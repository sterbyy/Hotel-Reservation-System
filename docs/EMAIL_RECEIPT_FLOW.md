# Booking email and demonstration receipts

New `POST /api/bookings` requests require an email address. The booking is committed before a confirmation email is attempted. The response includes `confirmation_email_sent`; a false value means the booking was saved but SMTP delivery was unavailable or failed.

Successful `POST /api/bookings/{booking_id}/payment` requests with `{"outcome":"SUCCEEDED"}` create one receipt in the same database transaction as the successful demo payment. The receipt has a unique number, immutable booking details, a PDF copy, and a one-to-one foreign key to the payment. Repeating the payment request returns that same receipt and does not send a duplicate email or create a second receipt. `FAILED` payments create no receipt.

Protected receipt endpoints use the `X-Booking-Access-Token` returned only when a booking is created:

- `GET /api/bookings/{booking_id}/receipt` downloads the PDF.
- `POST /api/bookings/{booking_id}/receipt/resend` retries email delivery without calling the payment simulator.

The PDF and its email clearly identify the payment as a demonstration and state that the receipt is not a fiscal document. No real payment provider is used.

## SMTP configuration

Set these values in `.env`; leave `SMTP_HOST` and `SMTP_FROM_EMAIL` empty to run without mail delivery:

```dotenv
SMTP_HOST=
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=
SMTP_FROM_EMAIL=
SMTP_USE_TLS=true
# Optional: path to a TrueType font with Cyrillic glyphs for the PDF.
# RECEIPT_FONT_PATH=
```

Use a local test SMTP server when exercising delivery. Automated tests replace the sender and clear SMTP configuration; they do not send real email. A Unicode TrueType font is discovered from common Windows and Linux locations, or can be set with `RECEIPT_FONT_PATH`.

## Migration

Apply Alembic revision `0003_booking_email_receipts`. The new booking email column is nullable in PostgreSQL to preserve existing rows; API validation requires an email for every newly created booking. The migration creates the durable `receipts` table without changing existing bookings or payments.
