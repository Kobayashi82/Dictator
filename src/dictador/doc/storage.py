"""Guardar y abrir documentos y exportarlos a otros formatos.

El formato propio, `.dictador`, es JSON con todo: lo que se oyó y lo que se corrigió de cada párrafo, su estado, el modo
y los nombres especiales. También se abren y se guardan archivos `.txt`, que solo llevan el texto.
"""

from __future__ import annotations

import io
import json
import os
import re
from datetime import datetime
from pathlib import Path

from dictador.doc.model import Paragraph
from dictador.i18n import tr

FORMAT = "dictador"
OLD_FORMATS = ("dictado",)  # versiones anteriores del programa, que se llamaba «Dictado»
VERSION = 1
EXTENSION = ".dictador"
OWN_EXTENSIONS = (EXTENSION, ".dictado")


class StorageError(Exception):
    pass


def _atomic_write(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        with tmp.open("wb") if isinstance(data, bytes) else tmp.open("w", encoding="utf-8") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())  # si se va la luz, que quede el de antes o el nuevo, no uno vacío
        os.replace(tmp, path)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


# -- documentos -------------------------------------------------------------------------------------------------------


def keeps_everything(path: str | Path) -> bool:
    """Si es del formato propio; en los demás solo cabe el texto."""
    return Path(path).suffix.lower() in OWN_EXTENSIONS


def saves_in_place(path: str | Path) -> bool:
    """Si «Guardar» puede escribir en ese mismo archivo: en un Markdown se perdería el formato que tuviera."""
    return Path(path).suffix.lower() != ".md"


def open_document(path: str | Path, mode: str) -> tuple[list[Paragraph], str, list[str]]:
    """Devuelve (párrafos, modo, glosario del documento). El texto no guarda el modo: se queda el que había."""
    if keeps_everything(path):
        return load(path)
    return import_text(path, mode), mode, []


def save_document(path: str | Path, paragraphs: list[Paragraph], mode: str, glossary: list[str]) -> None:
    if keeps_everything(path):
        save(path, paragraphs, mode, glossary)
    else:
        save_text(path, paragraphs)


def save_text(path: str | Path, paragraphs: list[Paragraph]) -> None:
    _atomic_write(Path(path), export_text(paragraphs))


# -- formato propio ---------------------------------------------------------------------------------------------------


def to_json(paragraphs: list[Paragraph], mode: str, glossary: list[str], created: str | None = None) -> str:
    now = datetime.now().isoformat(timespec="seconds")
    data = {
        "format": FORMAT,
        "version": VERSION,
        "created": created or now,
        "modified": now,
        "mode": mode,
        "glossary": list(glossary),
        "paragraphs": [p.to_dict() for p in paragraphs],
    }
    return json.dumps(data, ensure_ascii=False, indent=2)


def save(path: str | Path, paragraphs: list[Paragraph], mode: str, glossary: list[str]) -> None:
    path = Path(path)
    created = None
    if path.exists():
        try:
            created = json.loads(path.read_text(encoding="utf-8")).get("created")
        except (OSError, ValueError, AttributeError):
            pass
    _atomic_write(path, to_json(paragraphs, mode, glossary, created))


def load(path: str | Path) -> tuple[list[Paragraph], str, list[str]]:
    """Devuelve (párrafos, modo, glosario del documento)."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise StorageError(tr("No se puede leer el archivo: {error}", error=e)) from e
    except ValueError as e:
        raise StorageError(tr("El archivo no es un proyecto válido: {error}", error=e)) from e
    if not isinstance(data, dict) or data.get("format") not in (FORMAT, *OLD_FORMATS):
        raise StorageError(tr("El archivo no es un documento de Dictador."))
    if int(data.get("version", 0)) > VERSION:
        raise StorageError(tr("El proyecto es de una versión más nueva de Dictador."))
    paragraphs = [Paragraph.from_dict(p) for p in data.get("paragraphs", []) if isinstance(p, dict)]
    return paragraphs, data.get("mode", "prosa"), list(data.get("glossary", []))


# -- exportar ---------------------------------------------------------------------------------------------------------


def export_text(paragraphs: list[Paragraph]) -> str:
    blocks = [p.text.strip("\n").rstrip() for p in paragraphs if p.text.strip()]
    return "\n\n".join(blocks) + "\n" if blocks else ""


def export_markdown(paragraphs: list[Paragraph]) -> str:
    blocks = []
    for p in paragraphs:
        text = p.text.strip()
        if not text:
            continue
        if p.style == "title":
            blocks.append("# " + " ".join(text.split()))
        elif p.mode == "poesia":
            blocks.append("  \n".join(line.strip() for line in text.split("\n")))
        else:
            blocks.append(text)
    return "\n\n".join(blocks) + "\n"


_LIST_ITEM = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+(.*)$")


def export_docx(path: str | Path, paragraphs: list[Paragraph]) -> None:
    from docx import Document

    doc = Document()
    for p in paragraphs:
        text = p.text.strip()
        if not text:
            continue
        if p.style == "title":
            doc.add_heading(" ".join(text.split()), level=1)
            continue
        lines = text.split("\n")
        if p.mode == "notas" and any(_LIST_ITEM.match(line) for line in lines):
            for line in lines:
                m = _LIST_ITEM.match(line)
                if m:
                    numbered = line.strip()[0].isdigit()
                    doc.add_paragraph(m.group(1), style="List Number" if numbered else "List Bullet")
                elif line.strip():
                    doc.add_paragraph(line.strip())
            continue
        par = doc.add_paragraph()
        for i, line in enumerate(lines):
            run = par.add_run(line)
            if i < len(lines) - 1:
                run.add_break()
    data = io.BytesIO()
    doc.save(data)
    _atomic_write(Path(path), data.getvalue())


def export(path: str | Path, paragraphs: list[Paragraph]) -> None:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".docx":
        export_docx(path, paragraphs)
    elif suffix == ".md":
        _atomic_write(path, export_markdown(paragraphs))
    elif suffix == ".txt":
        _atomic_write(path, export_text(paragraphs))
    else:
        raise StorageError(tr("Formato de exportación no admitido: {suffix}", suffix=suffix))


# -- importar ---------------------------------------------------------------------------------------------------------


def read_text(path: str | Path) -> str:
    """El contenido de un archivo de texto, lo haya guardado quien lo haya guardado (UTF-8, UTF-16 o el de Windows)."""
    try:
        data = Path(path).read_bytes()
    except OSError as e:
        raise StorageError(tr("No se puede leer el archivo: {error}", error=e)) from e
    encodings = ("utf-16",) if data.startswith((b"\xff\xfe", b"\xfe\xff")) else ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:
            return text.replace("\r\n", "\n").replace("\r", "\n")
    raise StorageError(tr("Ese archivo no es de texto."))


def import_text(path: str | Path, mode: str = "prosa") -> list[Paragraph]:
    """Cada bloque separado por una línea en blanco entra como un párrafo. Es texto ya terminado: no se corrige solo."""
    content = read_text(path)
    is_md = Path(path).suffix.lower() == ".md"
    blocks = [b.strip("\n") for b in re.split(r"\n(?:[^\S\n]*\n)+", content) if b.strip()]
    paragraphs = []
    for block in blocks:
        style = "normal"
        if is_md and re.match(r"^#{1,6}\s", block) and "\n" not in block:
            block = re.sub(r"^#{1,6}\s+", "", block)
            style = "title"
        if is_md:
            block = re.sub(r" {2,}\n", "\n", block)
        paragraphs.append(Paragraph(raw=block, status="closed", mode=mode, user_edited=True, style=style))
    return paragraphs
