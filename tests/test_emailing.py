from datetime import UTC, date, datetime
from decimal import Decimal
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import smtplib
import pytest
from pypdf import PdfReader

from app.config import Settings
from app.emailing import EmailComposer, SmtpEmailSender
from app.models import Receipt
from app.receipts import generate_receipt_pdf

DATABASE_URL = "postgresql+psycopg://hotel_app:example@127.0.0.1/hotel"


class FakeSMTP:
    def __init__(self, *, fail=False):
        self.fail = fail
        self.messages = []
        self.logged_in = None
        self.tls_started = False

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def ehlo(self):
        pass

    def starttls(self, context):
        self.tls_started = True

    def login(self, username, password):
        self.logged_in = (username, password)

    def send_message(self, message):
        if self.fail:
            raise smtplib.SMTPAuthenticationError(535, b"private server detail")
        self.messages.append(message)


def configured_settings(**changes):
    values = {
        "database_url": DATABASE_URL,
        "smtp_host": "smtp.test",
        "smtp_port": 587,
        "smtp_user": "demo-user",
        "smtp_password": "demo-password",
        "smtp_from_email": "hotel@example.test",
        "smtp_use_tls": True,
    }
    values.update(changes)
    return Settings(**values)


def test_booking_and_receipt_templates_have_text_and_html_alternatives():
    composer = EmailComposer()
    booking = SimpleNamespace(
        id=15,
        check_in=date(2030, 6, 10),
        check_out=date(2030, 6, 13),
        guests=2,
        total_price=Decimal("75001.50"),
        status="PENDING",
    )
    room = SimpleNamespace(name="Suite <sea>")
    message = composer.booking_confirmation(recipient="guest@example.test", booking=booking, room=room)
    assert "№ 15" in message.text
    assert "Suite <sea>" in message.text
    assert "Suite &lt;sea&gt;" in message.html
    assert "<table" in message.html

    receipt = SimpleNamespace(
        receipt_number="MB-123",
        room_name="Suite",
        check_in=booking.check_in,
        check_out=booking.check_out,
        guests=booking.guests,
        amount=booking.total_price,
        currency="KZT",
        pdf_data=b"%PDF-demo",
    )
    payment_message = composer.payment_receipt(
        recipient="guest@example.test", booking=booking, receipt=receipt
    )
    assert "Демонстрационный чек. Не является фискальным документом" in payment_message.text
    assert payment_message.attachment == b"%PDF-demo"
    assert payment_message.attachment_name == "MB-123.pdf"


def test_smtp_sender_uses_tls_and_multipart_messages(monkeypatch):
    smtp = FakeSMTP()
    monkeypatch.setattr("app.emailing.smtplib.SMTP", lambda *args, **kwargs: smtp)
    content = EmailComposer().booking_confirmation(
        recipient="guest@example.test",
        booking=SimpleNamespace(
            id=1, check_in=date(2030, 1, 1), check_out=date(2030, 1, 2), guests=1,
            total_price=Decimal("100.00"), status="PENDING",
        ),
        room=SimpleNamespace(name="Standard"),
    )
    assert SmtpEmailSender(configured_settings()).send(content) is True
    assert smtp.tls_started is True
    assert smtp.logged_in == ("demo-user", "demo-password")
    assert smtp.messages[0]["To"] == "guest@example.test"
    assert smtp.messages[0].get_body(preferencelist=("plain",)).get_content()
    receipt = SimpleNamespace(
        receipt_number="MB-123", room_name="Standard", check_in=date(2030, 1, 1),
        check_out=date(2030, 1, 2), guests=1, amount=Decimal("100.00"),
        currency="KZT", pdf_data=b"%PDF-demo",
    )
    payment_content = EmailComposer().payment_receipt(
        recipient="guest@example.test", booking=SimpleNamespace(id=1), receipt=receipt
    )
    assert SmtpEmailSender(configured_settings()).send(payment_content) is True
    attachment = next(smtp.messages[-1].iter_attachments())
    assert attachment.get_content_type() == "application/pdf"
    assert attachment.get_filename() == "MB-123.pdf"


def test_smtp_failure_does_not_expose_server_details_or_password(monkeypatch, caplog):
    smtp = FakeSMTP(fail=True)
    monkeypatch.setattr("app.emailing.smtplib.SMTP", lambda *args, **kwargs: smtp)
    content = EmailComposer().booking_confirmation(
        recipient="guest@example.test",
        booking=SimpleNamespace(
            id=2, check_in=date(2030, 1, 1), check_out=date(2030, 1, 2), guests=1,
            total_price=Decimal("100.00"), status="PENDING",
        ),
        room=SimpleNamespace(name="Standard"),
    )
    assert SmtpEmailSender(configured_settings()).send(content) is False
    assert "private server detail" not in caplog.text
    assert "demo-password" not in caplog.text


def test_smtp_disabled_returns_false_without_connecting(monkeypatch, caplog):
    caplog.set_level("INFO")
    def fail_if_called(*_args, **_kwargs):
        raise AssertionError("SMTP must not be contacted when it is not configured")

    monkeypatch.setattr("app.emailing.smtplib.SMTP", fail_if_called)
    sender = SmtpEmailSender(configured_settings(smtp_host=None, smtp_from_email=None))
    content = EmailComposer().booking_confirmation(
        recipient="guest@example.test",
        booking=SimpleNamespace(
            id=3, check_in=date(2030, 1, 1), check_out=date(2030, 1, 2), guests=1,
            total_price=Decimal("100.00"), status="PENDING",
        ),
        room=SimpleNamespace(name="Standard"),
    )
    assert sender.send(content) is False
    assert "SMTP is not configured" in caplog.text


def test_receipt_pdf_is_valid_pdf_and_contains_unique_receipt_metadata():
    font = Path("C:/Windows/Fonts/DejaVuSans.ttf")
    receipt = Receipt(
        booking_id=17,
        receipt_number="MB-0123456789ABCDEF",
        issued_at=datetime(2030, 6, 10, 12, 30, tzinfo=UTC),
        room_name="Standard Twin",
        check_in=date(2030, 6, 10),
        check_out=date(2030, 6, 13),
        guests=2,
        amount=Decimal("75001.50"),
        currency="KZT",
        pdf_data=b"",
    )
    pdf = generate_receipt_pdf(receipt, str(font) if font.is_file() else None)
    assert pdf.startswith(b"%PDF-")
    assert receipt.receipt_number.encode() in pdf
    extracted = "\n".join(page.extract_text() or "" for page in PdfReader(BytesIO(pdf)).pages)
    for expected in (
        "Демонстрационный чек",
        "Не является фискальным документом",
        receipt.receipt_number,
        "Standard Twin",
        "10.06.2030",
        "13.06.2030",
        "75,001.50 KZT",
        "Оплачено (демонстрационный режим)",
    ):
        assert expected in extracted


def test_openapi_exposes_required_email_and_receipt_routes():
    from app.main import create_app

    app = create_app(configured_settings(smtp_host=None, smtp_from_email=None))
    spec = app.openapi()
    booking_schema = spec["components"]["schemas"]["BookingCreate"]
    assert "email" in booking_schema["required"]
    assert booking_schema["properties"]["email"]["format"] == "email"
    assert "/api/bookings/{booking_id}/receipt" in spec["paths"]
    assert "/api/bookings/{booking_id}/receipt/resend" in spec["paths"]


def test_implicit_tls_and_plaintext_login_protection(monkeypatch):
    smtp = FakeSMTP()
    monkeypatch.setattr(smtplib, "SMTP_SSL", lambda *args, **kwargs: smtp)
    content = EmailComposer().booking_confirmation(
        recipient="guest@example.com",
        booking=SimpleNamespace(id=1, check_in=date.today(), check_out=date.today(),
                                guests=1, total_price=100, status="PENDING"),
        room=SimpleNamespace(name="Suite"),
    )
    assert SmtpEmailSender(configured_settings(smtp_port=465)).send(content)
    assert not smtp.tls_started
    assert smtp.logged_in == ("demo-user", "demo-password")
    monkeypatch.setattr(smtplib, "SMTP", lambda *args, **kwargs: pytest.fail("plaintext"))
    assert not SmtpEmailSender(configured_settings(smtp_use_tls=False)).send(content)


def test_missing_password_is_reported_without_values(caplog):
    sender = SmtpEmailSender(configured_settings(smtp_password=None))
    assert not sender.configured
    assert "SMTP_PASSWORD" in caplog.text
    assert "demo-user" not in caplog.text
