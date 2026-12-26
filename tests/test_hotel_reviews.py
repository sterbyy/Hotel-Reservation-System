from concurrent.futures import ThreadPoolExecutor


def test_only_paid_booking_can_publish_one_public_hotel_review(client, room_id):
    created = client.post("/api/bookings", json={
        "room_id": room_id, "check_in": "2031-06-01", "check_out": "2031-06-03",
        "guests": 2, "email": "guest@example.com",
    })
    assert created.status_code == 201
    booking = created.json()
    url = f"/api/bookings/{booking['id']}"
    headers = {"X-Booking-Access-Token": booking["access_token"]}
    review = {"rating": 5, "comment": "  Great stay.  "}

    assert client.get("/api/hotel/reviews").json() == []
    assert client.post(url + "/review", json=review).status_code == 404
    wrong = {"X-Booking-Access-Token": "A" * 43}
    assert client.post(url + "/review", headers=wrong, json=review).status_code == 404
    assert client.post(url + "/review", headers=headers, json=review).status_code == 409
    assert client.post(url + "/payment", headers=headers, json={"outcome": "SUCCEEDED"}).status_code == 200
    for invalid in ({"rating": 6}, {"comment": "  "}, {"comment": "review\x00text"}):
        assert client.post(url + "/review", headers=headers, json=review | invalid).status_code == 422

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(
            lambda _: client.post(url + "/review", headers=headers, json=review), range(2)
        ))
    assert sorted(response.status_code for response in responses) == [201, 409]
    public_review = next(response.json() for response in responses if response.status_code == 201)
    assert set(public_review) == {"id", "rating", "comment", "created_at"}
    assert public_review["comment"] == "Great stay."
    assert client.get("/api/hotel/reviews").json() == [public_review]
    assert client.get(url, headers=headers).json()["review_submitted"] is True
