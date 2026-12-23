"""Renaming, deleting and correcting a class, from the terminal and the window.

Deleting is the one thing that could lose a class on purpose, so it goes to a
folder it can come back from, and nothing here touches a class that is still
being recorded or written up.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from notetaker import cli, config, shortcuts, store, webui
from notetaker.asr import Segment
from test_webui import _request, db, server  # noqa: F401  (fixtures)

HEADERS = {"X-NoteTaker": "1"}


def _class(title="Physics", notes="# Physics\n\n*today*\n\n## Key ideas\n- energy is conserved\n"):
    session = store.create_session(title, config.SOURCE_MIC, "test")
    store.write_transcript(session, [Segment(0.0, 3.0, "energy is conserved", "en", 0)])
    session.audio_path.write_bytes(b"sound")
    if notes:
        store.write_notes(session, notes)
    store.finish_session(session.id, duration=3000.0, language="en")
    return store.get_session(session.id)


def _post(server, session, action, body=None, headers=HEADERS):  # noqa: F811
    from urllib.parse import quote

    response, data = _request(server, "POST", f"/api/sessions/{quote(session.id)}/{action}",
                              body or {}, headers)
    return response.status, json.loads(data)


# ------------------------------------------------------------------ rename
def test_renaming_changes_the_title_and_the_notes_heading(db):  # noqa: F811
    session = _class()
    renamed = store.rename_session(session.id, "  Physics   week 4 ")
    assert renamed.title == "Physics week 4" and renamed.id == session.id
    assert renamed.notes_path.read_text(encoding="utf-8").startswith("# Physics week 4\n")


def test_a_heading_the_student_wrote_is_left_alone(db):  # noqa: F811
    session = _class(notes="# My own heading\n- energy\n")
    store.rename_session(session.id, "Chemistry")
    assert session.notes_path.read_text(encoding="utf-8").startswith("# My own heading")


@pytest.mark.parametrize("title", ["", "   ", "x" * 201])
def test_a_class_needs_a_sensible_name(db, title):  # noqa: F811
    session = _class()
    with pytest.raises(ValueError):
        store.rename_session(session.id, title)
    assert store.get_session(session.id).title == "Physics"


def test_rename_from_the_terminal(db):  # noqa: F811
    session = _class()
    assert cli.main(["rename", "physics", "ฟิสิกส์", "บทที่", "4"]) == 0
    assert store.get_session(session.id).title == "ฟิสิกส์ บทที่ 4"


# ------------------------------------------------------------------ delete
def test_a_deleted_class_can_come_back_whole(db):  # noqa: F811
    session = _class()
    store.trash_session(session.id)
    assert store.get_session(session.id) is None and not session.directory.exists()
    assert store.list_sessions() == [] and store.pending_sessions() == []
    assert [t.id for t in store.list_trash()] == [session.id]

    back = store.restore_session(session.id)
    assert back == session
    assert back.audio_path.read_bytes() == b"sound" and back.notes_path.exists()
    assert store.list_trash() == []
    assert not (back.directory / store.TRASH_RECORD).exists()


def test_a_failed_move_changes_nothing(db, monkeypatch):  # noqa: F811
    """Windows refuses to move a folder while one of its files is open."""
    session = _class()

    def refuse(*args):
        raise PermissionError("in use")

    monkeypatch.setattr(store.os, "replace", refuse)
    with pytest.raises(OSError):
        store.trash_session(session.id)
    monkeypatch.undo()
    assert session.audio_path.exists()


def test_a_deleted_name_is_not_reused_the_same_minute(db):  # noqa: F811
    """Otherwise Undo would find a different class standing in its place."""
    first = _class()
    store.trash_session(first.id)
    second = _class()
    assert second.id != first.id
    store.restore_session(first.id)
    assert len(store.list_sessions()) == 2


def test_deleted_classes_go_for_good_after_a_month(db):  # noqa: F811
    session = _class()
    store.trash_session(session.id)
    assert store.purge_trash(now=datetime.now() + timedelta(days=29)) == 0
    assert store.list_trash()
    assert store.purge_trash(now=datetime.now() + timedelta(days=31)) == 1
    assert store.list_trash() == []


def test_purging_never_touches_what_it_does_not_recognise(db):  # noqa: F811
    stranger = store.trash_dir() / "my-own-folder"
    stranger.mkdir(parents=True)
    (stranger / "keep.txt").write_text("mine")
    store.purge_trash(now=datetime.now() + timedelta(days=9999))
    assert (stranger / "keep.txt").exists()


def test_a_class_being_recorded_cannot_be_renamed_or_deleted(db):  # noqa: F811
    session = _class()
    (session.directory / store.RECORDING_MARKER).touch()
    for action in (lambda: store.trash_session(session.id),
                   lambda: store.rename_session(session.id, "Other")):
        with pytest.raises(store.BusyError, match="recorded"):
            action()
    assert store.get_session(session.id).title == "Physics"


def test_deleting_from_the_terminal_asks_and_can_be_undone(db, capsys):  # noqa: F811
    session = _class()
    with patch("sys.stdin.isatty", return_value=True), patch("builtins.input", return_value=""):
        assert cli.main(["delete", "physics"]) == 0
    assert store.get_session(session.id), "Enter must not delete"
    with patch("sys.stdin.isatty", return_value=False):
        assert cli.main(["delete", "physics"]) != 0
    assert store.get_session(session.id), "a script must say --yes"

    assert cli.main(["delete", "physics", "--yes"]) == 0
    assert "notes undelete" in capsys.readouterr().out
    assert store.get_session(session.id) is None
    assert cli.main(["undelete"]) == 0
    assert session.id in capsys.readouterr().out.replace("\n", "")
    assert cli.main(["undelete", "physics"]) == 0
    assert store.get_session(session.id)


@pytest.mark.parametrize("verb", ["rename", "delete", "undelete"])
def test_the_words_work_in_both_launchers(verb):
    from test_schoolday import _dispatch

    assert shortcuts.translate([verb]) == _dispatch(verb).removeprefix("CLI").split() == [verb]


# ----------------------------------------------------------- writing notes
def test_the_version_being_replaced_is_kept(db):  # noqa: F811
    """Rewrite must not be able to destroy an hour of hand corrections."""
    session = _class()
    corrected = "# Physics\n\n- my corrected notes\n"
    store.write_notes(session, corrected)
    store.write_notes(session, "# Physics\n\n- written again by the model\n")
    assert session.previous_notes_path.read_text(encoding="utf-8") == corrected
    store.write_notes(session, "# Physics\n\n- written again by the model\n")
    assert session.previous_notes_path.read_text(encoding="utf-8") == corrected, "same text"


# -------------------------------------------------------------- the window
def _detail(server, session):  # noqa: F811
    from urllib.parse import quote

    return json.loads(_request(server, "GET", f"/api/sessions/{quote(session.id)}")[1])


def test_the_window_renames_deletes_and_brings_back(server):  # noqa: F811
    session = _class()
    status, data = _post(server, session, "rename", {"title": "Maths"})
    assert status == 200 and data["title"] == "Maths"
    assert _post(server, session, "rename", {"title": " "})[0] == 400

    assert _post(server, session, "delete")[0] == 200
    assert store.get_session(session.id) is None
    assert _post(server, session, "delete")[0] == 404
    status, data = _post(server, session, "restore")
    assert status == 200 and data["title"] == "Maths"
    assert _post(server, session, "restore")[0] == 404


def test_notes_can_be_corrected_in_the_window(server):  # noqa: F811
    session = _class()
    before = _detail(server, session)
    new = "# Physics\n\n- พลังงานคงที่\n"
    status, data = _post(server, session, "notes", {"notes": new, "base": before["notesHash"]})
    assert status == 200 and data["notes"] == new and data["previous"] == before["notes"]
    assert session.notes_path.read_text(encoding="utf-8") == new


def test_an_edit_never_overwrites_notes_that_changed_meanwhile(server):  # noqa: F811
    session = _class()
    base = _detail(server, session)["notesHash"]
    store.write_notes(session, "# Physics\n\n- written again meanwhile\n")
    status, data = _post(server, session, "notes", {"notes": "my edit", "base": base})
    assert status == 409 and "changed" in data["error"]
    assert "meanwhile" in session.notes_path.read_text(encoding="utf-8")


@pytest.mark.parametrize("notes", ["", "  \n ", None, 5])
def test_empty_notes_are_not_saved(server, notes):  # noqa: F811
    session = _class()
    base = _detail(server, session)["notesHash"]
    assert _post(server, session, "notes", {"notes": notes, "base": base})[0] == 400
    assert "energy" in session.notes_path.read_text(encoding="utf-8")


def test_long_notes_are_saved_whole(server):  # noqa: F811
    session = _class()
    base = _detail(server, session)["notesHash"]
    long = "# Physics\n" + "- พลังงาน\n" * 8000  # well over the old 64 KB limit
    assert _post(server, session, "notes", {"notes": long, "base": base})[0] == 200
    assert session.notes_path.read_text(encoding="utf-8") == long
    status, data = _post(server, session, "notes", {"notes": "x" * (webui.MAX_BODY + 10)})
    assert status == 413 and "too long" in data["error"]


@pytest.mark.parametrize("action", ["rename", "delete", "notes", "restore"])
def test_another_web_page_cannot_change_a_class(server, action):  # noqa: F811
    session = _class()
    status, _ = _post(server, session, action, {"title": "hacked", "notes": "hacked"}, headers={})
    assert status == 403
    assert store.get_session(session.id) == session


def test_restore_cannot_reach_outside_the_deleted_folder(server):  # noqa: F811
    from urllib.parse import quote

    _class()
    path = "/api/sessions/" + quote("../sessions", safe="") + "/restore"
    assert _request(server, "POST", path, {}, HEADERS)[0].status == 404


def test_a_class_a_job_is_working_on_is_left_alone(server):  # noqa: F811
    session = _class()

    class Running:
        status, kind, session_id = "running", "summarize", session.id

    server.RequestHandlerClass.jobs.current = Running()
    for action, body in (("rename", {"title": "New"}), ("delete", {}), ("notes", {"notes": "x"})):
        status, data = _post(server, session, action, body)
        assert status == 409 and "finish" in data["error"]
    assert store.get_session(session.id) == session
