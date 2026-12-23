"""When each practice card should come back.

Seeing a card again just before it would be forgotten is what makes it stick,
so a card answered right comes back later each time (after 1, 3, 7, 14, then
30 days), and one that was missed comes back tomorrow. New cards are ready at
once.

Progress is kept in practice.json in the class folder, beside the notes and
questions it belongs to, so deleting or restoring a class takes it along. A
card is known by its own words: changing a note makes a new card, and every
other card keeps its progress. A damaged file only means starting afresh.
"""

from __future__ import annotations

import hashlib
import json
import threading
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from . import quiz, store
from .artifacts import write_text_atomic

PRACTICE_NAME = "practice.json"

# Days until a card comes back after the 1st, 2nd, ... right answer in a row.
INTERVALS = (1, 3, 7, 14, 30)

# Cards in one sitting. A month of classes can easily have hundreds waiting,
# and a pile that size is one nobody starts.
DECK_SIZE = 20

# The window answers requests on several threads at once.
_lock = threading.Lock()


def card_id(card: quiz.Card) -> str:
    words = "\0".join(" ".join(part.split()) for part in (card.question, card.answer))
    return hashlib.sha256(words.encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------
# Progress of one class
# --------------------------------------------------------------------------
def load(folder: Path) -> dict[str, dict]:
    """card id -> {"streak", "due"}, without anything unreadable."""
    try:
        data = json.loads((folder / PRACTICE_NAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    good = {}
    for key, entry in data.items() if isinstance(data, dict) else ():
        try:
            good[key] = {"streak": max(int(entry["streak"]), 0),
                         "due": date.fromisoformat(entry["due"]).isoformat()}
        except (KeyError, TypeError, ValueError):
            continue
    return good


def is_due(entry: dict | None, today: date | None = None) -> bool:
    return entry is None or entry["due"] <= (today or date.today()).isoformat()


def record(session: store.Session, card: str, right: bool, today: date | None = None) -> dict:
    """Note one answer. Returns the card's new progress."""
    today = today or date.today()
    with _lock:
        progress = load(session.directory)
        entry = progress.get(card)
        if not right:
            entry = {"streak": 0, "due": (today + timedelta(days=1)).isoformat()}
        elif is_due(entry, today):
            streak = (entry["streak"] if entry else 0) + 1
            days = INTERVALS[min(streak, len(INTERVALS)) - 1]
            entry = {"streak": streak, "due": (today + timedelta(days=days)).isoformat()}
        # Right again before it was due proves little: going round the same
        # cards five times tonight must not put them off for a month.
        progress[card] = entry
        write_text_atomic(session.directory / PRACTICE_NAME,
                          json.dumps(progress, ensure_ascii=False, indent=1))
    return entry


# --------------------------------------------------------------------------
# Across classes
# --------------------------------------------------------------------------
@dataclass
class DeckCard:
    session: store.Session
    card: quiz.Card
    id: str
    entry: dict | None

    def is_due(self, today: date | None = None) -> bool:
        return is_due(self.entry, today)


def class_cards(session: store.Session) -> list[DeckCard]:
    cards, _ = quiz.cards_for(session)
    if not cards:
        return []
    progress = load(session.directory)
    found = {}
    for card in cards:
        key = card_id(card)
        found.setdefault(key, DeckCard(session, card, key, progress.get(key)))
    return list(found.values())


def subject_key(title: str) -> str:
    """Classes with the same name are the same subject."""
    return " ".join(title.split()).casefold()


def _sessions(subject: str | None) -> list[store.Session]:
    return [s for s in store.list_sessions()
            if subject is None or subject_key(s.title) == subject]


def subjects(today: date | None = None) -> list[dict]:
    """Every subject with cards: how many there are, and how many are due.

    Subjects with something to do come first, then the most recent.
    """
    found: dict[str, dict] = {}
    for session in store.list_sessions():
        cards = class_cards(session)
        if not cards:
            continue
        entry = found.setdefault(subject_key(session.title), {
            "key": subject_key(session.title), "title": session.title,
            "classes": 0, "cards": 0, "due": 0, "next": None,
        })
        entry["classes"] += 1
        entry["cards"] += len(cards)
        for card in cards:
            if card.is_due(today):
                entry["due"] += 1
            elif entry["next"] is None or card.entry["due"] < entry["next"]:
                entry["next"] = card.entry["due"]
    return sorted(found.values(), key=lambda s: s["due"] == 0)


def due_cards(subject: str | None = None, today: date | None = None) -> list[DeckCard]:
    """What to practise now: cards seen before first, the longest-waiting ones
    ahead, then new cards from the latest class back."""
    due = [c for s in _sessions(subject) for c in class_cards(s) if c.is_due(today)]
    return sorted(due, key=lambda c: (c.entry is None, c.entry["due"] if c.entry else ""))


def all_cards(subject: str | None = None) -> list[DeckCard]:
    return [c for s in _sessions(subject) for c in class_cards(s)]
