/** Mirrors app/schemas.py. Decimals arrive as strings with two decimal places. */

export type BookingStatus = "PENDING" | "CONFIRMED" | "CANCELLED";
export type PaymentStatus = "FAILED" | "SUCCEEDED" | "REFUNDED";
export type DemoPaymentOutcome = "SUCCEEDED" | "FAILED";

export interface RoomSummary {
  id: number;
  name: string;
  category: string;
  capacity: number;
  nightly_rate: string;
}

export interface RoomDetails extends RoomSummary {
  description: string;
  amenities: string[];
}

export interface Stay {
  check_in: string;
  check_out: string;
  guests: number;
}

export interface BookingCreate extends Stay {
  room_id: number;
  email: string;
}

export interface Payment {
  status: PaymentStatus;
  refunded_amount: string | null;
}

export interface Booking {
  id: number;
  room_id: number;
  status: BookingStatus;
  check_in: string;
  check_out: string;
  guests: number;
  total_price: string;
  email: string | null;
  confirmation_email_sent: boolean | null;
}

export interface BookingState extends Booking {
  payment: Payment | null;
  receipt_number: string | null;
  receipt_email_sent: boolean | null;
  review_submitted: boolean;
}

export interface BookingCreated extends Booking {
  access_token: string;
}

export interface ReviewCreate {
  rating: number;
  comment: string;
}

export interface HotelReview extends ReviewCreate {
  id: number;
  created_at: string;
}
