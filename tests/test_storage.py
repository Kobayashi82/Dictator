import json

import pytest

from dictador.doc import storage
from dictador.doc.model import Paragraph


def sample():
    return [
        Paragraph(raw="El viejo y el mar", status="closed", style="title"),
        Paragraph(raw="era un viejo que pescaba solo", corrected="Era un viejo que pescaba solo.", status="corrected"),
        Paragraph(raw="Verso uno\nverso dos", status="rejected", mode="poesia", reason="cambia el número de versos"),
        Paragraph(raw="texto original", corrected="Texto a mano.", status="edited", user_edited=True),
        Paragraph(raw="sigo hablando", status="dictating"),
    ]


def test_roundtrip_keeps_every_field(tmp_path):
    path = tmp_path / "doc.dictado"
    paragraphs = sample()
    storage.save(path, paragraphs, "poesia", ["Santiago", "Manolín"])
    loaded, mode, glossary = storage.load(path)
    assert mode == "poesia"
    assert glossary == ["Santiago", "Manolín"]
    assert [p.to_dict() for p in loaded] == [p.to_dict() for p in paragraphs]


def test_correcting_becomes_pending_on_load(tmp_path):
    path = tmp_path / "doc.dictado"
    storage.save(path, [Paragraph(raw="a", status="correcting")], "prosa", [])
    loaded, _, _ = storage.load(path)
    assert loaded[0].status == "pending"


def test_created_is_preserved_on_resave(tmp_path):
    path = tmp_path / "doc.dictado"
    storage.save(path, [], "prosa", [])
    created = json.loads(path.read_text(encoding="utf-8"))["created"]
    storage.save(path, sample(), "prosa", [])
    assert json.loads(path.read_text(encoding="utf-8"))["created"] == created


@pytest.mark.parametrize("content", ["no es json", json.dumps({"format": "otro"}), json.dumps([1, 2])])
def test_invalid_files_raise(tmp_path, content):
    path = tmp_path / "x.dictado"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(storage.StorageError):
        storage.load(path)


def test_newer_version_is_rejected(tmp_path):
    path = tmp_path / "x.dictado"
    path.write_text(json.dumps({"format": "dictado", "version": 99, "paragraphs": []}), encoding="utf-8")
    with pytest.raises(storage.StorageError):
        storage.load(path)


def test_visible_text():
    p = sample()
    assert p[1].text == "Era un viejo que pescaba solo."
    p[1].show_raw = True
    assert p[1].text == "era un viejo que pescaba solo"
    assert p[2].text == "Verso uno\nverso dos"  # rechazado: se ve el crudo
    assert p[3].text == "Texto a mano."


def test_export_text_and_markdown():
    p = sample()
    txt = storage.export_text(p)
    assert txt.split("\n\n")[1] == "Era un viejo que pescaba solo."
    md = storage.export_markdown(p)
    assert md.startswith("# El viejo y el mar\n\n")
    assert "Verso uno  \nverso dos" in md


def test_export_docx(tmp_path):
    from docx import Document

    path = tmp_path / "out.docx"
    notes = Paragraph(raw="- pan\n- leche", status="closed", mode="notas")
    storage.export(path, sample() + [notes])
    doc = Document(str(path))
    texts = [par.text for par in doc.paragraphs]
    assert texts[0] == "El viejo y el mar"
    assert doc.paragraphs[0].style.name.startswith("Heading")
    assert "Era un viejo que pescaba solo." in texts
    assert "pan" in texts and "leche" in texts


def test_import_text_and_markdown(tmp_path):
    md = tmp_path / "a.md"
    md.write_text("# Título\n\nPrimer párrafo\nsigue.\n\n\nSegundo  \ncon salto.\n", encoding="utf-8")
    ps = storage.import_text(md)
    assert [p.style for p in ps] == ["title", "normal", "normal"]
    assert ps[0].text == "Título"
    assert ps[2].text == "Segundo\ncon salto."
    assert all(p.user_edited and p.status == "closed" for p in ps)

    txt = tmp_path / "b.txt"
    txt.write_bytes("Uno.\r\n\r\nDós.\r\n".encode("cp1252"))
    assert [p.text for p in storage.import_text(txt)] == ["Uno.", "Dós."]


def test_text_document_roundtrip(tmp_path):
    path = tmp_path / "doc.txt"
    storage.save_text(path, sample())
    assert path.read_bytes().startswith("El viejo y el mar\r\n\r\nEra un viejo".encode())
    loaded, mode, glossary = storage.open_document(path, "poesia")
    assert (mode, glossary) == ("poesia", [])
    assert [p.text for p in loaded] == [p.text for p in sample()]
    before = path.read_bytes()
    storage.save_text(path, loaded)
    assert path.read_bytes() == before


def test_text_from_other_programs(tmp_path):
    path = tmp_path / "a.txt"
    for data in ("\ufeffAño\r\n  sangrado".encode("utf-16-le"), "Año\r\n  sangrado".encode("cp1252"),
                 "\ufeffAño\n  sangrado".encode()):
        path.write_bytes(data)
        assert storage.export_text(storage.import_text(path)) == "Año\n  sangrado\n"
    path.write_bytes(b"")
    assert storage.import_text(path) == []
    path.write_bytes(b"PK\x03\x04\x00\x00\x00")  # un .docx con el nombre cambiado
    with pytest.raises(storage.StorageError):
        storage.import_text(path)
    with pytest.raises(storage.StorageError):
        storage.open_document(tmp_path / "no-existe.txt", "prosa")


def test_failed_save_keeps_the_previous_document(tmp_path, monkeypatch):
    path = tmp_path / "doc.txt"
    storage.save_text(path, [Paragraph(raw="Lo de antes.", status="closed")])

    def fail(_a, _b):
        raise PermissionError("en uso")

    monkeypatch.setattr(storage.os, "replace", fail)
    with pytest.raises(OSError):
        storage.save_text(path, [Paragraph(raw="Lo nuevo.", status="closed")])
    assert path.read_text("utf-8") == "Lo de antes.\n"
    assert [p.name for p in tmp_path.iterdir()] == ["doc.txt"]


def test_old_dictado_files_still_open(tmp_path):
    path = tmp_path / "viejo.dictado"
    path.write_text(json.dumps({"format": "dictado", "version": 1, "mode": "prosa", "paragraphs": [{"raw": "Hola."}]}),
                    encoding="utf-8")
    paragraphs, mode, _ = storage.open_document(path, "poesia")
    assert [p.text for p in paragraphs] == ["Hola."] and mode == "prosa"
    storage.save_document(path, paragraphs, mode, ["Santiago"])
    assert storage.load(path)[1:] == ("prosa", ["Santiago"])


def test_what_each_kind_of_file_keeps(tmp_path):
    kinds = {k: (storage.saves_in_place(k), storage.keeps_everything(k)) for k in ("a.dictador", "a.DICTADO", "a.txt", "a.md")}
    assert kinds == {"a.dictador": (True, True), "a.DICTADO": (True, True), "a.txt": (True, False), "a.md": (False, False)}
    storage.save_document(tmp_path / "a.txt", sample(), "prosa", ["Santiago"])
    assert (tmp_path / "a.txt").read_text("utf-8") == storage.export_text(sample())


def test_old_folders_are_migrated(tmp_path, monkeypatch):
    from dictador import config

    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    (tmp_path / "local" / "Dictado" / "models").mkdir(parents=True)
    (tmp_path / "roaming" / "Dictado").mkdir(parents=True)
    config.migrate_old_folders()
    assert (tmp_path / "local" / "Dictador" / "models").is_dir()
    assert (tmp_path / "roaming" / "Dictador").is_dir()
    assert not (tmp_path / "local" / "Dictado").exists()
