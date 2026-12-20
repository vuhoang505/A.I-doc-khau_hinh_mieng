"""Qt palette and monochrome vector icons, rendered at display scale."""
from __future__ import annotations
from dataclasses import dataclass
import os
from pathlib import Path

from PySide6.QtCore import Qt, QSize
from PySide6.QtGui import QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QLabel, QPushButton


def configure_fonts(application):
    # Offscreen Windows Qt can report an empty system font database.
    if "Segoe UI" not in QFontDatabase.families() and os.name == "nt":
        fonts = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "Fonts"
        for stem in ("segoeui", "seguisb", "segoeuib", "consola", "consolab"):
            path = fonts / f"{stem}.ttf"
            if path.is_file():
                QFontDatabase.addApplicationFont(str(path))
    if "Segoe UI" in QFontDatabase.families():
        application.setFont(QFont("Segoe UI", 10))


@dataclass(frozen=True)
class Colors:
    bg: str
    panel: str
    raised: str
    field: str
    line: str
    ink: str
    dim: str
    accent: str
    hover: str
    tint: str
    warm: str
    danger: str
    good: str


DARK = Colors("#090f17", "#101a26", "#162333", "#0c141e", "#253445", "#eef5fc", "#96aabe",
              "#44dfeb", "#203244", "#0e323e", "#ffc87a", "#ff8c92", "#5ee4b4")
LIGHT = Colors("#edf3f8", "#ffffff", "#f3f7fa", "#f7fafc", "#d5e1e8", "#112b3c", "#496478",
               "#007a8b", "#e5f1f6", "#dbf4f6", "#925000", "#b52236", "#077954")


PATHS = {
    "logo": "M2 12 Q6 6 10 7 L12 8 14 7 Q18 6 22 12 Q12 23 2 12 Z M5 12 H8 L10 10 12 15 14 10 16 12 H19",
    "home": "M3 3H10V10H3Z M14 3H21V10H14Z M3 14H10V21H3Z M14 14H21V21H14Z",
    "camera": "M4 5H14Q16 5 16 7V17Q16 19 14 19H4Q2 19 2 17V7Q2 5 4 5Z M16 10L22 6V18L16 14",
    "video": "M5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 5 3Z M10 8L16 12L10 16Z",
    "lab": "M2 12H5L8 4L12 20L16 7L18 12H22",
    "model": "M12 2L21 7V17L12 22L3 17V7Z M3 7L12 12L21 7 M12 12V22",
    "text": "M4 4H20Q22 4 22 6V18Q22 20 20 20H4Q2 20 2 18V6Q2 4 4 4Z M6 11H10 M14 11H18 M6 15H18",
    "performance": "M3 17A10 10 0 1 1 21 17 M12 14L17 9 M11 15A1 1 0 1 0 13 15A1 1 0 1 0 11 15 M5 20H19",
    "history": "M3 10A9 9 0 1 1 4 17 M3 4V10H9 M12 7V12L16 14",
    "settings": "M3 5H11 M15 5H21 M3 12H5 M9 12H21 M3 19H13 M17 19H21 "
                "M11 3H15V7H11Z M5 10H9V14H5Z M13 17H17V21H13Z",
    "diag": "M4 3H20Q22 3 22 5V17H2V5Q2 3 4 3Z M12 17V21 M8 21H16 M6 10L9 13L16 6",
    "lock": "M5 10H19V21H5Z M8 10V7A4 4 0 0 1 16 7V10 M12 14V17",
    "folder": "M3 19V5Q3 4 4 4H9L12 7H20Q21 7 21 8V19Z M4 11H21",
    "arrow": "M4 12H20 M14 6L20 12L14 18",
    "play": "M6 4L20 12L6 20Z",
    "pause": "M7 5H10V19H7Z M14 5H17V19H14Z",
    "stop": "M5 5H19V19H5Z",
    "plus": "M12 4V20 M4 12H20",
    "copy": "M8 8H21V21H8Z M4 15H3V3H15V4",
    "save": "M4 4H17L21 8V20H4Z M8 4V10H16V4 M8 20V14H16V20",
    "check": "M4 12L10 18L21 6",
    "download": "M12 3V16 M6 10L12 16L18 10 M3 16V21H21V16",
    "refresh": "M20 10A8 8 0 1 0 19 17 M20 4V10H14",
    "edit": "M4 16L17 3L21 7L8 20L3 21Z M14 6L18 10",
    "trash": "M3 6H21 M6 6L7 21H17L18 6 M9 6V3H15V6 M10 10V17 M14 10V17",
    "eye": "M2 12Q12 -2 22 12Q12 26 2 12Z M9 12A3 3 0 1 1 15 12A3 3 0 1 1 9 12",
    "close": "M6 6L18 18M6 18L18 6",
}


def icon(name: str, color: str) -> QIcon:
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="24" height="24">'
           f'<path stroke="{color}" fill="none" stroke-linecap="round" stroke-linejoin="round" '
           f'stroke-width="1.75" d="{PATHS[name]}"/></svg>')
    pixmap = QPixmap(60, 60)
    pixmap.fill(Qt.GlobalColor.transparent)
    paint = QPainter(pixmap)
    QSvgRenderer(svg.encode()).render(paint)
    paint.end()
    return QIcon(pixmap)


def update_icons(root, colors: Colors):
    for widget in root.findChildren(QPushButton):
        name = widget.property("glyph")
        if name:
            color = (colors.accent if widget.isChecked() else colors.dim if widget.property("nav")
                     else colors.danger if widget.property("kind") == "danger" else
                     "#06262b" if widget.property("kind") == "primary" else colors.ink)
            widget.setIcon(icon(name, color))
    for label in root.findChildren(QLabel):
        name = label.property("glyph")
        if name:
            size = label.property("glyphSize") or 20
            label.setPixmap(icon(name, colors.accent).pixmap(QSize(size, size)))


def stylesheet(c: Colors) -> str:
    primary = "#49dce8" if c == DARK else "#53d9e6"
    return f"""
    QWidget {{font-family: 'Segoe UI', 'Arial'; font-size: 14px; color:{c.ink};}}
    QWidget#body, QMainWindow, QDialog {{background:{c.bg};}}
    QWidget#sidebar, QWidget#top, QFrame#panel {{background: {c.panel};}}
    QWidget#sidebar {{border-right: 1px solid {c.line};}}
    QWidget#top {{border-bottom: 1px solid {c.line};}}
    QFrame#panel {{border-radius: 14px; border: 1px solid {c.line};}}
    QFrame#soft {{background: {c.raised}; border-radius: 10px; border: 1px solid {c.line};}}
    QFrame#rule {{background:{c.line}; border:0;}}
    QLabel {{background:transparent; border:none;}}
    QLabel[role="title"] {{font-size:23px; font-weight:700;}}
    QLabel[role="hero"] {{font-size:30px; font-weight:700;}}
    QLabel[role="brand"] {{font-size:19px; font-weight:800; letter-spacing:2px;}}
    QLabel[role="heading"] {{font-size:16px; font-weight:650;}}
    QLabel[role="eyebrow"] {{font-size:11px; font-weight:700; letter-spacing:1.3px; color:{c.accent};}}
    QLabel[role="group"] {{font-size:11px; font-weight:650; letter-spacing:1px; color:{c.dim};}}
    QLabel[role="hint"] {{color:{c.dim}; font-size:13px;}}
    QLabel[role="detail"] {{color:{c.dim}; font-size:12px;}}
    QLabel[role="muted"] {{color:{c.dim};}}
    QLabel[role="number"] {{font-family:'Consolas'; font-size:23px; font-weight:700;}}
    QLabel[role="mono"] {{font-family:'Consolas'; font-size:13px; color:{c.dim};}}
    QLabel[role="accent"] {{color:{c.accent}; font-weight:600;}}
    QLabel[role="good"] {{color:{c.good}; font-weight:600;}}
    QLabel[role="warning"] {{color:{c.warm};}}
    QLabel[role="error"] {{color:{c.danger};}}
    QLabel[role="badge"] {{border-radius:7px; background:{c.tint}; padding:5px 9px; color:{c.accent}; font-size:12px; font-weight:650;}}
    QFrame#notice {{background:{c.raised}; border:1px solid {c.line}; border-radius:9px;}}
    QPushButton {{
        background:{c.raised}; border:1px solid {c.line}; padding:7px 13px; border-radius:8px;
        min-height:19px; font-weight:600;
    }}
    QPushButton:hover {{background:{c.hover}; border-color:{c.dim};}}
    QPushButton:pressed {{background:{c.tint};}}
    QPushButton[kind="primary"] {{background:{primary}; color:#06262b; border-color:{primary};}}
    QPushButton[kind="primary"]:hover {{background:#7ae8ed; border-color:#7ae8ed;}}
    QPushButton[kind="danger"] {{color:{c.danger};}}
    QPushButton[kind="danger"]:hover {{border-color:{c.danger};}}
    QPushButton[kind="flat"] {{background:transparent; border-color:transparent; color:{c.accent}; padding:4px 6px;}}
    QPushButton[kind="flat"]:hover {{background:{c.tint};}}
    QPushButton[nav="true"] {{padding:9px 12px; font-weight:500; text-align:left; color:{c.dim}; background:transparent; border:1px solid transparent;}}
    QPushButton[nav="true"]:hover {{background:{c.raised}; color:{c.ink};}}
    QPushButton[nav="true"]:checked {{background:{c.tint};color:{c.accent}; font-weight:650;}}
    QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPlainTextEdit:focus {{border-color:{c.accent};}}
    QPushButton:disabled, QComboBox:disabled {{background:{c.field}; color:{c.dim}; border-color:{c.line}; font-weight:400;}}
    QLineEdit, QComboBox, QPlainTextEdit, QSpinBox {{
        background:{c.field}; border-radius:7px; border:1px solid {c.line}; min-height:21px; padding:6px 9px;
        selection-background-color:{c.tint}; selection-color:{c.ink};
    }}
    QComboBox::drop-down {{border:0; width:25px;}}
    QComboBox QAbstractItemView, QMenu {{background:{c.raised};color:{c.ink}; border:1px solid {c.line};
        padding:4px; selection-background-color:{c.tint}; selection-color:{c.accent};}}
    QMenu::item {{padding:7px 14px;}}
    QMenu::item:selected {{background:{c.tint};}}
    QTableWidget, QListWidget {{background:{c.field}; border:1px solid {c.line}; border-radius:8px;
        outline:0; alternate-background-color:{c.panel}; gridline-color:{c.line};}}
    QListWidget::item {{padding:7px; border-bottom:1px solid {c.line};}}
    QTableWidget::item {{padding:5px;}}
    QTableWidget::item:selected, QListWidget::item:selected {{background:{c.tint}; color:{c.accent};}}
    QHeaderView {{background:{c.raised};}}
    QHeaderView::section {{background:{c.raised}; color:{c.dim}; padding:8px; border:0; font-size:12px; font-weight:600;}}
    QCheckBox {{spacing:9px; min-height:23px;}}
    QCheckBox::indicator {{width:16px; height:16px; background:{c.field}; border:1px solid {c.dim};border-radius:5px;}}
    QCheckBox::indicator:checked {{background:{c.accent};border:4px solid {c.tint};width:10px;height:10px;}}
    QSlider::groove:horizontal {{height:5px; background:{c.line};border-radius:2px;}}
    QSlider::sub-page:horizontal {{background:{c.accent};border-radius:2px;}}
    QSlider::handle:horizontal {{background:{c.accent}; width:13px; margin:-5px 0;border-radius:6px;}}
    QProgressBar {{background:{c.line}; border-radius:3px; border:0; min-height:6px;max-height:6px;}}
    QProgressBar::chunk {{background:{c.accent};border-radius:3px;}}
    QScrollArea {{background:transparent; border:none;}}
    QScrollArea > QWidget > QWidget {{background:transparent;}}
    QScrollBar {{background:transparent; border:none;}}
    QScrollBar:vertical {{width:9px;}} QScrollBar:horizontal {{height:9px;}}
    QScrollBar::handle {{background:{c.line};border-radius:4px;min-width:24px;min-height:24px;}}
    QScrollBar::handle:hover {{background:{c.dim};}}
    QScrollBar::add-line,QScrollBar::sub-line {{width:0;height:0;}}
    QToolTip {{background:{c.raised};color:{c.ink};border:1px solid {c.line};padding:5px;}}
    QMessageBox, QInputDialog {{background:{c.panel};}}
    """
