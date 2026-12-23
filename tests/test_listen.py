"""Listening back, printing and freeing space from the window."""

from __future__ import annotations

import json
import struct
import wave
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote

import pytest

from notetaker import cli, printable, store, webui
from test_manage import _class
from test_webui import _request, db, server  # noqa: F401  (fixtures)


def _recorded(seconds=2.0):
    session = _class()
    with wave.open(str(session.audio_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(bytes(range(256)) * int(16000 * 2 * seconds / 256))
    return session


def _get(server, session, what, headers=None):  # noqa: F811
    return _request(server, "GET", f"/api/sessions/{quote(session.id)}/{what}", headers=headers)


# --------------------------------------------------------------- listening
def test_the_recording_can_be_played(server):  # noqa: F811
    session = _recorded()
    resp, data = _get(server, session, "audio")
    assert resp.status == 200 and data == session.audio_path.read_bytes()
    assert resp.getheader("Content-Type") == "audio/wav"
    assert resp.getheader("Accept-Ranges") == "bytes"
    # Another web page must not be able to play a student's class.
    assert resp.getheader("Cross-Origin-Resource-Policy") == "same-origin"


@pytest.mark.parametrize("asked, first, last", [
    ("bytes=1000-1999", 1000, 1999),
    ("bytes=60000-", 60000, None),
    ("bytes=-500", -500, None),
    ("bytes=60000-99999999", 60000, None),
    ("bytes=0-0", 0, 0),
])
def test_jumping_to_a_moment_sends_only_that_part(server, asked, first, last):  # noqa: F811
    session = _recorded()
    whole = session.audio_path.read_bytes()
    resp, data = _get(server, session, "audio", {"Range": asked})
    start = first if first >= 0 else len(whole) + first
    end = last if last is not None else len(whole) - 1
    assert resp.status == 206 and data == whole[start:end + 1]
    assert resp.getheader("Content-Range") == f"bytes {start}-{end}/{len(whole)}"


@pytest.mark.parametrize("asked", ["bytes=99999999-", "bytes=-0"])
def test_a_moment_past_the_end_is_refused(server, asked):  # noqa: F811
    assert _get(server, _recorded(), "audio", {"Range": asked})[0].status == 416


@pytest.mark.parametrize("asked", ["bytes=5-1", "lines=1-2", "bytes=a-b", "bytes=0-1,5-6", "bytes=-"])
def test_a_range_that_makes_no_sense_sends_everything(server, asked):  # noqa: F811
    assert _get(server, _recorded(), "audio", {"Range": asked})[0].status == 200


def test_a_recording_cut_off_mid_write_reports_its_real_length(server):  # noqa: F811
    """After a crash the header claims 37 hours, and the slider is useless."""
    session = _recorded()
    good = session.audio_path.read_bytes()
    broken = bytearray(good)
    at = broken.index(b"data") + 4
    broken[4:8] = broken[at:at + 4] = struct.pack("<I", 0xFFFFFFFF)
    session.audio_path.write_bytes(bytes(broken))
    assert _get(server, session, "audio")[1] == good
    assert session.audio_path.read_bytes() == bytes(broken), "the file itself is not touched"


def test_no_recording_is_a_clean_404(server):  # noqa: F811
    session = _class()
    session.audio_path.unlink()
    resp, data = _get(server, session, "audio")
    assert resp.status == 404 and "recording" in json.loads(data)["error"]


def test_the_page_may_play_sound_from_itself_only(server):  # noqa: F811
    policy = _request(server, "GET", "/")[0].getheader("Content-Security-Policy")
    assert "media-src 'self'" in policy


# ---------------------------------------------------------------- printing
def test_a_pdf_from_the_window(server, monkeypatch):  # noqa: F811
    session = _class("ฟิสิกส์")
    seen = {}

    def fake(page: Path, pdf: Path, browser: str) -> bool:
        seen["html"] = page.read_text(encoding="utf-8")
        pdf.write_bytes(b"%PDF-1.7 fake")
        return True

    monkeypatch.setattr(printable, "find_browser", lambda: "/bin/browser")
    monkeypatch.setattr(printable, "html_to_pdf", fake)
    resp, data = _get(server, session, "download?kind=pdf")
    assert resp.status == 200 and data == b"%PDF-1.7 fake"
    assert resp.getheader("Content-Type") == "application/pdf"
    assert quote("ฟิสิกส์") in resp.getheader("Content-Disposition")
    assert "energy is conserved" in seen["html"]
    assert [p.name for p in session.directory.iterdir() if p.suffix in (".pdf", ".html")] == []


@pytest.mark.parametrize("browser", [None, "/bin/broken"])
def test_without_a_browser_there_is_a_page_to_print(server, monkeypatch, browser):  # noqa: F811
    session = _class()
    monkeypatch.setattr(printable, "find_browser", lambda: browser)
    monkeypatch.setattr(printable, "html_to_pdf", lambda *a: False)
    assert _get(server, session, "download?kind=pdf")[0].status == 503
    resp, data = _get(server, session, "download?kind=html")
    assert resp.status == 200 and b"energy is conserved" in data
    assert resp.getheader("Content-Type").startswith("text/html")
    assert "default-src 'none'" in resp.getheader("Content-Security-Policy")
    assert "script-src" not in resp.getheader("Content-Security-Policy")


def test_there_is_nothing_to_print_before_the_notes(server):  # noqa: F811
    session = _class(notes=None)
    for kind in ("pdf", "html", "md"):
        assert _get(server, session, f"download?kind={kind}")[0].status == 404


# ------------------------------------------------------------ freeing space
def test_settings_say_how_much_space_can_be_freed(server):  # noqa: F811
    session = _recorded()
    old = (datetime.now() - timedelta(days=40)).isoformat(timespec="seconds")
    with store.connect() as conn:
        conn.execute("UPDATE sessions SET started_at = ? WHERE id = ?", (old, session.id))
        conn.commit()
    _recorded()  # recent, so it stays
    view = json.loads(_request(server, "GET", "/api/settings")[1])
    assert view["cleanup"] == {
        "days": 30, "count": 1, "bytes": session.audio_path.stat().st_size}


def test_freeing_space_is_the_same_command_as_notes_cleanup():
    kind, argv, _ = webui.job_argv({"kind": "cleanup"})
    args = cli.build_parser().parse_args(argv)
    assert kind == "cleanup" and args.command == "cleanup" and args.yes and args.older_than == 30
