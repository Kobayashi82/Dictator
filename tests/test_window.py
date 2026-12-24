"""La ventana y sus documentos: posición, guardar, exportar, el corrector apagado y lo que se corrige tarde."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QRect
from PySide6.QtWidgets import QApplication

import dictador.ui.main_window as mw
from dictador.config import Settings
from dictador.doc import storage
from dictador.doc.model import Paragraph


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def answers(monkeypatch):
    """Lo que se contesta a cada pregunta, por orden; las preguntas quedan en `asked`."""

    class Answers(list):
        asked: list[str] = []

    out = Answers()
    out.asked = []

    def ask(_parent, title, _text, buttons, **_k):
        out.asked.append(title)
        return buttons.index(out.pop(0))

    monkeypatch.setattr(mw, "ask", ask)
    monkeypatch.setattr(mw, "tell", lambda _w, title, text, **_k: out.asked.append(f"{title}: {text}"))
    return out


@pytest.fixture
def make(app, answers):
    windows = []

    def build(**settings):
        w = mw.MainWindow(Settings(onboarding_done=True, **settings), fake_asr=True, fake_llm=True)
        windows.append(w)
        return w

    yield build
    for w in windows:
        w._when_corrected = None
        w.model.load([])
        w.close()


def wait(app, condition, seconds=10):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.005)
    assert condition()


def dictate(w, text, mode="prosa"):
    p = w.model.append_sentence(text, mode)
    w.model.close_paragraph(correct=True)
    return p


# -- posición ---------------------------------------------------------------------------------------------------------


def test_window_comes_back_where_it_was(app, make):
    first = make()
    first.show()
    first.setGeometry(QRect(5, 50, 780, 640))  # la pantalla de las pruebas mide 800 × 800
    app.processEvents()
    placed = first.geometry()
    first.close()
    saved = Settings.load()
    assert saved.window_geometry
    second = mw.MainWindow(saved, fake_asr=True, fake_llm=True)
    second.show()
    assert second.geometry() == placed
    second.close()


def test_maximized_window_and_bad_geometry(app, make):
    first = make()
    first.showMaximized()
    first.close()
    second = make(window_geometry=first.settings.window_geometry)
    second.show()
    assert second.isMaximized()
    third = make(window_geometry="esto no vale ñ")
    assert third.width() >= 600 and not third.isMaximized()


# -- documentos -------------------------------------------------------------------------------------------------------


def choose(monkeypatch, path):
    seen = {}

    def dialog(_parent, _title, start="", filters="", *_):
        seen.update(start=start, filters=filters)
        return str(path), ""

    monkeypatch.setattr(mw.QFileDialog, "getSaveFileName", dialog)
    monkeypatch.setattr(mw.QFileDialog, "getOpenFileName", dialog)
    return seen


def test_documents_are_saved_and_opened(app, make, monkeypatch, tmp_path):
    w = make(mode="ninguno")
    w.model.add_title("Carta: a María")
    dictate(w, "Hola.", "ninguno")
    seen = choose(monkeypatch, tmp_path / "carta")
    assert w.file_save()
    assert seen["start"].endswith("Carta a María.dictador") and "*.dictador" in seen["filters"]
    assert w.path == tmp_path / "carta.dictador" and not w.model.modified
    dictate(w, "Adiós.", "ninguno")
    assert w.file_save()  # ya no pregunta el nombre
    w.file_new()
    choose(monkeypatch, tmp_path / "carta.dictador")
    w.file_open()
    assert [p.text for p in w.model.paragraphs] == ["Carta: a María", "Hola.", "Adiós."]
    assert w.model.paragraphs[0].style == "title" and w.model.paragraphs[1].raw == "Hola."
    assert not w.model.modified and w.settings.recent_files == [str(tmp_path / "carta.dictador")]


def test_name_without_extension_does_not_overwrite(app, make, monkeypatch, tmp_path, answers):
    w = make()
    (tmp_path / "carta.dictador").write_text("Otra.", "utf-8")
    dictate(w, "Hola.", "ninguno")
    choose(monkeypatch, tmp_path / "carta")
    answers.append("Cancelar")
    assert not w.file_save()
    assert (tmp_path / "carta.dictador").read_text("utf-8") == "Otra."


def test_text_files_are_saved_where_they_were(app, make, monkeypatch, tmp_path):
    path = tmp_path / "carta.txt"
    path.write_text("Hola.\n", "utf-8")
    w = make(glossary=["Macondo"])
    w.open_file(path)
    dictate(w, "Adiós.", "ninguno")
    w.model.glossary = ["Santiago"]
    assert w.file_save() and path.read_text("utf-8") == "Hola.\n\nAdiós.\n"
    # En el texto no caben los nombres del documento: pasan a los generales.
    assert w.settings.glossary == ["Macondo", "Santiago"] and w.model.glossary == []
    seen = choose(monkeypatch, tmp_path / "carta.dictador")
    assert w.file_save_as()
    assert seen["start"] == str(tmp_path / "carta.dictador") and w.path == tmp_path / "carta.dictador"


def test_markdown_is_not_overwritten(app, make, monkeypatch, tmp_path):
    path = tmp_path / "notas.md"
    path.write_text("Hola, **mundo**.\n", "utf-8")
    w = make()
    w.open_file(path)
    choose(monkeypatch, tmp_path / "notas.dictador")
    assert w.file_save() and w.path == tmp_path / "notas.dictador"
    assert path.read_text("utf-8") == "Hola, **mundo**.\n"


@pytest.mark.parametrize("suffix, start", [(".docx", b"PK"), (".pdf", b"%PDF"), (".txt", b"Hola."), (".md", b"Hola.")])
def test_export(app, make, monkeypatch, tmp_path, answers, suffix, start):
    w = make(mode="ninguno")
    dictate(w, "Hola.", "ninguno")
    w._save_to(tmp_path / "carta.dictador")
    seen = choose(monkeypatch, tmp_path / "copia")
    w.file_export(suffix)
    assert seen["start"] == str(tmp_path / f"carta{suffix}") and f"*{suffix}" in seen["filters"]
    copy = tmp_path / f"copia{suffix}"
    assert copy.read_bytes().startswith(start)
    # Es una copia: se sigue en el mismo documento.
    assert w.path == tmp_path / "carta.dictador" and w.settings.recent_files == [str(w.path)]

    # Con la copia abierta en otro programa, se dice y se queda como estaba.
    before = copy.read_bytes()
    answers.append("Sustituir")
    dictate(w, "Más.", "ninguno")
    with copy.open("rb"):
        w.file_export(suffix)
    assert answers.asked[-1].startswith("No se ha podido exportar") and copy.read_bytes() == before
    assert sorted(f.name for f in tmp_path.iterdir()) == sorted(["carta.dictador", copy.name])


def test_export_menu_offers_every_format(app, make):
    w = make()
    assert [w.act_export.shortcut().toString(), w.export_button.isEnabled()] == ["Ctrl+E", True]
    chosen = []
    w.file_export = chosen.append
    menu = w.export_menu()
    for row in menu.rows:
        row.click()
    wait(app, lambda: len(chosen) == 4, 2)
    assert chosen == [".docx", ".pdf", ".txt", ".md"]


def test_unreadable_document_is_explained(app, make, tmp_path, answers):
    w = make()
    w.open_file(tmp_path / "no-existe.txt")
    assert "No se puede abrir ese documento" in answers.asked[0]
    assert w.path is None


def test_names_belong_to_the_document(app, make, monkeypatch, tmp_path):
    w = make()
    w.set_mode("notas")
    assert not w.model.modified

    class Names:
        def __init__(self, terms, _parent):
            assert terms == []

        exec = staticmethod(lambda: True)
        terms = staticmethod(lambda: ["Úrsula"])

    w.settings.glossary = ["Macondo"]
    monkeypatch.setattr(mw, "GlossaryDialog", Names)
    w.edit_glossary()
    assert w.model.modified and w._glossary() == ["Macondo", "Úrsula"]
    assert w._save_to(tmp_path / "a.dictador") and w.settings.glossary == ["Macondo"]
    assert storage.load(tmp_path / "a.dictador")[1:] == ("notas", ["Úrsula"])


def test_last_words_stay_in_their_document(app, make, answers):
    w = make(mode="ninguno")
    w.start_dictation()
    wait(app, lambda: w.model.paragraphs)
    answers.append("No guardar")
    w.file_new()
    end = time.monotonic() + 0.5
    while time.monotonic() < end:
        app.processEvents()
    assert w.model.paragraphs == [] and not w.engine.running


# -- lo que se corrige después de guardar -----------------------------------------------------------------------------


class SlowCorrector:
    model = "lento"

    def __init__(self):
        import threading

        self.go = threading.Event()

    def list_models(self):
        return [self.model]

    def complete(self, _messages, _tokens):
        self.go.wait(10)
        return "Nadie esperaba."


def test_late_corrections_reach_the_saved_document(app, make, tmp_path):
    w = make()
    slow = SlowCorrector()
    w.corrector.set_client(slow)
    p = dictate(w, "nadie esperava")
    path = tmp_path / "a.txt"
    assert w._save_to(path) and path.read_text("utf-8") == "nadie esperava\n"
    slow.go.set()
    wait(app, lambda: p.status == "corrected")
    assert path.read_text("utf-8") == "Nadie esperaba.\n" and not w.model.modified


def test_corrections_go_on_when_the_document_is_opened_again(app, make, tmp_path, answers):
    w = make()
    slow = SlowCorrector()
    w.corrector.set_client(slow)
    dictate(w, "nadie esperava")
    path = tmp_path / "a.dictador"
    w._save_to(path)
    w.file_new()  # no pregunta: el documento recuerda lo que le falta
    assert w.path is None and answers.asked == []
    slow.go.set()
    w.open_file(path)
    p = w.model.paragraphs[0]
    wait(app, lambda: p.status == "corrected")
    assert not w.model.modified
    saved = storage.load(path)[0][0]
    assert (saved.raw, saved.text, saved.status) == ("nadie esperava", "Nadie esperaba.", "corrected")


def test_late_corrections_do_not_save_what_was_not_saved(app, make, tmp_path):
    w = make()
    slow = SlowCorrector()
    w.corrector.set_client(slow)
    p = dictate(w, "nadie esperava")
    path = tmp_path / "a.txt"
    w._save_to(path)
    dictate(w, "Más.", "ninguno")
    slow.go.set()
    wait(app, lambda: p.status == "corrected")
    assert path.read_text("utf-8") == "nadie esperava\n" and w.model.modified


@pytest.mark.parametrize("leave", ["close", "file_new"])
def test_leaving_waits_for_the_corrections(app, make, tmp_path, answers, leave):
    w = make()
    w.show()
    slow = SlowCorrector()
    w.corrector.set_client(slow)
    dictate(w, "nadie esperava")
    path = tmp_path / "a.txt"
    w._save_to(path)
    answers.append("Esperar")
    getattr(w, leave)()
    assert w.isVisible() and w.path == path and answers.asked == ["Aún se está corrigiendo"]
    slow.go.set()
    wait(app, lambda: not w.isVisible() if leave == "close" else w.path is None)
    assert path.read_text("utf-8") == "Nadie esperaba.\n" and answers.asked == ["Aún se está corrigiendo"]


# -- corrector --------------------------------------------------------------------------------------------------------


def test_without_corrector_nothing_is_corrected_nor_lost(app, make):
    w = make()
    p = dictate(w, "nadie esperava")
    wait(app, lambda: p.status == "corrected")
    fixed = p.text
    w.settings.corrector_enabled = False
    w.configure_llm()
    w.recorrect(p.id)
    w.recorrect_all()
    w.retry_failed()
    assert p.status == "corrected" and p.text == fixed  # no se tira la corrección que ya había
    q = dictate(w, "otra cosa")
    assert q.status == "closed" and q.text == "otra cosa"
    w.settings.corrector_enabled = True
    w.configure_llm()
    w.retry_failed()
    wait(app, lambda: q.status == "corrected")


class FakeServer:
    """Un llama-server de mentira que se puede matar."""

    made: list = []

    def __init__(self, exe, model, port, layers, ctx, log_path):
        import threading

        self.config, self.gpu_layers, self.alive, self.error = (exe, model, port, layers, ctx), layers, False, ""
        self.ready = threading.Event()
        self.base_url, self.model_name = "http://127.0.0.1:9/v1", "falso"
        FakeServer.made.append(self)

    def same_config(self, *config):
        return config == self.config

    def start(self):
        self.alive = True
        if FakeServer.broken_gpu and self.gpu_layers:
            self.alive, self.error = False, "se cerró al arrancar"
        self.ready.set()

    def stop(self):
        self.alive = False


@pytest.fixture
def managed(app, make, monkeypatch, tmp_path):
    from dictador.llm import client, managed
    from dictador.llm.client import LLMError

    FakeServer.made, FakeServer.broken_gpu = [], False

    class Client:
        def __init__(self, *_):
            self.server, self.model = FakeServer.made[-1], "falso"

        def list_models(self):
            return ["falso"]

        def complete(self, _messages, _tokens):
            if not self.server.alive:
                raise LLMError("sin conexión")
            return "Nadie esperaba."

    monkeypatch.setattr(managed, "ManagedServer", FakeServer)
    monkeypatch.setattr(client, "LLMClient", Client)
    (tmp_path / "x").write_bytes(b"x")

    def build(**settings):
        w = make(managed_server_path=str(tmp_path / "x"), managed_model_path=str(tmp_path / "x"), managed_enabled=True,
                 **settings)
        w.fake_llm = False
        w.configure_llm()
        return w

    return build


def test_dead_corrector_is_opened_again_and_the_paragraph_corrected(app, managed):
    w = managed()
    assert len(FakeServer.made) == 1
    FakeServer.made[0].alive = False
    p = dictate(w, "nadie esperava")
    wait(app, lambda: p.status == "corrected")
    assert len(FakeServer.made) == 2 and p.text == "Nadie esperaba." and w._revivals == 0


def test_corrector_that_keeps_dying_is_left_alone(app, managed, monkeypatch):
    w = managed()
    monkeypatch.setattr(FakeServer, "start", lambda self: self.ready.set())  # se cierra siempre
    FakeServer.made[0].alive = False
    p = dictate(w, "nadie esperava")
    wait(app, lambda: p.status == "rejected")
    assert len(FakeServer.made) == 1 + mw.MAX_REVIVALS and p.text == "nadie esperava"


def test_graphics_card_that_fails_falls_back_to_the_processor(app, managed):
    FakeServer.broken_gpu = True
    w = managed(managed_device="gpu")
    wait(app, lambda: len(FakeServer.made) == 2)
    assert [s.gpu_layers for s in FakeServer.made] == [99, 0]
    p = dictate(w, "nadie esperava")
    wait(app, lambda: p.status == "corrected")
    assert w.settings.managed_device == "gpu"  # el ajuste no se toca: solo esta sesión


# -- ya abierto -------------------------------------------------------------------------------------------------------


def test_opening_again_brings_the_window_and_the_document(app, make, tmp_path):
    path = tmp_path / "a.txt"
    path.write_text("Hola.", "utf-8")
    w = make()
    w.showMinimized()
    w.activate(str(path))
    assert not w.isMinimized() and w.path == path
    w.activate()
    assert w.path == path
