import { Link } from "react-router-dom";
import { api } from "../api/client";
import { Empty, ErrorState, Loading } from "../components/States";
import { formatFullDate, toIsoDate } from "../lib/format";
import { useAsync } from "../lib/useAsync";

export function ReviewsPage() {
  const reviews = useAsync(api.hotelReviews, []);

  return (
    <>
      <h1>Отзывы об отеле «Морской бриз»</h1>
      <p className="lead">Оставить отзыв можно из подтверждённой брони.</p>
      {reviews.loading ? <Loading label="Загружаем отзывы…" /> : null}
      {reviews.error ? <ErrorState error={reviews.error} onRetry={reviews.reload} /> : null}
      {reviews.data?.length === 0 ? (
        <Empty title="Отзывов пока нет" description="Если у вас есть подтверждённая бронь, вы можете оставить первый отзыв.">
          <Link className="out" to="/bookings">Мои брони</Link>
        </Empty>
      ) : null}
      {reviews.data && reviews.data.length > 0 ? (
        <div className="review-list">
          {reviews.data.map((review) => (
            <article key={review.id} className="card">
              <div className="cb">
                <h3>Оценка {review.rating} из 5</h3>
                <time className="mut" dateTime={review.created_at}>{formatFullDate(toIsoDate(new Date(review.created_at)))}</time>
                <p className="review-comment">{review.comment}</p>
              </div>
            </article>
          ))}
        </div>
      ) : null}
    </>
  );
}
