"""Ilha flutuante (estilo "Dynamic Island"): um painelzinho no topo da tela, sempre visível, que abre ao clicar.

Fechada é uma pílula com a música tocando (ou hora e estado do Rafael). Aberta tem abas: Início (hora, data, estado),
Música (título, artista, barra e controles), Rafael (falar e ver a última resposta) e Equipe (agentes e a Sala).
Só mostra e envia teclas de mídia; tudo o que o Rafael faz continua passando pela aprovação humana de sempre.
"""
from __future__ import annotations

import threading
import time
from typing import Callable

from core import device_profile, theme

from PyQt6.QtCore import QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QApplication, QFileDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QProgressBar, QPushButton,
                             QListWidget, QListWidgetItem, QMenu, QStackedWidget, QSystemTrayIcon, QVBoxLayout, QWidget)

BG, CARD, LINE = "#0b0d0c", "#1a1e1c", "#2a302d"
TEXT, DIM, LIME = "#f2f5f2", "#8a948d", "#c6f432"
AUTO_CLOSE_MS = 15000  # aberta e sem uso (mouse fora, nada digitado): fecha sozinha
TAB_GOALS, TAB_CHAT, TAB_TEAM = 3, 4, 5
CLOSED = (250, 36)
OPEN = (580, 244)
# O que o Rafael sabe fazer, a um clique. kind: send = manda o pedido pronto; fill = escreve o começo e espera você completar;
# folder = escolhe uma pasta no seu PC e manda analisar; stop/panel/mute/quit = controles da própria ilha.
ACTIONS = (
    ("Analisar pasta", "folder", "Analise a estrutura da pasta {path} e diga o que ela é."),
    ("Ordenar escritório", "send", "Mostre a prévia de como organizar meu escritório por tipo, sem mover nada ainda."),
    ("Faxina", "send", "FAXINA, procure arquivos velhos ou repetidos no projeto e me diga, sem mover nada."),
    ("Pesquisar", "fill", "Pesquise a fundo: "),
    ("Escrever aqui", "fill", "Escreva aqui: "),
    ("Abrir programa", "fill", "Abra o "),
    ("Ver minha tela", "send", "O que está na minha tela agora?"),
    ("Minhas tarefas", "send", "Quais são minhas tarefas e o quadro da equipe agora?"),
    ("Time de código", "fill", "Esquadrão de engenharia: "),
    ("Time do PC", "fill", "Esquadrão do PC: "),
    ("Time de estudos", "fill", "Esquadrão de estudos: "),
    ("Grande Sábio", "send", "Grande Sábio, o que deu errado ultimamente e como melhorar?"),
    ("Silenciar mic", "mute", ""),
    ("Parar tudo", "stop", ""),
    ("Abrir painel", "panel", ""),
    ("Sair do Rafael", "quit", ""),
)
WEEK = ("seg", "ter", "qua", "qui", "sex", "sáb", "dom")
MONTH = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
STATES = {"SPEAKING": "falando", "LISTENING": "ouvindo", "THINKING": "pensando", "PROCESSING": "pensando", "IDLE": "pronto"}

def set_palette(pal: dict[str, str]) -> None:
    """Troca as cores usadas pela ilha (e por tudo que ela desenha depois)."""
    global BG, CARD, LINE, TEXT, DIM, LIME, ON
    BG, CARD, LINE, TEXT, DIM, LIME, ON = pal["bg"], pal["card"], pal["line"], pal["text"], pal["dim"], pal["accent"], pal["on_accent"]


ON = "#0b0d0c"


def build_qss(scale: float = 1.0) -> str:
    """Folha de estilo da ilha com as cores atuais; ``scale`` aumenta ou diminui fontes, bordas e botões."""
    def s(n: float) -> int:
        return max(1, round(n * scale))

    return f"""
QLabel {{ color: {TEXT}; background: transparent; font-family: 'Segoe UI'; }}
QLabel#dim {{ color: {DIM}; font-size: {s(11)}px; }}
QPushButton#tab {{ color: {DIM}; background: transparent; border: none; padding: {s(4)}px {s(10)}px; border-radius: {s(11)}px; font: 600 {s(11)}px 'Segoe UI'; }}
QPushButton#tab:hover {{ color: {TEXT}; }}
QPushButton#tab:checked {{ color: {ON}; background: {LIME}; }}
QPushButton#act {{ color: {TEXT}; background: {CARD}; border: 1px solid {LINE}; border-radius: {s(10)}px; padding: {s(6)}px {s(4)}px; font: 600 {s(11)}px 'Segoe UI'; }}
QPushButton#act:hover {{ border-color: {LIME}; color: {LIME}; }}
QPushButton#ctl {{ color: {TEXT}; background: {CARD}; border: none; border-radius: {s(17)}px; min-width: {s(34)}px; max-width: {s(34)}px; min-height: {s(34)}px;
                   max-height: {s(34)}px; font-size: {s(15)}px; }}
QPushButton#ctl:hover {{ background: {LIME}; color: {ON}; }}
QPushButton#main {{ color: {BG}; background: {TEXT}; border: none; border-radius: {s(21)}px; min-width: {s(42)}px; max-width: {s(42)}px; min-height: {s(42)}px;
                    max-height: {s(42)}px; font-size: {s(18)}px; }}
QPushButton#main:hover {{ background: {LIME}; color: {ON}; }}
QLineEdit {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; border-radius: {s(12)}px; padding: {s(6)}px {s(10)}px; font: {s(12)}px 'Segoe UI'; }}
QLineEdit:focus {{ border-color: {LIME}; }}
QProgressBar {{ background: {CARD}; border: none; border-radius: 2px; max-height: {s(4)}px; min-height: {s(4)}px; }}
QProgressBar::chunk {{ background: {TEXT}; border-radius: 2px; }}
"""


QSS = build_qss()


def date_text(now: time.struct_time | None = None) -> str:
    t = now or time.localtime()
    return f"{WEEK[t.tm_wday]}, {t.tm_mday:02d} {MONTH[t.tm_mon - 1]}"


def pill_text(media: dict, state: str, now: time.struct_time | None = None, alert: str = "") -> str:
    """Texto da pílula fechada: um alerta de erro, senão a música tocando, senão a hora e o estado do Rafael."""
    if alert:
        return alert
    if media.get("title") and media.get("playing"):
        return "♪  " + media["title"][:26]
    t = now or time.localtime()
    return f"{t.tm_hour:02d}:{t.tm_min:02d}  ·  {STATES.get(state, 'pronto')}"


class Island(QWidget):
    _media_sig = pyqtSignal(dict)
    _note_sig = pyqtSignal(str)

    def __init__(self, name: str = "Rafael", on_send: Callable[[str], None] | None = None, media_reader: Callable[[], dict] | None = None,
                 on_stop: Callable[[], None] | None = None, on_open_panel: Callable[[], None] | None = None,
                 on_toggle_mute: Callable[[], None] | None = None, on_quit: Callable[[], None] | None = None,
                 on_files: Callable[[list], None] | None = None, pick_folder: Callable[[], str] | None = None,
                 list_goals: Callable[[], list] | None = None, cancel_goal: Callable[[str], bool] | None = None,
                 device_info: dict | None = None):
        super().__init__()
        self._prefs = theme.load()  # tema, posição, tamanho, transparência e modo de energia (memory/personalizacao.json)
        self._device = device_info if device_info is not None else self._read_device()
        self._scale = 1.0
        self._closed, self._open = CLOSED, OPEN
        self._tuning = device_profile.tuning("normal", self._device)
        self.on_tuning: Callable[[device_profile.Tuning], None] | None = None  # quem quiser saber quando o modo de energia mudar
        self._name, self._on_send = name, on_send
        self._reader = media_reader
        self._hooks = {"stop": on_stop, "panel": on_open_panel, "mute": on_toggle_mute, "quit": on_quit}
        self._on_files, self._pick_folder = on_files, pick_folder
        self._list_goals, self._cancel_goal = list_goals or (lambda: []), cancel_goal or (lambda _g: False)
        self._goal_tick = 0
        self._waiting_since = 0.0  # instante em que você mandou algo e a resposta ainda não veio
        self._last_notice = ""  # último aviso do sistema (conexão, erro): explica o silêncio
        self._alert = ""  # erro grave: aparece na pílula mesmo com a ilha fechada
        self.setAcceptDrops(True)
        self._state, self._media, self._expanded = "IDLE", {}, False
        self._busy = False
        self._opened_at = 0.0
        # Fechada NÃO fica por cima: janelas de outros programas passam por cima dela e não atrapalham botões. Aberta (ou chamada pela
        # bandeja) ela vem para a frente.
        self._topmost = False
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 8, 18, 8)
        root.setSpacing(4)
        self.pill = QLabel("")
        self.pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pill.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))
        root.addWidget(self.pill)

        self.body = QWidget()
        body = QVBoxLayout(self.body)
        body.setContentsMargins(0, 4, 0, 0)
        body.setSpacing(6)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._home_page())
        self.pages.addWidget(self._music_page())
        self.pages.addWidget(self._actions_page())
        self.pages.addWidget(self._goals_page())
        self.pages.addWidget(self._chat_page())
        self.pages.addWidget(self._team_page())
        body.addWidget(self.pages, 1)
        tabs = QHBoxLayout()
        tabs.setSpacing(2)
        tabs.addStretch(1)
        self._tabs: list[QPushButton] = []
        for index, label in enumerate(("Início", "Música", "Ações", "Andamento", name, "Equipe")):
            button = QPushButton(label)
            button.setObjectName("tab")
            button.setCheckable(True)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, i=index: self.show_tab(i))
            tabs.addWidget(button)
            self._tabs.append(button)
        tabs.addStretch(1)
        body.addLayout(tabs)
        root.addWidget(self.body)
        self._tabs[0].setChecked(True)

        for label in self.findChildren(QLabel):  # texto não rouba o clique: duplo clique em qualquer parte vazia fecha
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._auto_close = QTimer(self)
        self._auto_close.setSingleShot(True)
        self._auto_close.timeout.connect(self._maybe_close)
        self._media_sig.connect(self._set_media)
        self._note_sig.connect(self._show_note)
        self._tick_timer = QTimer(self)
        self._tick_timer.timeout.connect(self._tick)
        self._tick_timer.start(1000)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll)
        self._poll_timer.start(4000)
        self._power = device_profile.PowerWatcher(self._read_and_keep_device, lambda: self._prefs["power_mode"])
        self._power_timer = QTimer(self)  # tirou da tomada? bateria baixa? o modo de energia acompanha
        self._power_timer.timeout.connect(self._power_tick)
        self._power_timer.start(30000)
        self._tray = self._make_tray()
        self.apply_prefs()
        self._tick()
        QTimer.singleShot(300, self._safe_poll)

    # ----- páginas
    def _home_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        self.clock_lbl = QLabel("")
        self.clock_lbl.setFont(QFont("Segoe UI", 30, QFont.Weight.Bold))
        self.date_lbl = QLabel("")
        self.date_lbl.setObjectName("dim")
        self.state_lbl = QLabel("")
        self.state_lbl.setStyleSheet(f"color: {LIME}; font: 600 12px 'Segoe UI';")
        for widget in (self.clock_lbl, self.date_lbl, self.state_lbl):
            box.addWidget(widget)
        box.addStretch(1)
        return page

    def _music_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setSpacing(3)
        self.title_lbl = QLabel("Nada tocando")
        self.title_lbl.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        self.artist_lbl = QLabel("Toque algo no Spotify, YouTube ou outro player.")
        self.artist_lbl.setObjectName("dim")
        box.addWidget(self.title_lbl)
        box.addWidget(self.artist_lbl)
        box.addStretch(1)
        bar = QHBoxLayout()
        self.pos_lbl, self.end_lbl = QLabel("0:00"), QLabel("")
        for label in (self.pos_lbl, self.end_lbl):
            label.setObjectName("dim")
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        bar.addWidget(self.pos_lbl)
        bar.addWidget(self.progress, 1)
        bar.addWidget(self.end_lbl)
        box.addLayout(bar)
        ctl = QHBoxLayout()
        ctl.addStretch(1)
        for glyph, action, kind in (("🔈", "vol_down", "ctl"), ("⏪", "seek_back", "ctl"), ("⏮", "prev", "ctl"), ("⏯", "playpause", "main"),
                                    ("⏹", "stop", "ctl"), ("⏭", "next", "ctl"), ("⏩", "seek_fwd", "ctl"), ("🔊", "vol_up", "ctl")):
            button = QPushButton(glyph)
            button.setObjectName(kind)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, a=action: self.press(a))
            ctl.addWidget(button)
        ctl.addStretch(1)
        box.addLayout(ctl)
        return page

    def _actions_page(self) -> QWidget:
        page = QWidget()
        grid = QGridLayout(page)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setSpacing(5)
        for index, (label, kind, payload) in enumerate(ACTIONS):
            button = QPushButton(label)
            button.setObjectName("act")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=kind, p=payload: self.run_action(k, p))
            grid.addWidget(button, index // 4, index % 4)
        return page

    def run_action(self, kind: str, payload: str = "") -> None:
        """Um clique da aba Ações. Tudo que o Rafael faz a partir daqui passa pela aprovação de sempre."""
        if kind == "send":
            self._ask(payload)
        elif kind == "fill":
            self.show_tab(TAB_CHAT)
            self.input.setText(payload)
            self.input.setFocus()
        elif kind == "folder":
            path = (self._pick_folder or self._ask_folder)()
            if path:
                self._ask(payload.replace("{path}", path))
        else:
            hook = self._hooks.get(kind)
            if hook:
                hook()

    def _ask_folder(self) -> str:
        return QFileDialog.getExistingDirectory(self, "Escolha a pasta para analisar")

    def _ask(self, text: str) -> None:
        self.show_tab(TAB_CHAT)
        self._start_waiting()
        if self._on_send:
            self._on_send(text)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]
        if paths and self._on_files:
            self._on_files(paths)
            self.set_expanded(True)
            self.show_tab(TAB_CHAT)
            self.reply_lbl.setText(f"{len(paths)} arquivo(s) recebido(s). Diga o que fazer com eles.")

    def _goals_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        self.goal_list = QListWidget()
        self.goal_list.setMaximumHeight(84)
        self.goal_list.setStyleSheet(f"QListWidget {{ background: transparent; color: {TEXT}; border: none; font: 11px 'Segoe UI'; }}"
                                     f"QListWidget::item {{ padding: 3px 4px; border-radius: 6px; }}"
                                     f"QListWidget::item:selected {{ background: {CARD}; color: {LIME}; }}")
        self.goal_list.currentItemChanged.connect(lambda *_: self._show_goal_detail())
        box.addWidget(self.goal_list)
        self.goal_detail = QLabel("Nada em andamento.")
        self.goal_detail.setObjectName("dim")
        self.goal_detail.setWordWrap(True)
        self.goal_detail.setAlignment(Qt.AlignmentFlag.AlignTop)
        box.addWidget(self.goal_detail, 1)
        row = QHBoxLayout()
        for label, handler in (("Cancelar", self.cancel_selected), ("Ver entrega", self.open_selected)):
            button = QPushButton(label)
            button.setObjectName("act")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(handler)
            row.addWidget(button)
        box.addLayout(row)
        return page

    def _refresh_goals(self) -> None:
        """Lê o diário de objetivos (rodando agora e terminados há pouco) e mostra na lista, mantendo a seleção."""
        try:
            rows = list(self._list_goals())
        except Exception:  # noqa: BLE001 - o diário indisponível não pode quebrar a ilha
            rows = []
        current = self.goal_list.currentItem()
        selected = current.data(Qt.ItemDataRole.UserRole)["id"] if current else ""
        self.goal_list.blockSignals(True)
        self.goal_list.clear()
        running = 0
        for row in rows:
            mark = {"running": "●", "done": "✓"}.get(row["status"], "✗")
            running += row["status"] == "running"
            steps = f" · {row['steps']} etapa(s)" if row.get("steps") else ""
            item = QListWidgetItem(f"{mark}  {row['goal'][:46]}{steps}")
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.goal_list.addItem(item)
            if row["id"] == selected:
                self.goal_list.setCurrentItem(item)
        self.goal_list.blockSignals(False)
        self._tabs[TAB_GOALS].setText(f"Andamento ({running})" if running else "Andamento")
        if not rows:
            self.goal_detail.setText("Nada em andamento. Peça algo ao Rafael e acompanhe aqui.")
        elif self.goal_list.currentItem() is None:
            self.goal_list.setCurrentRow(0)
        self._show_goal_detail()

    def _selected_goal(self) -> dict | None:
        item = self.goal_list.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _show_goal_detail(self) -> None:
        row = self._selected_goal()
        if row is None:
            return
        state = {"running": "Rodando agora.", "done": "Pronto.", "failed": "Falhou.", "timeout": "Passou do tempo.",
                 "interrupted": "Foi interrompido."}.get(row["status"], row["status"])
        self.goal_detail.setText(f"{state} {row.get('report') or ''}"[:300])

    def cancel_selected(self) -> None:
        row = self._selected_goal()
        if row is None or row["status"] != "running":
            self.goal_detail.setText("Escolha um objetivo que esteja rodando para cancelar.")
            return
        ok = bool(self._cancel_goal(row["id"]))
        self.goal_detail.setText("Cancelando..." if ok else "Não consegui cancelar (já terminou?).")
        QTimer.singleShot(800, self._safe_refresh_goals)

    def _safe_refresh_goals(self) -> None:
        try:
            self._refresh_goals()
        except RuntimeError:  # a ilha já foi destruída: um erro aqui derrubaria o programa
            pass

    def open_selected(self) -> None:
        """Mostra a entrega do objetivo e, se ela citar um arquivo salvo, abre o arquivo."""
        import os
        import re
        from pathlib import Path

        row = self._selected_goal()
        if row is None:
            return
        report = row.get("report") or ""
        self.goal_detail.setText(report[:300] or ("Ainda rodando: sem entrega ainda." if row["status"] == "running" else "Sem relatório."))
        found = re.search(r"[A-Za-z]:\\[^\n\"<>|*?]+?\.(?:md|txt|docx)", report)
        if found and Path(found.group(0)).is_file():
            try:
                os.startfile(found.group(0))  # type: ignore[attr-defined]
            except (OSError, AttributeError):
                pass

    def _chat_page(self) -> QWidget:
        page = QWidget()
        box = QVBoxLayout(page)
        self.heard_lbl = QLabel("")  # o que o microfone entendeu por último: mostra na hora se ele ouviu errado
        self.heard_lbl.setObjectName("dim")
        self.heard_lbl.setWordWrap(True)
        self.status_lbl = QLabel("")  # avisos do sistema: reconectando, erro, sem internet...
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setStyleSheet("color: #f5b942; font: 10px 'Segoe UI';")
        self.reply_lbl = QLabel("Fale comigo aqui.")
        self.reply_lbl.setWordWrap(True)
        self.reply_lbl.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.input = QLineEdit()
        self.input.setPlaceholderText(f"Peça algo ao {self._name}…")
        self.input.returnPressed.connect(self._send)
        box.addWidget(self.heard_lbl)
        box.addWidget(self.status_lbl)
        box.addWidget(self.reply_lbl, 1)
        box.addWidget(self.input)
        return page

    def _team_page(self) -> QWidget:
        from ui_faces import COLORS, AgentFace

        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(2)
        self.faces: dict[str, AgentFace] = {}
        for agent in COLORS:
            cell = QVBoxLayout()
            cell.setSpacing(0)
            face = AgentFace(agent, 54)
            face.clicked.connect(lambda _=False, a=agent: self.address(a))
            self.faces[agent] = face
            name = QLabel(agent.title().replace("Grande Sabio", "Sábio").replace("Sexta-Feira", "Sexta"))
            name.setObjectName("dim")
            name.setStyleSheet("font-size: 9px;")
            name.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cell.addWidget(face, 0, Qt.AlignmentFlag.AlignHCenter)
            cell.addWidget(name)
            row.addLayout(cell)
        box.addLayout(row)
        self.team_lbl = QLabel("")
        self.team_lbl.setWordWrap(True)
        self.team_lbl.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.team_lbl.setStyleSheet("font-size: 11px;")
        box.addWidget(self.team_lbl, 1)
        return page

    def address(self, agent: str) -> None:
        """Clicar no rosto de um agente abre a conversa com o nome dele já escrito."""
        self.show_tab(TAB_CHAT)
        self.input.setText(f"{agent.title()}, ")
        self.input.setFocus()

    # ----- comportamento
    def press(self, action: str) -> threading.Thread:
        """Botão de mídia. O trabalho (PowerShell, ~1 s) roda em outra thread para a ilha não travar."""
        def work() -> None:
            from core.media_keys import act

            try:
                result = act(action)
                self._note_sig.emit("" if result.get("ok") else str(result.get("message", "")))
            except RuntimeError:  # ilha destruída
                pass

        worker = threading.Thread(target=work, daemon=True)
        worker.start()
        QTimer.singleShot(1200, self._safe_poll)
        return worker

    def _show_note(self, text: str) -> None:
        if text:
            self.artist_lbl.setText(text)

    def _safe_poll(self) -> None:
        try:
            self._poll()
        except RuntimeError:
            pass

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text:
            return
        self.input.clear()
        self._start_waiting()
        if self._on_send:
            self._on_send(text)

    def show_tab(self, index: int) -> None:
        self.pages.setCurrentIndex(index)
        for i, button in enumerate(self._tabs):
            button.setChecked(i == index)
        if index == 1:
            self._poll()
        if index == TAB_GOALS:
            self._refresh_goals()
        if index == TAB_TEAM:
            self._refresh_team()
        if index == TAB_CHAT:
            self.input.setFocus()

    def _set_topmost(self, value: bool) -> None:
        if value == self._topmost:
            return
        self._topmost = value
        was_visible = self.isVisible()
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, value)  # trocar a flag esconde a janela: mostra de novo
        if was_visible:
            self.show()

    def summon(self) -> None:
        """Traz a ilha para a frente e abre (pela bandeja, quando algum programa a cobriu)."""
        self.set_expanded(True)
        self.show()
        self.raise_()

    def _make_tray(self):
        if not QSystemTrayIcon.isSystemTrayAvailable():
            return None
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(LIME))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(3, 3, 26, 26)
        painter.setPen(QColor(BG))
        painter.setFont(QFont("Segoe UI", 15, QFont.Weight.Bold))
        painter.drawText(pixmap.rect(), Qt.AlignmentFlag.AlignCenter, self._name[:1].upper())
        painter.end()
        tray = QSystemTrayIcon(QIcon(pixmap), self)
        tray.setToolTip(self._name)
        menu = QMenu()
        menu.addAction("Mostrar a ilha", self.summon)
        for label, key in (("Abrir painel grande", "panel"), ("Silenciar microfone", "mute"), ("Parar tudo", "stop"),
                           ("Sair do " + self._name, "quit")):
            menu.addAction(label, lambda k=key: self._hooks.get(k) and self._hooks[k]())
        tray.setContextMenu(menu)
        tray.activated.connect(lambda reason: self.summon() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        tray.show()
        self._tray_menu = menu
        return tray

    def set_expanded(self, value: bool) -> None:
        self._expanded = bool(value)
        self._set_topmost(self._expanded)
        self._apply_size()
        if self._expanded:
            self._auto_close.start(AUTO_CLOSE_MS)
        else:
            self._auto_close.stop()

    def _maybe_close(self) -> None:
        """Fecha sozinha, mas nunca no meio de uma digitação ou com o mouse em cima."""
        if self._expanded and not self.underMouse() and not self.input.text().strip():
            self.set_expanded(False)
        elif self._expanded:
            self._auto_close.start(AUTO_CLOSE_MS)

    def enterEvent(self, event) -> None:
        self._auto_close.stop()

    def leaveEvent(self, event) -> None:
        if self._expanded:
            self._auto_close.start(AUTO_CLOSE_MS)

    # ----- personalização e adaptação ao aparelho
    def _read_device(self) -> dict:
        screen = QApplication.primaryScreen()
        size = None
        if screen is not None:
            geometry, ratio = screen.geometry(), float(screen.devicePixelRatio())
            size = (round(geometry.width() * ratio), round(geometry.height() * ratio), ratio)
        return device_profile.detect(size)

    def _read_and_keep_device(self) -> dict:
        self._device = self._read_device()
        return self._device

    def _power_tick(self) -> None:
        if self._power.step() is not None:
            self.apply_prefs()

    def apply_prefs(self, prefs: dict | None = None, device: dict | None = None) -> None:
        """Aplica tema, posição, tamanho, transparência e modo de energia. Chamado ao abrir, ao mudar um ajuste e quando a energia muda."""
        self._prefs = theme.validate(prefs) if prefs is not None else theme.load()
        if device is not None:
            self._device = device
        set_palette(theme.palette(self._prefs))
        mode = device_profile.power_mode(self._device, self._prefs["power_mode"])
        self._tuning = device_profile.tuning(mode, self._device)
        chosen = self._prefs["island"]["scale"]
        self._scale = chosen if abs(chosen - 1.0) > 0.01 else self._tuning.island_scale  # o que você escolheu vale mais que o sugerido
        self._closed = (round(CLOSED[0] * self._scale), round(CLOSED[1] * self._scale))
        self._open = (round(OPEN[0] * self._scale), round(OPEN[1] * self._scale))
        self.setStyleSheet(build_qss(self._scale))
        self._restyle()
        self.setWindowOpacity(self._prefs["island"]["opacity"])
        poll = getattr(self, "_poll_timer", None)
        if poll is not None:
            poll.setInterval(self._tuning.media_poll_ms)
        self._apply_size()
        if self.on_tuning is not None:
            self.on_tuning(self._tuning)

    def _restyle(self) -> None:
        """Fontes e estilos que não vêm da folha geral (criados em código)."""
        s = self._scale
        self.pill.setFont(QFont("Segoe UI", max(7, round(10 * s)), QFont.Weight.DemiBold))
        self.clock_lbl.setFont(QFont("Segoe UI", max(12, round(30 * s)), QFont.Weight.Bold))
        self.title_lbl.setFont(QFont("Segoe UI", max(9, round(15 * s)), QFont.Weight.Bold))
        self.state_lbl.setStyleSheet(f"color: {LIME}; font: 600 {max(8, round(12 * s))}px 'Segoe UI';")
        self.status_lbl.setStyleSheet(f"color: #f5b942; font: {max(8, round(10 * s))}px 'Segoe UI';")
        self.team_lbl.setStyleSheet(f"font-size: {max(8, round(11 * s))}px;")
        self.goal_list.setStyleSheet(f"QListWidget {{ background: transparent; color: {TEXT}; border: none; font: {max(8, round(11 * s))}px 'Segoe UI'; }}"
                                     f"QListWidget::item {{ padding: 3px 4px; border-radius: 6px; }}"
                                     f"QListWidget::item:selected {{ background: {CARD}; color: {LIME}; }}")
        for label in self.pages.widget(TAB_TEAM).findChildren(QLabel):
            if label.objectName() == "dim":
                label.setStyleSheet(f"font-size: {max(7, round(9 * s))}px;")
        size = max(36, round(54 * s))
        for face in self.faces.values():
            face._size = size
            face.setFixedSize(size, size)
        self.update()

    def _apply_size(self) -> None:
        w, h = self._open if self._expanded else self._closed
        self.body.setVisible(self._expanded)
        self.setFixedSize(w, h)
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            x, y = theme.island_origin(self._prefs["island"]["position"], (geo.x(), geo.y(), geo.width(), geo.height()), (w, h))
            self.move(x, y)
        self.update()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and not self._expanded:
            self._opened_at = time.monotonic()
            self.set_expanded(True)
        elif event.button() == Qt.MouseButton.RightButton and self._expanded:
            self.set_expanded(False)

    def mouseDoubleClickEvent(self, event) -> None:
        # o duplo clique que acabou de ABRIR a ilha não pode fechá-la de volta
        recent = time.monotonic() - self._opened_at < QApplication.doubleClickInterval() / 1000 + 0.2
        if event.button() == Qt.MouseButton.LeftButton and self._expanded and not recent:
            self.set_expanded(False)

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key.Key_Escape:
            self.set_expanded(False)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QColor(LINE))
        painter.setBrush(QColor(BG))
        radius = 28 if self._expanded else 18
        painter.drawRoundedRect(QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), radius, radius)

    def _start_waiting(self) -> None:
        self._waiting_since = time.monotonic()
        self.reply_lbl.setText("Pensando…")

    def _check_waiting(self) -> None:
        """Passou de 10 s sem resposta: diz isso e mostra o último aviso do sistema (em vez de ficar em "…" para sempre)."""
        if not self._waiting_since:
            return
        waited = time.monotonic() - self._waiting_since
        if waited > 120:
            self._waiting_since = 0.0
        elif waited > 10:
            self.reply_lbl.setText(f"Sem resposta há {int(waited)} s. " + (self._last_notice or "Confira a internet e a chave do Gemini."))

    def _tick(self) -> None:
        self._check_waiting()
        self._goal_tick += 1
        if self._goal_tick % 3 == 0 and (self._expanded or self._goal_tick % 9 == 0):  # a cada 3 s aberta, a cada 9 s fechada
            self._safe_refresh_goals()
        now = time.localtime()
        self.pill.setText(pill_text(self._media, self._state, now, self._alert))
        self.clock_lbl.setText(f"{now.tm_hour:02d}:{now.tm_min:02d}")
        self.date_lbl.setText(date_text(now))
        self.state_lbl.setText("●  " + STATES.get(self._state, "pronto"))
        if self._media.get("duration"):  # a barra anda sozinha entre uma leitura e outra
            if self._media.get("playing"):
                self._media["position"] = min(self._media["duration"], self._media.get("position", 0) + 1)
            self._paint_progress()

    def _paint_progress(self) -> None:
        from core.now_playing import clock

        pos, end = self._media.get("position", 0), self._media.get("duration", 0)
        self.progress.setValue(int(1000 * pos / end) if end else 0)
        self.pos_lbl.setText(clock(pos))
        self.end_lbl.setText("-" + clock(end - pos) if end else "")

    def _poll(self) -> None:
        if self._busy:
            return
        self._busy = True

        def work() -> None:
            try:
                reader = self._reader
                if reader is None:
                    from core.now_playing import current as reader
                self._media_sig.emit(reader() or {})
            except RuntimeError:  # ilha já destruída
                pass
            finally:
                self._busy = False

        threading.Thread(target=work, daemon=True).start()

    def _set_media(self, media: dict) -> None:
        self._media = media
        if media:
            self.title_lbl.setText(media["title"])
            self.artist_lbl.setText((media["artist"] or media["app"]).strip() or "—")
            if media.get("duration"):
                self._paint_progress()
            else:
                self.progress.setValue(0)
                self.pos_lbl.setText("")
                self.end_lbl.setText("")
        else:
            self.title_lbl.setText("Nada tocando")
            self.artist_lbl.setText("Toque algo no Spotify, YouTube ou outro player.")
            self.progress.setValue(0)
            self.pos_lbl.setText("")
            self.end_lbl.setText("")
        self._tick()

    def _refresh_team(self) -> None:
        try:
            from core.stark_crew import crew, format_line

            rows = crew().board.recent(12)
            recent = {r.get("from") for r in rows[-6:]}
            for agent, face in self.faces.items():
                face.set_active(agent in recent)  # ponto verde: falou há pouco
            self.team_lbl.setText("\n".join(format_line(r)[:70] for r in reversed(rows[-3:])) or "A equipe está em silêncio.")
        except Exception:
            self.team_lbl.setText("Sala indisponível agora.")

    # ----- ligações com o Rafael
    def on_state(self, state: str) -> None:
        self._state = str(state or "IDLE").upper()
        self._tick()

    def on_log(self, text: str) -> None:
        from ui_shell import parse_log

        role, body = parse_log(text, self._name)
        if role == "user" and body:
            self.heard_lbl.setText("Ouvi: " + body[:110])
        if role == "sys" and body.upper().startswith(("SYS:", "ERR:", "NET:")):
            self._last_notice = body.split(":", 1)[1].strip()[:140]
            is_error = body.upper().startswith("ERR")
            self.status_lbl.setText(("Erro: " if is_error else "Aviso: ") + self._last_notice)
            self._alert = ("⚠  " + self._last_notice[:24]) if is_error else self._alert
            self._tick()
        if role == "ai" and body:
            self._waiting_since = 0.0
            self._alert = ""
            self.status_lbl.setText("")
            self._tick()  # tira o alerta da pílula na hora, sem esperar o relógio
            self.reply_lbl.setText(body[:260])
