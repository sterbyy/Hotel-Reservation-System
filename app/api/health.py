from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import ProgrammingError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import Booking, HotelReview, Payment, Receipt, Room
from app.schemas import ErrorResponse

router = APIRouter()


class HealthResponse(BaseModel):
    status: Literal["ok"]


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={503: {"model": ErrorResponse, "description": "Database unavailable or schema incompatible"}},
)
def health(session: Annotated[Session, Depends(get_session)]) -> HealthResponse:
    try:
        session.execute(
            select(Room, Booking, Payment, Receipt, HotelReview)
            .select_from(Room)
            .outerjoin(Booking, Booking.room_id == Room.id)
            .outerjoin(Payment, Payment.booking_id == Booking.id)
            .outerjoin(Receipt, Receipt.booking_id == Payment.booking_id)
            .outerjoin(HotelReview, HotelReview.booking_id == Booking.id)
            .limit(0)
        )
    except ProgrammingError:
        raise
    except SQLAlchemyError as error:
        raise HTTPException(503, "Database unavailable") from error
    return HealthResponse(status="ok")
