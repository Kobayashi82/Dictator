"""Bajar un archivo aunque la conexión se corte, y ponerlo en su sitio aunque el antivirus lo esté mirando."""

from __future__ import annotations

import errno
import http.client
import logging
import os
import shutil
import socket
import ssl
import threading
import time
import urllib.error
import urllib.request
import zipfile
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from dictador.i18n import language, tr

log = logging.getLogger(__name__)

TIMEOUT_S = 30  # sin recibir nada en este tiempo, se da por cortada
ATTEMPTS = 6  # seguidos sin avanzar nada; si algo llega, se vuelve a empezar a contar
WAITS_S = (1, 3, 6, 12, 20)
_CHUNK = 1 << 20
_VIRUS = (225, 226)  # ERROR_VIRUS_INFECTED, ERROR_VIRUS_DELETED
_BUSY = (5, 32, 33)  # acceso denegado o en uso: el antivirus suele tener abierto un rato lo recién descargado


class DownloadCancelled(Exception):
    pass


class DownloadError(Exception):
    """Con un texto para quien usa el programa. `detail` es lo técnico, para el registro."""

    def __init__(self, text: str, detail: str = ""):
        super().__init__(text)
        self.detail = detail


@lru_cache(maxsize=1)
def ssl_context() -> ssl.SSLContext:
    """Los certificados de Windows y, además, los de certifi. Windows solo trae unos pocos y va añadiendo el resto con
    el uso, pero Python no se los pide: en un equipo recién instalado fallaba GitHub (llama.cpp) y no Hugging Face."""
    context = ssl.create_default_context()
    try:
        import certifi

        context.load_verify_locations(certifi.where())
    except (ImportError, OSError, ssl.SSLError) as e:
        log.warning("Sin los certificados de certifi: %s", e)
    return context


def explain(error: BaseException, name: str = "", host: str = "") -> DownloadError:
    """El motivo de un fallo, en palabras de quien usa el programa."""
    if isinstance(error, DownloadError):
        return error
    detail = f"{name}: {type(error).__name__}: {error}"
    cause = getattr(error, "reason", None)
    if isinstance(error, urllib.error.HTTPError):
        return DownloadError(tr("{host} no ha dejado descargar {name} (error {code}).", host=host, name=name,
                                code=error.code), detail)
    if isinstance(error, ssl.SSLCertVerificationError) or isinstance(cause, ssl.SSLCertVerificationError):
        return DownloadError(tr("No se ha podido comprobar que {host} es quien dice ser. Mire si la fecha y la hora de "
                                "Windows son correctas, o si un antivirus vigila las conexiones.", host=host), detail)
    if isinstance(error, OSError):
        if getattr(error, "winerror", None) in _VIRUS:
            return DownloadError(tr("El antivirus ha bloqueado {name}.", name=name), detail)
        if error.errno == errno.ENOSPC or getattr(error, "winerror", None) == 112:
            return DownloadError(tr("No queda sitio en el disco."), detail)
        if is_network(error):
            return DownloadError(tr("Se ha cortado la conexión con {host}. Compruebe que el ordenador está conectado a "
                                    "internet.", host=host), detail)
        if isinstance(error, PermissionError):
            return DownloadError(tr("Windows no deja guardar {name}. Puede que un antivirus lo esté bloqueando.",
                                    name=name), detail)
    return DownloadError(str(error) or type(error).__name__, detail)


def is_network(error: BaseException) -> bool:
    """Lo que se arregla volviendo a intentarlo: cortes, esperas agotadas, sin internet."""
    if isinstance(error, urllib.error.HTTPError):
        return error.code in (408, 425, 429) or error.code >= 500
    if isinstance(error, urllib.error.URLError):
        return not isinstance(error.reason, ssl.SSLCertVerificationError)
    if isinstance(error, ssl.SSLCertVerificationError):
        return False
    return isinstance(error, (ConnectionError, TimeoutError, socket.gaierror, ssl.SSLError, http.client.HTTPException))


def fetch(
    url: str,
    part: Path,
    size: int,
    on_bytes: Callable[[int], None],
    cancel: threading.Event | None = None,
) -> None:
    """Deja en `part` el archivo entero (`size` bytes), siguiendo por donde se quedó. `on_bytes` recibe los que hay ya."""
    host = urlsplit(url).hostname or url
    cancel = cancel or threading.Event()
    failed = 0
    while True:
        have = part.stat().st_size if part.is_file() else 0
        if have > size:
            part.unlink()
            have = 0
        on_bytes(have)
        if have == size:
            return
        before = have
        try:
            have = _receive(url, part, have, size, on_bytes, cancel)
            if have == size:
                return
            raise ConnectionError(f"cortado en {have} de {size} bytes")
        except DownloadCancelled:
            raise
        except Exception as e:
            now = part.stat().st_size if part.is_file() else 0
            failed = 1 if now > before else failed + 1
            log.warning("%s, intento %d (%d de %d bytes): %s: %s", part.name, failed, now, size, type(e).__name__, e)
            if not is_network(e) or failed >= ATTEMPTS:
                raise explain(e, part.name.removesuffix(".part"), host) from e
        if cancel.wait(WAITS_S[min(failed, len(WAITS_S)) - 1]):
            raise DownloadCancelled


def _receive(url: str, part: Path, have: int, size: int, on_bytes: Callable[[int], None], cancel: threading.Event) -> int:
    headers = {"User-Agent": "Dictador"}
    if have:
        headers["Range"] = f"bytes={have}-"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=TIMEOUT_S, context=ssl_context()) as r:
        if have and r.status != 206:  # el servidor lo manda entero otra vez
            have = 0
        with part.open("ab" if have else "wb") as out:
            while chunk := r.read(_CHUNK):
                if cancel.is_set():
                    raise DownloadCancelled
                out.write(chunk)
                have += len(chunk)
                on_bytes(min(have, size))
    return have


def patiently(action: Callable[[], object], seconds: float = 15) -> None:
    """Repite lo que falla porque el archivo está en uso (el antivirus lo revisa nada más descargarlo)."""
    deadline = time.monotonic() + seconds
    while True:
        try:
            action()
            return
        except PermissionError as e:
            if getattr(e, "winerror", 32) not in _BUSY or time.monotonic() > deadline:
                raise
            time.sleep(0.3)


def extract(archive: Path, folder: Path, marker: str) -> None:
    """Descomprime el zip en `folder`. El archivo que demuestra que está instalado (`marker`) se pone el último: si algo
    falla a medias, no se da por instalado."""
    fresh = folder / "nuevo.tmp"
    shutil.rmtree(fresh, ignore_errors=True)
    try:
        with zipfile.ZipFile(archive) as z:
            # Lo que hace falta para el corrector; los demás programas del zip solo dan motivos al antivirus.
            names = [n for n in z.namelist()
                     if n == marker or n.lower().endswith(".dll") or Path(n).name.upper().startswith("LICENSE")]
            if marker not in names:
                raise DownloadError(tr("A {name} le falta {file}.", name=archive.name, file=marker))
            z.extractall(fresh, names)  # extractall descarta rutas absolutas y «..»
        for name in sorted(names, key=lambda n: n == marker):
            target = folder / name
            target.parent.mkdir(parents=True, exist_ok=True)
            patiently(lambda source=fresh / name, target=target: os.replace(source, target))
    finally:
        shutil.rmtree(fresh, ignore_errors=True)


def ensure_space(folder: Path, needed: int) -> None:
    """Mejor decirlo antes de empezar que quedarse sin sitio a la mitad."""
    try:
        free = shutil.disk_usage(folder).free
    except OSError:
        return
    if free < needed + 200_000_000:
        gb = lambda n: f"{n / 1e9:.1f}".replace(".", "," if language() == "es" else ".")  # noqa: E731
        raise DownloadError(tr("No hay sitio en el disco: hacen falta {needed} GB y quedan {free} GB.",
                               needed=gb(needed + 200_000_000), free=gb(free)))
