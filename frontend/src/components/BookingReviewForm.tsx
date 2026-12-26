import { useState } from "react";
import { api } from "../api/client";
import { InlineError } from "./States";

interface Props {
  bookingId: number;
  token: string;
  onSubmitted: () => void;
}

export function BookingReviewForm({ bookingId, token, onSubmitted }: Props) {
  const [rating, setRating] = useState("");
  const [comment, setComment] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function submit() {
    setPending(true);
    setError(null);
    try {
      await api.createReview(bookingId, token, { rating: Number(rating), comment: comment.trim() });
      onSubmitted();
    } catch (problem) {
      setError(problem);
    } finally {
      setPending(false);
    }
  }

  return (
    <details>
      <summary className="mut">Оставить отзыв об отеле</summary>
      <form className="review-form" onSubmit={(event) => { event.preventDefault(); void submit(); }}>
        <label className="f">
          Оценка
          <select required value={rating} onChange={(event) => setRating(event.target.value)}>
            <option value="">Выберите оценку</option>
            {[5, 4, 3, 2, 1].map((score) => <option key={score} value={score}>{score} из 5</option>)}
          </select>
        </label>
        <label className="f">
          Отзыв
          <textarea required minLength={3} maxLength={1000} rows={4} value={comment}
            onChange={(event) => setComment(event.target.value)} />
        </label>
        {error ? <InlineError error={error} /> : null}
        <button className="btn" type="submit" disabled={pending || comment.trim().length < 3}>
          {pending ? "Публикуем…" : "Опубликовать отзыв"}
        </button>
      </form>
    </details>
  );
}
