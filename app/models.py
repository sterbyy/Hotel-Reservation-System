from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class BookingStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


class PaymentStatus(StrEnum):
    FAILED = "FAILED"
    SUCCEEDED = "SUCCEEDED"
    REFUNDED = "REFUNDED"


class Room(Base):
    __tablename__ = "rooms"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_rooms_capacity"),
        CheckConstraint("nightly_rate >= 0", name="ck_rooms_nightly_rate"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(80))
    capacity: Mapped[int]
    nightly_rate: Mapped[Decimal] = mapped_column(Numeric(10, 2))
    amenities: Mapped[list[str]] = mapped_column(
        ARRAY(Text), server_default=text("'{}'::text[]")
    )


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        CheckConstraint("check_out > check_in", name="ck_bookings_dates"),
        CheckConstraint("guests > 0", name="ck_bookings_guests"),
        CheckConstraint("total_price >= 0", name="ck_bookings_total_price"),
        CheckConstraint(
            "status IN ('PENDING', 'CONFIRMED', 'CANCELLED')", name="ck_bookings_status"
        ),
        CheckConstraint("octet_length(access_token_hash) = 32", name="ck_bookings_token_hash"),
        Index("ix_bookings_room_dates", "room_id", "check_in", "check_out"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    room_id: Mapped[int] = mapped_column(ForeignKey("rooms.id"))
    check_in: Mapped[date]
    check_out: Mapped[date]
    guests: Mapped[int]
    status: Mapped[str] = mapped_column(String(16))
    total_price: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    access_token_hash: Mapped[bytes | None] = mapped_column(LargeBinary)
    # Nullable only for bookings created before email collection was introduced.
    email: Mapped[str | None] = mapped_column(String(320))
    confirmation_email_sent: Mapped[bool | None]


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        CheckConstraint(
            "status IN ('FAILED', 'SUCCEEDED', 'REFUNDED')", name="ck_payments_status"
        ),
        CheckConstraint(
            "(status = 'REFUNDED' AND refunded_amount IS NOT NULL AND refunded_amount >= 0) "
            "OR (status <> 'REFUNDED' AND refunded_amount IS NULL)",
            name="ck_payments_refund",
        ),
    )

    booking_id: Mapped[int] = mapped_column(
        ForeignKey("bookings.id"), primary_key=True, autoincrement=False
    )
    status: Mapped[str] = mapped_column(String(16))
    refunded_amount: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))


class Receipt(Base):
    __tablename__ = "receipts"
    __table_args__ = (UniqueConstraint("receipt_number", name="uq_receipts_number"),)

    # One durable receipt per payment (payments are keyed by booking_id).
    booking_id: Mapped[int] = mapped_column(ForeignKey("payments.booking_id"), primary_key=True)
    receipt_number: Mapped[str] = mapped_column(String(40))
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    room_name: Mapped[str] = mapped_column(String(120))
    check_in: Mapped[date]
    check_out: Mapped[date]
    guests: Mapped[int]
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    currency: Mapped[str] = mapped_column(String(3), server_default=text("'KZT'"))
    pdf_data: Mapped[bytes] = mapped_column(LargeBinary)
    email_sent: Mapped[bool | None]


class HotelReview(Base):
    __tablename__ = "hotel_reviews"
    __table_args__ = (
        UniqueConstraint("booking_id", name="uq_hotel_reviews_booking"),
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_hotel_reviews_rating"),
        CheckConstraint("char_length(comment) BETWEEN 3 AND 1000", name="ck_hotel_reviews_comment"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    booking_id: Mapped[int] = mapped_column(ForeignKey("bookings.id"))
    rating: Mapped[int]
    comment: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
