"""Durable demonstration receipts and printable PDF generation."""

from __future__ import annotations

import io
import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Booking, Receipt, Room

logger = logging.getLogger(__name__)

_CYRILLIC = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюя"
_LATIN = (
    "A B V G D E Yo Zh Z I Y K L M N O P R S T U F Kh Ts Ch Sh Shch ' Y ' E Yu Ya "
    "a b v g d e yo zh z i y k l m n o p r s t u f kh ts ch sh shch ' y ' e yu ya"
).split()
_TRANSLITERATE = str.maketrans(dict(zip(_CYRILLIC, _LATIN, strict=True)))


def _font_path(configured: str | None) -> Path | None:
    candidates = [configured] if configured else []
    candidates.extend([
        "C:/Windows/Fonts/DejaVuSans.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansCondensed.ttf",
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    ])
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate)
    return None


def generate_receipt_pdf(receipt: Receipt, font_path: str | None = None) -> bytes:
    """Create a one-page receipt PDF with a Unicode font when available."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen.canvas import Canvas

    buffer = io.BytesIO()
    canvas = Canvas(buffer, pagesize=A4, pageCompression=1)
    width, height = A4
    font = _font_path(font_path)
    if font is not None:
        pdfmetrics.registerFont(TTFont("ReceiptUnicode", str(font)))
        face = "ReceiptUnicode"
    else:
        logger.warning("No Unicode TTF font found for receipt PDF; using transliterated text")
        face = "Helvetica"

    def pdf_text(value: str) -> str:
        return value if font is not None else value.translate(_TRANSLITERATE)

    canvas.setTitle(f"Demonstration receipt {receipt.receipt_number}")
    canvas.setAuthor("Hotel Reservation System")
    canvas.setFillColorRGB(0.055, 0.435, 0.471)
    canvas.setFont(face, 18)
    canvas.drawString(48, height - 58, pdf_text("Морской бриз"))
    canvas.setFillColorRGB(0.08, 0.13, 0.17)
    canvas.setFont(face, 15)
    canvas.drawString(48, height - 92, pdf_text("Демонстрационный чек"))
    canvas.setFont(face, 10)
    canvas.setFillColorRGB(0.35, 0.40, 0.44)
    canvas.drawString(48, height - 112, pdf_text("Не является фискальным документом"))
    canvas.setStrokeColorRGB(0.88, 0.85, 0.80)
    canvas.line(48, height - 132, width - 48, height - 132)

    issued = receipt.issued_at.astimezone(UTC).strftime("%d.%m.%Y %H:%M UTC")
    rows = [
        ("Номер чека", receipt.receipt_number),
        ("Дата и время оплаты", issued),
        ("Бронирование", f"№ {receipt.booking_id}"),
        ("Номер", receipt.room_name),
        ("Заезд", receipt.check_in.strftime("%d.%m.%Y")),
        ("Выезд", receipt.check_out.strftime("%d.%m.%Y")),
        ("Количество гостей", str(receipt.guests)),
        ("Сумма", f"{receipt.amount:,.2f} {receipt.currency}"),
        ("Статус платежа", "Оплачено (демонстрационный режим)"),
    ]
    y = height - 164
    for label, value in rows:
        canvas.setFillColorRGB(0.35, 0.40, 0.44)
        canvas.setFont(face, 10)
        canvas.drawString(48, y, pdf_text(label))
        canvas.setFillColorRGB(0.08, 0.13, 0.17)
        canvas.setFont(face, 11)
        canvas.drawRightString(width - 48, y, pdf_text(value))
        y -= 29

    canvas.setStrokeColorRGB(0.88, 0.85, 0.80)
    canvas.line(48, y - 2, width - 48, y - 2)
    canvas.setFont(face, 9)
    canvas.setFillColorRGB(0.35, 0.40, 0.44)
    canvas.drawString(48, y - 24, pdf_text("Платёж выполнен в демонстрационном режиме сайта."))
    canvas.showPage()
    canvas.save()
    return buffer.getvalue()


class ReceiptService:
    def __init__(self, settings: Settings):
        self.font_path = settings.receipt_font_path

    def create(self, session: Session, booking: Booking, room: Room) -> Receipt:
        existing = session.get(Receipt, booking.id)
        if existing is not None:
            return existing
        receipt = Receipt(
            booking_id=booking.id,
            receipt_number=f"MB-{uuid4().hex[:16].upper()}",
            issued_at=datetime.now(UTC),
            room_name=room.name,
            check_in=booking.check_in,
            check_out=booking.check_out,
            guests=booking.guests,
            amount=booking.total_price,
            currency="KZT",
            pdf_data=b"",
            email_sent=None,
        )
        receipt.pdf_data = generate_receipt_pdf(receipt, self.font_path)
        session.add(receipt)
        session.flush()
        return receipt
