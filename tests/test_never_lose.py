"""A class must never look finished while part of it was not transcribed.

The recording always goes to audio.wav, so whatever happens to the speech
model the class can be written up later. These tests make the model fail in
every way it can and check that the class is still offered to `notes catchup`,
and that `notes cleanup` never deletes the only full copy.
"""

from __future__ import annotations

import os
import threading
import time
import wave

import pytest

from notetaker import cli, config, pipeline as P, store
from notetaker.asr import Segment, TranscriptWriter
from notetaker.audio import AudioSource


@pytest.fixture()
def db(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "SESSIONS_DIR", tmp_path / "sessions")
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "notetaker.db")
    monkeypatch.setattr(P, "rms_level", lambda path: 0.1)
    return tmp_path


def _wav(path, seconds=1.0):
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(config.SAMPLE_RATE)
        wf.writeframes(b"\x01\x00" * int(config.SAMPLE_RATE * seconds))


class FakeRecorder:
    """The ffmpeg recorder without a microphone: every chunk is ready at once."""

    def __init__(self, source, session_dir, chunk_seconds=30, count=4):
        self.chunks_dir = session_dir / "chunks"
        self.audio_path = session_dir / "audio.wav"
        self.count = count
        self.started = threading.Event()
        self.is_running = False
        self.elapsed = 0.0

    def start(self):
        for index in range(self.count):
            _wav(self.chunks_dir / f"chunk_{index:05d}.wav")
        _wav(self.audio_path, 4)
        self.is_running, self.elapsed = True, 4.0
        self.started.set()

    def stop(self):
        self.is_running = False

    def chunks(self):
        return iter(sorted(self.chunks_dir.glob("chunk_*.wav")))

    def cleanup_chunks(self):
        import shutil

        shutil.rmtree(self.chunks_dir, ignore_errors=True)


class FakeTranscriber:
    """Hears one sentence per chunk, except where told to fail."""

    fail_on: dict[int, int] = {}  # chunk -> how many times it fails

    def __init__(self, *args, **kwargs):
        self.language = "en"
        self.left = dict(self.fail_on)

    def transcribe_chunk(self, path, offset_seconds=0.0, chunk_index=0):
        if self.left.get(chunk_index, 0) > 0:
            self.left[chunk_index] -= 1
            raise RuntimeError("out of memory")
        return [Segment(offset_seconds, offset_seconds + 5, f"sentence {chunk_index}", "en", chunk_index)]


def _record(monkeypatch, transcriber=FakeTranscriber, **kwargs):
    monkeypatch.setattr(P, "Recorder", FakeRecorder)
    monkeypatch.setattr(P, "Transcriber", transcriber)
    session = store.create_session("Physics", config.SOURCE_MIC)
    pipe = P.RecordingPipeline(
        source=AudioSource("stub", "Mic", config.SOURCE_MIC), session=session, **kwargs)
    pipe.start()
    if pipe._asr_thread:
        pipe._asr_thread.join(5)
    pipe.stop(timeout=5)
    pipe.finish()
    return pipe, store.get_session(session.id)


def _failing(**fail_on):
    return type("T", (FakeTranscriber,), {"fail_on": {int(k[1:]): v for k, v in fail_on.items()}})


def _write_notes(session):
    store.write_notes(session, "# Physics\n\n## Key ideas\n- the first part only\n")
    return store.get_session(session.id)


# --------------------------------------------------- the speech model failing
def test_a_clean_class_is_finished(db, monkeypatch):
    pipe, session = _record(monkeypatch)
    assert pipe.state.finished_cleanly and not session.chunks_dir.exists()
    assert len(store.load_transcript(session)) == 4
    assert store.pending_sessions() and not _write_notes(session).transcript_is_partial
    assert store.pending_sessions() == []


def test_one_bad_moment_is_tried_again(db, monkeypatch):
    pipe, session = _record(monkeypatch, _failing(c1=1))
    assert pipe.state.finished_cleanly
    assert len(store.load_transcript(session)) == 4


def test_a_chunk_that_keeps_failing_does_not_stop_the_rest(db, monkeypatch):
    pipe, session = _record(monkeypatch, _failing(c1=9))
    heard = [s.text for s in store.load_transcript(session)]
    assert heard == ["sentence 0", "sentence 2", "sentence 3"]
    assert pipe.state.undrained_chunks == 1


@pytest.mark.parametrize("fail_on", [{"c1": 9}, {"c1": 9, "c2": 9, "c3": 9}])
def test_a_class_with_a_gap_still_needs_catchup_even_with_notes(db, monkeypatch, fail_on):
    _, session = _record(monkeypatch, _failing(**fail_on))
    session = _write_notes(session)
    assert session.transcript_is_partial
    assert [s.id for s in store.pending_sessions()] == [session.id]
    later = __import__("datetime").datetime.now() + __import__("datetime").timedelta(days=90)
    assert store.audio_to_free(30, now=later) == [], "that recording is the only full copy"


def test_the_whole_worker_dying_is_not_a_clean_finish(db, monkeypatch):
    def broken(self, path):
        raise OSError("disk full")

    monkeypatch.setattr(TranscriptWriter, "__init__", broken)
    pipe, session = _record(monkeypatch)
    assert pipe.state.undrained_chunks == 4
    assert session.transcript_is_partial and "disk full" in pipe.state.error


# ---------------------------------------------- recording starts straight away
def test_sound_is_recorded_while_the_model_is_still_loading(db, monkeypatch):
    release = threading.Event()

    class Slow(FakeTranscriber):
        def __init__(self, *args, **kwargs):
            assert release.wait(5)
            super().__init__()

    monkeypatch.setattr(P, "Recorder", FakeRecorder)
    monkeypatch.setattr(P, "Transcriber", Slow)
    session = store.create_session("Physics", config.SOURCE_MIC)
    pipe = P.RecordingPipeline(source=AudioSource("s", "Mic", config.SOURCE_MIC), session=session)
    starter = threading.Thread(target=pipe.start, daemon=True)
    starter.start()
    try:
        assert pipe.recorder.started.wait(2), "the start of the class was lost to model loading"
    finally:
        release.set()
    starter.join(5)
    pipe._asr_thread.join(5)
    assert pipe.stop(timeout=5)
    assert len(store.load_transcript(session)) == 4


def test_a_model_that_cannot_load_still_saves_the_class(db, monkeypatch):
    class NoModel:
        def __init__(self, *args, **kwargs):
            raise OSError("no internet to download the model")

    pipe, session = _record(monkeypatch, NoModel)
    assert session.audio_path.exists() and session.transcript_is_partial
    assert "no internet" in pipe.state.error
    assert [s.id for s in store.pending_sessions()] == [session.id]


def test_an_english_only_model_is_refused_before_class_starts(db, monkeypatch):
    monkeypatch.setattr(P, "Recorder", FakeRecorder)
    session = store.create_session("Physics", config.SOURCE_MIC)
    pipe = P.RecordingPipeline(source=AudioSource("s", "Mic", config.SOURCE_MIC),
                               session=session, model="small.en")
    with pytest.raises(ValueError, match="English-only"):
        pipe.start()
    assert not pipe.recorder.started.is_set()


# ------------------------------------------ a class that is still being recorded
def test_catchup_leaves_a_class_being_recorded_alone(db, monkeypatch, capsys):
    monkeypatch.setattr(P, "Recorder", FakeRecorder)
    session = store.create_session("Physics", config.SOURCE_MIC)
    pipe = P.RecordingPipeline(source=AudioSource("s", "Mic", config.SOURCE_MIC),
                               session=session, transcribe=False)
    pipe.start()
    assert store.get_session(session.id).is_recording
    assert store.pending_sessions() == []
    assert cli.main(["catchup"]) == 0
    assert list(session.chunks_dir.glob("*.wav")), "catch-up deleted a live recording's sound"

    pipe.stop(timeout=5)
    pipe.finish()
    assert not store.get_session(session.id).is_recording
    assert [s.id for s in store.pending_sessions()] == [session.id]


def test_a_crashed_recording_can_be_written_up_again_soon(db):
    session = store.create_session("Physics", config.SOURCE_MIC)
    _wav(session.audio_path)
    marker = session.directory / store.RECORDING_MARKER
    marker.touch()
    assert store.pending_sessions() == []
    old = time.time() - store.RECORDING_STALE_SECONDS - 1
    os.utime(marker, (old, old))
    assert [s.id for s in store.pending_sessions()] == [session.id]


def test_catchup_fills_in_the_length_after_a_crash(db, monkeypatch):
    """The laptop died: the row never got an end time or a length."""
    session = store.create_session("Physics", config.SOURCE_MIC)
    _wav(session.audio_path, 7)

    class WholeFile(FakeTranscriber):
        def transcribe_file(self, path, progress=None):
            return [Segment(0, 5, "energy is conserved", "en", 0)]

    monkeypatch.setattr(cli, "Transcriber", WholeFile)
    monkeypatch.setattr(cli.summarize, "ollama_available", lambda: True)
    monkeypatch.setattr(cli.summarize, "summarize_segments",
                        lambda *a, **k: cli.summarize.Notes(markdown="- energy"))
    assert cli.main(["catchup"]) == 0
    assert store.get_session(session.id).duration == pytest.approx(7, abs=0.1)


def test_the_length_does_not_grow_while_the_backlog_is_transcribed(monkeypatch, tmp_path):
    """Thai can take hours to catch up after stopping. That is not class time."""
    from notetaker import audio

    clock = {"now": 100.0}
    monkeypatch.setattr(audio.time, "monotonic", lambda: clock["now"])
    recorder = audio.Recorder(AudioSource("s", "Mic", config.SOURCE_MIC), tmp_path)
    assert recorder.elapsed == 0
    recorder._started_at = 100.0
    clock["now"] = 160.0
    assert recorder.elapsed == 60
    recorder.stop()
    clock["now"] = 9000.0
    assert recorder.elapsed == 60


def test_the_real_recorder_end_to_end(db, monkeypatch, tmp_path):
    """Real ffmpeg, with a tone in place of a microphone and a slow model."""
    import shutil

    from notetaker import audio

    if not shutil.which(config.FFMPEG_BIN):
        pytest.skip("ffmpeg is not installed")
    monkeypatch.setattr(audio.Recorder, "_input_args",
                        lambda self: ["-re", "-f", "lavfi", "-i", "sine=frequency=300"])
    monkeypatch.setattr(audio, "list_sources", lambda: [])

    class SlowToLoad(FakeTranscriber):
        def __init__(self, *args, **kwargs):
            time.sleep(1.5)
            super().__init__()

    monkeypatch.setattr(P, "Transcriber", SlowToLoad)
    session = store.create_session("Physics", config.SOURCE_MIC)
    pipe = P.RecordingPipeline(source=AudioSource("s", "Tone", config.SOURCE_MIC),
                               session=session, chunk_seconds=1)
    pipe.start()
    time.sleep(2.5)
    assert store.get_session(session.id).is_recording
    assert pipe.stop(timeout=20)
    length = pipe.finish()
    heard = store.load_transcript(session)
    assert len(heard) >= 3 and heard[0].start == 0, "the start of the class is there"
    assert audio.wav_duration(session.audio_path) == pytest.approx(length, abs=0.6)
    assert not session.chunks_dir.exists() and store.pending_sessions()


# --------------------------------------------- problems are said out loud
def test_problems_are_printed_once_without_the_live_panel(monkeypatch, capsys):
    """The window reads the plain output, so this is all it can show."""
    monkeypatch.setattr(cli, "HAVE_RICH", False)
    monkeypatch.setattr(cli, "console", None)
    state = P.PipelineState()
    alerts = cli._PlainAlerts()
    alerts.show(state)
    state.silent_input = "the recording is silent: check the microphone"
    state.error = "part of the class could not be transcribed"
    alerts.show(state)
    alerts.show(state)
    out = capsys.readouterr().out
    assert out.count("the recording is silent") == 1
    assert out.count("could not be transcribed") == 1
