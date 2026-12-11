from collections.abc import Sequence

from fastapi import APIRouter

from app.api.bookings import SessionDependency
from app.models import HotelReview
from app.repositories import ReviewRepository
from app.schemas import ReviewResponse

router = APIRouter(prefix="/api/hotel", tags=["reviews"])


@router.get("/reviews", response_model=list[ReviewResponse])
def hotel_reviews(session: SessionDependency) -> Sequence[HotelReview]:
    return ReviewRepository(session).recent()
