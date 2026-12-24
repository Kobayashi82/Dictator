"""Un solo Dictador abierto: el segundo le pasa el documento al primero."""

import os
import subprocess
import sys
import time
import uuid

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from dictador.single import SingleInstance, hand_over

CLIENT = "import sys; from dictador.single import hand_over; sys.exit(0 if hand_over(sys.argv[1], sys.argv[2]) else 3)"


@pytest.fixture
def app():
    return QApplication.instance() or QApplication([])


def run_second(app, file, name):
    p = subprocess.Popen([sys.executable, "-c", CLIENT, file, name])
    end = time.monotonic() + 20
    while p.poll() is None and time.monotonic() < end:
        app.processEvents()
        time.sleep(0.01)
    return p.wait(timeout=1)


def test_second_one_hands_over_its_document(app):
    name = "Dictador-prueba-" + uuid.uuid4().hex
    assert not hand_over("nada.txt", name)  # todavía no hay ninguno
    first = SingleInstance(name=name)
    got = []
    first.opened.connect(got.append)
    assert run_second(app, "D:\\Mis cosas\\año nuevo.txt", name) == 0
    assert run_second(app, "", name) == 0
    assert got == ["D:\\Mis cosas\\año nuevo.txt", ""]
    first.close()
    assert not hand_over("", name)
