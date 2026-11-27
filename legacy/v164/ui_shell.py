"""Casca da interface: menu lateral escuro com destaque verde-limão e páginas (Início, Tarefas, Equipe, Meu PC, Ajustes).

A tela atual do Rafael (HUD, conversa, painéis) vira a página "Início" sem mudar nada dentro dela; as outras páginas são
novas e leem os dados que já existem (Kanban, Sala das IAs, organizador do escritório, config). Nada aqui apaga arquivos:
"Ordenar escritório" só move para pastas por tipo e antes mostra a prévia; "Faxina" move para a quarentena.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (QAbstractButton, QButtonGroup, QColorDialog, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QMessageBox,
                             QPushButton, QScrollArea, QSlider, QStackedWidget, QVBoxLayout, QWidget)

from core import device_profile, theme

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config" / "api_keys.json"

BG, SIDE, CARD, LINE = "#0b0d0c", "#101312", "#161a18", "#232826"
TEXT, DIM, LIME = "#eef2ee", "#8a948d", "#c6f432"

def build_qss() -> str:
    """Folha de estilo do menu lateral e das páginas, com a paleta atual."""
    return f"""
QWidget#shell {{ background: {BG}; }}
QFrame#side {{ background: {SIDE}; border-right: 1px solid {LINE}; }}
QLabel {{ color: {TEXT}; background: transparent; font-family: 'Segoe UI'; }}
QLabel#dim {{ color: {DIM}; }}
QLabel#title {{ font-size: 26px; font-weight: 700; }}
QLabel#section {{ color: {DIM}; font-size: 10px; letter-spacing: 2px; font-weight: 600; }}
QPushButton#nav {{ color: {DIM}; background: transparent; border: none; text-align: left; padding: 10px 14px;
                   border-radius: 10px; font: 600 13px 'Segoe UI'; }}
QPushButton#nav:hover {{ color: {TEXT}; background: {CARD}; }}
QPushButton#nav:checked {{ color: {ON}; background: {LIME}; }}
QPushButton#cta {{ color: {ON}; background: {LIME}; border: none; border-radius: 14px; padding: 7px 16px; font: 700 12px 'Segoe UI'; }}
QPushButton#cta:hover {{ background: {LIME_HOVER}; }}
QPushButton#ghost {{ color: {TEXT}; background: transparent; border: 1px solid {LINE}; border-radius: 14px; padding: 7px 16px;
                     font: 600 12px 'Segoe UI'; }}
QPushButton#ghost:hover {{ border-color: {LIME}; color: {LIME}; }}
QWidget#row {{ background: transparent; }}
QLineEdit#chatinput {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; border-radius: 14px; padding: 9px 14px;
                       font: 13px 'Segoe UI'; }}
QLineEdit#chatinput:focus {{ border-color: {LIME}; }}
QFrame#card {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }}
QListWidget {{ background: transparent; color: {TEXT}; border: none; font: 12px 'Segoe UI'; }}
QListWidget::item {{ padding: 5px 2px; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; height: 0; width: 0; }}
QScrollBar:horizontal {{ height: 0; }}
QScrollArea#page,QScrollArea#page > QWidget, QWidget#pagebody {{ border: none; background: {BG}; }}
QComboBox {{ background: {BG}; color: {TEXT}; border: 1px solid {LINE}; border-radius: 10px; padding: 5px 12px; min-width: 150px; font: 12px 'Segoe UI'; }}
QComboBox:hover, QComboBox:focus {{ border-color: {LIME}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; selection-background-color: {LIME}; selection-color: {ON}; outline: none; }}
QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {LIME}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {LIME}; width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; }}
"""


def set_palette(pal: dict[str, str]) -> None:
    """Troca as cores do menu lateral (vale para tudo que for desenhado depois)."""
    global BG, SIDE, CARD, LINE, TEXT, DIM, LIME, ON, LIME_HOVER
    BG, CARD, LINE, TEXT, DIM, LIME, ON = pal["bg"], pal["card"], pal["line"], pal["text"], pal["dim"], pal["accent"], pal["on_accent"]
    SIDE = theme.mix(BG, CARD, 0.5)
    LIME_HOVER = theme.mix(LIME, "#ffffff", 0.25)


ON, LIME_HOVER = "#0b0d0c", "#d8ff5a"
QSS = build_qss()


class Toggle(QAbstractButton):
    """Interruptor redondo (verde quando ligado)."""

    changed = pyqtSignal(bool)

    def __init__(self, on: bool = False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(on)
        self.setFixedSize(46, 26)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggled.connect(self.changed.emit)

    def sizeHint(self) -> QSize:
        return QSize(46, 26)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(LIME if self.isChecked() else "#2b312e"))
        painter.drawRoundedRect(QRectF(0, 0, 46, 26), 13, 13)
        painter.setBrush(QColor(BG if self.isChecked() else "#6d776f"))
        painter.drawEllipse(QRectF(23 if self.isChecked() else 3, 3, 20, 20))


def _label(text: str, name: str = "") -> QLabel:
    label = QLabel(text)
    if name:
        label.setObjectName(name)
    label.setWordWrap(True)
    return label


def _card() -> tuple[QFrame, QVBoxLayout]:
    frame = QFrame()
    frame.setObjectName("card")
    box = QVBoxLayout(frame)
    box.setContentsMargins(16, 14, 16, 14)
    box.setSpacing(8)
    return frame, box


def _row(title: str, hint: str, widget: QWidget) -> QWidget:
    holder = QWidget()
    line = QHBoxLayout(holder)
    line.setContentsMargins(0, 4, 0, 4)
    text = QVBoxLayout()
    text.setSpacing(2)
    text.addWidget(_label(title))
    text.addWidget(_label(hint, "dim"))
    line.addLayout(text, 1)
    line.addWidget(widget, 0, Qt.AlignmentFlag.AlignVCenter)
    return holder


def _list(min_height: int) -> QListWidget:
    widget = QListWidget()
    widget.setMinimumHeight(min_height)
    widget.setWordWrap(True)
    widget.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return widget


class Page(QScrollArea):
    """Página com título, subtítulo e uma coluna de cartões."""

    def __init__(self, title: str, subtitle: str):
        super().__init__()
        self.setObjectName("page")
        self.setWidgetResizable(True)
        inner = QWidget()
        inner.setObjectName("pagebody")
        self.col = QVBoxLayout(inner)
        self.col.setContentsMargins(30, 26, 30, 26)
        self.col.setSpacing(12)
        self.col.addWidget(_label(title, "title"))
        self.col.addWidget(_label(subtitle, "dim"))
        self.col.addSpacing(8)
        self.setWidget(inner)

    def refresh(self) -> None:  # páginas com dados sobrescrevem
        pass

    def finish(self) -> None:
        self.col.addStretch(1)


# ----------------------------------------------------------------------------------------------- páginas
class TasksPage(Page):
    def __init__(self):
        super().__init__("Tarefas", "O quadro da equipe: o que cada IA está fazendo agora.")
        self.lists: dict[str, QListWidget] = {}
        for status, name in (("todo", "A FAZER"), ("doing", "FAZENDO"), ("done", "FEITAS"), ("failed", "COM ERRO")):
            card, box = _card()
            box.addWidget(_label(name, "section"))
            widget = _list(70)
            self.lists[status] = widget
            box.addWidget(widget)
            self.col.addWidget(card)
        self.finish()

    def refresh(self) -> None:
        try:
            from core.kanban import kanban

            cards = kanban().cards()
        except Exception:
            cards = []
        for status, widget in self.lists.items():
            widget.clear()
            rows = [c for c in cards if c.get("status") == status][-12:]
            for card in reversed(rows):
                widget.addItem(f"{card.get('agent', '?')}: {card.get('title', '')}" + (f"  —  {card['result'][:80]}" if card.get("result") and status != "todo" else ""))
            if not rows:
                widget.addItem("—")


class TeamPage(Page):
    def __init__(self):
        super().__init__("Equipe", "As IAs auxiliares e a conversa delas na Sala.")
        self.agents, abox = _card()
        self.col.addWidget(self.agents)
        self.room, rbox = _card()
        rbox.addWidget(_label("SALA", "section"))
        self.feed = _list(220)
        rbox.addWidget(self.feed)
        self.col.addWidget(self.room)
        self._abox = abox
        self.finish()

    def refresh(self) -> None:
        try:
            from core.stark_crew import AGENTS, crew, format_line

            if self._abox.count() == 0:
                self._abox.addWidget(_label("AGENTES", "section"))
                for name, role in AGENTS.items():
                    self._abox.addWidget(_label(f"{name}  —  {role}"))
            self.feed.clear()
            for row in reversed(crew().board.recent(25)):
                self.feed.addItem(format_line(row))
        except Exception:
            self.feed.clear()
            self.feed.addItem("Sala indisponível agora.")


class PCPage(Page):
    def __init__(self):
        super().__init__("Meu PC", "Seu escritório e seus arquivos. Nada é apagado.")
        card, box = _card()
        box.addWidget(_label("ORDENAR ESCRITÓRIO", "section"))
        box.addWidget(_label("Agrupa os arquivos soltos por tipo em pastas (Images, Documents, Videos...). Não apaga nada e as pastas ficam no próprio escritório."))
        self.preview = _list(110)
        box.addWidget(self.preview)
        buttons = QHBoxLayout()
        review = QPushButton("Revisar")
        review.setObjectName("ghost")
        review.clicked.connect(self.review)
        self.apply = QPushButton("Ordenar agora")
        self.apply.setObjectName("cta")
        self.apply.clicked.connect(self.organize)
        self.apply.setEnabled(False)
        buttons.addStretch(1)
        buttons.addWidget(review)
        buttons.addWidget(self.apply)
        box.addLayout(buttons)
        self.col.addWidget(card)

        card2, box2 = _card()
        box2.addWidget(_label("FAXINA DO PROJETO", "section"))
        box2.addWidget(_label("A FAXINA procura arquivos velhos (.bak, .tmp, cópias). Mover leva para a quarentena; você pode recuperar."))
        self.clutter = _list(90)
        box2.addWidget(self.clutter)
        line = QHBoxLayout()
        scan = QPushButton("Procurar")
        scan.setObjectName("ghost")
        scan.clicked.connect(self.scan)
        self.move = QPushButton("Mover para quarentena")
        self.move.setObjectName("cta")
        self.move.clicked.connect(self.quarantine)
        self.move.setEnabled(False)
        line.addStretch(1)
        line.addWidget(scan)
        line.addWidget(self.move)
        box2.addLayout(line)
        self.col.addWidget(card2)
        self.finish()

    def review(self) -> None:
        from actions.file_controller import preview_desktop

        rows = preview_desktop()
        self.preview.clear()
        for name, folder in rows[:60]:
            self.preview.addItem(f"{name}   →   {folder}/")
        if not rows:
            self.preview.addItem("Escritório já está em ordem.")
        self.apply.setEnabled(bool(rows))

    def organize(self) -> None:
        if QMessageBox.question(self, "Ordenar escritório", "Mover os arquivos soltos do escritório para pastas por tipo?") != QMessageBox.StandardButton.Yes:
            return
        from actions.file_controller import organize_desktop

        QMessageBox.information(self, "Escritório", organize_desktop())
        self.review()

    def scan(self) -> None:
        from core.stark_crew import crew, scan_clutter

        self._found = scan_clutter(crew().project)
        self.clutter.clear()
        for item in self._found[:60]:
            self.clutter.addItem(str(item.get("path", item)))
        if not self._found:
            self.clutter.addItem("Nada para limpar.")
        self.move.setEnabled(bool(self._found))

    def quarantine(self) -> None:
        if QMessageBox.question(self, "Quarentena", "Mover estes arquivos para a quarentena? Nada será apagado.") != QMessageBox.StandardButton.Yes:
            return
        from core.stark_crew import crew, quarantine

        team = crew()
        result = quarantine(team.project, team.dir, [str(i["path"]) for i in self._found])
        QMessageBox.information(self, "Faxina", f"{len(result['moved'])} arquivo(s) em {result['where']}.")
        self.scan()


def _read_config() -> dict:
    try:
        data = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def set_wake_required(required: bool) -> bool:
    """Grava ``wake_word.required`` no config (vale ao reiniciar). Não toca em mais nada do arquivo."""
    data = _read_config()
    if not data:
        return False
    wake = data.get("wake_word") if isinstance(data.get("wake_word"), dict) else {"enabled": True, "word": "rafael"}
    wake["required"] = bool(required)
    data["wake_word"] = wake
    try:
        tmp = CONFIG_PATH.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=4), encoding="utf-8")
        tmp.replace(CONFIG_PATH)
    except OSError:
        return False
    return True


class SettingsPage(Page):
    def __init__(self, on_prefs: Callable[[], None] | None = None):
        super().__init__("Ajustes", "Como o Rafael escuta, age e aparece. Mudanças de voz valem ao reiniciar.")
        self._on_prefs = on_prefs
        self._build_look_cards()
        card, box = _card()
        box.addWidget(_label("VOZ", "section"))
        wake = (_read_config().get("wake_word") or {})
        self.free = Toggle(wake.get("required") is False)
        self.free.changed.connect(lambda on: set_wake_required(not on))
        box.addWidget(_row("Ouvir sem dizer «Rafael»", "Ligado: ele escuta direto. Desligado: só responde quando você o chama pelo nome (e logo depois da resposta, sem repetir).", self.free))
        self.col.addWidget(card)
        self.finish()


def _build_look_cards(self: "SettingsPage") -> None:
    prefs = theme.load()
    card, box = _card()
    box.addWidget(_label("APARÊNCIA", "section"))
    self.preset = QComboBox()
    for key, label in theme.PRESET_NAMES.items():
        self.preset.addItem(label, key)
    self.preset.setCurrentIndex(max(0, self.preset.findData(prefs["preset"])))
    self.preset.currentIndexChanged.connect(lambda _=0: self._change({"preset": self.preset.currentData(), "accent": ""}))
    box.addWidget(_row("Tema", "Cores da ilha e do menu. A HUD grande muda a cor de destaque junto.", self.preset))
    pick = QPushButton("Escolher cor…")
    pick.setObjectName("ghost")
    pick.clicked.connect(self._pick_accent)
    clear = QPushButton("Padrão do tema")
    clear.setObjectName("ghost")
    clear.clicked.connect(lambda: self._change({"accent": ""}))
    buttons = QWidget()
    line = QHBoxLayout(buttons)
    line.setContentsMargins(0, 0, 0, 0)
    line.addWidget(pick)
    line.addWidget(clear)
    box.addWidget(_row("Cor de destaque", "Qualquer cor: o texto sobre ela escolhe preto ou branco sozinho.", buttons))
    self.col.addWidget(card)

    card2, box2 = _card()
    box2.addWidget(_label("ILHA", "section"))
    self.position = QComboBox()
    for key, label in theme.POSITION_NAMES.items():
        self.position.addItem(label, key)
    self.position.setCurrentIndex(max(0, self.position.findData(prefs["island"]["position"])))
    self.position.currentIndexChanged.connect(lambda _=0: self._change({"island": {"position": self.position.currentData()}}))
    box2.addWidget(_row("Posição", "Em qual canto da tela a ilha fica.", self.position))
    self.scale = QSlider(Qt.Orientation.Horizontal)
    self.scale.setRange(int(theme.SCALE_RANGE[0] * 100), int(theme.SCALE_RANGE[1] * 100))
    self.scale.setValue(int(prefs["island"]["scale"] * 100))
    self.scale.setFixedWidth(180)
    self.scale.sliderReleased.connect(lambda: self._change({"island": {"scale": self.scale.value() / 100}}))
    box2.addWidget(_row("Tamanho", "100% usa o tamanho sugerido para a sua tela (menor em tela pequena, maior em tela grande).", self.scale))
    self.opacity = QSlider(Qt.Orientation.Horizontal)
    self.opacity.setRange(int(theme.OPACITY_RANGE[0] * 100), int(theme.OPACITY_RANGE[1] * 100))
    self.opacity.setValue(int(prefs["island"]["opacity"] * 100))
    self.opacity.setFixedWidth(180)
    self.opacity.sliderReleased.connect(lambda: self._change({"island": {"opacity": self.opacity.value() / 100}}))
    box2.addWidget(_row("Transparência", "Quanto da ilha aparece (50% a 100%).", self.opacity))
    self.col.addWidget(card2)

    card3, box3 = _card()
    box3.addWidget(_label("ENERGIA E APARELHO", "section"))
    self.power = QComboBox()
    for key, label in theme.POWER_NAMES.items():
        self.power.addItem(label, key)
    self.power.setCurrentIndex(max(0, self.power.findData(prefs["power_mode"])))
    self.power.currentIndexChanged.connect(lambda _=0: self._change({"power_mode": self.power.currentData()}))
    box3.addWidget(_row("Modo de energia", "Automático: economia no notebook na bateria ou com pouca RAM, desempenho na tomada.", self.power))
    self.device_lbl = _label("", "dim")
    box3.addWidget(self.device_lbl)
    reset = QPushButton("Restaurar aparência padrão")
    reset.setObjectName("ghost")
    reset.clicked.connect(lambda: (theme.reset(), self._refresh_controls(), self._notify()))
    box3.addWidget(reset)
    self.col.addWidget(card3)
    self._refresh_device_label()


def _change(self: "SettingsPage", changes: dict) -> None:
    theme.update(changes)
    self._notify()
    self._refresh_device_label()


def _notify(self: "SettingsPage") -> None:
    if self._on_prefs:
        self._on_prefs()


def _pick_accent(self: "SettingsPage") -> None:
    chosen = QColorDialog.getColor(QColor(theme.palette()["accent"]), self, "Cor de destaque")
    if chosen.isValid():
        self._change({"accent": chosen.name()})


def _refresh_controls(self: "SettingsPage") -> None:
    prefs = theme.load()
    for combo, value in ((self.preset, prefs["preset"]), (self.position, prefs["island"]["position"]), (self.power, prefs["power_mode"])):
        combo.blockSignals(True)
        combo.setCurrentIndex(max(0, combo.findData(value)))
        combo.blockSignals(False)
    self.scale.setValue(int(prefs["island"]["scale"] * 100))
    self.opacity.setValue(int(prefs["island"]["opacity"] * 100))
    self._refresh_device_label()


def _refresh_device_label(self: "SettingsPage") -> None:
    info = device_profile.detect()
    prefs = theme.load()
    self.device_lbl.setText(device_profile.describe(info, device_profile.power_mode(info, prefs["power_mode"]), prefs["power_mode"]))


SettingsPage._build_look_cards = _build_look_cards
SettingsPage._change = _change
SettingsPage._notify = _notify
SettingsPage._pick_accent = _pick_accent
SettingsPage._refresh_controls = _refresh_controls
SettingsPage._refresh_device_label = _refresh_device_label


def parse_log(text: str, ai_name: str = "Rafael") -> tuple[str, str]:
    """Linha do log -> (papel, texto): 'user', 'ai' ou 'sys'."""
    line = " ".join(str(text or "").split())
    low = line.lower()
    if low.startswith("you:"):
        return "user", line[4:].strip()
    if low.startswith("você (voz):") or low.startswith("voce (voz):"):  # microfone local (Vosk)
        return "user", line.split(":", 1)[1].strip()
    for prefix in (ai_name.lower() + ":", "rafael:", "jarvis:"):
        if low.startswith(prefix):
            return "ai", line[len(prefix):].strip()
    return "sys", line[:160]


AGENT_COLORS = {"JARVIS": "#6ab7ff", "EDITH": "#ff7ab8", "SEXTA-FEIRA": "#ffb454", "VISAO": "#b794ff", "PULSO": "#5eead4",
                "FAXINA": "#a3e635", "OFICINA": "#fb923c", "ESCUDO": "#f87171", "GRANDE SABIO": "#facc15"}


def list_dir(path: Path, limit: int = 300) -> list[tuple[str, bool, int]]:
    """[(nome, é_pasta, tamanho)] pastas primeiro; sem atalhos e sem ocultos."""
    rows: list[tuple[str, bool, int]] = []
    try:
        for entry in Path(path).iterdir():
            if entry.name.startswith(".") or entry.is_symlink():
                continue
            is_dir = entry.is_dir()
            try:
                size = 0 if is_dir else entry.stat().st_size
            except OSError:
                size = 0
            rows.append((entry.name, is_dir, size))
    except OSError:
        return []
    rows.sort(key=lambda r: (not r[1], r[0].lower()))
    return rows[:limit]


class Bubble(QFrame):
    def __init__(self, who: str, text: str, role: str):
        super().__init__()
        mine = role == "user"
        color = AGENT_COLORS.get(who.upper(), LIME)
        self.setStyleSheet(f"QFrame {{ background: {LIME if mine else CARD}; border: 1px solid {LIME if mine else LINE}; border-radius: 14px; }}"
                           f"QLabel {{ color: {BG if mine else TEXT}; background: transparent; border: none; }}")
        box = QVBoxLayout(self)
        box.setContentsMargins(12, 8, 12, 8)
        box.setSpacing(2)
        if not mine:
            head = QLabel(who)
            head.setStyleSheet(f"color: {color}; font: 700 10px 'Segoe UI'; background: transparent; border: none;")
            box.addWidget(head)
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(body)
        self.setMaximumWidth(560)


class ChatPage(QWidget):
    """Conversa com o Rafael e com as outras IAs no mesmo lugar. Clicar num agente escreve o nome dele na caixa."""

    def __init__(self, on_send: Callable[[str], None] | None, ai_name: str):
        super().__init__()
        self.setObjectName("pagebody")
        self._on_send, self._ai = on_send, ai_name
        self._last_sent = ""
        self._last_board = 0
        self._seeded = False
        outer = QHBoxLayout(self)
        outer.setContentsMargins(24, 22, 24, 18)
        outer.setSpacing(16)
        left = QVBoxLayout()
        left.addWidget(_label("Chat", "title"))
        self.scroll = QScrollArea()
        self.scroll.setObjectName("page")
        self.scroll.setWidgetResizable(True)
        holder = QWidget()
        holder.setObjectName("pagebody")
        self.msgs = QVBoxLayout(holder)
        self.msgs.setSpacing(8)
        self.msgs.addStretch(1)
        self.scroll.setWidget(holder)
        left.addWidget(self.scroll, 1)
        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Fale com o Rafael ou chame um agente…")
        self.input.setObjectName("chatinput")
        self.input.returnPressed.connect(self.send)
        send = QPushButton("Enviar")
        send.setObjectName("cta")
        send.clicked.connect(self.send)
        row.addWidget(self.input, 1)
        row.addWidget(send)
        left.addLayout(row)
        outer.addLayout(left, 1)

        side = QFrame()
        side.setObjectName("card")
        side.setFixedWidth(190)
        sbox = QVBoxLayout(side)
        sbox.setContentsMargins(12, 12, 12, 12)
        sbox.setSpacing(4)
        sbox.addWidget(_label("EQUIPE", "section"))
        for name in AGENT_COLORS:
            button = QPushButton(f"●  {name.title()}")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setStyleSheet(f"QPushButton {{ color: {AGENT_COLORS[name]}; background: transparent; border: none; text-align: left; "
                                 f"padding: 5px 4px; font: 600 12px 'Segoe UI'; }} QPushButton:hover {{ background: {BG}; border-radius: 8px; }}")
            button.clicked.connect(lambda _=False, n=name: self.address(n))
            sbox.addWidget(button)
        sbox.addStretch(1)
        outer.addWidget(side)

    def address(self, agent: str) -> None:
        self.input.setText(f"{agent.title()}, ")
        self.input.setFocus()

    def add(self, who: str, text: str, role: str) -> None:
        if not text:
            return
        if role == "sys":
            note = _label(text, "dim")
            note.setStyleSheet(f"color: {DIM}; font: 10px 'Segoe UI'; background: transparent;")
            self.msgs.insertWidget(self.msgs.count() - 1, note)
        else:
            bubble = Bubble(who, text, role)
            line = QHBoxLayout()
            if role == "user":
                line.addStretch(1)
            line.addWidget(bubble)
            if role != "user":
                line.addStretch(1)
            wrap = QWidget()
            wrap.setObjectName("row")
            wrap.setLayout(line)
            self.msgs.insertWidget(self.msgs.count() - 1, wrap)
        while self.msgs.count() > 201:  # mantém só as últimas 200
            item = self.msgs.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        QTimer.singleShot(30, self._scroll_bottom)

    def _scroll_bottom(self) -> None:
        try:
            bar = self.scroll.verticalScrollBar()
            bar.setValue(bar.maximum())
        except RuntimeError:  # widget já destruído (janela fechou): um erro aqui derrubaria o programa inteiro
            pass

    def send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self._last_sent = text
        self.add("Você", text, "user")
        if self._on_send:
            self._on_send(text)

    def on_log(self, text: str) -> None:
        role, body = parse_log(text, self._ai)
        if role == "user" and body == self._last_sent:
            self._last_sent = ""
            return  # já mostrei quando enviei
        self.add(self._ai if role == "ai" else "Você", body, role)

    def poll_board(self) -> None:
        """Mensagens novas das outras IAs na Sala aparecem aqui, com a cor de cada uma."""
        try:
            from core.stark_crew import crew

            rows = crew().board.recent(30)
        except Exception:
            return
        if not self._seeded:  # na primeira vez só marca o que já existia
            self._last_board = rows[-1]["id"] if rows else 0
            self._seeded = True
            return
        for row in rows:
            if row["id"] > self._last_board and row.get("from") not in ("pessoa", self._ai):
                self.add(str(row.get("from", "?")), f"→ {row.get('to', 'todos')}: {row.get('text', '')}", "ai")
        if rows:
            self._last_board = max(self._last_board, rows[-1]["id"])


class FilesPage(Page):
    """Navega pelas pastas e analisa a estrutura (só leitura). Duplo clique abre."""

    SHORTCUTS = (("Downloads", "Downloads"), ("Escritório", "Desktop"), ("Documentos", "Documents"), ("Projeto Rafael", ""))

    def __init__(self):
        super().__init__("Arquivos", "Navegue, abra e peça uma análise da estrutura de qualquer pasta.")
        self.current = Path.home()
        bar = QHBoxLayout()
        for label, folder in self.SHORTCUTS:
            button = QPushButton(label)
            button.setObjectName("ghost")
            button.clicked.connect(lambda _=False, f=folder: self.go(Path.home() / f if f else ROOT))
            bar.addWidget(button)
        bar.addStretch(1)
        self.col.addLayout(bar)
        card, box = _card()
        top = QHBoxLayout()
        self.where = QLabel(str(self.current))
        self.where.setStyleSheet(f"color: {DIM}; font: 11px 'Segoe UI';")
        up = QPushButton("↑ Subir")
        up.setObjectName("ghost")
        up.clicked.connect(lambda: self.go(self.current.parent))
        analyze = QPushButton("Analisar esta pasta")
        analyze.setObjectName("cta")
        analyze.clicked.connect(self.analyze)
        top.addWidget(self.where, 1)
        top.addWidget(up)
        top.addWidget(analyze)
        box.addLayout(top)
        self.items = _list(260)
        self.items.itemDoubleClicked.connect(self.open_item)
        box.addWidget(self.items)
        self.col.addWidget(card)
        card2, box2 = _card()
        box2.addWidget(_label("ANÁLISE", "section"))
        self.report = _label("Escolha uma pasta e clique em «Analisar esta pasta».")
        box2.addWidget(self.report)
        self.col.addWidget(card2)
        self.finish()
        self.go(self.current)

    def go(self, path: Path) -> None:
        if not path.is_dir():
            return
        self.current = path.resolve()
        self.where.setText(str(self.current))
        self.items.clear()
        for name, is_dir, size in list_dir(self.current):
            self.items.addItem(("📁  " if is_dir else "📄  ") + name + ("" if is_dir else f"    {size / 1024:.0f} KB"))
        if self.items.count() == 0:
            self.items.addItem("Pasta vazia.")

    def open_item(self, item) -> None:
        name = item.text()[3:].split("    ")[0].strip()
        target = self.current / name
        if target.is_dir():
            self.go(target)
        elif target.exists():
            import os

            os.startfile(str(target))  # abre com o programa padrão do Windows

    def analyze(self) -> None:
        from core.folder_analyzer import analyze

        out = analyze(self.current)
        if not out.get("ok"):
            self.report.setText(out.get("message", "Não consegui analisar."))
            return
        lines = [out["message"]]
        if out["folder_roles"]:
            lines.append("Pastas: " + "; ".join(f"{k} = {v}" for k, v in list(out["folder_roles"].items())[:8]))
        lines += ["Atenção: " + p for p in out["problems"][:5]]
        self.report.setText("\n".join(lines))


class MediaBar(QFrame):
    _note_sig = pyqtSignal(str)

    """Controles de música sempre visíveis no menu: anterior, play/pausa, parar, próxima e volume."""

    def __init__(self):
        super().__init__()
        self.setObjectName("card")
        box = QVBoxLayout(self)
        box.setContentsMargins(10, 8, 10, 8)
        box.setSpacing(4)
        box.addWidget(_label("MÚSICA", "section"))
        self.note = QLabel("")
        self.note.setStyleSheet(f"color: {DIM}; font: 10px 'Segoe UI';")
        row = QHBoxLayout()
        row.setSpacing(2)
        for glyph, action in (("⏪", "seek_back"), ("⏮", "prev"), ("⏯", "playpause"), ("⏭", "next"), ("⏩", "seek_fwd")):
            row.addWidget(self._button(glyph, action))
        box.addLayout(row)
        vol = QHBoxLayout()
        vol.setSpacing(2)
        for glyph, action in (("🔈", "vol_down"), ("⏹", "stop"), ("🔇", "mute"), ("🔊", "vol_up")):
            vol.addWidget(self._button(glyph, action))
        box.addLayout(vol)
        box.addWidget(self.note)
        self._note_sig.connect(self.note.setText)

    def _button(self, glyph: str, action: str) -> QPushButton:
        button = QPushButton(glyph)
        button.setFixedHeight(30)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setStyleSheet(f"QPushButton {{ color: {TEXT}; background: {BG}; border: 1px solid {LINE}; border-radius: 8px; font-size: 14px; }}"
                             f"QPushButton:hover {{ border-color: {LIME}; color: {LIME}; }}")
        button.clicked.connect(lambda _=False, a=action: self.press(a))
        return button

    def press(self, action: str):
        import threading

        def work() -> None:
            from core.media_keys import act

            out = act(action)
            self._note_sig.emit("" if out.get("ok") else str(out.get("message", "")))

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        return worker


# ----------------------------------------------------------------------------------------------- casca
class AppShell(QWidget):
    """Menu lateral + páginas. ``home`` é a tela atual do Rafael (página Início)."""

    def __init__(self, home: QWidget, name: str = "Rafael", on_home: Callable[[], None] | None = None,
                 on_send: Callable[[str], None] | None = None, on_prefs: Callable[[], None] | None = None):
        super().__init__()
        self.setObjectName("shell")
        self._external_prefs = on_prefs
        set_palette(theme.palette())
        self.setStyleSheet(build_qss())
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        side = QFrame()
        side.setObjectName("side")
        side.setFixedWidth(210)
        col = QVBoxLayout(side)
        col.setContentsMargins(14, 18, 14, 16)
        col.setSpacing(4)
        brand = QLabel(name)
        brand.setFont(QFont("Segoe UI", 17, QFont.Weight.Bold))
        col.addWidget(brand)
        self.status = QLabel("●  Pronto")
        self.status.setStyleSheet(f"color: {LIME}; font: 11px 'Segoe UI';")
        col.addWidget(self.status)
        col.addSpacing(16)

        self.stack = QStackedWidget()
        self.pages: list[Page | QWidget] = [home]
        self.stack.addWidget(home)
        group = QButtonGroup(self)
        group.setExclusive(True)
        self._on_home = on_home
        self.chat = ChatPage(on_send, name)
        entries = [("⌂  Início", None), ("💬  Chat", self.chat), ("🗂  Arquivos", FilesPage()), ("▤  Tarefas", TasksPage()),
                   ("☰  Equipe", TeamPage()), ("▣  Meu PC", PCPage()), ("⚙  Ajustes", SettingsPage(self._prefs_changed))]
        for index, (label, page) in enumerate(entries):
            if page is not None:
                self.stack.addWidget(page)
                self.pages.append(page)
            button = QPushButton(label)
            button.setObjectName("nav")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, i=index: self.show_page(i))
            group.addButton(button, index)
            col.addWidget(button)
            if index == 0:
                button.setChecked(True)
        col.addStretch(1)
        col.addWidget(MediaBar())
        outer.addWidget(side)
        outer.addWidget(self.stack, 1)
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(3000)

    def restyle(self) -> None:
        """Aplica a paleta atual (depois de mudar o tema)."""
        set_palette(theme.palette())
        self.setStyleSheet(build_qss())
        for widget in self.findChildren(Toggle):
            widget.update()
        self.update()

    def _prefs_changed(self) -> None:
        self.restyle()
        if self._external_prefs:
            self._external_prefs()

    def show_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        page = self.pages[index]
        if isinstance(page, Page):
            page.refresh()
        elif index == 0 and self._on_home:
            self._on_home()

    def _tick(self) -> None:
        self.chat.poll_board()  # as outras IAs falam no Chat mesmo com outra página aberta
        page = self.stack.currentWidget()
        if isinstance(page, (TasksPage, TeamPage)):
            page.refresh()

    def on_log(self, text: str) -> None:
        self.chat.on_log(text)

    def set_status(self, text: str) -> None:
        self.status.setText("●  " + text)
