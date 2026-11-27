"""HUD mascote: um avatar pequeno sempre na tela, com um balãozinho para conversar e anexar arquivos.

Substitui a janela grande no dia a dia (``"hud": "mascot"`` na configuração, padrão). A
janela completa continua existindo, escondida: é ela que guarda o log, as configurações e
os sinais; o mascote só mostra a última fala, envia o texto e os anexos por ela.

* clique no avatar: abre/fecha o balão;
* arrastar o avatar: move o mascote;
* arrastar arquivos para cima, ou o clipe: anexa;
* botão direito: painel completo, mudo, sair.

O avatar é ``assets/mascot/avatar.png`` (imagem do usuário, fora do git). Sem ela, um
círculo com a inicial do assistente.
"""
from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QPoint, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QAction, QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLayout, QLineEdit, QMenu,
    QPushButton, QTextBrowser, QVBoxLayout, QWidget,
)

AVATAR_PATH = Path(__file__).resolve().parent / "assets" / "mascot" / "avatar.png"
AVATAR_SIZE = 84
BALLOON_WIDTH = 270
MAX_BALLOON_CHARS = 6000
REPLY_MAX_HEIGHT = 260  # acima disso o texto rola dentro do balão
EDGE_GAP = 10  # distância da borda da tela quando encostado
SETTINGS_PATH = Path(__file__).resolve().parent / "memory" / "ui_mascot.json"


def load_dock() -> dict:
    """Lado (left/right) e posição vertical guardados; padrão: direita, embaixo."""
    try:
        data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    side = data.get("side") if data.get("side") in ("left", "right") else "right"
    bottom = data.get("bottom") if isinstance(data.get("bottom"), int) else None
    return {"side": side, "bottom": bottom}


def save_dock(side: str, bottom: int) -> None:
    try:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS_PATH.write_text(json.dumps({"side": side, "bottom": int(bottom)}), encoding="utf-8")
    except OSError:
        pass  # sem permissão para gravar: o Rafael só não lembra o lado

STATE_COLORS = {
    "LISTENING": "#35c46a",
    "THINKING": "#f5a524",
    "SPEAKING": "#4aa8ff",
    "SLEEPING": "#8a8f98",
    "INITIALISING": "#8a8f98",
}

_BALLOON_STYLE = """
QFrame#balloon { background: #ffffff; border: 2px solid #4aa8ff; border-radius: 14px; }
QTextBrowser#reply { color: #1d2733; font-size: 12px; background: transparent; border: none; }
QLabel#files { color: #4a6b8a; font-size: 10px; }
QLineEdit { border: 1px solid #c9d6e2; border-radius: 9px; padding: 5px 8px; font-size: 12px;
            color: #1d2733; background: #f6f9fc; }
QPushButton { border: none; border-radius: 9px; background: #e8f2fc; font-size: 14px; padding: 4px 7px; }
QPushButton:hover { background: #d3e8fb; }
"""


def clean_reply(line: str, assistant: str = "Rafael") -> str:
    """Linha do log → texto do balão ('' = não mostrar)."""
    text = str(line or "").strip()
    if text.lower().startswith("you:") or text.lower().startswith("você"):
        return ""
    match = re.match(rf"^{re.escape(assistant)}(?: \([^)]*\))?:\s*(.*)$", text, re.S)
    if match:
        text = match.group(1)
    elif text.startswith(("SYS:", "ERR:")):
        text = text[4:].strip()
    else:
        return ""
    text = re.sub(r"[*_`#]+", "", text)
    text = "\n".join(" ".join(row.split()) for row in text.splitlines())
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text if len(text) <= MAX_BALLOON_CHARS else text[: MAX_BALLOON_CHARS - 1] + "…"


class _ReplyView(QTextBrowser):
    """Resposta completa: cresce até REPLY_MAX_HEIGHT e depois rola. Mesma API de texto do QLabel."""

    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setOpenExternalLinks(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setText(text)

    def text(self) -> str:
        return self.toPlainText()

    def setText(self, text: str) -> None:  # noqa: N802 (nome do Qt)
        self.setPlainText(text)
        self._fit()

    def _fit(self) -> None:
        self.document().setTextWidth(max(80, self.viewport().width() or BALLOON_WIDTH - 24))
        self.setFixedHeight(min(REPLY_MAX_HEIGHT, int(self.document().size().height()) + 8))
        self.verticalScrollBar().setValue(0)

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if self.document().textWidth() != self.viewport().width():
            self._fit()


class _Avatar(QWidget):
    clicked = pyqtSignal()

    def __init__(self, initial: str, parent=None):
        super().__init__(parent)
        self.setFixedSize(AVATAR_SIZE + 8, AVATAR_SIZE + 8)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._initial = (initial or "R")[:1].upper()
        self._ring = QColor(STATE_COLORS["SLEEPING"])
        self._pixmap = QPixmap(str(AVATAR_PATH)) if AVATAR_PATH.is_file() else QPixmap()
        self._press: QPoint | None = None
        self._dragged = False

    def set_ring(self, color: str) -> None:
        self._ring = QColor(color)
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(4, 4, AVATAR_SIZE, AVATAR_SIZE)
        path = QPainterPath()
        path.addEllipse(rect)
        painter.setClipPath(path)
        if self._pixmap.isNull():
            painter.fillPath(path, QBrush(QColor("#4aa8ff")))
            painter.setPen(QColor("#ffffff"))
            painter.setFont(QFont("Segoe UI", 30, QFont.Weight.Bold))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._initial)
        else:
            scaled = self._pixmap.scaled(AVATAR_SIZE, AVATAR_SIZE, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)
            painter.drawPixmap(4, 4, scaled)
        painter.setClipping(False)
        painter.setPen(QPen(self._ring, 4))
        painter.drawEllipse(rect)

    # arrastar move a janela inteira; clique curto abre o balão
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._press = event.globalPosition().toPoint()
            self._dragged = False

    def mouseMoveEvent(self, event) -> None:
        if self._press is None:
            return
        now = event.globalPosition().toPoint()
        if self._dragged or (now - self._press).manhattanLength() > 6:
            self._dragged = True
            window = self.window()
            window.move(window.pos() + now - self._press)
            self._press = now

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self._press is not None:
            if self._dragged:
                self.window().snap_to_edge()  # soltou: encosta na borda mais perto, nunca fica jogado no meio
            else:
                self.clicked.emit()
        self._press = None


class MascotWidget(QWidget):
    """Avatar + balão. Toda a lógica fica em callbacks; não conhece o resto do Rafael."""

    def __init__(self, assistant: str, on_send: Callable[[str], None], on_files: Callable[[list[str]], None],
                 on_open_panel: Callable[[], None], on_toggle_mute: Callable[[], None],
                 on_quit: Callable[[], None], on_stop: Callable[[], None] | None = None):
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                         | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self._assistant = assistant or "Rafael"
        self._on_send, self._on_files = on_send, on_files
        self._on_open_panel, self._on_toggle_mute, self._on_quit = on_open_panel, on_toggle_mute, on_quit
        self._on_stop = on_stop

        self.balloon = QFrame(self)
        self.balloon.setObjectName("balloon")
        self.balloon.setFixedWidth(BALLOON_WIDTH)
        self.balloon.setStyleSheet(_BALLOON_STYLE)
        self.reply = _ReplyView(f"Oi! Sou o {self._assistant}. Escreva aqui embaixo.", self.balloon)
        self.reply.setObjectName("reply")
        self.files = QLabel("", self.balloon)
        self.files.setObjectName("files")
        self.files.setWordWrap(True)
        self.files.hide()
        self.input = QLineEdit(self.balloon)
        self.input.setPlaceholderText("Escreva para o " + self._assistant + "…")
        self.input.returnPressed.connect(self._send)
        self.attach = QPushButton("📎", self.balloon)
        self.attach.setToolTip("Anexar arquivos")
        self.attach.clicked.connect(self._browse)
        self.stop = QPushButton("⏹", self.balloon)
        self.stop.setToolTip("Interromper: para a fala e as tarefas em andamento")
        self.stop.clicked.connect(self._stop)
        row = QHBoxLayout()
        row.setSpacing(5)
        row.addWidget(self.input, 1)
        row.addWidget(self.stop)
        row.addWidget(self.attach)
        box = QVBoxLayout(self.balloon)
        box.setContentsMargins(11, 9, 11, 9)
        box.setSpacing(6)
        box.addWidget(self.reply)
        box.addWidget(self.files)
        box.addLayout(row)

        self.avatar = _Avatar(self._assistant, self)
        self.avatar.clicked.connect(self.toggle_balloon)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)
        layout.setSpacing(4)
        # A janela acompanha o layout (balão aberto/fechado, texto quebrando): sem isso o Qt avisa
        # 'Unable to set geometry' porque o tamanho pedido ficava menor que o mínimo do layout.
        layout.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self._layout = layout
        layout.addWidget(self.balloon, 0, Qt.AlignmentFlag.AlignRight)
        layout.addWidget(self.avatar, 0, Qt.AlignmentFlag.AlignRight)
        layout.activate()
        self._side = load_dock()["side"]
        self._place_bottom_right()

    # ── posição ──────────────────────────────────────────────────────────

    def _area(self):
        screen = self.screen() or QApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else None

    def _apply_side(self) -> None:
        align = Qt.AlignmentFlag.AlignLeft if self._side == "left" else Qt.AlignmentFlag.AlignRight
        self._layout.setAlignment(self.balloon, align)
        self._layout.setAlignment(self.avatar, align)
        self._layout.activate()

    def _corner(self) -> QPoint:
        rect = self.avatar.geometry()
        return self.mapToGlobal(rect.bottomLeft() if self._side == "left" else rect.bottomRight())

    def _clamp(self) -> None:
        """Mantém a janela inteira dentro da área útil da tela (balão que cresce não sai pelo topo)."""
        area = self._area()
        if area is None:
            return
        x = min(max(self.x(), area.left()), max(area.left(), area.right() - self.width() + 1))
        y = min(max(self.y(), area.top()), max(area.top(), area.bottom() - self.height() + 1))
        if (x, y) != (self.x(), self.y()):
            self.move(x, y)

    def _place_bottom_right(self, side: str | None = None, bottom: int | None = None) -> None:
        """Encosta na borda (direita por padrão) na altura guardada; sem altura guardada, embaixo."""
        area = self._area()
        if area is None:
            return
        self._side = side or self._side
        self._apply_side()
        saved = load_dock()["bottom"] if bottom is None else bottom
        floor = area.bottom() - EDGE_GAP if saved is None else min(saved + 4, area.bottom() - EDGE_GAP)
        x = area.left() + EDGE_GAP if self._side == "left" else area.right() - self.width() - EDGE_GAP + 1
        self.move(x, floor - self.height() + 1)
        self._clamp()

    def snap_to_edge(self) -> None:
        """Depois de arrastar: vai para a borda esquerda ou direita, a que estiver mais perto do avatar."""
        area = self._area()
        if area is None:
            return
        middle = self.mapToGlobal(self.avatar.geometry().center()).x()
        side = "left" if middle < area.center().x() else "right"
        bottom = self.mapToGlobal(self.avatar.geometry().bottomLeft()).y()
        self._place_bottom_right(side, bottom)
        save_dock(self._side, bottom)

    def _keep_avatar_anchored(self, change) -> None:
        """Abrir/fechar o balão muda a altura; o avatar fica no mesmo lugar da tela."""
        anchor = self._corner()
        change()
        self.layout().activate()
        self.move(self.pos() + anchor - self._corner())
        self._clamp()

    def _dock(self, side: str) -> None:
        self._place_bottom_right(side, None)
        save_dock(self._side, self.mapToGlobal(self.avatar.geometry().bottomLeft()).y())

    def toggle_balloon(self) -> None:
        self._keep_avatar_anchored(lambda: self.balloon.setVisible(not self.balloon.isVisible()))
        if self.balloon.isVisible():
            self.input.setFocus()

    # ── entradas do Rafael ───────────────────────────────────────────────

    def on_log(self, line: str) -> None:
        text = clean_reply(line, self._assistant)
        if not text:
            return

        def change() -> None:
            self.reply.setText(text)
            self.balloon.show()

        self._keep_avatar_anchored(change)

    def on_state(self, state: str) -> None:
        self.avatar.set_ring(STATE_COLORS.get(str(state).upper(), STATE_COLORS["SLEEPING"]))

    # ── ações do usuário ─────────────────────────────────────────────────

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self._keep_avatar_anchored(lambda: self.reply.setText("…"))
        self._on_send(text)

    def set_files(self, paths: list[str]) -> None:
        names = [Path(path).name for path in paths if Path(path).is_file()]
        if not names:
            return
        shown = ", ".join(names[:3]) + (f" +{len(names) - 3}" if len(names) > 3 else "")

        def change() -> None:
            self.files.setText("📎 " + shown)
            self.files.show()
            self.balloon.show()

        self._keep_avatar_anchored(change)
        self._on_files([str(path) for path in paths])

    def _stop(self) -> None:
        """Botão interromper: corta a fala e cancela o que o Rafael e os agentes estão fazendo."""
        if self._on_stop is not None:
            self._on_stop()
        self._keep_avatar_anchored(lambda: self.reply.setText("Parei."))

    def _browse(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, f"Anexar arquivos para o {self._assistant}", str(Path.home()))
        if paths:
            self.set_files(paths)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.set_files(paths)
            event.acceptProposedAction()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        for label, callback in (("Abrir painel completo", self._on_open_panel),
                                ("Ligar/desligar mudo", self._on_toggle_mute),
                                ("Encostar na esquerda", lambda: self._dock("left")),
                                ("Encostar na direita", lambda: self._dock("right")),
                                ("Sair", self._on_quit)):
            action = QAction(label, menu)
            action.triggered.connect(lambda _checked=False, cb=callback: cb())
            menu.addAction(action)
        menu.exec(event.globalPos())
