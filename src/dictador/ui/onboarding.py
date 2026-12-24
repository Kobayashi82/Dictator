"""Asistente de la primera vez: da la bienvenida, pregunta si se quiere el corrector, descarga lo necesario, prueba el
micrófono y explica el uso.

Letra grande, una idea por pantalla y nada técnico.
"""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from dictador.i18n import N_, language, tr
from dictador.ui import style
from dictador.ui.widgets import Badge, ChoiceCard, Combo, MicButton, SoftProgress, StepDots, fit

log = logging.getLogger(__name__)

TEST_PHRASE = N_("Hoy hace un día precioso")


def _title(text: str) -> QLabel:
    label = QLabel(text)
    label.setFont(style.display_font(26))
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setWordWrap(True)
    return label


def _body(text: str, size: float = 16) -> QLabel:
    label = QLabel(text)
    label.setFont(style.ui_font(size))
    label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setWordWrap(True)
    label.setProperty("soft", True)
    return label


class _Page(QWidget):
    def __init__(self, icon: str, color: str, title: str, text: str, badge: int = 96):
        super().__init__()
        self.layout_ = QVBoxLayout(self)
        self.layout_.setContentsMargins(56, 36, 56, 12)
        self.layout_.setSpacing(16)
        self.badge = Badge(icon, color, badge)
        self.layout_.addWidget(self.badge, 0, Qt.AlignmentFlag.AlignHCenter)
        self.title = _title(title)
        self.layout_.addWidget(self.title)
        self.text = _body(text)
        self.layout_.addWidget(self.text)

    def add(self, widget: QWidget, align=Qt.AlignmentFlag.AlignHCenter) -> QWidget:
        self.layout_.addWidget(widget, 0, align)
        return widget

    def finish(self) -> None:
        self.layout_.addStretch(1)

    # Ganchos para el asistente.
    def entered(self) -> None: ...

    def left(self) -> None: ...

    def can_continue(self) -> bool:
        return True

    def closed(self) -> None: ...

    def compact(self) -> None:
        """Para pantallas bajas: sin el dibujo y con menos aire, para que quepa todo."""
        self.badge.hide()
        self.layout_.setContentsMargins(40, 20, 40, 6)
        self.layout_.setSpacing(9)


class CorrectorPage(_Page):
    """Si se quiere el corrector: es lo que más ocupa y no todo el mundo lo necesita."""

    def __init__(self, wizard: Onboarding):
        from dictador.models.download import LLM_PACKS, VOICE_PACKS

        super().__init__(
            style.ICON_CHECK,
            "SUCCESS",
            tr("¿Quiere que se corrijan las faltas?"),
            tr("Dictador puede repasar lo que usted dicta: quita las faltas, pone la puntuación y limpia los titubeos.\n"
               "Lo hace en este ordenador, sin enviar nada a internet."),
        )
        self.wizard = wizard
        voice = sum(p.size for p in VOICE_PACKS)
        both = voice + sum(p.size for p in LLM_PACKS)
        on = wizard.window.settings.corrector_enabled
        self.yes = ChoiceCard(tr("Sí, corregir lo que dicte"),
                              tr("Hay que descargar {size} GB, una sola vez. Mientras esté abierto usará unos 2 GB de "
                                 "memoria.", size=_gb(both)))
        self.no = ChoiceCard(tr("No, escribir tal como se oye"),
                             tr("La descarga es más pequeña: {size} GB. Si cambia de idea, se activa en «Más» › "
                                "«Ajustes».", size=_gb(voice)))
        for card in (self.yes, self.no):
            self.add(card)
        self.yes.setChecked(on)
        self.no.setChecked(not on)
        self.yes.toggled.connect(self._chosen)
        self.finish()

    def _chosen(self, yes: bool) -> None:
        self.wizard.window.settings.corrector_enabled = yes


def _gb(n: int) -> str:
    return f"{n / 1e9:.1f}".replace(".", "," if language() == "es" else ".")


class _Downloader(QObject):
    progress = Signal(object, object, str)
    done = Signal(str)  # vacío si todo bien


_CANCELLED = "cancelada"


class DownloadPage(_Page):
    def __init__(self, wizard: Onboarding):
        super().__init__(
            style.ICON_DOWNLOAD,
            "ACCENT",
            tr("Preparando todo"),
            "",
        )
        self.wizard = wizard
        self.bar = SoftProgress()
        self.bar.setFixedWidth(460)
        self.add(self.bar)
        self.detail = _body("", 13)
        self.layout_.addWidget(self.detail)  # a todo lo ancho: centrado, Qt le quitaba alto y cortaba el motivo
        self.retry = QPushButton(tr("Reintentar"))
        self.retry.setProperty("primary", True)
        self.retry.clicked.connect(self.start)
        self.retry.hide()
        self.add(self.retry)
        # Con la voz ya se puede escribir: que el corrector no se deje descargar no debe impedir usar el programa.
        self.without = QPushButton(tr("Seguir sin el corrector"))
        self.without.clicked.connect(self._skip_corrector)
        self.without.hide()
        self.add(self.without)
        self.finish()
        self._ok = False
        self._running = False
        self._packs: list = []  # los que se están descargando (o ya están)
        self._cancel = threading.Event()
        self._worker = _Downloader(self)
        self._worker.progress.connect(self._on_progress)
        self._worker.done.connect(self._on_done)

    def packs(self):
        from dictador.models.download import LLM_PACKS, VOICE_PACKS

        s = self.wizard.window.settings
        return list(VOICE_PACKS) + (list(LLM_PACKS) if s.corrector_enabled and not external_corrector(s) else [])

    def entered(self) -> None:
        if self.packs() != self._packs:  # la primera vez, o ha vuelto atrás y ha elegido otra cosa
            self._ok = False
            if self._running:
                self._cancel.set()  # al terminar de parar, empieza con lo nuevo
                return
        if not self._ok and not self._running:
            self.start()

    def closed(self) -> None:
        self._cancel.set()  # lo descargado se queda: la próxima vez sigue por ahí

    def can_continue(self) -> bool:
        return self._ok

    def start(self) -> None:
        from dictador.models.download import DownloadCancelled, download_packs, pack_present

        window = self.wizard.window
        folder = window.settings.models_path()
        packs = self._packs = self.packs()
        self._cancel = cancel = threading.Event()
        self.retry.hide()
        self.without.hide()
        self.title.setText(tr("Preparando todo"))
        self.text.setText(
            tr("Estamos descargando lo que el programa necesita para entender su voz y corregir el texto.\n"
               "Puede tardar unos minutos. No hace falta hacer nada.") if len(packs) > 2 else
            tr("Estamos descargando lo que el programa necesita para entender su voz.\n"
               "Puede tardar unos minutos. No hace falta hacer nada."))
        if window.fake_asr or all(pack_present(folder, p) for p in packs):
            self.bar.set_value(1.0)
            self._on_done("")
            return
        self._running = True
        self.detail.setText(tr("Empezando…"))
        worker = self._worker

        def run():
            try:
                download_packs(packs, folder, lambda d, t, _s: worker.progress.emit(d, t, ""), cancel)
            except DownloadCancelled:
                worker.done.emit(_CANCELLED)
            except Exception as e:  # noqa: BLE001
                log.exception("No se ha podido descargar")
                worker.done.emit(str(e) or e.__class__.__name__)
            else:
                worker.done.emit("")

        threading.Thread(target=run, daemon=True, name="descarga").start()

    def _on_progress(self, done, total, _text: str) -> None:
        self.bar.set_value(done / max(total, 1))
        mb = lambda n: f"{n / 1_000_000:,.0f}".replace(",", ".")  # noqa: E731
        self.detail.setText(tr("{done} de {total} MB", done=mb(done), total=mb(total)))

    def _on_done(self, error: str) -> None:
        self._running = False
        if error == _CANCELLED:
            if self.wizard.isVisible() and self.wizard.current() is self:
                self.start()
            return
        if error:
            self._failed(error)
            return
        self._ok = True
        self.title.setText(tr("¡Todo preparado!"))
        self.text.setText(tr("Ya está todo descargado. Ahora vamos a probar el micrófono."))
        self.detail.setText("")
        self.bar.set_value(1.0)
        self.wizard.models_ready()
        self.wizard.update_buttons()
        QTimer.singleShot(900, lambda: self.wizard.current() is self and self.wizard.next())

    def _failed(self, error: str) -> None:
        from dictador.models.download import VOICE_PACKS, pack_present

        folder = self.wizard.window.settings.models_path()
        only_corrector = len(self._packs) > len(VOICE_PACKS) and all(pack_present(folder, p) for p in VOICE_PACKS)
        self.title.setText(tr("No se ha podido descargar el corrector") if only_corrector
                           else tr("No se ha podido descargar"))
        self.text.setText(
            tr("Lo que hace falta para entender su voz sí está. Puede volver a intentarlo o empezar a usar el programa "
               "sin corrector y descargarlo más adelante, en «Más» › «Ajustes».") if only_corrector else
            tr("Lo que ya se ha descargado no se pierde: al reintentar, sigue por donde iba."))
        self.detail.setText(error)
        self.retry.show()
        self.without.setVisible(only_corrector)
        self.wizard.update_buttons()

    def _skip_corrector(self) -> None:
        self.wizard.window.settings.corrector_enabled = False
        self.start()  # con la voz ya descargada, no queda nada por bajar


class MicTestPage(_Page):
    def __init__(self, wizard: Onboarding):
        super().__init__(
            style.ICON_MIC,
            "ACCENT",
            tr("Vamos a probar el micrófono"),
            tr("Pulse el botón y diga cualquier cosa en voz alta, por ejemplo:\n«{phrase}»", phrase=tr(TEST_PHRASE)),
        )
        self.wizard = wizard
        self.mic = MicButton(compact=True)
        self.mic.setFixedSize(self.mic.sizeHint())
        self.mic.clicked.connect(self.toggle)
        self.add(self.mic)
        self.box = QLabel(tr("Aquí aparecerá lo que diga…"))
        self.box.setObjectName("micBox")
        self.box.setFont(QFont(style.DOCUMENT_FONT, 20))
        self.box.setWordWrap(True)
        self.box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.box.setMinimumSize(560, 96)
        self.add(self.box)
        self.feedback = QLabel("")
        self.feedback.setFont(style.ui_font(15, QFont.Weight.DemiBold))
        self.feedback.setProperty("ok", True)
        self.feedback.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.add(self.feedback)
        self.change = QPushButton(tr("¿No le oye? Elegir otro micrófono"))
        self.change.setProperty("link", True)
        self.change.setCursor(Qt.CursorShape.PointingHandCursor)
        self.change.clicked.connect(self._show_devices)
        self.add(self.change)
        self.devices = Combo()
        self.devices.setMinimumWidth(460)
        self.devices.hide()
        self.devices.currentIndexChanged.connect(self._device_changed)
        self.add(self.devices)
        self.finish()
        self._heard = ""
        self._connected = False

    def entered(self) -> None:
        engine = self.wizard.window.engine
        self.wizard.window.suppress_dictation = True
        if not self._connected:
            engine.partial.connect(self._on_partial)
            engine.sentence.connect(self._on_sentence)
            engine.state.connect(self._on_state)
            engine.level.connect(self.mic.set_level)
            self._connected = True

    def left(self) -> None:
        engine = self.wizard.window.engine
        if engine.running:
            engine.stop()
        if self._connected:
            for signal, slot in (
                (engine.partial, self._on_partial),
                (engine.sentence, self._on_sentence),
                (engine.state, self._on_state),
                (engine.level, self.mic.set_level),
            ):
                try:
                    signal.disconnect(slot)
                except (RuntimeError, TypeError):
                    pass
            self._connected = False
        self.wizard.window.suppress_dictation = False
        self.mic.set_state("idle")

    def toggle(self) -> None:
        engine = self.wizard.window.engine
        if engine.running:
            engine.stop()
        else:
            self.feedback.setText("")
            engine.start()
            self.mic.set_state("loading")

    def _on_state(self, state: str) -> None:
        self.mic.set_state({"cargando": "loading", "escuchando": "listening", "parado": "idle"}[state])
        if state == "escuchando" and not self._heard:
            self.box.setText(tr("Le escucho…"))

    def _on_partial(self, text: str) -> None:
        if text:
            self._show(text, live=True)

    def _on_sentence(self, text: str) -> None:
        # Solo se comprueba que el micrófono llega bien: no hace falta decir la frase de ejemplo.
        self._heard = text
        self._show(text, live=False)
        self.feedback.setText(tr("✓  ¡Muy bien! El micrófono funciona y le oigo bien."))

    def _show(self, text: str, live: bool) -> None:
        self.box.setProperty("heard", not live)
        self.box.style().unpolish(self.box)
        self.box.style().polish(self.box)
        self.box.setText(text)

    def _show_devices(self) -> None:
        from dictador.audio.capture import list_input_devices

        self.devices.blockSignals(True)
        self.devices.clear()
        self.devices.addItem(tr("El micrófono de siempre (predeterminado)"), "")
        try:
            for name in list_input_devices():
                self.devices.addItem(name, name)
        except Exception:  # noqa: BLE001
            pass
        current = self.wizard.window.settings.input_device
        self.devices.setCurrentIndex(max(0, self.devices.findData(current)))
        self.devices.blockSignals(False)
        self.devices.show()
        self.change.hide()

    def _device_changed(self, _index: int) -> None:
        window = self.wizard.window
        window.settings.input_device = self.devices.currentData() or ""
        if window.engine.running:  # volver a abrir el micrófono con el nuevo
            window.engine.stop()
            QTimer.singleShot(400, self.toggle)


class HowToPage(_Page):
    def __init__(self, settings, key: str = "F9"):
        super().__init__(style.ICON_IDEA, "WARNING", tr("Así de fácil"), "", badge=76)
        self.text.hide()
        steps = [
            (style.ICON_MIC, tr("Pulse «Empezar a hablar» (o la tecla {key})\n"
                                "y hable con normalidad. Verá aparecer lo que dice.", key=key)),
            (style.ICON_ENTER, tr("Para empezar un párrafo nuevo, pulse «Nuevo párrafo»,\n"
                                  "haga una pausa larga o diga «punto y aparte».")),
            (style.ICON_SAVE, tr("Cuando termine, pulse «Parar» y después «Guardar».")),
        ]
        for i, (icon, text) in enumerate(steps, 1):
            card = QFrame()
            card.setObjectName("card")
            row = QHBoxLayout(card)
            row.setContentsMargins(18, 14, 22, 14)
            row.setSpacing(18)
            number = QLabel(str(i))
            number.setFixedSize(40, 40)
            number.setAlignment(Qt.AlignmentFlag.AlignCenter)
            number.setFont(style.display_font(16))
            number.setProperty("number", True)
            row.addWidget(number)
            glyph = QLabel(icon)
            glyph.setFont(style.icon_font(20))
            glyph.setProperty("accent", True)
            row.addWidget(glyph)
            label = QLabel(text)
            label.setFont(style.ui_font(15))
            row.addWidget(label, 1)
            card.setFixedWidth(640)
            self.add(card)
        self.last_step = label
        self.settings = settings
        tip = _body(tr("Si se equivoca al hablar, no pasa nada: diga la frase bien\ny el programa se queda con lo último."), 14)
        tip.setWordWrap(False)  # dos líneas fijas: con ajuste automático Qt calculaba mal el alto
        tip.setMinimumHeight(64)
        self.add(tip)
        self.finish()

    def entered(self) -> None:
        text = tr("Cuando termine, pulse «Parar» y después «Guardar».")
        if self.settings.corrector_enabled:
            text += "\n" + tr("Las faltas se corrigen solas.")
        self.last_step.setText(text)


def external_corrector(settings) -> bool:
    """El corrector es un servidor puesto a mano en config.json: no hay que descargar el integrado."""
    return bool(settings.llm_model) and not settings.managed_enabled


class Onboarding(QDialog):
    def __init__(self, window, intro_only: bool = False):
        super().__init__(window)
        self.window = window
        self.setWindowTitle(tr("Bienvenida a Dictador"))
        self.setModal(True)
        self.setFixedSize(fit(self, 840, 730))

        welcome = _Page(
            style.ICON_MIC,
            "ACCENT",
            tr("¡Hola!"),
            tr("Dictador escribe lo que usted dice en voz alta.\n\n"
               "Vamos a dejarlo preparado. Solo hay que hacerlo una vez\ny no tardaremos mucho."),
        )
        welcome.finish()
        done = _Page(
            style.ICON_CHECK,
            "SUCCESS",
            tr("¡Todo listo!"),
            tr("Ya puede escribir con la voz.\n\n"
               "Si alguna vez quiere volver a ver esta explicación,\npulse «Más» y luego «Ayuda»."),
        )
        done.finish()
        how_to = HowToPage(window.settings, window.dictate_key_text())
        if intro_only:
            self.pages = [how_to, done]
        else:
            self.download = DownloadPage(self)
            choice = [] if external_corrector(window.settings) else [CorrectorPage(self)]
            self.pages = [welcome, *choice, self.download, MicTestPage(self), how_to, done]
        if self.height() < 700:
            for page in self.pages:
                page.compact()

        self.stack = QStackedWidget()
        for page in self.pages:
            self.stack.addWidget(page)

        self.dots = StepDots(len(self.pages))
        self.back = QPushButton(tr("Atrás"))
        self.back.clicked.connect(self.previous)
        self.forward = QPushButton(tr("Siguiente"))
        self.forward.setProperty("primary", True)
        self.forward.setDefault(True)
        self.forward.clicked.connect(self.next)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(28, 0, 28, 24)
        bottom.setSpacing(10)
        bottom.addWidget(self.dots, 0, Qt.AlignmentFlag.AlignVCenter)
        bottom.addStretch(1)
        bottom.addWidget(self.back)
        bottom.addWidget(self.forward)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.stack, 1)
        layout.addLayout(bottom)

        self._index = 0
        self._anims: list = []
        self._go(0, animate=False)

    def current(self) -> _Page:
        return self.pages[self._index]

    def models_ready(self) -> None:
        window = self.window
        s = window.settings
        if s.corrector_enabled and not s.managed_enabled and not external_corrector(s):
            s.managed_enabled = True  # el corrector integrado, en el procesador (no toca la tarjeta gráfica)
            s.managed_device = "cpu"
        window.save_settings()
        window.configure_llm()
        if not window.fake_asr:
            window.engine.preload()

    def update_buttons(self) -> None:
        last = self._index == len(self.pages) - 1
        self.back.setVisible(0 < self._index and not last)
        self.forward.setText(tr("Empezar a escribir") if last
                             else tr("Empezar") if self._index == 0 and len(self.pages) > 2 else tr("Siguiente"))
        self.forward.setEnabled(self.current().can_continue())

    def next(self) -> None:
        if self._index == len(self.pages) - 1:
            self.accept()
            return
        if self.current().can_continue():
            self._go(self._index + 1)

    def previous(self) -> None:
        if self._index > 0:
            self._go(self._index - 1, forward=False)

    def _go(self, index: int, animate: bool = True, forward: bool = True) -> None:
        if index != self._index:
            self.current().left()
        self._index = index
        page = self.pages[index]
        self.stack.setCurrentWidget(page)
        self.dots.set_step(index)
        if animate:
            effect = QGraphicsOpacityEffect(page)
            page.setGraphicsEffect(effect)
            fade = QPropertyAnimation(effect, b"opacity", self, duration=260, startValue=0.0, endValue=1.0)
            slide = QPropertyAnimation(page, b"pos", self, duration=320, easingCurve=QEasingCurve.Type.OutCubic)
            end = page.pos()
            slide.setStartValue(end + QPoint(40 if forward else -40, 0))
            slide.setEndValue(end)
            fade.finished.connect(lambda: page.setGraphicsEffect(None))
            self._anims = [fade, slide]
            fade.start()
            slide.start()
        page.entered()
        self.update_buttons()

    def accept(self) -> None:
        self.current().left()
        if len(self.pages) > 2:
            self.window.settings.onboarding_done = True
            self.window.save_settings()
        super().accept()

    def reject(self) -> None:
        self.current().left()
        for page in self.pages:
            page.closed()
        if len(self.pages) > 2:
            if self.download.can_continue():  # ya está todo descargado: no hay por qué volver a empezar la próxima vez
                self.window.settings.onboarding_done = True
            self.window.save_settings()
            self.window.configure_llm()  # puede haber cambiado de idea sobre el corrector
        super().reject()
