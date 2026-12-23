"""Lectura de archivos de audio (o la pista de audio de un vídeo) con PyAV: mono float32 a 16 kHz."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np

from dictador.audio.vad import SAMPLE_RATE
from dictador.i18n import tr

EXTENSIONS = (
    ".wav", ".mp3", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".flac", ".wma", ".amr", ".aiff", ".aif",
    ".mp4", ".mkv", ".webm", ".mov", ".avi", ".3gp",
)


class AudioFileError(Exception):
    pass


class AudioFile:
    """Se lee por trozos, sin cargar el archivo entero en memoria. `duration` son segundos (None si no se sabe)."""

    def __init__(self, path: str | Path):
        import av

        try:
            self._container = av.open(str(path))
        except (av.error.FFmpegError, OSError, ValueError) as e:
            raise AudioFileError(tr("No es un archivo de audio que se pueda leer.")) from e
        if not self._container.streams.audio:
            self._container.close()
            raise AudioFileError(tr("El archivo no tiene sonido."))
        self._stream = self._container.streams.audio[0]
        length = self._container.duration
        self.duration = length / av.time_base if length and length > 0 else None

    def __enter__(self) -> AudioFile:
        return self

    def __exit__(self, *_exc) -> None:
        self._container.close()

    def chunks(self) -> Iterator[np.ndarray]:
        import av

        resampler = av.AudioResampler(format="flt", layout="mono", rate=SAMPLE_RATE)
        empty = True
        try:
            for packet in self._container.demux(self._stream):
                try:
                    frames = packet.decode()
                except av.error.InvalidDataError:
                    continue  # un trozo dañado no estropea el resto
                for frame in frames:
                    for out in resampler.resample(frame):
                        empty = False
                        yield out.to_ndarray().reshape(-1)
            if not empty:
                for out in resampler.resample(None):  # lo que quedaba dentro del remuestreador
                    yield out.to_ndarray().reshape(-1)
        except (av.error.FFmpegError, ValueError) as e:
            raise AudioFileError(tr("El archivo está dañado: {error}", error=e)) from e
        if empty:
            raise AudioFileError(tr("El archivo no tiene sonido."))


def frames(chunks: Iterator[np.ndarray], size: int) -> Iterator[np.ndarray]:
    """Reagrupa los trozos en tramas de `size` muestras; la última se completa con silencio."""
    pending = np.zeros(0, dtype=np.float32)
    for chunk in chunks:
        pending = np.concatenate([pending, chunk])
        n = len(pending) // size
        for i in range(n):
            yield pending[i * size : (i + 1) * size]
        pending = pending[n * size :]
    if len(pending):
        yield np.concatenate([pending, np.zeros(size - len(pending), dtype=np.float32)])
