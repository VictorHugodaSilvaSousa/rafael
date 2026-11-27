"""Rosto de cada agente da equipe, desenhado em código (sem imagens): busto, cabelo, olhos com brilho e um visual próprio por nome.

* JARVIS: mordomo de IA, cabelo escuro, terno, fone no ouvido e olhos azuis brilhantes;
* EDITH: óculos de realidade aumentada com lentes rosadas e cabelo longo;
* SEXTA-FEIRA: franja, rabo de cavalo e microfone de headset;
* VISAO: androide vermelho com a gema amarela na testa e capa verde;
* PULSO: robô ciano com uma tela de batimento na testa;
* FAXINA: boné azul, bandana e um brilho de limpeza;
* OFICINA: capacete laranja de obra e óculos de proteção;
* ESCUDO: capacete com viseira e o brasão de escudo no peito;
* GRANDE SABIO: chapéu de mago roxo com estrela, óculos redondos e barba branca.

Quer usar uma imagem sua? Coloque ``assets/agents/<nome>.png`` (ex.: ``jarvis.png``, ``grande_sabio.png``, ``sexta_feira.png``): se o
arquivo existir, ele aparece no lugar do desenho. O ponto verde no canto mostra quem falou há pouco na Sala.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import QPushButton

ASSETS = Path(__file__).resolve().parent / "assets" / "agents"
COLORS = {"JARVIS": "#6ab7ff", "EDITH": "#ff7ab8", "SEXTA-FEIRA": "#ffb454", "VISAO": "#b794ff", "PULSO": "#5eead4",
          "FAXINA": "#a3e635", "OFICINA": "#fb923c", "ESCUDO": "#f87171", "GRANDE SABIO": "#facc15"}
ROLES = {"JARVIS": "coordena", "EDITH": "risco", "SEXTA-FEIRA": "prazos", "VISAO": "tela", "PULSO": "tempo", "FAXINA": "limpeza",
         "OFICINA": "melhorias", "ESCUDO": "segurança", "GRANDE SABIO": "conserta"}
# (pele, cabelo, olhos, roupa)
LOOK = {
    "JARVIS": ("#f1c7a3", "#1f2937", "#38bdf8", "#111827"), "EDITH": ("#e9b48c", "#8b3a1e", "#7c3aed", "#312e81"),
    "SEXTA-FEIRA": ("#8d5a3b", "#18181b", "#f59e0b", "#7c2d12"), "VISAO": ("#e0453a", "#e0453a", "#fde047", "#166534"),
    "PULSO": ("#7dd3c8", "#0f766e", "#0f172a", "#134e4a"), "FAXINA": ("#d9b38c", "#3f2a1d", "#16a34a", "#1e3a8a"),
    "OFICINA": ("#e8b88f", "#4b2e1c", "#92400e", "#9a3412"), "ESCUDO": ("#c99a73", "#27272a", "#dc2626", "#334155"),
    "GRANDE SABIO": ("#f3d3b8", "#f8fafc", "#475569", "#5b21b6"),
}
INK = QColor("#14110f")


def image_for(agent: str) -> QPixmap | None:
    path = ASSETS / (agent.lower().replace(" ", "_").replace("-", "_") + ".png")
    if path.is_file():
        pixmap = QPixmap(str(path))
        return pixmap if not pixmap.isNull() else None
    return None


def _pt(s: float, x: float, y: float) -> QPointF:
    return QPointF(s * x, s * y)


def _fill(p: QPainter, color: str | QColor, line: str | QColor | None = None, width: float = 0) -> None:
    p.setBrush(QBrush(QColor(color)))
    p.setPen(QPen(QColor(line), width) if line else Qt.PenStyle.NoPen)


def _eye(p: QPainter, s: float, x: float, y: float, iris: str, glow: bool = False) -> None:
    _fill(p, "#ffffff")
    p.drawEllipse(_pt(s, x, y), s * 0.052, s * 0.04)
    _fill(p, iris)
    p.drawEllipse(_pt(s, x, y), s * 0.03, s * 0.03)
    _fill(p, "#0b0b0b")
    p.drawEllipse(_pt(s, x, y), s * 0.016, s * 0.016)
    _fill(p, "#ffffff")
    p.drawEllipse(_pt(s, x - 0.011, y - 0.011), s * 0.008, s * 0.008)
    if glow:
        halo = QColor(iris)
        halo.setAlpha(70)
        _fill(p, halo)
        p.drawEllipse(_pt(s, x, y), s * 0.07, s * 0.055)


def draw_face(painter: QPainter, agent: str, size: float) -> None:
    """Desenha o busto do agente num quadrado ``size`` x ``size`` na origem."""
    p, s = painter, size
    skin, hair, iris, cloth = LOOK.get(agent, LOOK["JARVIS"])
    accent = QColor(COLORS.get(agent, "#c6f432"))
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

    # emblema redondo com degradê na cor do agente
    back = QRadialGradient(_pt(s, 0.5, 0.35), s * 0.7)
    back.setColorAt(0, accent.lighter(135))
    back.setColorAt(1, accent.darker(150))
    p.setBrush(QBrush(back))
    p.setPen(QPen(accent.darker(190), s * 0.03))
    p.drawEllipse(QRectF(s * 0.03, s * 0.03, s * 0.94, s * 0.94))
    clip = QPainterPath()
    clip.addEllipse(QRectF(s * 0.03, s * 0.03, s * 0.94, s * 0.94))
    p.save()
    p.setClipPath(clip)

    if agent == "VISAO":  # capa atrás do corpo
        _fill(p, "#15803d")
        path = QPainterPath(_pt(s, 0.1, 1.05))
        path.quadTo(_pt(s, 0.12, 0.62), _pt(s, 0.5, 0.66))
        path.quadTo(_pt(s, 0.88, 0.62), _pt(s, 0.9, 1.05))
        p.drawPath(path)
    if agent in ("EDITH", "GRANDE SABIO", "SEXTA-FEIRA"):  # cabelo/barba comprido atrás
        _fill(p, hair)
        back_hair = QPainterPath()
        back_hair.addRoundedRect(QRectF(s * 0.27, s * 0.22, s * 0.46, s * (0.62 if agent != "SEXTA-FEIRA" else 0.5)), s * 0.2, s * 0.2)
        p.drawPath(back_hair)

    # busto (roupa) e pescoço
    cloth_grad = QLinearGradient(0, s * 0.72, 0, s)
    cloth_grad.setColorAt(0, QColor(cloth).lighter(125))
    cloth_grad.setColorAt(1, QColor(cloth).darker(130))
    p.setBrush(QBrush(cloth_grad))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(s * 0.16, s * 0.72, s * 0.68, s * 0.5), s * 0.2, s * 0.2)
    _fill(p, QColor(skin).darker(112))
    p.drawRect(QRectF(s * 0.43, s * 0.6, s * 0.14, s * 0.15))
    _fill(p, QColor(skin).darker(120))  # decote
    p.drawPolygon([_pt(s, 0.42, 0.72), _pt(s, 0.58, 0.72), _pt(s, 0.5, 0.84)])

    # cabeça
    head = QRadialGradient(_pt(s, 0.46, 0.4), s * 0.3)
    head.setColorAt(0, QColor(skin).lighter(112))
    head.setColorAt(1, QColor(skin).darker(108))
    p.setBrush(QBrush(head))
    p.setPen(QPen(QColor(skin).darker(150), s * 0.012))
    p.drawEllipse(_pt(s, 0.5, 0.45), s * 0.19, s * 0.23)
    _fill(p, QColor(skin).darker(105))  # orelhas
    for x in (0.31, 0.69):
        p.drawEllipse(_pt(s, x, 0.47), s * 0.03, s * 0.045)

    # rosto
    glow = agent in ("JARVIS", "VISAO", "PULSO")
    if agent == "PULSO":
        _fill(p, "#06231f")  # tela do robô com o batimento
        p.drawRoundedRect(QRectF(s * 0.36, s * 0.27, s * 0.28, s * 0.1), s * 0.03, s * 0.03)
        p.setPen(QPen(QColor("#5eead4"), s * 0.018, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        beat = QPainterPath(_pt(s, 0.38, 0.32))
        for x, y in ((0.45, 0.32), (0.48, 0.285), (0.52, 0.355), (0.55, 0.32), (0.62, 0.32)):
            beat.lineTo(_pt(s, x, y))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(beat)
    for x in (0.4, 0.6):
        _eye(p, s, x, 0.47, iris, glow)
    p.setPen(QPen(QColor(hair if agent not in ("VISAO", "PULSO") else "#7f1d1d" if agent == "VISAO" else "#0f766e"), s * 0.022,
                  Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.setBrush(Qt.BrushStyle.NoBrush)
    for x1, x2 in ((0.34, 0.45), (0.55, 0.66)):  # sobrancelhas
        p.drawLine(_pt(s, x1, 0.405), _pt(s, x2, 0.395 if x1 < 0.5 else 0.395))
    p.setPen(QPen(QColor(skin).darker(145), s * 0.014, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    p.drawLine(_pt(s, 0.5, 0.49), _pt(s, 0.495, 0.545))  # nariz
    p.setPen(QPen(QColor("#7f1d1d") if agent not in ("VISAO", "PULSO") else QColor("#450a0a"), s * 0.02, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    mouth = QPainterPath(_pt(s, 0.43, 0.6))
    mouth.quadTo(_pt(s, 0.5, 0.655), _pt(s, 0.57, 0.6))
    p.drawPath(mouth)
    _fill(p, QColor("#fb7185") if agent not in ("VISAO", "PULSO", "GRANDE SABIO") else QColor(0, 0, 0, 0))
    for x in (0.36, 0.64):  # bochechas
        blush = QColor("#fb7185")
        blush.setAlpha(55)
        _fill(p, blush)
        p.drawEllipse(_pt(s, x, 0.56), s * 0.035, s * 0.022)

    _accessories(p, s, agent, hair, accent)
    p.restore()
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.setPen(QPen(accent.darker(190), s * 0.03))
    p.drawEllipse(QRectF(s * 0.03, s * 0.03, s * 0.94, s * 0.94))


def _accessories(p: QPainter, s: float, agent: str, hair: str, accent: QColor) -> None:
    def arc_hair(color, top=0.2, side=0.3, low=0.36):
        _fill(p, color)
        path = QPainterPath(_pt(s, 0.3, low))
        path.quadTo(_pt(s, 0.28, top), _pt(s, 0.5, top - 0.02))
        path.quadTo(_pt(s, 0.72, top), _pt(s, 0.7, low))
        path.quadTo(_pt(s, 0.62, 0.3), _pt(s, 0.5, 0.31))
        path.quadTo(_pt(s, 0.38, 0.3), _pt(s, 0.3, low))
        p.drawPath(path)

    if agent == "JARVIS":
        arc_hair(hair)
        p.setPen(QPen(QColor("#38bdf8"), s * 0.016))  # fone no ouvido + microfone fino
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(s * 0.28, s * 0.38, s * 0.1, s * 0.16), 90 * 16, 180 * 16)
        p.drawLine(_pt(s, 0.3, 0.54), _pt(s, 0.4, 0.64))
        _fill(p, "#38bdf8")  # anel de energia no peito
        p.drawEllipse(_pt(s, 0.5, 0.9), s * 0.05, s * 0.05)
        _fill(p, "#0b1220")
        p.drawEllipse(_pt(s, 0.5, 0.9), s * 0.028, s * 0.028)
    elif agent == "EDITH":
        arc_hair(hair, 0.19)
        lens = QColor("#f472b6")
        lens.setAlpha(110)
        p.setPen(QPen(QColor("#1f2937"), s * 0.018))
        p.setBrush(QBrush(lens))
        for x in (0.4, 0.6):
            p.drawRoundedRect(QRectF(s * (x - 0.075), s * 0.425, s * 0.15, s * 0.1), s * 0.03, s * 0.03)
        p.drawLine(_pt(s, 0.475, 0.465), _pt(s, 0.525, 0.465))
    elif agent == "SEXTA-FEIRA":
        arc_hair(hair, 0.2)
        _fill(p, hair)  # franja e rabo de cavalo
        p.drawEllipse(_pt(s, 0.74, 0.3), s * 0.06, s * 0.1)
        bang = QPainterPath(_pt(s, 0.3, 0.38))
        bang.quadTo(_pt(s, 0.5, 0.2), _pt(s, 0.7, 0.38))
        bang.quadTo(_pt(s, 0.55, 0.33), _pt(s, 0.3, 0.38))
        p.drawPath(bang)
        p.setPen(QPen(QColor("#fde68a"), s * 0.016))  # headset com microfone
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(s * 0.28, s * 0.26, s * 0.44, s * 0.34), 20 * 16, 140 * 16)
        p.drawLine(_pt(s, 0.31, 0.45), _pt(s, 0.37, 0.62))
        _fill(p, "#fde68a")
        p.drawEllipse(_pt(s, 0.38, 0.63), s * 0.02, s * 0.02)
    elif agent == "VISAO":
        _fill(p, "#fde047", "#a16207", s * 0.01)  # gema da mente
        p.drawEllipse(_pt(s, 0.5, 0.29), s * 0.035, s * 0.04)
        p.setPen(QPen(QColor("#fff7b0"), s * 0.01))
        p.drawPoint(_pt(s, 0.495, 0.28))
        _fill(p, "#ca8a04")  # testa dourada
        p.drawChord(QRectF(s * 0.31, s * 0.22, s * 0.38, s * 0.2), 0, 180 * 16)
    elif agent == "FAXINA":
        _fill(p, "#1d4ed8", "#1e3a8a", s * 0.01)  # boné com aba
        p.drawChord(QRectF(s * 0.3, s * 0.2, s * 0.4, s * 0.3), 0, 180 * 16)
        p.drawRoundedRect(QRectF(s * 0.5, s * 0.33, s * 0.26, s * 0.045), s * 0.02, s * 0.02)
        _fill(p, "#fde047")  # brilho de limpeza
        for x, y, r in ((0.78, 0.22, 0.045), (0.2, 0.3, 0.03)):
            star = QPainterPath(_pt(s, x, y - r))
            for dx, dy in ((r * 0.3, -r * 0.3), (r, 0), (r * 0.3, r * 0.3), (0, r), (-r * 0.3, r * 0.3), (-r, 0), (-r * 0.3, -r * 0.3)):
                star.lineTo(_pt(s, x + dx, y + dy))
            p.drawPath(star)
        _fill(p, "#60a5fa")  # bandana
        p.drawPolygon([_pt(s, 0.38, 0.69), _pt(s, 0.62, 0.69), _pt(s, 0.5, 0.8)])
    elif agent == "OFICINA":
        _fill(p, "#f97316", "#9a3412", s * 0.012)  # capacete de obra
        p.drawChord(QRectF(s * 0.29, s * 0.14, s * 0.42, s * 0.34), 0, 180 * 16)
        p.drawRoundedRect(QRectF(s * 0.26, s * 0.3, s * 0.48, s * 0.05), s * 0.02, s * 0.02)
        _fill(p, "#fdba74")
        p.drawRect(QRectF(s * 0.47, s * 0.15, s * 0.06, s * 0.15))
        goggles = QColor("#bae6fd")
        goggles.setAlpha(120)
        p.setPen(QPen(QColor("#1f2937"), s * 0.016))
        p.setBrush(QBrush(goggles))
        for x in (0.4, 0.6):
            p.drawEllipse(_pt(s, x, 0.47), s * 0.065, s * 0.055)
        p.drawLine(_pt(s, 0.465, 0.47), _pt(s, 0.535, 0.47))
    elif agent == "ESCUDO":
        helm = QLinearGradient(0, s * 0.15, 0, s * 0.45)
        helm.setColorAt(0, QColor("#94a3b8"))
        helm.setColorAt(1, QColor("#475569"))
        p.setBrush(QBrush(helm))
        p.setPen(QPen(QColor("#1e293b"), s * 0.012))
        p.drawChord(QRectF(s * 0.28, s * 0.14, s * 0.44, s * 0.36), 0, 180 * 16)
        _fill(p, "#e2e8f0")
        p.drawRect(QRectF(s * 0.47, s * 0.15, s * 0.06, s * 0.18))
        visor = QColor("#ef4444")
        visor.setAlpha(150)
        _fill(p, visor)
        p.drawRoundedRect(QRectF(s * 0.32, s * 0.4, s * 0.36, s * 0.045), s * 0.02, s * 0.02)
        _fill(p, "#e2e8f0", "#475569", s * 0.012)  # brasão de escudo no peito
        shield = QPainterPath(_pt(s, 0.43, 0.82))
        shield.lineTo(_pt(s, 0.57, 0.82))
        shield.lineTo(_pt(s, 0.57, 0.9))
        shield.quadTo(_pt(s, 0.5, 0.99), _pt(s, 0.43, 0.9))
        shield.closeSubpath()
        p.drawPath(shield)
    elif agent == "GRANDE SABIO":
        p.setPen(QPen(QColor("#475569"), s * 0.016))  # óculos redondos
        p.setBrush(Qt.BrushStyle.NoBrush)
        for x in (0.4, 0.6):
            p.drawEllipse(_pt(s, x, 0.47), s * 0.062, s * 0.062)
        p.drawLine(_pt(s, 0.462, 0.47), _pt(s, 0.538, 0.47))
        _fill(p, "#f8fafc", "#cbd5e1", s * 0.01)  # barba
        beard = QPainterPath(_pt(s, 0.31, 0.55))
        beard.quadTo(_pt(s, 0.32, 0.9), _pt(s, 0.5, 0.92))
        beard.quadTo(_pt(s, 0.68, 0.9), _pt(s, 0.69, 0.55))
        beard.quadTo(_pt(s, 0.62, 0.64), _pt(s, 0.5, 0.63))
        beard.quadTo(_pt(s, 0.38, 0.64), _pt(s, 0.31, 0.55))
        p.drawPath(beard)
        _fill(p, "#6d28d9", "#4c1d95", s * 0.012)  # chapéu de mago com estrela
        p.drawPolygon([_pt(s, 0.26, 0.34), _pt(s, 0.5, -0.12), _pt(s, 0.74, 0.34)])
        p.drawRoundedRect(QRectF(s * 0.2, s * 0.31, s * 0.6, s * 0.06), s * 0.03, s * 0.03)
        _fill(p, "#fde047")
        star = QPainterPath(_pt(s, 0.5, 0.12))
        for dx, dy in ((0.012, 0.03), (0.04, 0.035), (0.018, 0.06), (0.025, 0.095), (0.0, 0.075), (-0.025, 0.095), (-0.018, 0.06),
                       (-0.04, 0.035), (-0.012, 0.03)):
            star.lineTo(_pt(s, 0.5 + dx, 0.12 + dy))
        p.drawPath(star)
    elif agent == "PULSO":
        _fill(p, "#0f766e")  # antena
        p.drawRect(QRectF(s * 0.485, s * 0.12, s * 0.03, s * 0.12))
        _fill(p, "#f43f5e")
        p.drawEllipse(_pt(s, 0.5, 0.11), s * 0.035, s * 0.035)


class AgentFace(QPushButton):
    """Botão redondo com o rosto do agente; ``set_active`` acende o ponto verde."""

    def __init__(self, agent: str, size: int = 56):
        super().__init__()
        self.agent, self._size, self._active = agent, size, False
        self._image = image_for(agent)
        self.setFixedSize(size, size)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFlat(True)
        self.setToolTip(f"{agent.title()}: {ROLES.get(agent, '')}")

    def set_active(self, value: bool) -> None:
        if value != self._active:
            self._active = value
            self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        if self._image is not None:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            clip = QPainterPath()
            clip.addEllipse(QRectF(2, 2, self._size - 4, self._size - 4))
            painter.setClipPath(clip)
            painter.drawPixmap(2, 2, self._image.scaled(self._size - 4, self._size - 4, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                        Qt.TransformationMode.SmoothTransformation))
            painter.setClipping(False)
        else:
            draw_face(painter, self.agent, self._size)
        if self._active:
            painter.setPen(QPen(QColor("#0b0d0c"), 2))
            painter.setBrush(QColor("#4ade80"))
            painter.drawEllipse(QPointF(self._size - 9, self._size - 9), 5.5, 5.5)
