"""Ventana principal: una hoja blanca, un botón grande para hablar y lo mínimo alrededor."""

from __future__ import annotations

import html
import json
import logging
import re
import sys
import time
from pathlib import Path

from PySide6.QtCore import (
    QByteArray,
    QEventLoop,
    QIODevice,
    QMarginsF,
    QProcess,
    QPropertyAnimation,
    QRect,
    QSaveFile,
    QStandardPaths,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QKeySequence,
    QLinearGradient,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from dictador import commands
from dictador.i18n import N_, language, system_language, tr
from dictador.audio.files import EXTENSIONS as AUDIO_EXTENSIONS
from dictador.config import Settings, localdata_dir, recovery_dir
from dictador.doc import storage
from dictador.doc.model import DocumentModel
from dictador.engine import DictationEngine
from dictador.llm.queue import CorrectionJob, CorrectionQueue
from dictador.transcriber import FileTranscriber
from dictador.ui import style
from dictador.ui.dialogs import DiffDialog, GlossaryDialog
from dictador.ui.editor import DictationEditor
from dictador.ui.theme import apply_theme
from dictador.ui.widgets import IconButton, MenuPanel, MicButton, PillButton, SegmentedControl, Toast, ask, fit, tell

log = logging.getLogger(__name__)

SAVE_FILTER = N_("Documento de Dictador (*.dictador)")
OPEN_FILTER = N_("Documentos (*.dictador *.dictado *.txt *.md)")
# Extensión, icono, nombre en el menú y tipo en el diálogo de guardar.
EXPORT_FORMATS = (
    (".docx", style.ICON_DOCUMENT, "Word", N_("Documento de Word (*.docx)")),
    (".pdf", style.ICON_PDF, "PDF", N_("Documento PDF (*.pdf)")),
    (".txt", style.ICON_FONT, N_("Solo el texto"), N_("Documento de texto (*.txt)")),
    (".md", style.ICON_CODE, "Markdown", "Markdown (*.md)"),
)
FONT_SIZES = (14, 16, 18, 20, 22, 24, 28, 32)
MODE_OPTIONS = [
    ("prosa", N_("Texto"), N_("Texto normal: se corrigen solas las faltas y la puntuación.")),
    ("poesia", N_("Poesía"), N_("Cada pausa corta es un verso y cada pausa larga, una estrofa.")),
    ("notas", N_("Lista"), N_("Las enumeraciones («primero…, segundo…») se convierten en una lista.")),
    ("ninguno", N_("Sin corregir"), N_("Escribe exactamente lo que dice, sin corregir nada.")),
]
# Con el corrector apagado, los otros dos modos harían lo mismo que «Texto».
PLAIN_MODE_OPTIONS = [
    ("prosa", N_("Texto"), N_("Texto normal, tal como se oye.")),
    MODE_OPTIONS[1],
]
MAX_REVIVALS = 3  # veces seguidas que se vuelve a abrir el corrector si se cierra solo
PAGE_WIDTH = 900
# Mantener pulsado más que esto para que pare al soltar (más en el botón: un clic lento no es «mantener»).
HOLD_MS = {"key": 500, "button": 1000}
HOLD_TAIL_MS = 300  # al soltar tras mantener, lo que se sigue escuchando


def documents_dir() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation) or Path.home())


class _BottomFade(QWidget):
    """Degradado blanco al pie de la hoja, para que el texto pase con suavidad por detrás del botón."""

    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        g = QLinearGradient(0, 0, 0, self.height())
        clear = QColor(style.PAGE)
        clear.setAlpha(0)
        g.setColorAt(0.0, clear)
        g.setColorAt(0.55, style.PAGE)
        g.setColorAt(1.0, style.PAGE)
        p.fillRect(self.rect(), g)
        p.end()


class _Canvas(QWidget):
    """Fondo gris con la hoja blanca en el centro y, flotando sobre ella, el botón de hablar y los avisos."""

    def __init__(self, editor: DictationEditor, parent: QWidget):
        super().__init__(parent)
        self.editor = editor
        editor.setParent(self)
        editor.setFrameShape(DictationEditor.Shape.NoFrame)
        editor.setObjectName("page")
        editor.set_page_margins(72, 56, 72, 190)
        editor.setPlaceholderText("")  # la línea de estado de abajo ya explica qué hacer
        self.fade = _BottomFade(self)

        self.status = QLabel(self)
        self.status.setObjectName("status")
        self.status.setFont(style.ui_font(14))
        self.status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._status_fx = QGraphicsOpacityEffect(self.status)
        self.status.setGraphicsEffect(self._status_fx)
        self._status_anim = QPropertyAnimation(self._status_fx, b"opacity", self, duration=160)
        self._next_status = ""
        self._status_anim.finished.connect(self._status_swap)

        self.mic = MicButton(self)
        self.paragraph = PillButton(style.ICON_ENTER, tr("Nuevo párrafo"), self)
        self.paragraph.setToolTip(tr("Termina el párrafo y empieza otro (también puede decir «punto y aparte»)  (Ctrl+Intro)"))
        self.toast = Toast(self)

    def page_rect(self) -> QRect:
        w = min(PAGE_WIDTH, self.width() - 40)
        return QRect((self.width() - w) // 2, 22, w, self.height() - 22)

    def resizeEvent(self, event) -> None:
        page = self.page_rect()
        self.editor.setGeometry(page)
        self.fade.setGeometry(page.left(), page.bottom() - 150, page.width() - 14, 151)
        mic = self.mic.sizeHint()
        mx = (self.width() - mic.width()) // 2
        my = self.height() - mic.height() - 20
        self.mic.setGeometry(mx, my, mic.width(), mic.height())
        self.status.setGeometry(page.left(), my - 34, page.width(), 30)
        ph = self.paragraph.sizeHint()
        self.paragraph.setGeometry(mx + mic.width() - 6, my + (mic.height() - ph.height()) // 2, ph.width(), ph.height())
        self.toast.reposition()
        super().resizeEvent(event)

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), style.BACKGROUND)
        page = self.page_rect()
        # Sombra suave de la hoja.
        for i, alpha in enumerate((10, 8, 6, 4, 2)):
            shadow = QColor(0, 0, 0, alpha)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(shadow)
            g = i + 1
            p.drawRoundedRect(page.adjusted(-g, -g + 2, g, g + 2), 6 + g, 6 + g)
        p.setBrush(style.PAGE)
        p.drawRoundedRect(page, 6, 6)
        p.end()

    # -- texto de estado con transición -----------------------------------------------------------------------------

    def set_status(self, text: str) -> None:
        if text == self._next_status:
            return
        self._next_status = text
        self._status_anim.stop()
        self._status_anim.setStartValue(self._status_fx.opacity())
        self._status_anim.setEndValue(0.0)
        self._status_anim.start()

    def update_status(self, text: str) -> None:
        """Cambia el texto sin transición (un porcentaje que avanza no debe parpadear)."""
        if not self._next_status:
            self.set_status(text)
            return
        self._next_status = text
        if self._status_anim.endValue() != 0.0 or self._status_anim.state() != QPropertyAnimation.State.Running:
            self.status.setText(text)

    def _status_swap(self) -> None:
        if self._status_anim.endValue() == 0.0:
            self.status.setText(self._next_status)
            self._status_anim.setStartValue(0.0)
            self._status_anim.setEndValue(1.0)
            self._status_anim.start()


class _Header(QWidget):
    """Barra de arriba con los botones de archivo, el modo y el tamaño de letra."""

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.fillRect(self.rect(), style.SURFACE)
        p.fillRect(0, self.height() - 1, self.width(), 1, style.BORDER)
        p.end()


class MainWindow(QMainWindow):
    closed = Signal()  # se ha cerrado de verdad (no se ha cancelado al preguntar)

    def __init__(self, settings: Settings, fake_asr: bool = False, fake_llm: bool = False):
        super().__init__()
        self.settings = settings
        self.fake_asr = fake_asr
        self.fake_llm = fake_llm
        self.path: Path | None = None
        self.server = None  # llama-server propio (corrector integrado)
        self.suppress_dictation = False  # el asistente prueba el micrófono sin escribir en el documento
        self._llm_state = ("sin-configurar", "")
        self._sent_to: dict[str, object] = {}  # párrafo → llama-server al que se mandó a corregir
        self._revivals = 0
        self._gpu_failed = False  # la tarjeta gráfica no ha podido con el corrector: en esta sesión, el procesador
        self._on_leave = None
        self._when_corrected = None  # lo que se hará cuando no quede nada por corregir (cerrar, abrir otro…)

        self.model = DocumentModel(self)
        self.model.mode = settings.mode
        self.editor = DictationEditor(self.model, self)
        self.editor.highlight_changes = settings.highlight_changes
        self.editor.show_marks = settings.highlight_changes
        self.editor.italic = settings.document_italic
        self.editor.set_text_font(style.DOCUMENT_FONT, settings.font_size)

        self.engine = DictationEngine(settings, fake_asr=fake_asr, parent=self)
        self.engine.sentence.connect(self.on_sentence)
        self.engine.paragraph_break.connect(self.on_paragraph_break)
        self.engine.level.connect(self._on_level)
        self.engine.state.connect(self._on_engine_state)
        self.engine.error.connect(self._on_engine_error)
        self.engine.partial.connect(self._on_partial)
        self.engine.speaking.connect(self._on_speaking)
        self.engine.recording_saved.connect(
            lambda path: self.notify(tr("Audio de diagnóstico guardado en {path}", path=path)))

        self.transcriber = FileTranscriber(settings, self.engine.ensure_asr, fake=fake_asr, parent=self)
        self.transcriber.file_started.connect(self._on_file_started)
        self.transcriber.sentence.connect(self._on_file_sentence)
        self.transcriber.paragraph_break.connect(self._on_file_break)
        self.transcriber.progress.connect(self._on_file_progress)
        self.transcriber.finished.connect(self._on_file_finished)
        self._file_job = 0  # trabajo de transcripción en marcha (0: ninguno)
        self._file_count = 0
        self._file_name = ""
        self._file_percent = 0

        self.corrector = CorrectionQueue(self)
        self.corrector.started.connect(self._on_correction_started)
        self.corrector.finished.connect(self._on_correction_finished)
        self.corrector.status.connect(self._on_llm_status)
        self.model.paragraph_closed.connect(self._on_paragraph_closed)
        self.editor.show_diff.connect(self.show_diff)
        self.editor.revert.connect(self.model.revert)
        self.editor.recorrect.connect(self.recorrect)

        self._build_actions()
        self.canvas = _Canvas(self.editor, self)
        self._press_at: tuple[str, float] | None = None  # quién empezó a dictar al pulsar, y cuándo
        self.canvas.mic.pressed.connect(lambda: self._press("button"))
        self.canvas.mic.released.connect(lambda: self._release("button"))
        self.canvas.paragraph.clicked.connect(self.new_paragraph)
        root = QWidget(self)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        layout.addWidget(self.canvas, 1)
        self.setCentralWidget(root)
        QApplication.instance().installEventFilter(self)  # soltar la tecla tras mantenerla, esté donde esté el foco
        self.apply_dictate_key()
        self._refresh_status()

        self.model.modified_changed.connect(lambda _m: self._update_title())
        self.model.reset.connect(self._refresh_status)
        self.model.paragraph_added.connect(lambda *_: self._refresh_status())
        self._update_title()

        self._autosave = QTimer(self)
        self._autosave.timeout.connect(self.autosave)
        self._autosave.start(max(10, settings.autosave_s) * 1000)

        self._place()
        self.configure_llm()

    # -- construcción ---------------------------------------------------------------------------------------------

    def _place(self) -> None:
        """Donde y como estaba al cerrarla la última vez; la primera, en el centro. Qt se encarga de que no aparezca
        fuera si ya no está esa pantalla."""
        self.setMinimumSize(fit(self, 860, 600))
        saved = QByteArray.fromBase64(self.settings.window_geometry.encode("ascii", "ignore"))
        if not saved.isEmpty() and self.restoreGeometry(saved):
            return
        self.resize(fit(self, 1180, 860))
        frame = self.frameGeometry()
        frame.moveCenter(self.screen().availableGeometry().center())
        self.move(frame.topLeft())

    def _action(self, text: str, slot, shortcut=None, checkable=False) -> QAction:
        act = QAction(text, self)
        if shortcut:
            act.setShortcut(QKeySequence(shortcut))
            act.setShortcutContext(Qt.ShortcutContext.ApplicationShortcut)
        act.setCheckable(checkable)
        act.triggered.connect(slot)
        self.addAction(act)  # los atajos funcionan aunque la acción no esté en ningún menú visible
        return act

    def _build_actions(self) -> None:
        self.act_dictate = self._action(tr("Empezar o parar de hablar"), lambda: self._press("key"))
        self.act_dictate.setAutoRepeat(False)  # mantener la tecla no debe arrancar y parar sin fin
        self.act_paragraph = self._action(tr("Nuevo párrafo"), self.new_paragraph, "Ctrl+Return")
        self.act_new = self._action(tr("Documento nuevo"), self.file_new, QKeySequence.StandardKey.New)
        self.act_open = self._action(tr("Abrir…"), self.file_open, QKeySequence.StandardKey.Open)
        self.act_save = self._action(tr("Guardar"), self.file_save, QKeySequence.StandardKey.Save)
        self.act_save_as = self._action(tr("Guardar con otro nombre…"), self.file_save_as, "Ctrl+Shift+S")
        self.act_export = self._action(tr("Exportar a otro formato…"), self.show_export_menu, "Ctrl+E")
        self.act_print = self._action(tr("Imprimir…"), self.file_print, QKeySequence.StandardKey.Print)
        self.act_transcribe = self._action(tr("Transcribir archivos de audio…"), self.file_transcribe, "Ctrl+T")
        self.act_bigger = self._action(tr("Letra más grande"), lambda: self.change_font(+1), "Ctrl++")
        self.act_smaller = self._action(tr("Letra más pequeña"), lambda: self.change_font(-1), "Ctrl+-")
        self.act_settings = self._action(tr("Ajustes…"), self.open_settings, "Ctrl+,")
        self.act_glossary = self._action(tr("Nombres y palabras especiales…"), self.edit_glossary)
        self.act_correct_all = self._action(tr("Volver a corregir todo el documento"), self.recorrect_all)
        self.act_retry = self._action(tr("Reintentar los párrafos sin corregir"), self.retry_failed)
        self.act_help = self._action(tr("Ver la explicación otra vez"), lambda: self.run_onboarding(intro_only=True), "F1")
        self.act_quit = self._action(tr("Salir"), self.close, "Ctrl+Q")

    def _build_header(self) -> QWidget:
        header = _Header(self)
        row = QHBoxLayout(header)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(2)
        for icon, text, act in (
            (style.ICON_NEW, tr("Nuevo"), self.act_new),
            (style.ICON_OPEN, tr("Abrir"), self.act_open),
            (style.ICON_SAVE, tr("Guardar"), self.act_save),
            (style.ICON_EXPORT, tr("Exportar"), self.act_export),
            (style.ICON_PRINT, tr("Imprimir"), self.act_print),
        ):
            b = IconButton(icon, text, act.text().rstrip("…") + f"  ({act.shortcut().toString(QKeySequence.SequenceFormat.NativeText)})")
            b.clicked.connect(act.trigger)
            row.addWidget(b)
            if act is self.act_export:
                self.export_button = b
        row.addStretch(1)
        self.mode_control = SegmentedControl(self._mode_options(), header)
        self.mode_control.set_current(self.model.mode, animate=False)
        self.mode_control.changed.connect(self.set_mode)
        row.addWidget(self.mode_control, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)
        for size, text, act in ((12, tr("Letra −"), self.act_smaller), (19, tr("Letra +"), self.act_bigger)):
            b = IconButton("A", text, act.text(), glyph_font=style.display_font(size))
            b.clicked.connect(act.trigger)
            row.addWidget(b)
        self.more_button = IconButton(style.ICON_MORE, tr("Más"), tr("Más opciones"))
        self.more_button.clicked.connect(self._show_more_menu)
        row.addWidget(self.more_button)
        return header

    def _mode_options(self) -> list[tuple[str, str, str]]:
        options = MODE_OPTIONS if self.settings.corrector_enabled else PLAIN_MODE_OPTIONS
        return [(k, tr(t), tr(h)) for k, t, h in options]

    def more_menu(self) -> MenuPanel:
        """El panel de «Más»: pocas opciones, grandes y agrupadas."""
        panel = MenuPanel(self)
        recent = [f for f in self.settings.recent_files if Path(f).exists() and (not self.path or Path(f) != self.path)]
        if recent:
            panel.add_section(tr("Abrir de nuevo"))
            for f in recent[:4]:
                name = Path(f).stem if storage.keeps_everything(f) else Path(f).name
                panel.add_row(style.ICON_RECENT, name, lambda f=f: self.open_file(Path(f)))
        panel.add_section(tr("Documento"))
        panel.add_row(style.ICON_SAVE_AS, tr("Guardar con otro nombre…"), self.act_save_as.trigger)
        panel.add_row(style.ICON_AUDIO, tr("Transcribir archivos de audio…"), self.act_transcribe.trigger)
        if self.settings.corrector_enabled:
            panel.add_section(tr("Corrección"))
            panel.add_row(style.ICON_BOOK, tr("Nombres y palabras especiales…"), self.act_glossary.trigger)
            panel.add_row(style.ICON_HIGHLIGHT, tr("Marcar lo que se ha corregido"), self._toggle_highlight,
                          toggle=self.settings.highlight_changes)
            if any(self._can_retry(p) for p in self.model.paragraphs):
                panel.add_row(style.ICON_WARNING, tr("Reintentar los párrafos sin corregir"), self.act_retry.trigger)
            panel.add_row(style.ICON_REFRESH, tr("Volver a corregir todo"), self.act_correct_all.trigger)
        panel.add_tiles([
            (style.ICON_HELP, tr("Ayuda"), self.act_help.trigger),
            (style.ICON_SETTINGS, tr("Ajustes"), self.act_settings.trigger),
            (style.ICON_QUIT, tr("Salir"), self.act_quit.trigger),
        ])
        panel.add_note(self._llm_text())
        return panel

    def export_menu(self) -> MenuPanel:
        panel = MenuPanel(self)
        panel.add_section(tr("Exportar como"))
        for suffix, icon, name, _filter in EXPORT_FORMATS:
            panel.add_row(icon, tr(name), lambda suffix=suffix: self.file_export(suffix), hint=suffix)
        return panel

    def show_export_menu(self) -> None:
        self.export_menu().popup_under(self.export_button, width=340, left=True)

    def _show_more_menu(self) -> None:
        self.more_menu().popup_under(self.more_button)

    # -- avisos ---------------------------------------------------------------------------------------------------

    def notify(self, text: str, ms: int = 2600) -> None:
        self.canvas.toast.show_message(text, ms)

    def _refresh_status(self) -> None:
        state = self.canvas.mic.state
        if self._file_job:
            self.canvas.update_status(
                tr("Transcribiendo «{name}»… {percent} %", name=self._file_name, percent=self._file_percent))
            return
        if state == "loading":
            text = tr("Preparando el micrófono…")
        elif state == "listening":
            text = tr("Le escucho. Hable con normalidad.")
        elif not any(p.text.strip() for p in self.model.paragraphs):
            text = tr("Pulse el botón y empiece a hablar")
        else:
            text = ""
        self.canvas.set_status(text)

    # -- dictado --------------------------------------------------------------------------------------------------

    def toggle_dictation(self) -> None:
        if self.engine.running:
            self.stop_dictation()
        else:
            self.start_dictation()

    def start_dictation(self) -> None:
        if self.engine.running or self._file_job or not self.ensure_models():
            return
        self._when_corrected = None  # si se había quedado esperando para cerrar, ya no
        self.engine.set_mode(self.model.mode)
        self.engine.start()
        self.canvas.mic.set_state("loading")
        self._refresh_status()

    def stop_dictation(self) -> None:
        if not self.engine.running:
            return
        self.engine.stop()
        self.canvas.mic.set_state("idle")
        self._refresh_status()

    def settle_dictation(self) -> None:
        """Para de dictar y espera a que llegue lo último que se ha dicho: si no, acabaría en el documento siguiente."""
        self.stop_dictation()
        skip_input = QEventLoop.ProcessEventsFlag.ExcludeUserInputEvents
        deadline = time.monotonic() + 8
        while self.engine.busy and time.monotonic() < deadline:
            QApplication.processEvents(skip_input, 30)
            time.sleep(0.01)
        QApplication.processEvents(skip_input)

    # -- botón y tecla: un toque empieza y otro para; si se mantiene pulsado, para al soltar -------------------------

    def dictate_key_text(self) -> str:
        return self.act_dictate.shortcut().toString(QKeySequence.SequenceFormat.NativeText) or "F9"

    def apply_dictate_key(self) -> None:
        key = QKeySequence(self.settings.dictate_key)
        if key.isEmpty():
            key = QKeySequence("F9")
        self.act_dictate.setShortcut(key)
        self._dictate_qt_key = key[0].key()
        self.canvas.mic.setToolTip(
            tr("Empezar o parar de hablar  ({key})\nSi lo mantiene pulsado, para al soltarlo.", key=self.dictate_key_text())
        )

    def taken_shortcuts(self) -> dict[str, str]:
        """Atajos que ya usa el programa (texto → acción), para no repetirlos al elegir la tecla de hablar."""
        out = {}
        for act in self.actions():
            if act is not self.act_dictate and not act.shortcut().isEmpty():
                out[act.shortcut().toString(QKeySequence.SequenceFormat.PortableText)] = act.text().rstrip("…")
        return out

    def _press(self, source: str) -> None:
        """`source`: "button" o "key" (la tecla de hablar)."""
        if self._file_job:  # mientras se transcribe un archivo, «Parar» es dejar de transcribirlo
            self._press_at = None
            self.transcriber.cancel()
            return
        if self.engine.running:
            self._press_at = None
            self.stop_dictation()
            return
        self.start_dictation()
        self._press_at = (source, time.monotonic()) if self.engine.running else None

    def _release(self, source: str) -> None:
        if self._press_at is None or self._press_at[0] != source:
            return
        held_ms = (time.monotonic() - self._press_at[1]) * 1000
        self._press_at = None
        if held_ms >= HOLD_MS[source]:
            # Se mantuvo pulsado: para al soltar, con un momento más de micrófono para la última palabra.
            QTimer.singleShot(HOLD_TAIL_MS, lambda: self._press_at is None and self.stop_dictation())

    def eventFilter(self, obj, event) -> bool:
        if (event.type() == event.Type.KeyRelease and event.key() == self._dictate_qt_key
                and not event.isAutoRepeat()):
            self._release("key")
        return super().eventFilter(obj, event)

    def ensure_models(self) -> bool:
        """Sin los modelos de voz no se puede dictar: se abre el asistente para descargarlos."""
        if self.fake_asr:
            return True
        from dictador.engine import models_present

        if models_present(self.settings.models_path()):
            return True
        self.run_onboarding()
        return models_present(self.settings.models_path())

    def run_onboarding(self, intro_only: bool = False) -> None:
        from dictador.ui.onboarding import Onboarding

        Onboarding(self, intro_only=intro_only).exec()

    def new_paragraph(self) -> None:
        if self.engine.running:
            self.engine.request_paragraph_break()
        else:
            self.model.close_paragraph(correct=True)
        self.notify(tr("Párrafo nuevo"))

    def set_mode(self, mode: str) -> None:
        self.model.mode = mode
        self.engine.set_mode(mode)
        self.settings.mode = mode
        current = self.model.current()
        if current is not None:
            current.mode = mode
        self.mode_control.set_current(mode)
        hint = next((h for k, _t, h in self._mode_options() if k == mode), "")
        if hint:
            self.notify(hint, 3500)

    def on_sentence(self, text: str) -> None:
        if self.suppress_dictation:
            return
        actions = commands.parse(text, language()) if self.settings.voice_commands else [commands.Text(text)]
        for action in actions:
            if isinstance(action, commands.Text):
                mode = self.model.mode
                # En poesía cada frase es un verso; si llegan dos versos juntos, se separan por su puntuación.
                for piece in commands.split_verses(action.text) if mode == "poesia" else [action.text]:
                    self.model.append_sentence(piece, mode)
            elif isinstance(action, commands.NewParagraph):
                self.model.close_paragraph(correct=True)
                self.notify(tr("Párrafo nuevo"))
            elif isinstance(action, commands.DeleteLastSentence):
                done = self.model.delete_last_sentence()
                self.notify(tr("He borrado la última frase") if done else tr("No hay ninguna frase que borrar"))
            elif isinstance(action, commands.Title):
                self.model.add_title(action.text)
                self.notify(tr("Título añadido"))
        self._refresh_status()

    def on_paragraph_break(self) -> None:
        if not self.suppress_dictation:
            self.model.close_paragraph(correct=True)

    def _on_partial(self, text: str) -> None:
        # Una vista previa que llegue tarde, con el dictado ya parado, no se muestra.
        if not self.suppress_dictation:
            self.editor.set_partial(text if self.engine.running else "")

    def _on_level(self, value: float) -> None:
        self.canvas.mic.set_level(value)

    def _on_speaking(self, _speaking: bool) -> None:
        pass

    def _on_engine_state(self, state: str) -> None:
        mic = self.canvas.mic
        mic.set_state({"cargando": "loading", "escuchando": "listening", "parado": "idle"}[state])
        # Mientras se dicta, deshacer mezclaría el texto que llega con lo que escribe el usuario.
        self.editor.setUndoRedoEnabled(state == "parado")
        self.editor.set_following(state == "escuchando")
        if state == "parado":
            self.editor.set_partial("")
        self._refresh_status()

    def _on_engine_error(self, message: str) -> None:
        low = message.lower()
        if "micr" in low or "portaudio" in low or "device" in low or "dispositivo" in low:
            title, text = tr("No oigo el micrófono"), tr("Compruebe que el micrófono está conectado y vuelva a pulsar el botón.")
        elif "transcri" in low:
            self.notify(tr("No he entendido un trozo; siga hablando."))
            return
        else:
            title, text = tr("No he podido empezar a escuchar"), tr("Vuelva a intentarlo. Si sigue pasando, reinicie el programa.")
        if not self.engine.running:
            tell(self, title, text + "\n\n" + tr("(Detalle: {detail})", detail=message), warning=True)
        else:
            self.notify(title)

    # -- transcribir archivos ---------------------------------------------------------------------------------------

    def file_transcribe(self) -> None:
        """Elige uno o varios archivos de audio y los transcribe en un documento nuevo."""
        if self._file_job or self.engine.running:
            self.notify(tr("Pulse «Parar» antes de transcribir otro archivo."))
            return
        if not self.ensure_models() or not self.can_leave(self.file_transcribe):
            return
        patterns = " ".join(f"*{e}" for e in AUDIO_EXTENSIONS)
        names, _ = QFileDialog.getOpenFileNames(
            self, tr("Transcribir archivos de audio"), str(documents_dir()),
            tr("Audio y vídeo ({patterns})", patterns=patterns) + ";;" + tr("Todos los archivos (*)"),
        )
        if names:
            self.transcribe_files([Path(n) for n in names])

    def transcribe_files(self, files: list[Path]) -> None:
        self.path = None
        self.model.load([], mode=self.model.mode)
        self._update_title()
        self._file_count = len(files)
        self._file_name = files[0].name
        self._file_percent = 0
        self._file_job = self.transcriber.start(files, self.model.mode)
        self.canvas.mic.set_state("listening")
        self.editor.setUndoRedoEnabled(False)  # igual que al dictar
        self.editor.set_following(True)
        self._refresh_status()

    def _abandon_transcription(self) -> None:
        """El documento se va a sustituir por otro: lo que falte por llegar ya no vale."""
        if self._file_job:
            self.transcriber.cancel()
            self._end_transcription()

    def _end_transcription(self) -> None:
        self._file_job = 0
        self.canvas.mic.set_state("idle")
        self.editor.setUndoRedoEnabled(True)
        self.editor.set_following(False)
        self._refresh_status()

    def _on_file_started(self, job: int, path: str) -> None:
        if job == self._file_job:
            self._file_name = Path(path).name
            if self._file_count > 1:  # con varios, cada uno empieza con su nombre como título
                self.model.add_title(Path(path).stem)
            self._refresh_status()

    def _on_file_sentence(self, job: int, text: str) -> None:
        if job == self._file_job:
            self.on_sentence(text)

    def _on_file_break(self, job: int) -> None:
        if job == self._file_job:
            self.model.close_paragraph(correct=True)

    def _on_file_progress(self, job: int, percent: int) -> None:
        if job == self._file_job:
            self._file_percent = percent
            self._refresh_status()

    def _on_file_finished(self, job: int, errors: list, cancelled: bool) -> None:
        if job != self._file_job:
            return
        self._end_transcription()
        if errors:
            tell(self, tr("No se ha podido transcribir"), "\n\n".join(f"{name}: {why}" for name, why in errors),
                 warning=True)
        elif cancelled:
            self.notify(tr("Transcripción detenida"))
        elif not any(p.text.strip() and p.style != "title" for p in self.model.paragraphs):
            self.notify(tr("No he oído ninguna voz en la grabación"), 4000)
        else:
            self.notify(tr("Transcripción terminada"))

    # -- archivos -------------------------------------------------------------------------------------------------

    def _update_title(self) -> None:
        name = self.path.stem if self.path else tr("Documento nuevo")
        self.setWindowTitle(f"{'• ' if self.model.modified else ''}{name} — Dictador")

    def maybe_save(self) -> bool:
        if not self.model.modified or not any(p.text.strip() for p in self.model.paragraphs):
            return True
        choice = ask(
            self,
            tr("¿Quiere guardar lo que ha escrito?"),
            tr("Si no lo guarda, lo escrito desde la última vez que guardó se perderá."),
            [tr("Guardar"), tr("No guardar"), tr("Cancelar")],
            icon=style.ICON_SAVE,
        )
        if choice == 0:
            return self.file_save()
        return choice == 1

    # Lo que se ha guardado y aún se está corrigiendo se vuelve a guardar solo cuando termina. Un .dictador recuerda lo
    # que le falta y sigue al abrirlo otra vez; en un .txt no cabe, así que antes de dejarlo se ofrece esperar.

    def _correcting(self) -> bool:
        return self.corrector.configured and any(p.status in ("pending", "correcting") for p in self.model.paragraphs)

    def can_leave(self, then, closing: bool = False) -> bool:
        """Si se puede dejar este documento ahora. Si se elige esperar al corrector, `then` se hará al terminar."""
        self._when_corrected = None
        self.settle_dictation()
        if not self.maybe_save():
            return False
        if (self.path is None or self.model.modified or not storage.saves_in_place(self.path)
                or storage.keeps_everything(self.path) or not self._correcting()):
            return True
        choice = ask(
            self,
            tr("Aún se está corrigiendo"),
            tr("El documento está guardado, pero falta corregir lo último que ha dictado. Si espera un momento, se "
               "guardará ya corregido."),
            [tr("Esperar"), tr("Cerrar ya") if closing else tr("Seguir sin esperar"), tr("Cancelar")],
            icon=style.ICON_CHECK,
        )
        if choice == 0:
            if not self._correcting():  # ha terminado mientras se preguntaba
                return True
            self._when_corrected = then
            self.notify(tr("Terminando de corregir…"), 6000)
        return choice == 1

    def _check_corrected(self) -> None:
        if self._when_corrected is not None and not self._correcting():
            then, self._when_corrected = self._when_corrected, None
            QTimer.singleShot(0, then)

    def file_new(self) -> None:
        if not self.can_leave(self.file_new):
            return
        self._abandon_transcription()
        self.path = None
        self.model.load([], mode=self.model.mode)
        self._update_title()

    def file_open(self) -> None:
        if not self.can_leave(self.file_open):
            return
        start = str(self.path.parent) if self.path else str(documents_dir())
        name, _ = QFileDialog.getOpenFileName(self, tr("Abrir un documento"), start,
                                              tr(OPEN_FILTER) + ";;" + tr("Todos los archivos (*)"))
        if name:
            self.open_path(Path(name))

    def open_file(self, path: Path) -> None:
        """Abre un documento desde fuera (los recientes, un doble clic), preguntando antes por el que hay."""
        if self.can_leave(lambda: self.open_file(path)):
            self.open_path(path)

    def activate(self, file: str = "") -> None:
        """Han vuelto a abrir el programa: en vez de otra ventana, se trae esta (con el documento que pidieran)."""
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()
        if file and QApplication.activeModalWidget() is None:
            self.open_file(Path(file))

    def open_path(self, path: Path) -> bool:
        try:
            paragraphs, mode, glossary = storage.open_document(path, self.model.mode)
        except storage.StorageError as e:
            tell(self, tr("No se puede abrir ese documento"), str(e), warning=True)
            return False
        self._abandon_transcription()
        self.path = path
        self.model.load(paragraphs, mode=mode, glossary=glossary)
        self.mode_control.set_current(mode, animate=False)
        self.engine.set_mode(mode)
        self.settings.add_recent(str(path))
        self._update_title()
        self.after_open()
        return True

    def after_open(self) -> None:
        """Al reabrir, lo que estaba pendiente vuelve a la cola."""
        for p in self.model.paragraphs:
            if p.status == "pending":
                self._on_paragraph_closed(p.id)

    def file_save(self) -> bool:
        if self.path is None or not storage.saves_in_place(self.path):
            return self.file_save_as()
        return self._save_to(self.path)

    def file_save_as(self) -> bool:
        start = str(self._export_base()) + storage.EXTENSION
        name, _ = QFileDialog.getSaveFileName(self, tr("Guardar el documento"), start, tr(SAVE_FILTER))
        if not name:
            return False
        path = Path(name)
        if path.suffix.lower() not in (*storage.OWN_EXTENSIONS, ".txt"):
            path = path.with_name(path.name + storage.EXTENSION)
            if not self._may_replace(path):
                return False
        return self._save_to(path)

    def _may_replace(self, path: Path) -> bool:
        """El diálogo de Windows pregunta por el nombre que se escribe, no por el que queda al añadirle la extensión."""
        return not path.exists() or ask(
            self, tr("Ya hay un documento con ese nombre"), tr("¿Quiere sustituir «{name}»?", name=path.name),
            [tr("Sustituir"), tr("Cancelar")], primary=1, icon=style.ICON_WARNING) == 0

    def _save_to(self, path: Path) -> bool:
        self.editor.reconcile()
        try:
            storage.save_document(path, self.model.paragraphs, self.model.mode, self.model.glossary)
        except OSError as e:
            log.warning("No se ha podido guardar: %s", e)
            tell(self, tr("No se ha podido guardar"),
                 tr("Pruebe a guardarlo en otra carpeta.") + "\n\n" + tr("(Detalle: {detail})", detail=e), warning=True)
            return False
        if self.model.glossary and not storage.keeps_everything(path):
            self.settings.glossary = self._glossary()  # en el texto no caben: sus nombres pasan a los generales
            self.model.glossary = []
        self.path = path
        self.model.set_modified(False)
        self.settings.add_recent(str(path))
        self._update_title()
        self.clear_recovery()
        self.notify(tr("Guardado"))
        return True

    def _save_corrected(self) -> None:
        """El documento ya estaba guardado y ha llegado una corrección: se guarda otra vez, sin decir nada."""
        try:
            storage.save_document(self.path, self.model.paragraphs, self.model.mode, self.model.glossary)
        except OSError as e:
            log.warning("No se ha podido guardar lo corregido: %s", e)
            return  # queda como modificado: al cerrar, se preguntará
        self.model.set_modified(False)

    def _export_base(self) -> Path:
        """Dónde proponer guardar, sin extensión: el nombre que tiene o, si es nuevo, el de su título."""
        if self.path:
            return self.path.with_suffix("")
        title = next((p.text for p in self.model.paragraphs if p.style == "title" and p.text.strip()), "")
        name = " ".join(re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", title).split())[:80].strip(" .")
        return documents_dir() / (name or tr("Mi documento"))

    def file_export(self, suffix: str) -> None:
        """Una copia en otro formato: el documento abierto sigue siendo el mismo."""
        self.editor.reconcile()
        kind = next(f for s, _icon, _name, f in EXPORT_FORMATS if s == suffix)
        name, _ = QFileDialog.getSaveFileName(self, tr("Exportar"), str(self._export_base()) + suffix, tr(kind))
        if not name:
            return
        path = Path(name)
        if path.suffix.lower() != suffix:
            path = path.with_name(path.name + suffix)
            if not self._may_replace(path):
                return
        try:
            if suffix == ".pdf":
                self._export_pdf(path)
            else:
                storage.export(path, self.model.paragraphs)
        except (OSError, storage.StorageError) as e:
            log.warning("No se ha podido exportar: %s", e)
            tell(self, tr("No se ha podido exportar"),
                 tr("¿Está ese documento abierto en otro programa? Ciérrelo y vuelva a probar.") + "\n\n"
                 + tr("(Detalle: {detail})", detail=e), warning=True)
            return
        self.notify(tr("Exportado: {name}", name=path.name), 3500)

    def _export_pdf(self, path: Path) -> None:
        file = QSaveFile(str(path))  # QPdfWriter no avisa si no puede escribir; esto sí, y no deja nada a medias
        if not file.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(file.errorString())
        pdf = QPdfWriter(file)
        pdf.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        pdf.setPageMargins(QMarginsF(5, 5, 5, 5), QPageLayout.Unit.Millimeter)  # al imprimir, Qt añade otros 2 cm
        pdf.setTitle(self._export_base().name)
        pdf.setCreator("Dictador")
        self.printable_document().print_(pdf)
        if not file.commit():
            raise OSError(file.errorString())

    def file_print(self) -> None:
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter

        self.editor.reconcile()
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        dialog = QPrintDialog(printer, self)
        dialog.setWindowTitle(tr("Imprimir"))
        if dialog.exec() != QPrintDialog.DialogCode.Accepted:
            return
        self.printable_document().print_(printer)
        self.notify(tr("Enviado a la impresora"))

    def printable_document(self) -> QTextDocument:
        """El texto limpio, sin marcas ni lo que se está diciendo en ese momento, para imprimirlo."""
        parts = []
        for p in self.model.paragraphs:
            text = p.text.strip()
            if not text:
                continue
            body = html.escape(text).replace("\n", "<br>")
            parts.append(f"<h1>{body}</h1>" if p.style == "title" else f"<p>{body}</p>")
        doc = QTextDocument()
        doc.setDefaultStyleSheet(
            "body { font-family: Georgia; font-size: 13pt; } p { margin-bottom: 10pt; line-height: 140%; }"
            " h1 { font-size: 20pt; }"
        )
        doc.setHtml("<body>" + "".join(parts) + "</body>")
        return doc

    def change_font(self, step: int) -> None:
        current = self.settings.font_size
        sizes = sorted(set(FONT_SIZES) | {current})
        i = sizes.index(current) + step
        if not 0 <= i < len(sizes):
            self.notify(tr("Es el tamaño más grande") if step > 0 else tr("Es el tamaño más pequeño"))
            return
        self.settings.font_size = sizes[i]
        self.editor.set_text_font(style.DOCUMENT_FONT, sizes[i])
        self.notify(tr("Tamaño de letra: {size}", size=sizes[i]))

    # -- recuperación ---------------------------------------------------------------------------------------------

    @staticmethod
    def _recovery_files() -> tuple[Path, Path]:
        d = recovery_dir()
        return d / "recuperacion.dictador", d / "recuperacion.json"

    def autosave(self) -> None:
        if not self.model.modified:
            return
        data, meta = self._recovery_files()
        try:
            self.editor.reconcile()
            storage.save(data, self.model.paragraphs, self.model.mode, self.model.glossary)
            meta.write_text(json.dumps({"path": str(self.path) if self.path else None}), encoding="utf-8")
        except OSError:
            pass  # la copia de seguridad no debe molestar

    def clear_recovery(self) -> None:
        for f in self._recovery_files():
            f.unlink(missing_ok=True)

    def offer_recovery(self) -> None:
        data, meta = self._recovery_files()
        if not data.exists():
            return
        choice = ask(
            self,
            tr("¿Recuperamos lo que estaba escribiendo?"),
            tr("La última vez el programa se cerró sin guardar. Podemos recuperar lo que estaba escribiendo."),
            [tr("Recuperar"), tr("No, empezar de cero")],
            icon=style.ICON_IDEA,
        )
        if choice != 0:
            self.clear_recovery()
            return
        try:
            paragraphs, mode, glossary = storage.load(data)
            original = json.loads(meta.read_text(encoding="utf-8")).get("path") if meta.exists() else None
        except (storage.StorageError, OSError, ValueError) as e:
            tell(self, tr("No se ha podido recuperar"), str(e), warning=True)
            return
        self.path = Path(original) if original else None
        self.model.load(paragraphs, mode=mode, glossary=glossary)
        self.mode_control.set_current(mode, animate=False)
        self.model.set_modified(True)
        self._update_title()
        self.after_open()

    # -- varios ---------------------------------------------------------------------------------------------------

    def _toggle_highlight(self, checked: bool) -> None:
        self.settings.highlight_changes = checked
        self.editor.highlight_changes = checked
        self.editor.show_marks = checked
        self.editor.refresh_formats()

    # -- corrección ------------------------------------------------------------------------------------------------

    def configure_llm(self) -> None:
        """Pone en marcha el corrector que digan los ajustes (o ninguno)."""
        s = self.settings
        self._revivals = 0
        self._gpu_failed = False
        self.mode_control.set_options(self._mode_options(), self.model.mode)
        if not s.corrector_enabled:
            self._stop_server()
            self.corrector.set_client(None)
        elif self.fake_llm:
            from dictador.llm.client import FakeLLMClient

            self._stop_server()
            self.corrector.set_client(FakeLLMClient())
        elif s.managed_enabled:
            self._configure_managed()
        elif s.llm_base_url and s.llm_model:
            self._stop_server()
            from dictador.llm.client import LLMClient

            self.corrector.set_client(
                LLMClient(
                    s.llm_base_url, s.llm_model, s.llm_api_key, s.llm_timeout_s, s.llm_temperature, s.llm_disable_thinking
                )
            )
        else:
            self._stop_server()
            self.corrector.set_client(None)

    def _configure_managed(self) -> None:
        from dictador.llm.client import LLMClient
        from dictador.llm.managed import ManagedServer
        from dictador.models.download import builtin_model, builtin_server

        s = self.settings
        exe = s.managed_server_path or str(builtin_server(s.models_path()))
        gguf = s.managed_model_path or str(builtin_model(s.models_path()))
        if not Path(exe).is_file() or not Path(gguf).is_file():
            self._stop_server()
            self.corrector.set_client(None)
            self._on_llm_status("error", tr("Falta descargar el corrector (Más › Ajustes › Corrector)."))
            return
        layers = s.managed_gpu_layers if s.managed_device == "gpu" and not self._gpu_failed else 0
        config = (exe, gguf, s.managed_port, layers, s.managed_ctx)
        if self.server is None or not self.server.alive or not self.server.same_config(*config):
            self._stop_server()
            self.server = ManagedServer(*config, log_path=localdata_dir() / "llama-server.log")
            try:
                self.server.start()
            except OSError as e:
                self.server = None
                self.corrector.set_client(None)
                self._on_llm_status("error", str(e))
                return
        server = self.server
        client = LLMClient(server.base_url, server.model_name, "", s.llm_timeout_s, s.llm_temperature, s.llm_disable_thinking)
        client.wait_until_ready = lambda: (server.ready.wait(), server.error)[1]
        client.is_ready = server.ready.is_set
        self.corrector.set_client(client)

    def _stop_server(self) -> None:
        if self.server is not None:
            self.server.stop()
            self.server = None

    def _revive_server(self) -> None:
        """Si el corrector integrado se ha cerrado solo (falta de memoria, un fallo del controlador…), se vuelve a abrir."""
        server = self.server
        if server is None or server.alive or self._revivals >= MAX_REVIVALS:
            return
        self._revivals += 1
        log.warning("El corrector se ha cerrado (%s). Se vuelve a abrir, vez %d.", server.error or "sin avisar",
                    self._revivals)
        if server.gpu_layers and server.error:  # ni siquiera llegó a arrancar en la tarjeta gráfica
            self._gpu_failed = True
        self._configure_managed()

    def _glossary(self) -> list[str]:
        seen, terms = set(), []
        for t in self.settings.glossary + self.model.glossary:
            if t.lower() not in seen:
                seen.add(t.lower())
                terms.append(t)
        return terms

    def _on_paragraph_closed(self, pid: str) -> None:
        p = self.model.get(pid)
        if p is None or p.status != "pending":
            return
        if p.mode == "ninguno" or not self.corrector.configured:
            self.model.set_status(pid, "closed")
            return
        s = self.settings
        self._sent_to[pid] = self.server
        self.corrector.enqueue(
            CorrectionJob(
                pid=pid,
                raw=p.raw,
                mode=p.mode,
                context=self.model.context_before(pid, s.context_paragraphs),
                glossary=self._glossary(),
                max_distance=s.guard_max_distance,
                max_length_change=s.guard_max_length_change,
                max_removed=s.guard_max_removed,
                prompt=s.custom_prompts.get(f"{language()}/{p.mode}", ""),
                lang=language(),
            )
        )

    def _on_correction_started(self, pid: str) -> None:
        p = self.model.get(pid)
        if p is not None and p.status == "pending" and not p.user_edited:
            self.model.set_status(pid, "correcting")

    def _on_correction_finished(self, pid: str, raw: str, corrected, reason: str) -> None:
        sent_to = self._sent_to.pop(pid, None)
        if corrected is not None:
            self._revivals = 0
        elif sent_to is not None and not sent_to.alive:
            self._revive_server()
        p = self.model.get(pid)
        if p is not None and p.status in ("pending", "correcting"):
            self._apply_correction(p, raw, corrected, reason, sent_to)
        self._check_corrected()

    def _apply_correction(self, p, raw: str, corrected, reason: str, sent_to) -> None:
        server_replaced = corrected is None and sent_to is not None and self.server not in (None, sent_to)
        if self.corrector.configured and (p.raw != raw or server_replaced):
            # El párrafo ha cambiado mientras se corregía, o el corrector se cerró y ya hay otro: se manda de nuevo.
            p.status = "pending"
            self._on_paragraph_closed(p.id)
            return
        saved = self.path is not None and not self.model.modified and storage.saves_in_place(self.path)
        if corrected is None and not self.corrector.configured:
            self.model.set_status(p.id, "closed")
            return
        p.status = "correcting"
        before = p.text
        if self.model.apply_correction(p.id, raw, corrected, reason) and corrected != raw:
            self.editor.flash(p.id)
        if saved:
            if p.text == before and not storage.keeps_everything(self.path):
                self.model.set_modified(False)
            else:
                self._save_corrected()

    def _on_llm_status(self, state: str, detail: str) -> None:
        self._llm_state = (state, detail)
        if state == "error":
            self._revive_server()

    def _llm_text(self) -> str:
        if not self.settings.corrector_enabled:
            return tr("Corrector: desactivado")
        state, detail = self._llm_state
        return {
            "ok": tr("Corrector: listo") + (tr(" (simulado)") if self.fake_llm else ""),
            "corrigiendo": tr("Corrector: corrigiendo…"),
            "arrancando": tr("Corrector: preparándose…"),
            "error": tr("Corrector: no disponible ({detail})", detail=detail) if detail else tr("Corrector: no disponible"),
        }.get(state, tr("Corrector: sin configurar"))

    def show_diff(self, pid: str) -> None:
        p = self.model.get(pid)
        if p is not None and p.corrected is not None:
            DiffDialog(p.raw, p.corrected, self).exec()

    @staticmethod
    def _can_retry(p) -> bool:
        return p.status in ("rejected", "closed") and not p.user_edited and p.style != "title" and p.mode != "ninguno"

    def _corrector_ready(self) -> bool:
        """Sin corrector no se intenta: volver a corregir empieza por tirar la corrección que ya había."""
        if self.corrector.configured:
            return True
        self.notify(tr("El corrector está desactivado. Puede activarlo en «Más» › «Ajustes».")
                    if not self.settings.corrector_enabled else self._llm_text(), 4500)
        return False

    def recorrect(self, pid: str) -> None:
        if self._corrector_ready():
            self.model.request_recorrect(pid)

    def retry_failed(self) -> None:
        if not self._corrector_ready():
            return
        for p in list(self.model.paragraphs):
            if self._can_retry(p):
                self.model.request_recorrect(p.id)

    def recorrect_all(self) -> None:
        if not self._corrector_ready():
            return
        choice = ask(
            self,
            tr("¿Volver a corregir todo?"),
            tr("Se volverán a corregir todos los párrafos dictados que no haya cambiado a mano, partiendo de lo que se "
               "oyó al dictar."),
            [tr("Corregir de nuevo"), tr("Cancelar")],
        )
        if choice != 0:
            return
        for p in list(self.model.paragraphs):
            if not p.user_edited and p.style != "title" and p.mode != "ninguno":
                self.model.request_recorrect(p.id)

    def edit_glossary(self) -> None:
        dialog = GlossaryDialog(self.model.glossary, self)
        if dialog.exec() and dialog.terms() != self.model.glossary:
            self.model.glossary = dialog.terms()
            self.model.set_modified(True)

    def open_settings(self) -> None:
        from dictador.ui.settings import SettingsDialog

        dialog = SettingsDialog(self.settings, self, fake_llm=self.fake_llm, taken=self.taken_shortcuts())
        if not dialog.exec():
            return
        new = dialog.result_settings()
        restart = self.engine.running and (
            new.input_device != self.settings.input_device
            or new.vad_threshold != self.settings.vad_threshold
            or new.models_dir != self.settings.models_dir
            or new.save_session_audio != self.settings.save_session_audio
        )
        for name, value in vars(new).items():
            setattr(self.settings, name, value)
        self.save_settings()
        self._offer_corrector_download()
        self.editor.italic = self.settings.document_italic
        self.editor.set_text_font(style.DOCUMENT_FONT, self.settings.font_size)
        apply_theme(self.settings.theme)
        self.apply_dictate_key()
        self._autosave.start(max(10, self.settings.autosave_s) * 1000)
        self.engine.set_mode(self.model.mode)  # las pausas se aplican en caliente
        self.configure_llm()
        if restart:
            self.notify(tr("Los cambios del micrófono se aplican al volver a pulsar «Empezar a hablar»."), 4000)
        if (new.language or system_language()) != language():
            choice = ask(self, tr("Cambiar el idioma"),
                         tr("Para cambiar el idioma hay que reiniciar Dictador. Si tiene algo sin guardar, "
                            "se le preguntará antes."),
                         [tr("Reiniciar ahora"), tr("Más tarde")], icon=style.ICON_REFRESH)
            if choice == 0:
                self.restart_app()

    def _offer_corrector_download(self) -> None:
        """Con el corrector activado pero sin descargar no se corregiría nada: se ofrece descargarlo en el momento."""
        from dictador.models.download import LLM_PACKS, pack_present
        from dictador.ui.models_dialog import ModelsDialog

        s = self.settings
        folder = s.models_path()
        missing = sum(p.size for p in LLM_PACKS if not pack_present(folder, p))
        if (self.fake_llm or not s.corrector_enabled or not s.managed_enabled or not missing
                or (s.managed_server_path and s.managed_model_path)):
            return
        choice = ask(self, tr("Falta descargar el corrector"),
                     tr("Son {size} MB y solo hay que hacerlo una vez. Hasta entonces se escribirá lo que diga, sin "
                        "corregir.", size=f"{missing / 1_000_000:,.0f}".replace(",", ".")),
                     [tr("Descargar ahora"), tr("Más tarde")], icon=style.ICON_DOWNLOAD)
        if choice == 0:
            ModelsDialog(folder, self, include_llm=True, start=True).exec()

    def restart_app(self) -> None:
        """Vuelve a abrir el programa (con el mismo documento) para aplicar el idioma."""
        self._on_leave = self.restart_app  # si elige esperar al corrector, al terminar se reinicia (no solo se cierra)
        closed = self.close()
        self._on_leave = None
        if not closed:  # ha cancelado al preguntarle si guardar
            return
        args = [] if getattr(sys, "frozen", False) else ["-m", "dictador"]
        args += ["--fake-asr"] * self.fake_asr + ["--fake-llm"] * self.fake_llm
        if self.path is not None:
            args.append(str(self.path))
        QProcess.startDetached(sys.executable, args)
        QApplication.instance().quit()

    def save_settings(self) -> None:
        try:
            self.settings.save()
        except OSError:
            pass

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self.can_leave(self._on_leave or self.close, closing=True):
            event.ignore()
            return
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        QApplication.instance().removeEventFilter(self)
        self._file_job = 0
        self.transcriber.shutdown()
        self.engine.shutdown()
        self.corrector.shutdown()
        self._stop_server()
        self.clear_recovery()
        self.save_settings()
        self.closed.emit()
        event.accept()
