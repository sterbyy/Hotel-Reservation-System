"""Store one public hotel review per booking."""

import sqlalchemy as sa
from alembic import op

revision = "0004_hotel_reviews"
down_revision = "0003_booking_email_receipts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hotel_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("booking_id", sa.Integer(), sa.ForeignKey("bookings.id"), nullable=False),
        sa.Column("rating", sa.Integer(), nullable=False),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.UniqueConstraint("booking_id", name="uq_hotel_reviews_booking"),
        sa.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_hotel_reviews_rating"),
        sa.CheckConstraint("char_length(comment) BETWEEN 3 AND 1000", name="ck_hotel_reviews_comment"),
    )


def downgrade() -> None:
    op.drop_table("hotel_reviews")
