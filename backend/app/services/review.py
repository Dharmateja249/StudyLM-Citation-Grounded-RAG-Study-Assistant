"""Bounded per-process reuse for short-lived study results and durable review state."""
import hashlib
import json
import time
from collections import OrderedDict
from uuid import uuid4

from fastapi import HTTPException
from pydantic import BaseModel, Field

from app.models import ReviewDeck

_cache = OrderedDict()


def selection(sources):
    first = sources[0]
    scope = [first.user_id, first.notebook_id, sorted(s.id for s in sources)]
    versions = sorted((s.id, s.active_ingest_run_id, s.title) for s in sources)
    return tuple(hashlib.sha256(json.dumps(value).encode()).hexdigest() for value in (scope, versions))


def cached(key, items=None):
    now = time.monotonic()
    while _cache and next(iter(_cache.values()))[0] <= now:
        _cache.popitem(last=False)
    if items is not None:
        _cache.pop(key, None)
        if len(_cache) >= 64:
            _cache.popitem(last=False)
        _cache[key] = (now + 300, items)
    return _cache.get(key, (None, None))[1]


def new_deck(sources, items):
    key, version = selection(sources)
    cards = [dict(item, review_id=str(uuid4()), due=0, interval=0, reviews=0) for item in items]
    return ReviewDeck(id=key, version=version, notebook_id=sources[0].notebook_id,
                      user_id=sources[0].user_id, cards=json.dumps(cards),
                      **{f"source_{i}": s.id for i, s in enumerate(sources)})


class Rating(BaseModel):
    source_ids: list[str] = Field(min_length=1, max_length=4)
    review_id: str
    reviews: int = Field(ge=0)
    remembered: bool


def rate(deck, rating):
    cards = json.loads(deck.cards)
    card = next((c for c in cards if c["review_id"] == rating.review_id), None)
    now = int(time.time() * 1000)
    if not card or card["reviews"] != rating.reviews or card["due"] > now:
        raise HTTPException(409, "Review changed. Reopen Flashcards to refresh.")
    delay = min(30 * 86400000, max(300000, card["interval"] * 2)) if rating.remembered else 60000
    card.update(interval=delay, due=now + delay, reviews=card["reviews"] + 1)
    cards.sort(key=lambda c: c["due"])
    deck.cards = json.dumps(cards)
    return cards
