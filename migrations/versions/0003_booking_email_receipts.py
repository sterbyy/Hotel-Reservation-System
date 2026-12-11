"""Store booking emails and one durable PDF receipt per payment."""

import sqlalchemy as sa
from alembic import op

revision = "0003_booking_email_receipts"
down_revision = "0002_booking_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Nullable preserves all historical bookings created before email collection.
    op.add_column("bookings", sa.Column("email", sa.String(length=320), nullable=True))
    op.add_column("bookings", sa.Column("confirmation_email_sent", sa.Boolean(), nullable=True))
    op.create_table(
        "receipts",
        sa.Column("booking_id", sa.Integer(), nullable=False),
        sa.Column("receipt_number", sa.String(length=40), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("room_name", sa.String(length=120), nullable=False),
        sa.Column("check_in", sa.Date(), nullable=False),
        sa.Column("check_out", sa.Date(), nullable=False),
        sa.Column("guests", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), server_default="KZT", nullable=False),
        sa.Column("pdf_data", sa.LargeBinary(), nullable=False),
        sa.Column("email_sent", sa.Boolean(), nullable=True),
        sa.ForeignKeyConstraint(["booking_id"], ["payments.booking_id"]),
        sa.PrimaryKeyConstraint("booking_id"),
        sa.UniqueConstraint("receipt_number", name="uq_receipts_number"),
    )


def downgrade() -> None:
    op.execute("LOCK TABLE bookings, receipts IN ACCESS EXCLUSIVE MODE")
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM receipts) OR EXISTS (
                SELECT 1 FROM bookings WHERE email IS NOT NULL OR confirmation_email_sent IS NOT NULL
            ) THEN
                RAISE EXCEPTION 'Cannot downgrade: email or receipt data exists';
            END IF;
        END;
        $$;
    """)
    op.drop_table("receipts")
    op.drop_column("bookings", "confirmation_email_sent")
    op.drop_column("bookings", "email")
