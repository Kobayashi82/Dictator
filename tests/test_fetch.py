"""Descargas: cortes, reanudación, cancelación, falta de sitio y archivos en uso (contra un servidor local)."""

import hashlib
import http.server
import threading
import zipfile
from pathlib import Path

import pytest

from dictador.models import download, fetch
from dictador.models.download import ModelFile, ModelPack, download_packs, pack_present
from dictador.models.fetch import DownloadCancelled, DownloadError

DATA = bytes(range(256)) * 12_000  # ~3 MB


@pytest.fixture
def server(monkeypatch):
    monkeypatch.setattr(fetch, "WAITS_S", (0.01,))

    class Handler(http.server.BaseHTTPRequestHandler):
        cuts: list[int] = []  # bytes que se mandan en cada petición antes de cortar (vacía: entero)
        ranges = True
        status = 0
        asked: list[str] = []

        def do_GET(self):
            cls = type(self)
            cls.asked.append(self.headers.get("Range", ""))
            if cls.status:
                self.send_error(cls.status)
                return
            start = 0
            if cls.ranges and (r := self.headers.get("Range")):
                start = int(r.split("=")[1].rstrip("-"))
                self.send_response(206)
            else:
                self.send_response(200)
            body = DATA[start:]
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body[: cls.cuts.pop(0)] if cls.cuts else body)

        def log_message(self, *_):
            pass

    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    Handler.url = f"http://127.0.0.1:{httpd.server_port}/modelo.bin"
    Handler.asked = []
    yield Handler
    httpd.shutdown()


def pack(url, sha=None):
    f = ModelFile("r", "v", "modelo.bin", len(DATA), sha256=sha or hashlib.sha256(DATA).hexdigest(), direct_url=url)
    return ModelPack("m", "Modelo", "m", (f,), "MIT")


def test_download_goes_on_after_every_cut(server, tmp_path):
    server.cuts = [1_200_000, 0, 1_000_000]
    seen = []
    download_packs([pack(server.url)], tmp_path, lambda d, t, _s: seen.append((d, t)))
    assert (tmp_path / "m" / "modelo.bin").read_bytes() == DATA
    assert server.asked[0] == "" and all(r.startswith("bytes=") for r in server.asked[1:])
    assert seen[-1] == (len(DATA), len(DATA))
    assert not list(tmp_path.rglob("*.part"))


def test_server_without_resume_starts_over(server, tmp_path):
    server.cuts = [1_500_000]
    server.ranges = False
    download_packs([pack(server.url)], tmp_path)
    assert (tmp_path / "m" / "modelo.bin").read_bytes() == DATA


def test_corrupt_partial_file_is_downloaded_again(server, tmp_path):
    part = tmp_path / "m" / "modelo.bin.part"
    part.parent.mkdir()
    part.write_bytes(b"x" * 1000)
    download_packs([pack(server.url)], tmp_path)
    assert (tmp_path / "m" / "modelo.bin").read_bytes() == DATA


def test_wrong_file_is_never_installed(server, tmp_path):
    with pytest.raises(DownloadError, match="integridad"):
        download_packs([pack(server.url, "0" * 64)], tmp_path)
    assert not pack_present(tmp_path, pack(server.url)) and not list(tmp_path.rglob("*.part"))


def test_errors_are_explained(server, tmp_path):
    server.status = 404
    with pytest.raises(DownloadError, match="127.0.0.1 no ha dejado descargar modelo.bin .error 404"):
        download_packs([pack(server.url)], tmp_path)
    assert len(server.asked) == 1  # un 404 no se arregla insistiendo
    server.status = 503
    with pytest.raises(DownloadError, match="error 503"):
        download_packs([pack(server.url)], tmp_path)
    assert len(server.asked) == 1 + fetch.ATTEMPTS


def test_no_connection(tmp_path, monkeypatch):
    monkeypatch.setattr(fetch, "WAITS_S", (0.01,))
    monkeypatch.setattr(fetch, "ATTEMPTS", 1)
    with pytest.raises(DownloadError, match="Se ha cortado la conexión con 127.0.0.1"):
        download_packs([pack("http://127.0.0.1:9/modelo.bin")], tmp_path)


def test_cancel_keeps_what_was_downloaded(server, tmp_path):
    cancel = threading.Event()
    with pytest.raises(DownloadCancelled):
        download_packs([pack(server.url)], tmp_path, lambda d, _t, _s: d > 1_000_000 and cancel.set(), cancel)
    assert (tmp_path / "m" / "modelo.bin.part").stat().st_size > 1_000_000
    download_packs([pack(server.url)], tmp_path)
    assert (tmp_path / "m" / "modelo.bin").read_bytes() == DATA
    assert server.asked[-1].startswith("bytes=")


def test_no_space(server, tmp_path, monkeypatch):
    usage = fetch.shutil.disk_usage(tmp_path)
    monkeypatch.setattr(fetch.shutil, "disk_usage", lambda _p: usage._replace(free=1_000_000))
    with pytest.raises(DownloadError, match="No hay sitio en el disco: hacen falta 0,2 GB y quedan 0,0 GB"):
        download_packs([pack(server.url)], tmp_path)
    assert server.asked == []


def make_zip(path: Path, names):
    with zipfile.ZipFile(path, "w") as z:
        for name in names:
            z.writestr(name, name)


def test_extract_puts_the_marker_last_and_skips_the_rest(tmp_path, monkeypatch):
    make_zip(tmp_path / "a.zip", ["llama-server.exe", "ggml.dll", "llama-cli.exe", "LICENSE-X"])
    order = []
    real = fetch.os.replace
    monkeypatch.setattr(fetch.os, "replace", lambda a, b: (order.append(Path(b).name), real(a, b)))
    fetch.extract(tmp_path / "a.zip", tmp_path / "out", "llama-server.exe")
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["LICENSE-X", "ggml.dll", "llama-server.exe"]
    assert order[-1] == "llama-server.exe"
    make_zip(tmp_path / "b.zip", ["ggml.dll"])
    with pytest.raises(DownloadError, match="le falta llama-server.exe"):
        fetch.extract(tmp_path / "b.zip", tmp_path / "out2", "llama-server.exe")


def test_locked_files_are_retried(monkeypatch):
    calls = []

    def action():
        calls.append(1)
        if len(calls) < 3:
            error = PermissionError(13, "en uso")
            error.winerror = 32
            raise error

    monkeypatch.setattr(fetch.time, "sleep", lambda _s: None)
    fetch.patiently(action)
    assert len(calls) == 3


def test_second_download_waits_for_the_first(server, tmp_path):
    cancel = threading.Event()
    with download._busy:
        threading.Timer(0.3, cancel.set).start()
        with pytest.raises(DownloadCancelled):
            download_packs([pack(server.url)], tmp_path, cancel=cancel)
    assert server.asked == []


def test_certificates_include_the_bundled_ones():
    import certifi

    fetch.ssl_context.cache_clear()
    names = {dict(x[0] for x in c["subject"]).get("commonName", "") for c in fetch.ssl_context().get_ca_certs()}
    assert Path(certifi.where()).is_file()
    assert any("ISRG Root X1" in n for n in names) and any("USERTrust" in n for n in names)
