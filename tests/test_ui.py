"""Interfaz sencilla: ventana, componentes animados y asistente de la primera vez (sin pantalla)."""

import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from dictador.config import Settings
from dictador.doc.model import Paragraph


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app):
    from dictador.ui.main_window import MainWindow

    w = MainWindow(Settings(onboarding_done=True), fake_asr=True, fake_llm=True)
    yield w
    w.model.set_modified(False)
    w.close()


def pump(app, seconds=0.3):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)


def test_mode_buttons_change_mode(window):
    window.set_mode("poesia")
    assert window.model.mode == "poesia"
    assert window.mode_control.current() == "poesia"
    assert window.settings.mode == "poesia"


def test_font_size_steps(window):
    window.settings.font_size = 18
    window.change_font(+1)
    assert window.settings.font_size == 20
    window.change_font(-1)
    window.change_font(-1)
    assert window.settings.font_size == 16
    assert window.editor.document().defaultFont().pointSize() == 16


def test_dictation_button_states(app, window):
    mic = window.canvas.mic
    assert mic.state == "idle"
    window.toggle_dictation()
    pump(app, 0.5)
    assert mic.state == "listening"
    window.toggle_dictation()
    pump(app, 0.5)
    assert mic.state == "idle"


def test_printable_document_has_clean_text(window):
    window.model.load([Paragraph(raw="Título", style="title", status="closed"), Paragraph(raw="Uno <dos>\ntres", status="closed")])
    window.editor.set_partial("esto no se imprime")
    text = window.printable_document().toPlainText()
    assert "Título" in text and "Uno <dos>" in text and "tres" in text
    assert "esto no se imprime" not in text


def test_more_menu_lists_advanced_options(window):
    panel = window.more_menu()
    texts = panel.texts()
    assert "Ajustes" in texts and "Ayuda" in texts and "Salir" in texts
    assert "Marcar lo que se ha corregido" in texts
    assert "Reintentar los párrafos sin corregir" not in texts  # solo aparece si hay alguno
    panel.close()


def test_corrected_paragraph_flashes(app, window):
    m = window.model
    p = m.append_sentence("nadie esperava", "prosa")
    m.close_paragraph(correct=True)
    deadline = time.monotonic() + 10
    while p.status != "corrected" and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)
    assert p.status == "corrected"
    pump(app, 0.1)
    assert window.editor.extraSelections()  # el destello verde está en marcha


def test_onboarding_walkthrough(app, window):
    from dictador.ui.onboarding import Onboarding

    wizard = Onboarding(window)
    assert wizard.forward.text() == "Empezar"
    wizard.next()  # si se quiere el corrector: sí, de serie
    assert wizard.current().yes.isChecked() and not wizard.current().no.isChecked()
    wizard.next()  # descarga: con --fake-asr no hay nada que bajar
    pump(app, 0.2)
    assert wizard.current().can_continue()
    wizard.next()  # prueba del micrófono
    assert window.suppress_dictation
    wizard.current().toggle()
    pump(app, 2.0)
    assert "El micrófono funciona" in wizard.current().feedback.text()
    assert window.model.paragraphs == []  # la prueba no escribe en el documento
    wizard.next()
    assert not window.suppress_dictation and not window.engine.running
    wizard.next()
    assert wizard.forward.text() == "Empezar a escribir"
    wizard.next()
    assert window.settings.onboarding_done
    assert window.settings.managed_enabled and window.settings.managed_device == "cpu"


def test_onboarding_without_the_corrector(app, window):
    from dictador.models.download import LLM_PACKS, VOICE_PACKS
    from dictador.ui.onboarding import Onboarding

    wizard = Onboarding(window)
    wizard.next()
    wizard.current().no.click()
    assert not window.settings.corrector_enabled
    assert wizard.download.packs() == list(VOICE_PACKS)
    wizard.current().yes.click()
    assert wizard.download.packs() == [*VOICE_PACKS, *LLM_PACKS]
    wizard.current().no.click()
    wizard.next()
    pump(app, 0.2)
    wizard.next()
    wizard.next()
    assert "se corrigen solas" not in wizard.current().last_step.text()
    wizard.next()
    wizard.next()
    assert window.settings.onboarding_done
    assert not window.settings.managed_enabled and not window.corrector.configured
    assert [o[0] for o in window.mode_control._options] == ["prosa", "poesia"]
    texts = window.more_menu().texts()
    assert "Nombres y palabras especiales…" not in texts and "Ajustes" in texts
    assert window._llm_text() == "Corrector: desactivado"


@pytest.fixture
def downloads(monkeypatch, window):
    """El asistente con descargas de mentira: `have` son los paquetes que hay y `error`, los que fallan."""
    import dictador.models.download as download

    class Fake:
        have, error, asked = set(), {}, []

    def download_packs(packs, _folder, progress, cancel):
        Fake.asked.append([p.key for p in packs])
        for p in packs:
            if p.key in Fake.error:
                raise download.DownloadError(Fake.error[p.key])
            Fake.have.add(p.key)
            progress(1, 1, "")

    Fake.have, Fake.error, Fake.asked = set(), {}, []
    monkeypatch.setattr(download, "download_packs", download_packs)
    monkeypatch.setattr(download, "pack_present", lambda _folder, p: p.key in Fake.have)
    window.fake_asr = False
    monkeypatch.setattr(window.engine, "preload", lambda: None)
    yield Fake
    window.fake_asr = True


def test_wizard_can_finish_when_the_corrector_does_not_download(app, window, downloads):
    from dictador.ui.onboarding import Onboarding

    downloads.error["llama.cpp"] = "Se ha cortado la conexión con github.com."
    window.settings.onboarding_done = False
    wizard = Onboarding(window)
    wizard.next()
    wizard.next()
    page = wizard.current()
    pump(app, 0.3)
    assert "github.com" in page.detail.text() and not page.can_continue()
    assert not page.retry.isHidden() and not page.without.isHidden()
    page.without.click()
    pump(app, 0.1)
    assert page.can_continue() and not window.settings.corrector_enabled
    wizard.reject()  # cerrarlo con todo descargado no obliga a repetirlo
    assert window.settings.onboarding_done


def test_wizard_needs_the_voice(app, window, downloads):
    from dictador.ui.onboarding import Onboarding

    downloads.error["parakeet"] = "No queda sitio en el disco."
    window.settings.onboarding_done = False
    wizard = Onboarding(window)
    wizard.next()
    wizard.next()
    page = wizard.current()
    pump(app, 0.3)
    assert page.detail.text() == "No queda sitio en el disco."
    assert page.without.isHidden() and not page.retry.isHidden()
    downloads.error.clear()
    page.retry.click()
    pump(app, 0.3)
    assert page.can_continue() and window.settings.corrector_enabled
    # Volver atrás y cambiar de idea vuelve a mirar qué falta.
    wizard.previous()
    wizard.current().no.click()
    wizard.next()
    pump(app, 0.2)
    assert page.can_continue() and page.packs() == page._packs and len(page._packs) == 2
    wizard.reject()


def test_wizard_fits_in_a_small_screen(window, monkeypatch):
    from PySide6.QtCore import QSize

    import dictador.ui.onboarding as onboarding

    monkeypatch.setattr(onboarding, "fit", lambda _w, w, h: QSize(w, min(h, 600)))
    wizard = onboarding.Onboarding(window)
    assert wizard.height() == 600
    assert all(page.minimumSizeHint().height() <= 540 for page in wizard.pages), [
        p.minimumSizeHint().height() for p in wizard.pages]


def test_intro_only_has_two_pages(window):
    from dictador.ui.onboarding import Onboarding

    window.settings.onboarding_done = False
    wizard = Onboarding(window, intro_only=True)
    assert len(wizard.pages) == 2
    wizard.next()
    wizard.next()
    assert not window.settings.onboarding_done  # repasar la explicación no cuenta como instalación


def test_segmented_and_dialog_widgets(app):
    from dictador.ui.widgets import FriendlyDialog, SegmentedControl

    seg = SegmentedControl([("a", "Uno", ""), ("b", "Dos", "")])
    got = []
    seg.changed.connect(got.append)
    seg.show()
    seg.set_current("b", animate=False)
    assert seg.current() == "b"
    dialog = FriendlyDialog(None, "Título", "Texto", ["Sí", "No"])
    dialog._pick(1)
    assert dialog._choice == 1


def test_custom_prompt_reaches_the_corrector(window):
    jobs = []
    window.corrector.enqueue = jobs.append
    window.settings.custom_prompts = {"es/prosa": "Instrucciones propias."}
    p = window.model.append_sentence("hola", "prosa")
    window.model.close_paragraph(correct=True)
    assert jobs and jobs[0].pid == p.id and jobs[0].prompt == "Instrucciones propias."


def test_stop_closes_paragraph_and_corrects_it(app, window):
    window.toggle_dictation()
    deadline = time.monotonic() + 10
    while not window.model.paragraphs and time.monotonic() < deadline:
        pump(app, 0.05)
    assert window.model.paragraphs and window.model.paragraphs[-1].status == "dictating"
    window.toggle_dictation()  # «Parar», a mitad de párrafo
    deadline = time.monotonic() + 10
    while window.model.paragraphs[-1].status != "corrected" and time.monotonic() < deadline:
        pump(app, 0.05)
    assert window.model.paragraphs[-1].status == "corrected"


def test_no_drag_and_drop_inside_the_page(window):
    assert not window.editor.acceptDrops() and not window.editor.viewport().acceptDrops()


def _release_key(app, window, autorepeat=False):
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent

    app.sendEvent(window, QKeyEvent(QEvent.Type.KeyRelease, Qt.Key.Key_F9, Qt.KeyboardModifier.NoModifier, "",
                                    autorepeat))


def test_tap_toggles_and_hold_stops_on_release(app, window, monkeypatch):
    import dictador.ui.main_window as mw

    mic = window.canvas.mic
    # Toque corto en el botón: empieza; otro toque: para.
    mic.pressed.emit()
    mic.released.emit()
    pump(app, 0.5)
    assert window.engine.running
    mic.pressed.emit()
    mic.released.emit()
    assert not window.engine.running
    pump(app, 0.3)

    # Toque corto en F9: igual.
    window.act_dictate.trigger()
    _release_key(app, window)
    pump(app, 0.5)
    assert window.engine.running
    window.act_dictate.trigger()
    _release_key(app, window)
    assert not window.engine.running
    pump(app, 0.3)

    # Mantener F9: al soltar, para (tras un momento para la última palabra).
    monkeypatch.setattr(mw, "HOLD_MS", {"key": 50, "button": 50})
    window.act_dictate.trigger()
    pump(app, 0.1)
    _release_key(app, window, autorepeat=True)  # la repetición automática de la tecla no es soltarla
    pump(app, 0.5)
    assert window.engine.running
    _release_key(app, window)
    assert window.engine.running
    pump(app, 0.6)
    assert not window.engine.running

    # Mantener el botón: igual.
    mic.pressed.emit()
    pump(app, 0.1)
    mic.released.emit()
    pump(app, 0.6)
    assert not window.engine.running


def test_dictate_key_can_be_changed(app, window):
    from PySide6.QtGui import QKeySequence

    assert "F9" in window.canvas.mic.toolTip()
    window.settings.dictate_key = "Ctrl+D"
    window.apply_dictate_key()
    assert window.act_dictate.shortcut() == QKeySequence("Ctrl+D")
    assert "Ctrl+D" in window.canvas.mic.toolTip()
    from dictador.ui.onboarding import Onboarding

    howto = Onboarding(window, intro_only=True).pages[0]
    assert any("Ctrl+D" in label.text() for label in howto.findChildren(type(howto.title)))


def test_dictate_key_rules(app, window):
    from PySide6.QtGui import QKeySequence

    from dictador.ui.settings import key_problem

    taken = window.taken_shortcuts()
    assert key_problem(QKeySequence("F8"), taken) == ""
    assert key_problem(QKeySequence("Ctrl+D"), taken) == ""
    assert "escribe" in key_problem(QKeySequence("A"), taken)
    assert "escribe" in key_problem(QKeySequence("Space"), taken)
    assert "Guardar" in key_problem(QKeySequence("Ctrl+S"), taken)
    assert "explicación" in key_problem(QKeySequence("F1"), taken)
