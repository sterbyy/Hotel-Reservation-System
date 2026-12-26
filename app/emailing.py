"""Booking and receipt email templates and optional SMTP delivery."""

from contextlib import contextmanager
from collections.abc import Iterator
import logging
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from html import escape
from typing import Protocol

from app.config import Settings
from app.models import Booking, Receipt, Room

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmailContent:
    recipient: str
    subject: str
    text: str
    html: str
    kind: str
    booking_id: int
    attachment: bytes | None = None
    attachment_name: str | None = None


class EmailComposer:
    hotel_name = "Морской бриз"

    @staticmethod
    def _message(subject: str, lines: list[tuple[str, str]], intro: str) -> tuple[str, str]:
        text = "\n".join([intro, "", *(f"{label}: {value}" for label, value in lines)])
        rows = "".join(
            "<tr>"
            f'<th style="padding:8px 12px;text-align:left;color:#5a6670">{escape(label)}</th>'
            f'<td style="padding:8px 12px">{escape(value)}</td></tr>'
            for label, value in lines
        )
        html = (
            '<div style="font-family:Arial,sans-serif;color:#14202b;max-width:620px">'
            f"<h1 style=\"font-family:Georgia,serif;color:#0e6f78\">{escape(subject)}</h1>"
            f"<p>{escape(intro)}</p><table style=\"border-collapse:collapse;width:100%\">"
            f"{rows}</table><p>{escape(EmailComposer.hotel_name)}</p></div>"
        )
        return text, html

    def booking_confirmation(
        self, *, recipient: str, booking: Booking, room: Room
    ) -> EmailContent:
        lines = [
            ("Гостиница", self.hotel_name),
            ("Бронирование", f"№ {booking.id}"),
            ("Номер", room.name),
            ("Заезд", booking.check_in.isoformat()),
            ("Выезд", booking.check_out.isoformat()),
            ("Гостей", str(booking.guests)),
            ("Стоимость", f"{booking.total_price:.2f} KZT"),
            ("Статус", str(booking.status)),
        ]
        text, html = self._message(
            "Бронирование зарегистрировано", lines,
            "Ваше бронирование успешно зарегистрировано.",
        )
        return EmailContent(recipient, "Бронирование зарегистрировано — Морской бриз", text, html, "booking", booking.id)

    def payment_receipt(
        self, *, recipient: str, booking: Booking, receipt: Receipt
    ) -> EmailContent:
        lines = [
            ("Бронирование", f"№ {booking.id}"),
            ("Чек", receipt.receipt_number),
            ("Номер", receipt.room_name),
            ("Даты проживания", f"{receipt.check_in.isoformat()} — {receipt.check_out.isoformat()}"),
            ("Гостей", str(receipt.guests)),
            ("Оплачено", f"{receipt.amount:.2f} {receipt.currency}"),
            ("Статус платежа", "Оплачено (демонстрационный режим)"),
        ]
        text, html = self._message(
            "Демонстрационная оплата прошла успешно", lines,
            "Платёж отмечен как успешный в демонстрационном режиме. Это не банковская транзакция.",
        )
        disclaimer = "Демонстрационный чек. Не является фискальным документом."
        text += f"\n\n{disclaimer}"
        html = html.replace("</div>", f"<p><strong>{escape(disclaimer)}</strong></p></div>")
        return EmailContent(
            recipient, "Чек по бронированию — Морской бриз", text, html,
            "receipt", booking.id, receipt.pdf_data, f"{receipt.receipt_number}.pdf",
        )


class EmailSender(Protocol):
    def send(self, content: EmailContent) -> bool: ...


class SmtpEmailSender:
    def __init__(self, settings: Settings):
        self.host = settings.smtp_host
        self.port = settings.smtp_port
        self.user = settings.smtp_user
        self.password = (
            settings.smtp_password.get_secret_value() if settings.smtp_password else None
        )
        self.from_email = settings.smtp_from_email
        self.implicit_tls = self.port == 465
        self.use_tls = settings.smtp_use_tls and not self.implicit_tls
        self.configured = bool(self.host and self.from_email and (not self.user or self.password))
        if not self.configured:
            missing = [
                name
                for name, value in (
                    ("SMTP_HOST", self.host),
                    ("SMTP_FROM_EMAIL", self.from_email),
                    ("SMTP_PASSWORD", self.password or not self.user),
                )
                if not value
            ]
            # Names only. Uvicorn leaves INFO records of the app hidden, so warn.
            logger.warning("SMTP is not configured; email delivery is disabled, missing: %s", ", ".join(missing))

    def send(self, content: EmailContent) -> bool:
        if not self.configured:
            return False
        message = EmailMessage()
        message["From"] = self.from_email
        message["To"] = content.recipient
        message["Subject"] = content.subject
        message["Date"] = formatdate(localtime=True)
        message["Message-ID"] = make_msgid(domain=str(self.from_email).rpartition("@")[2] or None)
        message.set_content(content.text)
        message.add_alternative(content.html, subtype="html")
        if content.attachment is not None:
            message.add_attachment(
                content.attachment,
                maintype="application",
                subtype="pdf",
                filename=content.attachment_name or "receipt.pdf",
            )
        try:
            with self.connect() as smtp:
                smtp.send_message(message)
            return True
        except (OSError, smtplib.SMTPException) as error:
            logger.error(
                "SMTP delivery failed: %s code=%s type=%s booking_id=%d",
                type(error).__name__,
                getattr(error, "smtp_code", "-"),
                content.kind,
                content.booking_id,
            )
            return False

    @contextmanager
    def connect(self) -> Iterator[smtplib.SMTP]:
        with self._connect() as smtp:
            smtp.ehlo()
            if self.use_tls:
                smtp.starttls(context=ssl.create_default_context())
                smtp.ehlo()
            if self.user:
                if self.host == "smtp.gmail.com" and "PLAIN" in smtp.esmtp_features.get("auth", "").split():
                    # Over verified TLS, report Gmail's first response. login() may
                    # retry LOGIN after a 535 and obscure the original rejection.
                    smtp.auth("PLAIN", lambda challenge=None: f"\0{self.user}\0{self.password or ''}")
                else:
                    smtp.login(self.user, self.password or "")
            yield smtp

    def _connect(self) -> smtplib.SMTP:
        if self.implicit_tls:
            return smtplib.SMTP_SSL(
                self.host, self.port, timeout=10, context=ssl.create_default_context()
            )
        if self.user and not self.use_tls:
            raise smtplib.SMTPNotSupportedError("SMTP login requires TLS")
        return smtplib.SMTP(self.host, self.port, timeout=10)


class BookingEmailService:
    def __init__(self, composer: EmailComposer, sender: EmailSender):
        self.composer = composer
        self.sender = sender

    def send_booking_confirmation(self, booking: Booking, room: Room) -> bool:
        if not booking.email:
            logger.info("Booking email unavailable for legacy booking_id=%d", booking.id)
            return False
        return self._send(self.composer.booking_confirmation(
            recipient=booking.email, booking=booking, room=room,
        ))

    def send_receipt(self, booking: Booking, receipt: Receipt) -> bool:
        if not booking.email:
            logger.info("Receipt email unavailable for legacy booking_id=%d", booking.id)
            return False
        return self._send(self.composer.payment_receipt(
            recipient=booking.email, booking=booking, receipt=receipt,
        ))

    def _send(self, content: EmailContent) -> bool:
        try:
            sent = self.sender.send(content)
        except Exception:
            logger.error(
                "Email composition or delivery failed: type=%s booking_id=%d",
                content.kind,
                content.booking_id,
            )
            return False
        if not sent:
            logger.warning("Email not delivered: type=%s booking_id=%d", content.kind, content.booking_id)
        return sent
