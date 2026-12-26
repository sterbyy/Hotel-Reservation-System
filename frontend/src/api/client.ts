import type {
  BookingCreate,
  BookingCreated,
  BookingState,
  DemoPaymentOutcome,
  HotelReview,
  ReviewCreate,
  RoomDetails,
  RoomSummary,
  Stay,
} from "./types";

/** Empty by default so the Vite dev proxy keeps the browser on one origin. */
const BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

/** Public header name from app/api/bookings.py. */
const TOKEN_HEADER = "X-Booking-Access-Token";

interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
  type: string;
}

/** A failed API call, carrying the HTTP status so screens can react to 404/409. */
export class ApiError extends Error {
  readonly status: number;
  readonly issues: ValidationIssue[];

  constructor(status: number, message: string, issues: ValidationIssue[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.issues = issues;
  }
}

/** Raised when the browser could not reach the backend at all. */
export class NetworkError extends Error {
  constructor() {
    super("Не удалось связаться с сервером. Проверьте, что backend запущен.");
    this.name = "NetworkError";
  }
}

const FALLBACK: Record<number, string> = {
  400: "Запрос отклонён сервером.",
  404: "Запрошенные данные не найдены.",
  409: "Данные изменились: повторите действие.",
  422: "Проверьте введённые значения.",
  500: "Внутренняя ошибка сервера.",
  503: "База данных недоступна. Попробуйте позже.",
};

/** Fixed English details from app/services.py, shown to the guest in Russian. */
const DETAILS: Record<string, string> = {
  "Booking not found": "Бронь не найдена или доступ к ней потерян.",
  "Room not found": "Номер не найден.",
  "Receipt not found": "Чек для этой брони не найден.",
  "Guest count exceeds room capacity": "Гостей больше, чем вмещает номер.",
  "Check-in date is in the past": "Дата заезда не может быть в прошлом.",
  "Room is unavailable for the selected dates": "Номер уже занят на выбранные даты. Измените период.",
  "Cancelled booking cannot be paid": "Отменённую бронь нельзя оплатить.",
  "Confirmed booking cannot be paid again": "Бронь уже оплачена.",
  "Booking cannot be cancelled on or after check-in": "Бронь нельзя отменить в день заезда и позже.",
  "A successful payment receipt is not available": "Чек доступен только после успешной оплаты.",
  "Only confirmed bookings can review the hotel": "Отзыв можно оставить только по оплаченной брони.",
  "This booking already has a review": "По этой брони уже есть отзыв.",
  "Database unavailable": FALLBACK[503],
};

const FIELDS: Record<string, string> = {
  email: "Проверьте адрес электронной почты.",
  check_in: "Проверьте дату заезда.",
  check_out: "Проверьте дату выезда.",
  guests: "Проверьте количество гостей.",
  rating: "Выберите оценку от 1 до 5.",
  comment: "Отзыв должен содержать от 3 до 1000 символов.",
};

/** The backend answers with either {detail: string} or {detail: ValidationIssue[]}. */
async function readError(response: Response): Promise<ApiError> {
  let detail: unknown;
  try {
    detail = ((await response.json()) as { detail?: unknown }).detail;
  } catch {
    detail = undefined;
  }
  if (typeof detail === "string" && detail) {
    if (response.status === 503 && detail === "Database schema is incompatible") {
      return new ApiError(503, "База данных не готова. Примените миграции (alembic upgrade head) и повторите попытку.");
    }
    return new ApiError(
      response.status,
      DETAILS[detail] ?? FALLBACK[response.status] ?? detail,
    );
  }
  if (Array.isArray(detail)) {
    const issues = detail as ValidationIssue[];
    const field = issues[0]?.loc.at(-1);
    const message = FIELDS[String(field)] ?? FALLBACK[422];
    return new ApiError(response.status, message, issues);
  }
  return new ApiError(
    response.status,
    FALLBACK[response.status] ?? `Ошибка сервера (${response.status}).`,
  );
}

interface RequestOptions {
  method?: "GET" | "POST";
  body?: unknown;
  token?: string;
  signal?: AbortSignal;
}

async function requestResponse(path: string, options: RequestOptions = {}): Promise<Response> {
  const { method = "GET", body, token, signal } = options;
  const headers: Record<string, string> = {};
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (token) {
    headers[TOKEN_HEADER] = token;
  }

  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      signal,
    });
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") {
      throw error;
    }
    throw new NetworkError();
  }

  if (!response.ok) {
    throw await readError(response);
  }
  return response;
}

async function request<T>(path: string, options?: RequestOptions): Promise<T> {
  return (await (await requestResponse(path, options)).json()) as T;
}

function stayQuery(stay: Stay): string {
  return new URLSearchParams({
    check_in: stay.check_in,
    check_out: stay.check_out,
    guests: String(stay.guests),
  }).toString();
}

export const api = {
  health: (signal?: AbortSignal) => request<{ status: "ok" }>("/health", { signal }),

  searchRooms: (stay: Stay, signal?: AbortSignal) =>
    request<RoomSummary[]>(`/api/rooms/search?${stayQuery(stay)}`, { signal }),

  roomDetails: (roomId: number, signal?: AbortSignal) =>
    request<RoomDetails>(`/api/rooms/${roomId}`, { signal }),

  createBooking: (booking: BookingCreate) =>
    request<BookingCreated>("/api/bookings", { method: "POST", body: booking }),

  getBooking: (bookingId: number, token: string, signal?: AbortSignal) =>
    request<BookingState>(`/api/bookings/${bookingId}`, { token, signal }),

  payBooking: (bookingId: number, token: string, outcome: DemoPaymentOutcome) =>
    request<BookingState>(`/api/bookings/${bookingId}/payment`, {
      method: "POST",
      body: { outcome },
      token,
    }),

  cancelBooking: (bookingId: number, token: string) =>
    request<BookingState>(`/api/bookings/${bookingId}/cancel`, { method: "POST", token }),

  downloadReceipt: async (bookingId: number, token: string) =>
    (await requestResponse(`/api/bookings/${bookingId}/receipt`, { token })).blob(),

  resendReceipt: (bookingId: number, token: string) =>
    request<BookingState>(`/api/bookings/${bookingId}/receipt/resend`, { method: "POST", token }),

  hotelReviews: (signal?: AbortSignal) =>
    request<HotelReview[]>("/api/hotel/reviews", { signal }),

  createReview: (bookingId: number, token: string, review: ReviewCreate) =>
    request<HotelReview>(`/api/bookings/${bookingId}/review`, { method: "POST", token, body: review }),
};
