import hashlib
import logging
import secrets
from collections.abc import Callable
from datetime import UTC, date, datetime

from sqlalchemy.orm import Session

from app.booking_events import BookingEvent, BookingEventPublisher, BookingEventType
from app.cancellation import CancellationPolicy, PaidCancellationPolicy, UnpaidCancellationPolicy
from app.emailing import BookingEmailService
from app.models import Booking, BookingStatus, HotelReview, Payment, PaymentStatus, Receipt, Room
from app.payments import DemoPaymentOutcome, PaymentGatewayFactory
from app.repositories import BookingRepository, ReviewRepository, RoomRepository
from app.receipts import ReceiptService
from app.schemas import (
    BookingCreate,
    BookingCreatedResponse,
    BookingResponse,
    BookingStateResponse,
    PaymentResponse,
    ReviewCreate,
    ReviewResponse,
)

logger = logging.getLogger(__name__)


class RoomNotFound(Exception):
    pass


class RoomCapacityExceeded(Exception):
    pass


class RoomUnavailable(Exception):
    pass


class CheckInPast(Exception):
    pass


class BookingNotFound(Exception):
    pass


class BookingConflict(Exception):
    pass


def utc_today() -> date:
    return datetime.now(UTC).date()


def token_digest(token: str | None) -> bytes:
    if token is None or len(token) != 43 or not token.isascii():
        raise BookingNotFound("Booking not found")
    return hashlib.sha256(token.encode("ascii")).digest()


def booking_state(
    session: Session, booking: Booking, payment: Payment | None, receipt: Receipt | None = None
) -> BookingStateResponse:
    return BookingStateResponse(
        **BookingResponse.model_validate(booking).model_dump(),
        payment=PaymentResponse.model_validate(payment) if payment is not None else None,
        receipt_number=receipt.receipt_number if receipt is not None else None,
        receipt_email_sent=receipt.email_sent if receipt is not None else None,
        review_submitted=(
            booking.status != BookingStatus.PENDING
            and ReviewRepository(session).exists_for_booking(booking.id)
        ),
    )


def booking_event(
    kind: BookingEventType, booking: Booking, payment: Payment | None = None
) -> BookingEvent:
    return BookingEvent(
        kind,
        booking.id,
        BookingStatus(booking.status),
        PaymentStatus(payment.status) if payment is not None else None,
    )


class BookingService:
    def __init__(
        self,
        gateway_factory: PaymentGatewayFactory,
        publisher: BookingEventPublisher,
        today: Callable[[], date] = utc_today,
        email_service: BookingEmailService | None = None,
        receipt_service: ReceiptService | None = None,
    ):
        self.gateway_factory = gateway_factory
        self.publisher = publisher
        self.today = today
        self.email_service = email_service
        self.receipt_service = receipt_service
        self.cancellation_policies: dict[BookingStatus, CancellationPolicy] = {
            BookingStatus.PENDING: UnpaidCancellationPolicy(),
            BookingStatus.CONFIRMED: PaidCancellationPolicy(),
        }

    def create(self, session: Session, request: BookingCreate) -> BookingCreatedResponse:
        rooms = RoomRepository(session)
        bookings = BookingRepository(session)
        if request.check_in < self.today():
            raise CheckInPast("Check-in date is in the past")

        with session.begin():
            room = rooms.lock(request.room_id)
            if room is None:
                raise RoomNotFound("Room not found")
            if request.guests > room.capacity:
                raise RoomCapacityExceeded("Guest count exceeds room capacity")
            if bookings.overlaps(room.id, request.check_in, request.check_out):
                raise RoomUnavailable("Room is unavailable for the selected dates")

            token = secrets.token_urlsafe(32)
            nights = (request.check_out - request.check_in).days
            booking = Booking(
                room_id=room.id,
                check_in=request.check_in,
                check_out=request.check_out,
                guests=request.guests,
                email=str(request.email),
                confirmation_email_sent=None,
                status=BookingStatus.PENDING,
                total_price=room.nightly_rate * nights,
                access_token_hash=token_digest(token),
            )
            bookings.add(booking)
            response = BookingCreatedResponse(
                **BookingResponse.model_validate(booking).model_dump(), access_token=token
            )
            event = booking_event(BookingEventType.CREATED, booking)
        self.publisher.publish(event)
        if self.email_service is not None:
            sent = self._send_booking_email(booking, room)
            try:
                with session.begin():
                    booking.confirmation_email_sent = sent
                    session.add(booking)
            except Exception:
                logger.error("Could not persist booking email status: booking_id=%d", booking.id)
            response = response.model_copy(update={"confirmation_email_sent": sent})
        return response

    def _send_booking_email(self, booking: Booking, room: Room) -> bool:
        try:
            return self.email_service.send_booking_confirmation(booking, room) if self.email_service else False
        except Exception:
            logger.error("Booking email failed: booking_id=%d", booking.id)
            return False

    def get(self, session: Session, booking_id: int, token: str | None) -> BookingStateResponse:
        state = BookingRepository(session).details(booking_id, token_digest(token))
        if state is None:
            raise BookingNotFound("Booking not found")
        return booking_state(session, *state, BookingRepository(session).get_receipt(booking_id))

    def pay(
        self, session: Session, booking_id: int, token: str | None, outcome: DemoPaymentOutcome
    ) -> BookingStateResponse:
        bookings = BookingRepository(session)
        digest = token_digest(token)
        receipt = None
        email_receipt = False
        event = None
        with session.begin():
            booking = bookings.lock(booking_id, digest)
            if booking is None:
                raise BookingNotFound("Booking not found")
            if booking.status == BookingStatus.CANCELLED:
                raise BookingConflict("Cancelled booking cannot be paid")

            # Read payment in a new statement after obtaining the booking lock.
            payment = bookings.get_payment(booking.id)
            if booking.status == BookingStatus.CONFIRMED:
                if payment is None or payment.status != PaymentStatus.SUCCEEDED:
                    raise BookingConflict("Booking has an inconsistent payment state")
                if outcome == DemoPaymentOutcome.FAILED:
                    raise BookingConflict("Confirmed booking cannot be paid again")
                receipt = bookings.get_receipt(booking.id)
                if receipt is None and self.receipt_service is not None:
                    room = RoomRepository(session).get(booking.room_id)
                    if room is None:
                        raise BookingNotFound("Booking not found")
                    receipt = self.receipt_service.create(session, booking, room)
                    email_receipt = True
            elif payment is not None:
                if payment.status != PaymentStatus.FAILED:
                    raise BookingConflict("Booking has an inconsistent payment state")
                if outcome == DemoPaymentOutcome.FAILED:
                    return booking_state(session, booking, payment)

            if booking.status != BookingStatus.CONFIRMED:
                gateway = self.gateway_factory.create_gateway()
                approved = gateway.charge(outcome)
                payment_status = PaymentStatus.SUCCEEDED if approved else PaymentStatus.FAILED
                if payment is None:
                    payment = Payment(booking_id=booking.id, status=payment_status)
                    bookings.add_payment(payment)
                else:
                    payment.status = payment_status

                kind = BookingEventType.PAYMENT_FAILED
                if approved:
                    booking.status = BookingStatus.CONFIRMED
                    kind = BookingEventType.CONFIRMED
                    room = RoomRepository(session).get(booking.room_id)
                    if room is None:
                        raise BookingNotFound("Booking not found")
                    if self.receipt_service is not None:
                        receipt = self.receipt_service.create(session, booking, room)
                        email_receipt = True
                event = booking_event(kind, booking, payment)
            if receipt is None:
                receipt = bookings.get_receipt(booking.id)
            response = booking_state(session, booking, payment, receipt)
        if event is not None:
            self.publisher.publish(event)
        if email_receipt and receipt is not None and self.email_service is not None:
            sent = self._send_receipt_email(booking, receipt)
            try:
                with session.begin():
                    receipt.email_sent = sent
                    session.add(receipt)
            except Exception:
                logger.error("Could not persist receipt email status: booking_id=%d", booking.id)
            response = response.model_copy(update={"receipt_email_sent": sent})
        return response

    def _send_receipt_email(self, booking: Booking, receipt: Receipt) -> bool:
        try:
            return self.email_service.send_receipt(booking, receipt) if self.email_service else False
        except Exception:
            logger.error("Receipt email failed: booking_id=%d", booking.id)
            return False

    def resend_receipt(self, session: Session, booking_id: int, token: str | None) -> BookingStateResponse:
        bookings = BookingRepository(session)
        with session.begin():
            booking = bookings.lock(booking_id, token_digest(token))
            if booking is None:
                raise BookingNotFound("Booking not found")
            payment = bookings.get_payment(booking_id)
            receipt = bookings.get_receipt(booking_id)
            if payment is None or payment.status != PaymentStatus.SUCCEEDED or receipt is None:
                raise BookingConflict("A successful payment receipt is not available")
        sent = self._send_receipt_email(booking, receipt)
        try:
            with session.begin():
                receipt.email_sent = sent
                session.add(receipt)
        except Exception:
            logger.error("Could not persist resent receipt email status: booking_id=%d", booking.id)
        return booking_state(session, booking, payment, receipt)

    def receipt_pdf(self, session: Session, booking_id: int, token: str | None):
        state = BookingRepository(session).details(booking_id, token_digest(token))
        if state is None:
            raise BookingNotFound("Booking not found")
        payment = state[1]
        receipt = BookingRepository(session).get_receipt(booking_id)
        if payment is None or payment.status != PaymentStatus.SUCCEEDED or receipt is None:
            raise BookingNotFound("Receipt not found")
        return receipt

    def cancel(
        self, session: Session, booking_id: int, token: str | None
    ) -> BookingStateResponse:
        bookings = BookingRepository(session)
        digest = token_digest(token)
        with session.begin():
            booking = bookings.lock(booking_id, digest)
            if booking is None:
                raise BookingNotFound("Booking not found")
            payment = bookings.get_payment(booking.id)
            if booking.status == BookingStatus.CANCELLED:
                return booking_state(session, booking, payment, bookings.get_receipt(booking.id))

            policy = self.cancellation_policies[BookingStatus(booking.status)]
            decision = policy.decide((booking.check_in - self.today()).days)
            if not decision.allowed:
                raise BookingConflict("Booking cannot be cancelled on or after check-in")
            if decision.refund:
                if payment is None or payment.status != PaymentStatus.SUCCEEDED:
                    raise BookingConflict("Booking has an inconsistent payment state")
                gateway = self.gateway_factory.create_gateway()
                payment.refunded_amount = gateway.refund(booking.total_price)
                payment.status = PaymentStatus.REFUNDED

            booking.status = BookingStatus.CANCELLED
            event = booking_event(BookingEventType.CANCELLED, booking, payment)
            response = booking_state(session, booking, payment, bookings.get_receipt(booking.id))
        self.publisher.publish(event)
        return response

    def review(
        self, session: Session, booking_id: int, token: str | None, request: ReviewCreate
    ) -> ReviewResponse:
        bookings = BookingRepository(session)
        reviews = ReviewRepository(session)
        with session.begin():
            booking = bookings.lock(booking_id, token_digest(token))
            if booking is None:
                raise BookingNotFound("Booking not found")
            payment = bookings.get_payment(booking_id)
            if booking.status != BookingStatus.CONFIRMED or not payment or payment.status != PaymentStatus.SUCCEEDED:
                raise BookingConflict("Only confirmed bookings can review the hotel")
            if reviews.exists_for_booking(booking_id):
                raise BookingConflict("This booking already has a review")

            review = HotelReview(booking_id=booking_id, rating=request.rating, comment=request.comment)
            reviews.add(review)
            return ReviewResponse.model_validate(review)
