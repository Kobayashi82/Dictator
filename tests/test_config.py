"""Ajustes: un archivo dañado o con valores raros no impide abrir el programa ni pierde lo que había."""

import json

from dictador.config import Settings


def test_new_settings_are_kept(tmp_path):
    path = tmp_path / "config.json"
    Settings(corrector_enabled=False, window_geometry="AAAA").save(path)
    loaded = Settings.load(path)
    assert loaded.corrector_enabled is False and loaded.window_geometry == "AAAA"


def test_settings_of_older_versions_keep_the_corrector_on(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"onboarding_done": True, "managed_enabled": True}), "utf-8")
    assert Settings.load(path).corrector_enabled is True


def test_damaged_file_is_kept_apart(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"glossary": ["Macondo"', "utf-8")
    assert Settings.load(path) == Settings()
    assert "Macondo" in (tmp_path / "config.damaged.json").read_text("utf-8")


def test_values_of_another_type_fall_back_to_the_default(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"font_size": "grande", "vad_threshold": 1, "live_text": 0, "glossary": None,
                                "mode": "otro", "autosave_s": 30}), "utf-8")
    s = Settings.load(path)
    assert (s.font_size, s.live_text, s.glossary, s.mode) == (14, True, [], "prosa")
    assert s.vad_threshold == 1 and s.autosave_s == 30
