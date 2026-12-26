import assert from "node:assert/strict";
import test from "node:test";
import { loadBookings, saveBooking, forgetBooking, isTemporaryStorage } from "../src/lib/storage.ts";

const booking = {
  id: 7, token: "test-only", roomId: 3, roomName: "Suite", checkIn: "2030-06-10",
  checkOut: "2030-06-13", guests: 2, totalPrice: "30000", savedAt: "2026-01-01",
};

test("reload from browser storage and forget only the selected booking", async () => {
  let raw;
  globalThis.window = {localStorage: {getItem: () => raw, setItem: (_, value) => {raw = value;}}};
  saveBooking(booking);
  saveBooking({...booking, id: 8});
  const afterReload = await import("../src/lib/storage.ts?reload");
  assert.deepEqual(afterReload.loadBookings().map(item => item.id), [8, 7]);
  forgetBooking(8);
  assert.deepEqual(loadBookings(), [booking]);
  assert.equal(isTemporaryStorage(), false);
});

test("blocked storage preserves access within the current page", () => {
  globalThis.window = { get localStorage() { throw new Error("blocked"); } };
  saveBooking(booking);
  assert.equal(isTemporaryStorage(), true);
  assert.deepEqual(loadBookings(), [booking]);
  forgetBooking(7);
  assert.deepEqual(loadBookings(), []);
});
