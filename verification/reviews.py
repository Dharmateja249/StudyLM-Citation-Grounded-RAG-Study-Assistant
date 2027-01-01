"""Real API + PG with only study generation stubbed."""
from unittest.mock import patch


async def verify_reviews(call, path, sid, other):
    body = {"mode": "flashcards", "source_ids": [sid]}
    item = dict(question="Which property?", answer="Atomicity", explanation="All or nothing",
                choices=[], references=[dict(source_id=sid)])
    with patch("app.routers.query.study_set", return_value=[item]) as generate:
        card, = await call("POST", path + "/study", json=body)
        rating = dict(source_ids=[sid], remembered=True, review_id=card["review_id"], reviews=0)
        await call("POST", path + "/review", 404, headers=other, json=rating)
        saved, = await call("POST", path + "/review", json=rating)
        assert saved["reviews"] == 1 and saved["interval"] == 300000
        await call("POST", path + "/review", 409, json=rating)
        assert await call("POST", path + "/study", json=body) == [saved]
        for _ in range(2):
            await call("POST", path + "/study", json=dict(body, mode="quiz"))
        assert generate.await_count == 2
        print("Verified review persistence, ownership, stale write rejection and quiz reuse")
