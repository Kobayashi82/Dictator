"""Transcripción de archivos: lectura de formatos, documento nuevo, varios archivos, errores y «Parar»."""

import os
import time
import wave
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from dictador.audio.files import AudioFile, AudioFileError, frames
from dictador.audio.vad import SAMPLE_RATE
from dictador.config import Settings
from dictador.engine import models_present

DATA = Path(__file__).parent / "data"
MODELS = Path(os.environ.get("LOCALAPPDATA", "")) / "Dictador" / "models"
FORMATS = {".wav": "pcm_s16le", ".mp3": "libmp3lame", ".ogg": "libopus", ".m4a": "aac", ".flac": "flac"}


def convert(source: Path, target: Path, codec: str, rate: int = 48000, layout: str = "stereo") -> Path:
    import av

    with av.open(str(source)) as src, av.open(str(target), "w") as dst:
        out = dst.add_stream(codec, rate=rate, layout=layout)
        for frame in src.decode(audio=0):
            dst.mux(out.encode(frame))
        dst.mux(out.encode(None))
    return target


def tone_wav(path: Path, bursts: int = 3, rate: int = 22050) -> Path:
    """Pitidos de 1 s separados por 1 s de silencio: cada uno hace de frase."""
    t = np.arange(rate) / rate
    beep = np.sin(2 * np.pi * 440 * t) * 0.5
    audio = np.concatenate([np.concatenate([beep, np.zeros(rate)]) for _ in range(bursts)])
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes((audio * 32767).astype(np.int16).tobytes())
    return path


@pytest.mark.parametrize("ext", FORMATS)
def test_reads_every_format(tmp_path, ext):
    path = convert(DATA / "dictado_es.wav", tmp_path / f"año «1»{ext}", FORMATS[ext])
    with wave.open(str(DATA / "dictado_es.wav")) as w:
        seconds = w.getnframes() / w.getframerate()
    with AudioFile(path) as audio:
        assert audio.duration == pytest.approx(seconds, abs=0.2)
        samples = np.concatenate(list(audio.chunks()))
    assert samples.dtype == np.float32
    assert len(samples) / SAMPLE_RATE == pytest.approx(seconds, abs=0.2)
    assert 0.05 < np.abs(samples).max() <= 1.5


def test_unreadable_files(tmp_path):
    bad = tmp_path / "no.mp3"
    bad.write_bytes(b"esto no es audio" * 100)
    for path in (bad, tmp_path / "no-existe.wav"):
        with pytest.raises(AudioFileError):
            with AudioFile(path) as audio:
                list(audio.chunks())


def test_mp3_with_old_tags(tmp_path):
    """Muchos .mp3 llevan las etiquetas en Latin-1, no en UTF-8: no debe impedir leerlos."""
    path = convert(DATA / "dictado_es.wav", tmp_path / "a.mp3", "libmp3lame")
    title = "Canción del año".encode("latin-1").ljust(30, b"\0")
    path.write_bytes(path.read_bytes() + b"TAG" + title + b"\0" * 95)
    with AudioFile(path) as audio:
        assert sum(map(len, audio.chunks())) > SAMPLE_RATE


def test_frames_regroups_and_pads():
    out = list(frames(iter([np.ones(3, np.float32), np.ones(6, np.float32)]), 4))
    assert [len(f) for f in out] == [4, 4, 4]
    assert out[-1].tolist() == [1, 0, 0, 0]


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def told(monkeypatch):
    """Los avisos que se mostrarían (una ventana de verdad dejaría el test esperando un clic)."""
    import dictador.ui.main_window as mw

    out = []
    monkeypatch.setattr(mw, "tell", lambda _w, _title, text, **_k: out.append(text))
    return out


@pytest.fixture
def window(app, told):
    from dictador.ui.main_window import MainWindow

    w = MainWindow(Settings(onboarding_done=True, mode="ninguno"), fake_asr=True, fake_llm=True)
    yield w
    w.model.set_modified(False)
    w.close()


def wait(app, condition, seconds=20):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert condition()


def test_file_goes_to_a_new_document(app, window, tmp_path):
    window.model.append_sentence("Lo de antes.", "ninguno")
    window.path = tmp_path / "antes.dictador"
    window.transcribe_files([tone_wav(tmp_path / "a.wav")])
    assert window.path is None and window.canvas.mic.state == "listening"
    window.start_dictation()
    assert not window.engine.running  # no se mezclan el micrófono y el archivo
    wait(app, lambda: not window._file_job)
    texts = [p.text for p in window.model.paragraphs]
    assert texts and "Lo de antes." not in " ".join(texts)
    assert len(texts[0].split(". ")) == 3  # tres pitidos, tres frases
    assert all(p.status == "closed" for p in window.model.paragraphs)
    assert window.canvas.mic.state == "idle" and window.model.modified
    assert window._file_percent >= 95


def test_several_files_and_one_broken(app, window, told, tmp_path):
    bad = tmp_path / "roto.mp3"
    bad.write_bytes(b"nada")
    window.transcribe_files([tone_wav(tmp_path / "uno.wav", 1), bad, tone_wav(tmp_path / "dos.wav", 1)])
    wait(app, lambda: not window._file_job)
    assert [p.text for p in window.model.paragraphs if p.style == "title"] == ["uno", "roto", "dos"]
    assert sum(p.style != "title" for p in window.model.paragraphs) == 2
    assert len(told) == 1 and "roto.mp3" in told[0]


def test_stop_keeps_what_was_written(app, window, tmp_path):
    window.transcribe_files([tone_wav(tmp_path / "largo.wav", 60)])
    wait(app, lambda: window.model.paragraphs)
    window.canvas.mic.pressed.emit()  # «Parar»
    window.canvas.mic.released.emit()
    wait(app, lambda: not window._file_job)
    assert window.model.paragraphs and not window.engine.running
    assert sum(len(p.text.split(". ")) for p in window.model.paragraphs) < 60


def test_new_document_drops_the_rest(app, window, tmp_path, monkeypatch):
    monkeypatch.setattr(window, "maybe_save", lambda: True)
    window.transcribe_files([tone_wav(tmp_path / "largo.wav", 60)])
    wait(app, lambda: window.model.paragraphs)
    window.file_new()
    end = time.monotonic() + 1
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    assert window.model.paragraphs == [] and window.canvas.mic.state == "idle"


def test_long_speech_is_split_into_paragraphs(app, tmp_path):
    from dictador.transcriber import PARAGRAPH_MAX_WORDS, FileTranscriber

    class Talker:
        def transcribe(self, _audio):
            return "una frase de exactamente diez palabras para poder contarlas bien."

    got = []
    t = FileTranscriber(Settings(), Talker, fake=True)
    t.sentence.connect(lambda _job, text: got.append(text))
    t.paragraph_break.connect(lambda _job: got.append(None))
    done = []
    t.finished.connect(lambda *a: done.append(a))
    t.start([tone_wav(tmp_path / "largo.wav", 40)], "prosa")
    wait(app, lambda: done)
    lengths, words = [], 0
    for item in got:
        if item is None:
            lengths.append(words)
            words = 0
        else:
            words += len(item.split())
    assert sum(lengths) == 400 and len([n for n in lengths if n]) >= 4
    assert max(lengths) <= PARAGRAPH_MAX_WORDS


@pytest.mark.skipif(not models_present(MODELS), reason="sin modelos de voz")
def test_real_mp3_transcription(app, told, tmp_path):
    from dictador.ui.main_window import MainWindow

    mp3 = convert(DATA / "dictado_es.wav", tmp_path / "dictado.mp3", "libmp3lame")
    w = MainWindow(Settings(models_dir=str(MODELS), mode="ninguno"))
    try:
        w.transcribe_files([mp3])
        wait(app, lambda: not w._file_job, 50)
        texts = [p.text for p in w.model.paragraphs]
        assert texts[0].startswith("Era una mañana tranquila"), texts
        assert any("Nadie esperaba la carta" in t for t in texts), texts
    finally:
        w.model.set_modified(False)
        w.close()
