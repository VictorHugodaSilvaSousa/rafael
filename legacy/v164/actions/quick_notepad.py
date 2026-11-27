"""Lightweight floating quick-notepad for Rafael.

The window is deliberately local and declarative: it only edits one text file
under ``memory/notes`` and never executes or interprets its contents. The
instance is owned by the Qt main window, so opening it from a worker is done by
emitting a UI signal rather than creating Qt widgets in an asyncio thread.
"""
from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QFont, QTextCursor
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QMainWindow, QPushButton, QTextEdit, QVBoxLayout, QWidget


BASE_DIR = Path(__file__).resolve().parent.parent
NOTES_PATH = BASE_DIR / "memory" / "notes" / "quick_notes.txt"
MAX_NOTE_CHARS = 200_000


class QuickNotepad(QMainWindow):
    """A reusable always-on-top note window with low-frequency autosave."""

    def __init__(self, parent=None, notes_path: Path | None = None):
        super().__init__(parent)
        self._notes_path = Path(notes_path or NOTES_PATH)
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.setInterval(1200)
        self._save_timer.timeout.connect(self.save_now)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowCloseButtonHint
            | Qt.WindowType.WindowMinimizeButtonHint
        )
        self.setWindowTitle("Rafael — Bloco rápido")
        self.setWindowOpacity(0.96)
        self.resize(520, 380)

        root = QWidget(self)
        root.setStyleSheet(
            "QWidget { background:#061219; color:#d8f7ff; }"
            "QTextEdit { background:#071821; color:#e8fbff; border:1px solid #2a6a7a;"
            "border-radius:4px; padding:6px; }"
            "QPushButton { background:#0a2630; color:#8deaff; border:1px solid #2a6a7a;"
            "border-radius:3px; padding:4px 9px; }"
            "QPushButton:hover { background:#103944; }"
        )
        self.setCentralWidget(root)
        layout = QVBoxLayout(root)
        layout.setContentsMargins(9, 8, 9, 8)
        layout.setSpacing(6)

        header = QHBoxLayout()
        title = QLabel("NOTAS RÁPIDAS")
        title.setFont(QFont("Courier New", 9, QFont.Weight.Bold))
        header.addWidget(title)
        header.addStretch()
        self._status = QLabel("salvo localmente")
        self._status.setStyleSheet("color:#76aeb9; font-size:9px;")
        header.addWidget(self._status)
        layout.addLayout(header)

        self.editor = QTextEdit()
        self.editor.setAcceptRichText(False)
        self.editor.setFont(QFont("Segoe UI", 10))
        self.editor.setPlaceholderText("Digite uma ideia… ela será salva automaticamente.")
        self.editor.textChanged.connect(self._schedule_save)
        layout.addWidget(self.editor, stretch=1)

        buttons = QHBoxLayout()
        buttons.addStretch()
        save_btn = QPushButton("Salvar agora")
        save_btn.clicked.connect(self.save_now)
        buttons.addWidget(save_btn)
        close_btn = QPushButton("Fechar")
        close_btn.clicked.connect(self.close)
        buttons.addWidget(close_btn)
        layout.addLayout(buttons)
        self._load_notes()

    def _load_notes(self) -> None:
        try:
            if self._notes_path.is_file():
                self.editor.setPlainText(self._notes_path.read_text(encoding="utf-8")[:MAX_NOTE_CHARS])
        except (OSError, UnicodeError) as exc:
            self._status.setText(f"leitura falhou: {exc}")

    def _schedule_save(self) -> None:
        self._status.setText("alterações pendentes")
        self._save_timer.start()

    def save_now(self) -> None:
        text = self.editor.toPlainText()
        if len(text) > MAX_NOTE_CHARS:
            text = text[-MAX_NOTE_CHARS:]
        try:
            self._notes_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._notes_path.with_suffix(self._notes_path.suffix + ".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self._notes_path)
            self._status.setText("salvo localmente")
        except (OSError, UnicodeError) as exc:
            self._status.setText(f"falha ao salvar: {exc}")

    def set_text(self, text: str) -> None:
        """Substitui o conteúdo atual por um relatório, evitando duplicação em auditorias."""
        value = str(text or "")[:MAX_NOTE_CHARS]
        self.editor.blockSignals(True)
        try:
            self.editor.setPlainText(value)
            self.editor.moveCursor(QTextCursor.MoveOperation.End)
        finally:
            self.editor.blockSignals(False)
        self._status.setText("relatório carregado")
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._schedule_save()

    def append_text(self, text: str) -> None:
        value = " ".join(str(text or "").split())
        if not value:
            return
        current = self.editor.toPlainText().rstrip()
        self.editor.setPlainText((current + ("\n" if current else "") + value)[-MAX_NOTE_CHARS:])
        self.editor.moveCursor(QTextCursor.MoveOperation.End)
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        self.save_now()
        event.accept()


def notes_file_path() -> str:
    return str(NOTES_PATH)
