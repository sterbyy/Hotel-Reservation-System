import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, api } from "../api/client";
import type { BookingState, DemoPaymentOutcome } from "../api/types";
import { BookingReviewForm } from "../components/BookingReviewForm";
import { StatusPill, paymentStatusLabel } from "../components/BookingStatus";
import { Empty, InlineError, Loading, describeError } from "../components/States";
import { formatFullDate, formatMoney, guestsLabel, nightsBetween, nightsLabel } from "../lib/format";
import { roomCover } from "../lib/images";
import { forgetBooking, isTemporaryStorage, loadBookings } from "../lib/storage";
import type { SavedBooking } from "../lib/storage";

type Loaded =
  | { kind: "loading" }
  | { kind: "ready"; state: BookingState }
  | { kind: "missing" }
  | { kind: "error"; error: unknown };

export function BookingsPage() {
  const [saved, setSaved] = useState<SavedBooking[]>(() => loadBookings());
  const [states, setStates] = useState<Record<number, Loaded>>({});
  const [busy, setBusy] = useState<number | null>(null);
  const [confirming, setConfirming] = useState<number | null>(null);
  const [actionError, setActionError] = useState<Record<number, unknown>>({});

  const refresh = useCallback(async (item: SavedBooking, signal?: AbortSignal) => {
    setStates((current) => ({ ...current, [item.id]: { kind: "loading" } }));
    try {
      const state = await api.getBooking(item.id, item.token, signal);
      setStates((current) => ({ ...current, [item.id]: { kind: "ready", state } }));
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      // 404 also covers a token the server no longer accepts.
      const kind = error instanceof ApiError && error.status === 404 ? "missing" : "error";
      setStates((current) => ({
        ...current,
        [item.id]: kind === "missing" ? { kind: "missing" } : { kind: "error", error },
      }));
    }
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    for (const item of saved) {
      void refresh(item, controller.signal);
    }
    return () => controller.abort();
  }, [saved, refresh]);

  // Lets the confirmation link from the room page scroll to the fresh booking.
  useEffect(() => {
    const target = window.location.hash.slice(1);
    if (target) {
      document.getElementById(target)?.scrollIntoView({ block: "center" });
    }
  }, [saved]);

  async function act(
    item: SavedBooking,
    action: (token: string) => Promise<BookingState>,
  ): Promise<void> {
    setBusy(item.id);
    setActionError((current) => ({ ...current, [item.id]: null }));
    try {
      const state = await action(item.token);
      setStates((current) => ({ ...current, [item.id]: { kind: "ready", state } }));
    } catch (error) {
      setActionError((current) => ({ ...current, [item.id]: error }));
      void refresh(item);
    } finally {
      setBusy(null);
    }
  }

  function pay(item: SavedBooking, outcome: DemoPaymentOutcome) {
    return act(item, (token) => api.payBooking(item.id, token, outcome));
  }

  async function downloadReceipt(item: SavedBooking, receiptNumber: string) {
    setBusy(item.id);
    setActionError((current) => ({ ...current, [item.id]: null }));
    try {
      const blob = await api.downloadReceipt(item.id, item.token);
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = `${receiptNumber}.pdf`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      setActionError((current) => ({ ...current, [item.id]: error }));
    } finally {
      setBusy(null);
    }
  }

  async function cancel(item: SavedBooking) {
    setConfirming(null);
    await act(item, (token) => api.cancelBooking(item.id, token));
  }

  function forget(id: number) {
    setSaved(forgetBooking(id));
  }

  if (saved.length === 0) {
    return (
      <>
        <h1>Мои брони</h1>
        <p className="lead">
          Здесь появятся брони, оформленные в этом браузере.
        </p>
        <Empty
          title="Броней пока нет"
          description="Найдите свободный номер и оформите бронь — она появится в этом списке."
        >
          <Link className="btn" to="/">
            Найти номер
          </Link>
        </Empty>
      </>
    );
  }

  return (
    <>
      <h1>Мои брони</h1>
      <p className="lead">
        {isTemporaryStorage()
          ? "Хранилище недоступно. Скачайте чек до обновления или закрытия страницы."
          : "Брони доступны в этом профиле браузера до очистки данных сайта. Статусы обновляются с сервера."}
      </p>

      <div className="list" style={{ display: "flex", flexDirection: "column", gap: 20 }}>
        {saved.map((item) => {
          const loaded = states[item.id] ?? { kind: "loading" as const };
          const cover = roomCover(item.roomCategory ?? item.roomName);
          const state = loaded.kind === "ready" ? loaded.state : null;
          const nights = nightsBetween(item.checkIn, item.checkOut);
          const working = busy === item.id;
          // One request at a time: finishing another action must not re-enable this one.
          const locked = busy !== null;
          const payment = state?.payment ?? null;
          const receiptNumber = payment?.status === "SUCCEEDED" ? state?.receipt_number : null;

          return (
            <article className="card row" key={item.id} id={`booking-${item.id}`}>
              <div className="ph">
                <img src={cover.src} alt="" loading="lazy" />
                <span>Бронь №{item.id}</span>
              </div>
              <div className="cb">
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    gap: 12,
                    flexWrap: "wrap",
                    alignItems: "center",
                  }}
                >
                  <h3>{item.roomName}</h3>
                  {state ? <StatusPill status={state.status} /> : null}
                </div>

                <dl className="kv">
                  <dt>Заезд</dt>
                  <dd>{formatFullDate(item.checkIn)}</dd>
                  <dt>Выезд</dt>
                  <dd>{formatFullDate(item.checkOut)}</dd>
                  <dt>Срок</dt>
                  <dd>
                    {nightsLabel(nights)} · {guestsLabel(item.guests)}
                  </dd>
                  <dt>Сумма</dt>
                  <dd>{formatMoney(state?.total_price ?? item.totalPrice)}</dd>
                  {payment ? (
                    <>
                      <dt>Платёж</dt>
                      <dd>
                        {paymentStatusLabel(payment.status)}
                        {payment.refunded_amount
                          ? ` · возврат ${formatMoney(payment.refunded_amount)}`
                          : ""}
                      </dd>
                    </>
                  ) : null}
                  {receiptNumber ? (
                    <>
                      <dt>Квитанция</dt>
                      <dd>{receiptNumber}</dd>
                      <dt>Чек по почте</dt>
                      <dd role="status">
                        {state?.receipt_email_sent === true
                          ? "Письмо с PDF принято почтовым сервером."
                          : state?.receipt_email_sent === false
                            ? "Отправка не удалась. Скачайте PDF или повторите отправку."
                            : "Статус отправки неизвестен."}
                      </dd>
                    </>
                  ) : null}
                </dl>

                {loaded.kind === "loading" ? (
                  <Loading label="Запрашиваем состояние брони…" />
                ) : null}

                {loaded.kind === "missing" ? (
                  <div className="warn" role="status">
                    Бронь удалена или доступ с этого устройства потерян.
                  </div>
                ) : null}

                {loaded.kind === "error" ? (
                  <div className="err" role="alert">
                    <span>{describeError(loaded.error).description}</span>
                    <button className="out" type="button" onClick={() => void refresh(item)}>
                      Повторить
                    </button>
                  </div>
                ) : null}

                {actionError[item.id] ? <InlineError error={actionError[item.id]} /> : null}

                {confirming === item.id ? (
                  <div className="warn" role="alertdialog" aria-label={`Отмена брони №${item.id}`}>
                    <b>Отменить бронь №{item.id}?</b>
                    <span>
                      {state?.status === "CONFIRMED"
                        ? "Для оплаченной брони полный возврат возможен не позднее чем за два дня до заезда. Позже бронь отменяется без возврата."
                        : "Бронь ещё не оплачена, поэтому отмена проходит без возврата."}{" "}
                      Действие необратимо: номер снова станет доступен другим гостям.
                    </span>
                    <div className="actions">
                      <button
                        className="out danger"
                        type="button"
                        disabled={locked}
                        onClick={() => void cancel(item)}
                      >
                        {working ? "Отменяем…" : "Да, отменить"}
                      </button>
                      <button className="out" type="button" onClick={() => setConfirming(null)}>
                        Оставить бронь
                      </button>
                    </div>
                  </div>
                ) : null}

                <div className="actions">
                  {receiptNumber ? (
                    <button className="out" type="button" disabled={locked}
                      onClick={() => void downloadReceipt(item, receiptNumber)}>
                      Скачать PDF
                    </button>
                  ) : null}
                  {receiptNumber && !state?.receipt_email_sent ? (
                    <button className="out" type="button" disabled={locked}
                      onClick={() => void act(item, (token) => api.resendReceipt(item.id, token))}>
                      Повторить отправку письма
                    </button>
                  ) : null}
                  {state?.status === "PENDING" ? (
                    <>
                      <button
                        className="btn"
                        type="button"
                        disabled={locked}
                        onClick={() => void pay(item, "SUCCEEDED")}
                      >
                        {working ? "Обрабатываем…" : "Оплатить (demo)"}
                      </button>
                      <button
                        className="out"
                        type="button"
                        disabled={locked}
                        onClick={() => void pay(item, "FAILED")}
                        title="Демонстрация неуспешного платежа: бронь остаётся в статусе ожидания"
                      >
                        Отказ платежа
                      </button>
                    </>
                  ) : null}

                  {state && state.status !== "CANCELLED" ? (
                    <button
                      className="out danger"
                      type="button"
                      disabled={locked || confirming === item.id}
                      onClick={() => setConfirming(item.id)}
                    >
                      Отменить бронь
                    </button>
                  ) : null}

                  {state ? (
                    <button
                      className="out"
                      type="button"
                      disabled={locked}
                      onClick={() => void refresh(item)}
                    >
                      Обновить
                    </button>
                  ) : null}

                  {state?.status === "CANCELLED" || loaded.kind === "missing" ? (
                    <button className="out" type="button" onClick={() => forget(item.id)}>
                      Убрать из списка
                    </button>
                  ) : null}
                </div>

                {state?.review_submitted ? (
                  <Link to="/reviews">Отзыв опубликован</Link>
                ) : state?.status === "CONFIRMED" ? (
                  <BookingReviewForm bookingId={item.id} token={item.token}
                    onSubmitted={() => setStates((current) => ({
                      ...current,
                      [item.id]: { kind: "ready", state: { ...state, review_submitted: true } },
                    }))} />
                ) : null}

              </div>
            </article>
          );
        })}
      </div>
    </>
  );
}
