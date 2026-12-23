"""Practice cards that come back when it is time to see them again."""

from __future__ import annotations

import json
from datetime import date, timedelta
from unittest.mock import patch
from urllib.parse import quote

import pytest

from notetaker import cli, config, practice, quiz, store
from test_webui import _request, db, server  # noqa: F401  (fixtures)

HEADERS = {"X-NoteTaker": "1"}
DAY = date(2026, 3, 2)


def _notes(*ideas, words=("Joule: a unit of energy",)):
    return ("# Physics\n\n## Key ideas\n" + "".join(f"- {i}\n" for i in ideas)
            + "\n## Terms & definitions\n" + "".join(f"- {w}\n" for w in words))


def _class(title="Physics", ideas=("energy is conserved",), words=("Joule: a unit of energy",),
           questions=True):
    session = store.create_session(title, config.SOURCE_MIC)
    store.write_notes(session, _notes(*ideas, words=words))
    if questions:
        quiz.save(session.directory, [quiz.Card(f"What about {i}?", i, "idea") for i in ideas])
    store.finish_session(session.id, duration=60, language="en")
    return store.get_session(session.id)


def _ids(session):
    return {c.card.question: c.id for c in practice.class_cards(session)}


# ---------------------------------------------------------- when cards return
def test_right_answers_come_back_later_and_later(db):  # noqa: F811
    session = _class()
    card, today, gaps = _ids(session)["Joule"], DAY, []
    for _ in range(7):
        due = date.fromisoformat(practice.record(session, card, True, today)["due"])
        gaps.append((due - today).days)
        today = due
    assert gaps == [1, 3, 7, 14, 30, 30, 30]


def test_a_missed_card_starts_again_tomorrow(db):  # noqa: F811
    session = _class()
    card = _ids(session)["Joule"]
    practice.record(session, card, True, DAY)
    practice.record(session, card, True, DAY + timedelta(days=1))
    entry = practice.record(session, card, False, DAY + timedelta(days=4))
    assert entry == {"streak": 0, "due": (DAY + timedelta(days=5)).isoformat()}
    assert practice.record(session, card, True, DAY + timedelta(days=5))["streak"] == 1


def test_going_round_again_tonight_changes_nothing(db):  # noqa: F811
    session = _class()
    card = _ids(session)["Joule"]
    first = practice.record(session, card, True, DAY)
    for _ in range(5):
        assert practice.record(session, card, True, DAY) == first
    # Missed, then right on the second go: it was still missed today.
    missed = practice.record(session, card, False, DAY)
    assert practice.record(session, card, True, DAY) == missed


@pytest.mark.parametrize("junk", [
    "not json", "[]", '{"a": 1}', '{"a": {"streak": "x", "due": "soon"}}', '{"a": {"streak": 1}}'])
def test_a_damaged_file_only_means_starting_afresh(db, junk):  # noqa: F811
    session = _class()
    (session.directory / practice.PRACTICE_NAME).write_text(junk)
    assert all(c.is_due(DAY) for c in practice.class_cards(session))
    practice.record(session, _ids(session)["Joule"], True, DAY)
    assert len(practice.load(session.directory)) == 1


# --------------------------------------------- questions that match the notes
def test_a_corrected_note_drops_its_old_question(db):  # noqa: F811
    """The answer must never be a mistake the student has already corrected."""
    session = _class(ideas=("energy is conserved", "work is force times time"))
    kept = _ids(session)["What about energy is conserved?"]
    practice.record(session, kept, True, DAY)
    store.write_notes(session, _notes("energy is conserved", "work is force times distance"))

    answers = [c.card.answer for c in practice.class_cards(session)]
    assert answers == ["a unit of energy", "energy is conserved"]
    entry = next(c.entry for c in practice.class_cards(session) if c.id == kept)
    assert entry["streak"] == 1, "a card that did not change keeps its progress"


def test_notes_written_again_need_new_questions(db):  # noqa: F811
    session = _class()
    assert quiz.cards_for(session)[1] is True
    store.write_notes(session, _notes("a completely different point"))
    cards, written = quiz.cards_for(session)
    assert written is False and [c.kind for c in cards] == ["word"]


def test_a_word_added_by_hand_becomes_a_card(db):  # noqa: F811
    session = _class()
    store.write_notes(session, _notes("energy is conserved",
                                      words=("Joule: a unit of energy", "Watt: a joule a second")))
    assert "Watt" in _ids(session)


# ------------------------------------------------------------ across classes
def test_a_subject_is_every_class_with_that_name(db):  # noqa: F811
    _class("Physics")
    second = _class("  PHYSICS ", ideas=("light is fast",), words=())
    _class("ชีววิทยา", ideas=("พืชสร้างอาหาร",), words=())
    store.create_session("Empty", config.SOURCE_MIC)
    found = {s["key"]: s for s in practice.subjects(DAY)}
    assert set(found) == {"physics", "ชีววิทยา"}
    assert (found["physics"]["classes"], found["physics"]["cards"]) == (2, 3)

    practice.record(second, _ids(second)["What about light is fast?"], True, DAY)
    again = {s["key"]: s for s in practice.subjects(DAY)}["physics"]
    assert again["due"] == 2 and again["next"] == (DAY + timedelta(days=1)).isoformat()
    assert len(practice.due_cards("physics", DAY)) == 2
    assert len(practice.due_cards("physics", DAY + timedelta(days=1))) == 3


def test_cards_seen_before_come_ahead_of_new_ones(db):  # noqa: F811
    session = _class(ideas=("one", "two", "three"), words=())
    ids = _ids(session)
    practice.record(session, ids["What about two?"], True, DAY)
    practice.record(session, ids["What about three?"], False, DAY - timedelta(days=5))
    order = [c.card.answer for c in practice.due_cards(today=DAY + timedelta(days=1))]
    assert order == ["three", "two", "one"]


def test_progress_goes_with_a_deleted_class_and_back(db):  # noqa: F811
    session = _class()
    practice.record(session, _ids(session)["Joule"], True, DAY)
    store.trash_session(session.id)
    assert practice.subjects(DAY) == []
    back = store.restore_session(session.id)
    assert len(practice.load(back.directory)) == 1


# --------------------------------------------------------------- terminal
def _quiz(*args, answers=()):
    with patch("sys.stdin.isatty", return_value=True), \
            patch("builtins.input", side_effect=list(answers)), \
            patch.object(cli.summarize, "ollama_available", return_value=False):
        return cli.main(["quiz", *args])


def test_answers_in_the_terminal_are_remembered(db, capsys):  # noqa: F811
    session = _class()
    assert _quiz("--in-order", answers=["", "y", "", "n"]) == 0
    assert "come back tomorrow" in capsys.readouterr().out
    assert sorted(e["streak"] for e in practice.load(session.directory).values()) == [0, 1]
    assert _quiz("--due") == 0
    assert "Nothing is due today" in capsys.readouterr().out


@pytest.mark.parametrize("stop", [KeyboardInterrupt, EOFError])
def test_stopping_with_ctrl_c_is_not_an_answer(db, capsys, stop):  # noqa: F811
    session = _class()
    assert _quiz("--in-order", answers=["", "y", "", stop]) == 0
    assert "You got 1 of 1" in capsys.readouterr().out
    assert [e["streak"] for e in practice.load(session.directory).values()] == [1]
    assert _quiz("--in-order", answers=[stop]) == 0


def test_due_and_subject_collect_across_classes(db, capsys):  # noqa: F811
    _class("Physics week 1")
    _class("Physics week 2", ideas=("light is fast",), words=())
    _class("History", ideas=("the treaty was signed",), words=())
    assert _quiz("--subject", "physics", "--list") == 0
    out = capsys.readouterr().out
    assert "light is fast" in out and "a unit of energy" in out and "treaty" not in out
    assert _quiz("--due", "--list") == 0
    assert "treaty" in capsys.readouterr().out
    assert _quiz("--subject", "geography") != 0
    assert _quiz("--due", "--new") != 0


def test_a_huge_pile_is_served_in_small_helpings(db, capsys, monkeypatch):  # noqa: F811
    monkeypatch.setattr(practice, "DECK_SIZE", 2)
    _class(ideas=("one", "two", "three"), words=())
    assert _quiz("--due", "--list") == 0
    out = capsys.readouterr().out
    assert "3 cards are due" in out and "2." in out and "3." not in out


def test_nothing_to_practise_is_explained(db, capsys):  # noqa: F811
    assert _quiz("--due") != 0
    assert "notes quiz CLASS" in capsys.readouterr().out


# ----------------------------------------------------------------- window
def _json(server, path):  # noqa: F811
    resp, data = _request(server, "GET", path)
    assert resp.status == 200, data
    return json.loads(data)


def test_the_window_practises_a_subject(server):  # noqa: F811
    session = _class("ฟิสิกส์")
    _class("History", ideas=("the treaty was signed",), words=())
    view = _json(server, "/api/practise")
    assert view["due"] == 3 and len(view["subjects"]) == 2
    deck = _json(server, "/api/practise/deck?subject=" + quote("ฟิสิกส์"))
    assert {c["session"] for c in deck["cards"]} == {session.id} and deck["waiting"] == 0

    card = deck["cards"][0]
    resp, data = _request(server, "POST", "/api/practise",
                          {"session": session.id, "card": card["id"], "right": True}, HEADERS)
    assert resp.status == 200 and json.loads(data)["streak"] == 1
    assert _json(server, "/api/practise")["due"] == 2
    assert len(_json(server, "/api/practise/deck")["cards"]) == 2
    everything = _json(server, "/api/practise/deck?all=1&subject=" + quote("ฟิสิกส์"))
    assert [c["due"] for c in everything["cards"]].count(False) == 1


@pytest.mark.parametrize("change, status", [
    ({"card": "nope"}, 404), ({"session": "nope"}, 404), ({"right": "yes"}, 400), ({}, 200)])
def test_only_real_answers_are_recorded(server, change, status):  # noqa: F811
    session = _class()
    body = {"session": session.id, "card": _ids(session)["Joule"], "right": True, **change}
    assert _request(server, "POST", "/api/practise", body, HEADERS)[0].status == status
    assert _request(server, "POST", "/api/practise", body)[0].status == 403
    assert (session.directory / practice.PRACTICE_NAME).exists() == (status == 200)


def test_a_school_year_of_classes_is_quick(db):  # noqa: F811
    import time

    for n in range(150):
        _class(f"Subject {n % 8}", ideas=[f"idea {n} {i}" for i in range(12)])
    started = time.perf_counter()
    assert sum(s["cards"] for s in practice.subjects()) == 150 * 13
    assert time.perf_counter() - started < 2
