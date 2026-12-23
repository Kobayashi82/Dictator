"""Transcripción de archivos de audio en un hilo: los mismos pasos que el micrófono, pero tan rápido como se pueda."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np
from PySide6.QtCore import QObject, Signal

from dictador.audio.files import AudioFile, frames
from dictador.audio.vad import FRAME, SAMPLE_RATE, Segmenter, Sentence, SileroVad
from dictador.config import Settings
from dictador.engine import pauses_for

# En una grabación puede no haber ninguna pausa larga: sin esto saldría un solo párrafo enorme, que además el
# corrector no podría manejar. Se corta al acabar una frase o, si no acaba ninguna, al llegar al máximo.
PARAGRAPH_WORDS = 90
PARAGRAPH_MAX_WORDS = 180


class FileTranscriber(QObject):
    """Las señales llevan el número de trabajo, para descartar las que lleguen tarde de uno abandonado."""

    file_started = Signal(int, str)  # ruta
    sentence = Signal(int, str)
    paragraph_break = Signal(int)
    progress = Signal(int, int)  # porcentaje de todos los archivos
    finished = Signal(int, object, bool)  # errores [(nombre, motivo)], cancelado

    def __init__(self, settings: Settings, load_asr: Callable, fake: bool = False, parent: QObject | None = None):
        super().__init__(parent)
        self.settings = settings
        self._load_asr = load_asr
        self._fake = fake
        self._job = 0
        self._cancel = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self, files: list[Path], mode: str) -> int:
        self.cancel()
        self._job += 1
        self._cancel = threading.Event()  # uno por trabajo: el anterior puede estar aún terminando
        self._thread = threading.Thread(
            target=self._run, args=(self._job, list(files), mode, self._cancel), daemon=True, name="transcribir"
        )
        self._thread.start()
        return self._job

    def cancel(self) -> None:
        self._cancel.set()

    def shutdown(self) -> None:
        self.cancel()
        if self._thread is not None:
            self._thread.join(timeout=5)

    # -- hilo -----------------------------------------------------------------------------------------------------

    def _make_vad(self) -> Callable[[np.ndarray], float]:
        if self._fake:
            return lambda frame: float(np.abs(frame).max() > 0.02)
        return SileroVad(self.settings.models_path() / "silero-vad")

    def _run(self, job: int, files: list[Path], mode: str, cancel: threading.Event) -> None:
        errors: list[tuple[str, str]] = []
        for i, path in enumerate(files):
            if cancel.is_set():
                break
            self.file_started.emit(job, str(path))
            try:
                self._transcribe(job, path, mode, cancel, lambda done: int((i + done) * 100 / len(files)))
            except Exception as e:  # noqa: BLE001 - un archivo que falla no impide transcribir los demás
                errors.append((path.name, str(e)))
            self.paragraph_break.emit(job)
        self.finished.emit(job, errors, cancel.is_set())

    def _transcribe(self, job: int, path: Path, mode: str, cancel: threading.Event, percent: Callable) -> None:
        with AudioFile(path) as audio:
            asr = self._load_asr()
            vad = self._make_vad()
            s = self.settings
            seg = Segmenter(*pauses_for(s, mode), s.vad_threshold, max_sentence_s=s.max_sentence_s)
            words = 0
            shown = -1

            def handle(event) -> None:
                nonlocal words
                if not isinstance(event, Sentence):
                    words = 0
                    self.paragraph_break.emit(job)
                    return
                text = asr.transcribe(event.audio)
                if not text:
                    return
                self.sentence.emit(job, text)
                words += len(text.split())
                if mode != "poesia" and (
                    words >= PARAGRAPH_MAX_WORDS or (words >= PARAGRAPH_WORDS and text[-1] in ".!?…")
                ):
                    words = 0
                    self.paragraph_break.emit(job)

            for n, frame in enumerate(frames(audio.chunks(), FRAME)):
                if cancel.is_set():
                    return
                for event in seg.feed(frame, vad(frame)):
                    handle(event)
                if audio.duration:
                    now = percent(min(1.0, n * FRAME / SAMPLE_RATE / audio.duration))
                    if now != shown:
                        shown = now
                        self.progress.emit(job, now)
            for event in seg.flush():
                handle(event)
