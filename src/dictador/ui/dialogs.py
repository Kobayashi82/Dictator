"""Diálogos pequeños: ver cambios y nombres especiales."""

from __future__ import annotations

import difflib
import html
import re

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QTextBrowser, QVBoxLayout

from dictador.i18n import tr
from dictador.ui import style

_TOKENS = re.compile(r"\s+|[^\s]+")


def diff_html(old: str, new: str, dark: bool = False) -> str:
    """Diferencias palabra a palabra: lo quitado tachado en rojo, lo añadido en verde."""
    a = _TOKENS.findall(old)
    b = _TOKENS.findall(new)
    out = []
    removed = "#5a2a2a" if dark else "#fbd5d5"
    added = "#2a4a2a" if dark else "#d3f2cf"

    def esc(tokens):
        return html.escape("".join(tokens)).replace("\n", "<br>")

    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        if tag == "equal":
            out.append(esc(a[i1:i2]))
            continue
        if i2 > i1:
            out.append(f'<span style="background:{removed};text-decoration:line-through">{esc(a[i1:i2])}</span>')
        if j2 > j1:
            out.append(f'<span style="background:{added}">{esc(b[j1:j2])}</span>')
    return "".join(out)


class DiffDialog(QDialog):
    def __init__(self, raw: str, corrected: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Cambios del corrector"))
        self.resize(640, 380)
        view = QTextBrowser(self)
        view.setHtml(
            '<p style="font-size:13pt;line-height:140%">' + diff_html(raw, corrected, style.DARK) + "</p>"
            "<hr><p><b>" + html.escape(tr("Lo que se oyó al dictar:")) + "</b><br>" + html.escape(raw).replace("\n", "<br>") + "</p>"
        )
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(view)
        layout.addWidget(buttons)


class GlossaryDialog(QDialog):
    def __init__(self, terms: list[str], parent=None):
        super().__init__(parent)
        self.setWindowTitle(tr("Nombres y palabras especiales"))
        self.resize(620, 420)
        layout = QVBoxLayout(self)
        layout.addWidget(
            QLabel(
                tr("Nombres de personas, lugares y palabras poco corrientes de este documento, uno por línea.\n"
                   "Se guardan con él y se suman a los que haya en Ajustes para todos los documentos.")
            )
        )
        self.edit = QPlainTextEdit("\n".join(terms))
        layout.addWidget(self.edit)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def terms(self) -> list[str]:
        return [t.strip() for t in self.edit.toPlainText().splitlines() if t.strip()]
