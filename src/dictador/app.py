"""Arranque: `uv run dictador [documento] [--fake-asr] [--fake-llm]`."""

from __future__ import annotations

import argparse
import logging
import sys
import threading
from pathlib import Path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="dictador", description="Dictador: dictado por voz a un documento, en local.")
    parser.add_argument("archivo", nargs="?", help="documento que abrir (.txt, o un .dictador de antes)")
    parser.add_argument("--fake-asr", action="store_true", help="frases de ejemplo en lugar del micrófono y Parakeet")
    parser.add_argument("--fake-llm", action="store_true", help="corrector simulado en lugar del LLM")
    parser.add_argument(
        "--transcribe",
        metavar="AUDIO",
        help="diagnóstico: segmenta y transcribe un archivo de audio sin abrir la ventana",
    )
    return parser.parse_args(argv)


def transcribe_file(wav: str) -> int:
    """Pasa un archivo de audio por la VAD, la segmentación y Parakeet, como el micrófono. Sin consola, escribe un .txt al lado."""
    import time

    from dictador.asr.parakeet import ParakeetASR
    from dictador.audio.files import AudioFile, frames
    from dictador.audio.vad import FRAME, SAMPLE_RATE, Segmenter, Sentence, SileroVad
    from dictador.config import Settings

    settings = Settings.load()
    lines = []
    try:
        t0 = time.perf_counter()
        asr = ParakeetASR(settings.models_path())
        vad = SileroVad(settings.models_path() / "silero-vad")
        lines.append(f"Modelos cargados en {time.perf_counter() - t0:.1f} s")
        seg = Segmenter(settings.short_pause_ms, settings.long_pause_ms, settings.vad_threshold)
        i = 0

        def show(events):
            for event in events:
                if isinstance(event, Sentence):
                    t = time.perf_counter()
                    text = asr.transcribe(event.audio)
                    lines.append(f"[{i / SAMPLE_RATE:6.1f} s] ({time.perf_counter() - t:.2f} s) {text}")
                else:
                    lines.append("--- párrafo ---")

        with AudioFile(wav) as audio:
            for frame in frames(audio.chunks(), FRAME):
                show(seg.feed(frame, vad(frame)))
                i += FRAME
        show(seg.flush())
        code = 0
    except Exception as e:  # noqa: BLE001
        lines.append(f"Error: {e}")
        code = 1
    report = "\n".join(lines) + "\n"
    if sys.stdout is not None:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stdout.write(report)
    else:
        Path(wav).with_suffix(".txt").write_text(report, encoding="utf-8")
    return code


def start_log() -> None:
    """Los avisos y los fallos, a %LOCALAPPDATA%\\Dictador\\dictador.log (nunca lo que se dicta)."""
    from logging.handlers import RotatingFileHandler

    from dictador.config import localdata_dir

    try:
        folder = localdata_dir()
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(folder / "dictador.log", maxBytes=500_000, backupCount=1, encoding="utf-8",
                                      delay=True)
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[handler])
    logging.getLogger("dictador").setLevel(logging.INFO)
    show = sys.excepthook

    def failed(kind, error, trace) -> None:
        logging.getLogger("dictador").critical("Error sin capturar", exc_info=(kind, error, trace))
        if sys.stderr is not None:
            show(kind, error, trace)

    sys.excepthook = failed
    threading.excepthook = lambda a: failed(a.exc_type, a.exc_value, a.exc_traceback)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    from dictador.config import migrate_old_folders

    migrate_old_folders()
    if args.transcribe:
        return transcribe_file(args.transcribe)
    start_log()

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QIcon
    from PySide6.QtWidgets import QApplication

    from dictador.config import APP_NAME, Settings
    from dictador.i18n import language, set_language

    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setWindowIcon(QIcon(str(Path(__file__).parent / "ui" / "assets" / "dictador.png")))

    from dictador.single import SingleInstance, hand_over

    file = str(Path(args.archivo).absolute()) if args.archivo else ""
    instance = None
    if not (args.fake_asr or args.fake_llm):  # las de prueba no molestan a la de verdad
        if hand_over(file):
            return 0
        instance = SingleInstance(app)
    settings = Settings.load()
    # El idioma, antes de importar la interfaz: algunos textos se leen al importar.
    set_language(settings.language)
    if language() == "es":
        from PySide6.QtCore import QLibraryInfo, QLocale, QTranslator

        translator = QTranslator(app)  # textos de Qt (botones estándar, atajos) en español
        path = QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)
        if translator.load(QLocale("es_ES"), "qtbase", "_", path):
            app.installTranslator(translator)

    from dictador.ui import style
    from dictador.ui.main_window import MainWindow
    from dictador.ui.theme import apply_theme

    app.setFont(style.ui_font(12))
    # Por defecto, el tema de Windows (claro u oscuro); se cambia en Ajustes.
    apply_theme(settings.theme)

    window = MainWindow(settings, fake_asr=args.fake_asr, fake_llm=args.fake_llm)
    if instance is not None:
        instance.opened.connect(window.activate)
        window.closed.connect(instance.close)
    window.show()
    window.offer_recovery()
    if file:
        window.open_file(Path(file))

    from dictador.engine import models_present

    if not settings.onboarding_done or not (args.fake_asr or models_present(settings.models_path())):
        QTimer.singleShot(250, window.run_onboarding)
    elif not args.fake_asr:
        window.engine.preload()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
