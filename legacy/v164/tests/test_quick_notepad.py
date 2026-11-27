from __future__ import annotations

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def test_quick_notepad_saves_and_appends_locally(tmp_path):
    from PyQt6.QtWidgets import QApplication
    from actions.quick_notepad import QuickNotepad

    app = QApplication.instance() or QApplication([])
    path = tmp_path / "quick_notes.txt"
    window = QuickNotepad(notes_path=path)
    window.editor.setPlainText("primeira ideia")
    window.save_now()
    assert path.read_text(encoding="utf-8") == "primeira ideia"

    window.append_text("segunda ideia")
    window.save_now()
    assert path.read_text(encoding="utf-8") == "primeira ideia\nsegunda ideia"
    window.close()
    app.processEvents()
