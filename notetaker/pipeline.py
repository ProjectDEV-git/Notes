"""Recording pipeline: capture -> transcribe -> (optional live notes).

Runs the audio recorder, ASR worker, and optional incremental summarizer on
separate threads so that summarization can never stall audio capture. If the
live summarizer falls behind it skips a cycle rather than queueing a backlog.

See docs/BUILD_PLAN.md phases 8 and 8b.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import config, store, summarize
from .asr import Segment, Transcriber, TranscriptWriter, check_model_name
from . import audio
from .audio import AudioSource, Recorder, rms_level

# Below this RMS a chunk is digital silence, not a quiet room. A blocked mic on
# macOS/Windows delivers exact zeros; even a silent classroom has hiss.
SILENCE_RMS = 1e-4

# How often the class folder is marked as still being recorded. Well inside
# store.RECORDING_STALE_SECONDS, so a busy laptop never looks like a crash.
MARKER_SECONDS = 5.0


@dataclass
class PipelineState:
    """Snapshot of a running session, for the live display."""

    elapsed: float = 0.0
    level: float = 0.0
    chunks_done: int = 0
    chunks_pending: int = 0
    segments: list[Segment] = field(default_factory=list)
    live_points: list[str] = field(default_factory=list)
    language: str | None = None
    error: str | None = None
    warning: str | None = None
    # Set when stop() gave up before the ASR worker had drained its backlog.
    # The chunks are still on disk and can be finished later.
    undrained_chunks: int = 0
    # Chunks the speech model could not transcribe, even on a second try. The
    # transcript has a gap there until `notes catchup` redoes the class.
    failed_chunks: int = 0
    # Key/admin points already extracted by the live-notes thread, and how many
    # segments they cover. Reused at finish so an hour of MAP work is not
    # repeated after the bell.
    live_key_points: list[str] = field(default_factory=list)
    live_admin_points: list[str] = field(default_factory=list)
    live_consumed: int = 0
    # Set when ffmpeg exited by itself mid-class (microphone unplugged,
    # headset disconnected). Nothing after that moment is being recorded.
    capture_stopped: bool = False
    # Set when the first chunk is pure digital silence: a privacy setting is
    # blocking the mic, or online-class audio is not routed to the recorder.
    silent_input: str | None = None

    @property
    def recent_text(self) -> list[str]:
        return [s.text for s in self.segments[-6:]]

    @property
    def is_falling_behind(self) -> bool:
        """True when ASR cannot keep up and a backlog is accumulating.

        Chunks queue safely on disk, so nothing is lost, but the user should
        know that stopping will not end the work immediately. This happens with
        Thai, which runs several times slower than real time on CPU.
        """
        return self.chunks_pending >= 3

    @property
    def finished_cleanly(self) -> bool:
        """True when every recorded chunk made it into the transcript."""
        return self.undrained_chunks == 0


class RecordingPipeline:
    """Owns the threads for one recording session."""

    def __init__(
        self,
        source: AudioSource,
        session: store.Session,
        model: str = config.ASR_MODEL,
        language: str | None = None,
        live_notes: bool = False,
        summary_model: str = config.SUMMARY_MODEL,
        chunk_seconds: int = config.CHUNK_SECONDS,
        live_interval: int = config.LIVE_NOTES_INTERVAL_SECONDS,
        on_update: Callable[[PipelineState], None] | None = None,
        transcribe: bool = True,
        level: str | None = None,
    ) -> None:
        self.source = source
        self.session = session
        self.model = model
        self.language = language
        # Audio-only mode cannot show live notes: there is no transcript yet.
        self.transcribe = transcribe
        self.live_notes = live_notes and transcribe
        self.summary_model = summary_model
        self.live_interval = live_interval
        self.on_update = on_update
        # Live points are reused as the final notes, so they must be written at
        # the same reading level the final pass will use.
        self.level = level or config.NOTES_LEVEL

        self.state = PipelineState(language=language)
        self.recorder = Recorder(source, session.directory, chunk_seconds=chunk_seconds)
        self._transcriber: Transcriber | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._threads: list[threading.Thread] = []
        self._chunk_seconds = chunk_seconds
        # Rolling measurement of how long one chunk takes to transcribe, used to
        # size the drain timeout. Thai on CPU runs several times slower than
        # real time, so a fixed timeout truncates the end of a long class.
        self._chunk_cost: float = 0.0
        self._asr_thread: threading.Thread | None = None
        self._silence_checked = False
        self._finished = threading.Event()
        self._worker_died = False

    # -- lifecycle ------------------------------------------------------
    def start(self) -> None:
        # Record first, load the speech model second. Loading takes seconds,
        # and the first time it is a 500 MB download: the start of the class
        # must not be lost to it. Chunks wait on disk until the model is ready.
        # Audio-only mode never loads one, which is the point: no CPU load, no
        # hot laptop.
        if self.transcribe:
            check_model_name(self.model)
        self.recorder.start()
        self._mark_recording()
        threading.Thread(target=self._marker_loop, name="marker", daemon=True).start()

        self._threads = [threading.Thread(target=self._tick_loop, name="tick", daemon=True)]
        if self.transcribe:
            asr = threading.Thread(target=self._transcribe_loop, name="asr", daemon=True)
            self._asr_thread = asr
            self._threads.insert(0, asr)
        if self.live_notes:
            self._threads.append(
                threading.Thread(target=self._live_notes_loop, name="live", daemon=True)
            )
        for thread in self._threads:
            thread.start()

    def drain_timeout(self, floor: float = 120.0) -> float:
        """How long to wait for the ASR worker, based on the real backlog.

        A flat timeout silently truncates a long class: an hour of Thai can
        leave a 20-chunk backlog that needs far longer than two minutes to
        finish. Budget the measured per-chunk cost for every pending chunk,
        with generous headroom, and never wait less than `floor`.
        """
        with self._lock:
            pending = self.state.chunks_pending
        cost = self._chunk_cost or float(self._chunk_seconds)
        return max(floor, pending * cost * 1.5 + floor)

    def stop(self, timeout: float | None = None) -> bool:
        """Stop capture and wait for the ASR worker to drain remaining chunks.

        Returns True when every chunk was transcribed. When not (out of time,
        a chunk that kept failing, or a speech model that never loaded), the leftover
        chunks stay on disk and `state.undrained_chunks` says how many, so the
        caller can tell the user how to finish the job rather than deleting
        their audio.
        """
        self.recorder.stop()
        budget = self.drain_timeout() if timeout is None else timeout
        self._stop.set()

        # The ASR worker is the only thread whose unfinished work loses data,
        # so it gets the whole budget; the display threads exit promptly.
        if self._asr_thread is not None:
            self._asr_thread.join(timeout=budget)
        for thread in self._threads:
            if thread is not self._asr_thread:
                thread.join(timeout=10.0)

        with self._lock:
            if self._asr_thread is None:
                left = 0
            else:
                left = self._pending_on_disk() + self.state.failed_chunks
                # A worker that is still busy, or that died, has not finished,
                # whatever the count of files says. "Finished" deletes them.
                if self._asr_thread.is_alive() or self._worker_died:
                    left = max(left, 1)
            self.state.undrained_chunks = left
        return left == 0

    # -- worker threads --------------------------------------------------
    def _pending_on_disk(self) -> int:
        """Chunks written but not yet transcribed. Caller holds the lock."""
        try:
            on_disk = len(list(self.recorder.chunks_dir.glob("chunk_*.wav")))
        except Exception:
            return 0
        return max(on_disk - self.state.chunks_done, 0)

    def _mark_recording(self) -> None:
        try:
            (self.session.directory / store.RECORDING_MARKER).touch()
        except OSError:
            pass  # a hint for other processes, never worth failing a class for

    def _marker_loop(self) -> None:
        """Until finish(), not stop(): the backlog is still being read after."""
        while not self._finished.wait(MARKER_SECONDS):
            self._mark_recording()

    def _transcribe_with_retry(self, chunk: Path, index: int) -> list[Segment] | None:
        """The chunk's segments, or None if it cannot be transcribed.

        One bad chunk (a moment without memory, say) must not end transcription
        for the rest of the class.
        """
        assert self._transcriber is not None
        for attempt in (1, 2):
            try:
                return self._transcriber.transcribe_chunk(
                    chunk,
                    offset_seconds=index * self._chunk_seconds,
                    chunk_index=index,
                )
            except Exception as exc:
                if attempt == 2:
                    with self._lock:
                        self.state.failed_chunks += 1
                        self.state.error = (
                            f"part of the class could not be transcribed ({exc}). "
                            "The sound is saved; notes catchup will redo it"
                        )
        return None

    def _transcribe_loop(self) -> None:
        try:
            self._transcriber = Transcriber(self.model, language=self.language)
        except Exception as exc:
            self._worker_died = True
            with self._lock:
                self.state.error = (
                    f"the speech model could not be loaded ({exc}). The sound is still "
                    "being recorded; notes catchup will transcribe it"
                )
            self._notify()
            return
        try:
            with TranscriptWriter(self.session.transcript_path) as writer:
                for index, chunk in enumerate(self.recorder.chunks()):
                    try:
                        level = rms_level(chunk)
                    except Exception:
                        level = 0.0

                    started = time.monotonic()
                    segments = self._transcribe_with_retry(chunk, index) or []
                    writer.write(segments)
                    elapsed = time.monotonic() - started
                    # Exponential moving average: recent chunks predict the
                    # remaining backlog better than a lifetime mean.
                    self._chunk_cost = (
                        elapsed if not self._chunk_cost
                        else self._chunk_cost * 0.7 + elapsed * 0.3
                    )

                    with self._lock:
                        self.state.segments.extend(segments)
                        self.state.chunks_done = index + 1
                        self.state.level = level
                        self.state.language = self._transcriber.language
                    self._notify()
        except Exception as exc:  # keep the recording alive; surface the problem
            self._worker_died = True
            with self._lock:
                self.state.error = (
                    f"transcription stopped: {exc}. The sound is still being "
                    "recorded; notes catchup will finish it"
                )
            self._notify()

    def _check_silence(self) -> None:
        """Warn within the first minute if the recording is pure silence.

        Without this, a mic blocked by macOS or Windows privacy settings
        records an entire class of nothing and the student finds out at home.
        """
        if self._silence_checked:
            return
        try:
            chunks = sorted(self.recorder.chunks_dir.glob("chunk_*.wav"))
        except Exception:
            return
        if len(chunks) < 2:
            return  # the first chunk is only safe to read once the next exists
        self._silence_checked = True
        try:
            level = rms_level(chunks[0])
        except Exception:
            return
        if level >= SILENCE_RMS:
            return
        kind = getattr(self.source, "kind", config.SOURCE_MIC)
        if kind == config.SOURCE_MIC:
            audio.open_settings("microphone")
        with self._lock:
            self.state.silent_input = "the recording is silent: " + audio.silent_input_help(kind)

    def _tick_loop(self) -> None:
        """Keeps the elapsed clock moving and tracks the ASR backlog."""
        while not self._stop.is_set():
            self._check_silence()
            try:
                on_disk = len(list(self.recorder.chunks_dir.glob("chunk_*.wav")))
            except Exception:
                on_disk = 0
            capture_died = not self.recorder.is_running and not self._stop.is_set()
            with self._lock:
                if capture_died and not self.state.capture_stopped:
                    self.state.capture_stopped = True
                    self.state.error = (
                        "recording stopped: the microphone or audio device was lost. "
                        "Everything up to now is saved."
                    )
                if not self.state.capture_stopped:
                    self.state.elapsed = self.recorder.elapsed
                # In audio-only mode nothing is meant to be transcribed yet, so
                # untranscribed chunks are the plan, not a backlog.
                # The newest chunk is still being written, so it is not backlog.
                self.state.chunks_pending = (
                    max(on_disk - self.state.chunks_done - 1, 0) if self.transcribe else 0
                )
                if self.state.is_falling_behind:
                    self.state.warning = (
                        f"transcription is {self.state.chunks_pending} chunks behind; "
                        "it will finish after you stop"
                    )
                else:
                    self.state.warning = None
            self._notify()
            time.sleep(0.5)

    def _live_notes_loop(self) -> None:
        """Periodically summarize new segments only.

        Deliberately does not queue: if a cycle is still running when the next
        is due, the next is skipped. Falling behind must not snowball.
        """
        consumed = 0
        while not self._stop.is_set():
            if self._stop.wait(self.live_interval):
                break

            with self._lock:
                pending = self.state.segments[consumed:]
                language = self.state.language or "en"
            if not pending:
                continue

            # After a failed cycle the backlog spans several intervals. Mapping
            # it in one call would squeeze many minutes into MAP_MAX_TOKENS and
            # drop points, so map it a normal-sized window at a time.
            for window in summarize.build_windows(pending, config.MAP_WINDOW_SECONDS):
                if self._stop.is_set():
                    break
                try:
                    keys, admins = summarize.map_window(
                        window, language, self.summary_model, level=self.level
                    )
                except summarize.SummarizerError:
                    break  # live notes are best-effort; the transcript is safe

                consumed += window.segment_count
                with self._lock:
                    # Kept separately from the display list so the finish step
                    # can reuse the MAP work instead of paying for it twice.
                    self.state.live_key_points.extend(keys)
                    self.state.live_admin_points.extend(admins)
                    self.state.live_consumed = consumed
                    self.state.live_points = summarize.dedupe_points(
                        self.state.live_points + keys + admins
                    )
                self._notify()

    def _notify(self) -> None:
        if self.on_update:
            try:
                self.on_update(self.state)
            except Exception:
                pass  # a broken display must never kill the recording

    # -- results ---------------------------------------------------------
    def finish(self, cleanup: bool = True) -> float:
        """Finalize the session row and remove transient chunks.

        Chunks are only deleted once the ASR worker has drained them. If it was
        cut short, they stay on disk: an untranscribed chunk is the only copy of
        that part of the class that can still be recovered cheaply.
        """
        wall_clock = self.recorder.elapsed
        duration = wall_clock
        try:
            if self.recorder.audio_path.exists():
                from .audio import wav_duration

                measured = wav_duration(self.recorder.audio_path)
                # Wall clock is the ground truth for how long we recorded.
                # Only trust the file if it agrees, so a malformed WAV header
                # can never store a 65-second lecture as 37 hours.
                if wall_clock <= 0 or abs(measured - wall_clock) <= max(30.0, wall_clock * 0.25):
                    duration = measured
        except Exception:
            pass

        store.finish_session(
            self.session.id,
            duration=duration,
            language=self.state.language,
        )
        if cleanup and self.state.finished_cleanly:
            self.recorder.cleanup_chunks()
        self._finished.set()
        try:
            (self.session.directory / store.RECORDING_MARKER).unlink(missing_ok=True)
        except OSError:
            pass  # goes stale by itself within a minute
        return duration
