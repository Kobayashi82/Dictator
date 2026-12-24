"""Sincronización editor ↔ modelo, sin ventana (QT_QPA_PLATFORM=offscreen)."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QApplication

from dictador.doc.model import DocumentModel, Paragraph
from dictador.ui.editor import DictationEditor, diff_ranges


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ed(app):
    model = DocumentModel()
    editor = DictationEditor(model)
    return model, editor


def blocks(editor):
    out = []
    b = editor.document().firstBlock()
    while b.isValid():
        out.append(b.text().replace(" ", "\n"))
        b = b.next()
    return out


def type_at(editor, position, text, select_to=None):
    c = QTextCursor(editor.document())
    c.setPosition(position)
    if select_to is not None:
        c.setPosition(select_to, QTextCursor.MoveMode.KeepAnchor)
    c.insertText(text)
    editor.reconcile()


def test_dictation_appends_and_closes(ed):
    model, editor = ed
    model.append_sentence("Hola.", "prosa")
    model.append_sentence("Qué tal.", "prosa")
    assert blocks(editor) == ["Hola. Qué tal."]
    model.close_paragraph(correct=True)
    model.append_sentence("Otro.", "prosa")
    assert blocks(editor) == ["Hola. Qué tal.", "Otro."]
    assert [p.status for p in model.paragraphs] == ["pending", "dictating"]


def test_poetry_lines_stay_in_one_block(ed):
    model, editor = ed
    model.append_sentence("Verde que te quiero verde", "poesia")
    model.append_sentence("verde viento", "poesia")
    assert editor.document().blockCount() == 1
    assert blocks(editor) == ["Verde que te quiero verde\nverde viento"]


def test_correction_replaces_text(ed):
    model, editor = ed
    p = model.append_sentence("era una vez", "prosa")
    model.close_paragraph(correct=True)
    model.set_status(p.id, "correcting")
    assert model.apply_correction(p.id, "era una vez", "Era una vez.")
    assert blocks(editor) == ["Era una vez."]
    model.revert(p.id)
    assert blocks(editor) == ["era una vez"]


def test_user_edit_marks_paragraph(ed):
    model, editor = ed
    p = model.append_sentence("Uno.", "prosa")
    model.close_paragraph(correct=True)
    model.append_sentence("Dos.", "prosa")
    type_at(editor, 0, "X")
    assert p.user_edited and p.text == "XUno."
    assert p.status == "edited"
    # Una corrección que llega tarde se descarta.
    assert not model.apply_correction(p.id, "Uno.", "UNO.")
    assert blocks(editor) == ["XUno.", "Dos."]


def test_user_split_and_merge(ed):
    model, editor = ed
    model.append_sentence("Primera frase. Segunda frase.", "prosa")
    model.close_paragraph(correct=False)
    type_at(editor, len("Primera frase."), "\n", select_to=len("Primera frase. "))
    assert [p.text for p in model.paragraphs] == ["Primera frase.", "Segunda frase."]
    assert len({p.id for p in model.paragraphs}) == 2
    # Unir de nuevo: el segundo párrafo desaparece del modelo.
    type_at(editor, len("Primera frase."), " ", select_to=len("Primera frase.") + 1)
    assert [p.text for p in model.paragraphs] == ["Primera frase. Segunda frase."]


def test_typing_after_dictating_paragraph_closes_it(ed):
    model, editor = ed
    p = model.append_sentence("Dictando.", "prosa")
    end = editor.document().characterCount() - 1
    type_at(editor, end, "\nEscrito a mano")
    assert p.status == "pending"
    assert model.paragraphs[-1].text == "Escrito a mano"
    # El siguiente dictado va a un párrafo nuevo, al final.
    model.append_sentence("Más dictado.", "prosa")
    assert blocks(editor) == ["Dictando.", "Escrito a mano", "Más dictado."]


def test_dictation_reuses_trailing_empty_line(ed):
    model, editor = ed
    model.append_sentence("Uno.", "prosa")
    model.close_paragraph(correct=False)
    type_at(editor, editor.document().characterCount() - 1, "\n")
    assert len(model.paragraphs) == 2
    model.append_sentence("Dos.", "prosa")
    assert blocks(editor) == ["Uno.", "Dos."]
    assert model.paragraphs[-1].status == "dictating" and not model.paragraphs[-1].user_edited


def test_dictation_keeps_user_cursor(ed):
    model, editor = ed
    model.append_sentence("Uno.", "prosa")
    model.close_paragraph(correct=False)
    model.append_sentence("Dos.", "prosa")
    cursor = editor.textCursor()
    cursor.setPosition(2)
    editor.setTextCursor(cursor)
    model.append_sentence("Tres.", "prosa")
    assert editor.textCursor().position() == 2


def test_delete_everything(ed):
    model, editor = ed
    model.append_sentence("Uno.", "prosa")
    model.close_paragraph(correct=False)
    model.append_sentence("Dos.", "prosa")
    type_at(editor, 0, "", select_to=editor.document().characterCount() - 1)
    assert [p.text for p in model.paragraphs if p.text] == []
    model.append_sentence("Nuevo.", "prosa")
    assert [b for b in blocks(editor) if b] == ["Nuevo."]


def test_rebuild_from_loaded_document(ed):
    model, editor = ed
    model.load([Paragraph(raw="Título", status="closed", style="title"), Paragraph(raw="a\nb", mode="poesia", status="closed")])
    assert blocks(editor) == ["Título", "a\nb"]
    model.remove(model.paragraphs[0].id)
    assert blocks(editor) == ["a\nb"]


def test_delete_last_sentence(ed):
    model, editor = ed
    model.append_sentence("Uno.", "prosa")
    model.append_sentence("Dos.", "prosa")
    assert model.delete_last_sentence()
    assert blocks(editor) == ["Uno."]


def test_diff_ranges():
    old = "hola que tal estas"
    new = "Hola, ¿qué tal estás?"
    ranges = diff_ranges(old, new)
    changed = [new[a:b] for a, b in ranges]
    assert "tal" not in " ".join(changed)
    assert any("qué" in c for c in changed)


# -- texto en vivo --------------------------------------------------------------------------------------------------


def test_partial_in_empty_document_is_not_part_of_model(ed):
    model, editor = ed
    editor.set_partial("hola qué")
    assert blocks(editor) == ["hola qué"]
    editor.reconcile()
    assert model.paragraphs == []
    editor.set_partial("")
    assert blocks(editor) == [""]


def test_partial_follows_dictating_paragraph(ed):
    model, editor = ed
    model.append_sentence("Uno.", "prosa")
    editor.set_partial("dos tres")
    assert blocks(editor) == ["Uno. dos tres"]
    model.append_sentence("Dos tres.", "prosa")  # la frase se cierra…
    assert blocks(editor) == ["Uno. Dos tres. dos tres"]  # …y el en vivo sigue detrás hasta que llega el vacío
    editor.set_partial("")
    assert blocks(editor) == ["Uno. Dos tres."]
    assert model.paragraphs[0].text == "Uno. Dos tres."


def test_partial_after_closed_paragraph_gets_its_own_block(ed):
    model, editor = ed
    model.append_sentence("Uno.", "prosa")
    model.close_paragraph(correct=False)
    editor.set_partial("empieza otro")
    assert blocks(editor) == ["Uno.", "empieza otro"]
    editor.set_partial("empieza otro párrafo")
    assert blocks(editor) == ["Uno.", "empieza otro párrafo"]
    model.append_sentence("Empieza otro párrafo.", "prosa")
    editor.set_partial("")
    assert blocks(editor) == ["Uno.", "Empieza otro párrafo."]
    assert [p.text for p in model.paragraphs] == ["Uno.", "Empieza otro párrafo."]


def test_partial_in_poetry_goes_on_new_line(ed):
    model, editor = ed
    model.append_sentence("Verde que te quiero verde.", "poesia")
    editor.set_partial("verde viento")
    assert blocks(editor) == ["Verde que te quiero verde.\nverde viento"]


def test_user_edit_with_partial_on_screen(ed):
    model, editor = ed
    p = model.append_sentence("Uno.", "prosa")
    editor.set_partial("en vivo")
    type_at(editor, 0, "X")
    assert p.text == "XUno."
    assert blocks(editor) == ["XUno. en vivo"]


def test_partial_survives_correction_of_previous_paragraph(ed):
    model, editor = ed
    p = model.append_sentence("uno", "prosa")
    model.close_paragraph(correct=True)
    editor.set_partial("sigo")
    model.set_status(p.id, "correcting")
    model.apply_correction(p.id, "uno", "Uno.")
    assert blocks(editor) == ["Uno.", "sigo"]


def test_paragraph_stays_laid_out_after_status_change(ed):
    """Al cerrar un párrafo largo (solo cambia el formato) el texto no puede quedarse sin maquetar: desaparecía de
    la pantalla hasta el siguiente cambio."""
    model, editor = ed
    editor.resize(800, 600)
    editor.show()  # sin mostrarse, Qt no maqueta nada
    model.append_sentence("Una frase bastante larga que ocupa varias líneas. " * 20, "prosa")
    layout = editor.document().documentLayout()

    def lines():
        block = editor.document().firstBlock()
        layout.blockBoundingRect(block)
        return block.layout().lineCount()

    assert lines() > 1
    model.close_paragraph(correct=True)  # dictating → pending: solo cambia el color
    assert lines() > 1
    editor.highlight_changes = False
    editor.refresh_formats()
    assert lines() > 1


def test_changing_document_during_the_flash(app, ed):
    """Con el destello de «corregido» en marcha, abrir otro documento o borrar el párrafo cerraba el programa."""
    import time

    model, editor = ed
    editor.resize(500, 400)
    editor.show()

    def pump(seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            app.processEvents()
            time.sleep(0.005)

    def lose_all():
        model.load([])

    def lose_one():
        model.remove(p.id)

    def erase():
        editor.selectAll()
        editor.textCursor().removeSelectedText()

    for lose in (lose_all, lose_one, erase):
        p = Paragraph(raw="hola", corrected="Hola.", status="corrected")
        model.load([p] if lose is not lose_one else [Paragraph(raw="Uno.", status="closed"), p])
        editor.flash(p.id)
        pump(0.1)
        assert editor.extraSelections()
        lose()
        pump(0.1)
        assert not editor.extraSelections()
    editor.hide()
