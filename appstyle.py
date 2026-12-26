"""
appstyle - the shared look of the PySide6 apps (FileBot Pipeline, Split on Black, SushiSync, ...).

ONE file, copy it next to each app's code. The master copy and the rules it follows are in STYLE.md.
Change a style here (master copy), bump APPSTYLE_VERSION, then copy the file into every app.

    import appstyle
    app.setStyle("Fusion")
    app.setFont(appstyle.base_font())
    app.setStyleSheet(appstyle.stylesheet(mode))        # mode is "dark" or "light"

Widget variants are chosen with properties, never with colours in code:
    QPushButton   primary=True              accent button           kind="use"  green button
    QLabel        dim=True                  muted text              objectName "title" / "h2" / "version"
    QLabel#chip   tone = good|bad|warn|accent                       QFrame#banner / QLabel#banner  tone = good|bad|warn
    QFrame#folderCard  selected=True        QFrame#panel            QPlainTextEdit/QTextEdit#log   monospace
    QFrame#section     (a settings group: card fill, no hover)         QLabel#h3  (section heading)
    QLabel#statusText  tone = good|bad|warn  (coloured one-line status, no background)
Call appstyle.prop(widget, name=value) to change a property later (it re-polishes the widget).
"""
from __future__ import annotations

import tempfile
from pathlib import Path

APPSTYLE_VERSION = "1.2"

DARK = {
    "bg": "#101216", "surface": "#171a21", "card": "#1c2029", "border": "#2a2f3b",
    "text": "#e8eaf0", "dim": "#8c94a6", "accent": "#5b9dff", "accent_text": "#0b1220",
    "good": "#3ecf8e", "bad": "#ff6b6b", "warn": "#f5b942", "hover": "#232835",
}
LIGHT = {
    "bg": "#f3f5f9", "surface": "#ffffff", "card": "#ffffff", "border": "#dde1e9",
    "text": "#1c2230", "dim": "#667085", "accent": "#2f6fed", "accent_text": "#ffffff",
    "good": "#14935c", "bad": "#d63f3f", "warn": "#b97d05", "hover": "#eceff5",
}

SANS = '"Segoe UI", "Inter", "Helvetica Neue", Arial, sans-serif'
MONO = '"Cascadia Mono", "Consolas", "Courier New", monospace'


def palette(mode: str) -> dict[str, str]:
    return DARK if mode == "dark" else LIGHT


def rgba(color: str, alpha: float) -> str:
    """'#rrggbb' -> 'rgba(r,g,b,alpha)' (used for tinted banners and selections)."""
    r, g, b = (int(color[i:i + 2], 16) for i in (1, 3, 5))
    return f"rgba({r},{g},{b},{alpha})"


# --------------------------------------------------------------------------
# Small images the stylesheet needs (checkbox tick, combo-box chevron). They are drawn at
# start-up into the temp folder, so no data files have to be shipped with the exe.
# --------------------------------------------------------------------------
def _asset(name: str, color: str, size: int, draw) -> str:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter, QPen

    folder = Path(tempfile.gettempdir()) / f"appstyle-assets-{APPSTYLE_VERSION}"
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{name}_{color.lstrip('#')}"
    for scale, suffix in ((1, ""), (2, "@2x")):
        path = folder / f"{stem}{suffix}.png"
        if path.exists():
            continue
        px = size * scale
        img = QImage(px, px, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(QColor(color))
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.scale(scale, scale)
        draw(p, pen)
        p.end()
        img.save(str(path), "PNG")
    return (folder / f"{stem}.png").as_posix()


def _tick(color: str) -> str:
    def draw(p, pen):
        pen.setWidthF(2.0)
        p.setPen(pen)
        p.drawPolyline([_pt(3.8, 8.4), _pt(6.6, 11.2), _pt(12.2, 4.8)])
    return _asset("tick", color, 16, draw)


def _chevron(color: str, up: bool = False) -> str:
    def draw(p, pen):
        pen.setWidthF(1.8)
        p.setPen(pen)
        a, b = (9.0, 5.0) if up else (5.0, 9.0)
        p.drawPolyline([_pt(3.0, a), _pt(7.0, b), _pt(11.0, a)])
    return _asset("chevron_up" if up else "chevron", color, 14, draw)


def _pt(x: float, y: float):
    from PySide6.QtCore import QPointF
    return QPointF(x, y)


# --------------------------------------------------------------------------
# The stylesheet
# --------------------------------------------------------------------------
def stylesheet(mode: str) -> str:
    c = palette(mode)
    on_good = c["accent_text"] if mode == "dark" else "#ffffff"
    tick = _tick(c["accent_text"])
    chevron = _chevron(c["dim"])
    chevron_up = _chevron(c["dim"], up=True)
    return f"""
* {{ font-family: {SANS}; font-size: 10pt; }}
QWidget {{ background: {c['bg']}; color: {c['text']}; }}
QLabel {{ background: transparent; }}
QLabel#dim, QLabel[dim="true"], WrapLabel[dim="true"] {{ color: {c['dim']}; }}
QLabel#title {{ font-size: 15pt; font-weight: 600; }}
QLabel#version {{ color: {c['dim']}; font-size: 9pt; }}
QLabel#h2, WrapLabel#h2 {{ font-size: 12pt; font-weight: 600; }}
QLabel#info {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; padding: 10px 12px; }}

QFrame#panel {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame#panel QLabel, QFrame#panel QWidget#inner {{ background: transparent; }}

QPushButton {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 14px; }}
QPushButton:hover {{ background: {c['hover']}; }}
QPushButton:disabled {{ color: {c['dim']}; background: {c['surface']}; }}
QPushButton[primary="true"] {{ background: {c['accent']}; color: {c['accent_text']}; border: none; font-weight: 600; }}
QPushButton[primary="true"]:hover {{ background: {c['accent']}; }}
QPushButton[primary="true"]:disabled {{ background: {c['border']}; color: {c['dim']}; }}
QPushButton[kind="use"] {{ background: {c['good']}; color: {on_good}; border: none; font-weight: 600; }}
QPushButton[kind="use"]:hover {{ background: {c['good']}; }}
QPushButton:checked {{ background: {c['accent']}; color: {c['accent_text']}; }}

QCheckBox {{ spacing: 8px; background: transparent; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border: 1px solid {c['dim']}; border-radius: 4px; background: {c['card']}; }}
QCheckBox::indicator:hover {{ border-color: {c['accent']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url({tick}); }}
QCheckBox::indicator:disabled {{ background: {c['surface']}; border-color: {c['border']}; }}

QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ background: transparent; border: none; padding: 0px; }}
QListWidget::item:selected, QListWidget::item:hover {{ background: transparent; }}
QListWidget#choices {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 10px; }}
QListWidget#choices::item {{ padding: 10px 12px; border-radius: 8px; margin: 2px 4px; }}
QListWidget#choices::item:hover {{ background: {c['hover']}; }}
QListWidget#choices::item:selected {{ background: {c['accent']}; color: {c['accent_text']}; }}

QFrame#section {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame#section QLabel, QFrame#section QCheckBox {{ background: transparent; }}
QLabel#h3, WrapLabel#h3 {{ font-size: 10pt; font-weight: 600; }}
QLabel#statusText[tone="good"] {{ color: {c['good']}; }}
QLabel#statusText[tone="bad"] {{ color: {c['bad']}; }}
QLabel#statusText[tone="warn"] {{ color: {c['warn']}; }}

QFrame#folderCard {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
QFrame#folderCard:hover {{ background: {c['hover']}; }}
QFrame#folderCard[selected="true"] {{ border: 1px solid {c['accent']}; }}

QLabel#chip {{ border-radius: 9px; padding: 2px 9px; font-size: 9pt; font-weight: 600;
  background: {c['border']}; color: {c['text']}; }}
QLabel#chip[tone="good"] {{ background: {c['good']}; color: {on_good}; }}
QLabel#chip[tone="bad"] {{ background: {c['bad']}; color: #ffffff; }}
QLabel#chip[tone="warn"] {{ background: {c['warn']}; color: #1a1300; }}
QLabel#chip[tone="accent"] {{ background: {c['accent']}; color: {c['accent_text']}; }}

QFrame#banner, QLabel#banner {{ border-radius: 10px; }}
QLabel#banner {{ padding: 10px 14px; font-weight: bold; }}
QFrame#banner[tone="bad"] WrapLabel {{ color: {c['bad']}; }}
QFrame#banner[tone="bad"], QLabel#banner[tone="bad"] {{ background: {rgba(c['bad'], 0.16)}; color: {c['bad']}; border: 1px solid {c['bad']}; }}
QFrame#banner[tone="warn"] WrapLabel {{ color: {c['warn']}; }}
QFrame#banner[tone="warn"], QLabel#banner[tone="warn"] {{ background: {rgba(c['warn'], 0.16)}; color: {c['warn']}; border: 1px solid {c['warn']}; }}
QFrame#banner[tone="good"] WrapLabel {{ color: {c['good']}; }}
QFrame#banner[tone="good"], QLabel#banner[tone="good"] {{ background: {rgba(c['good'], 0.14)}; color: {c['good']}; border: 1px solid {c['good']}; }}

QProgressBar {{ background: {c['border']}; border: none; border-radius: 4px; max-height: 8px; min-height: 8px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 4px; }}

QTabWidget::pane {{ border: none; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {c['dim']}; padding: 8px 16px; margin-right: 4px; border-bottom: 2px solid transparent; }}
QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {c['accent']}; }}
QTabBar::tab:hover {{ color: {c['text']}; }}

QTextEdit, QPlainTextEdit, QLineEdit {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px 8px;
  selection-background-color: {c['accent']}; selection-color: {c['accent_text']}; }}
QTextEdit#log, QPlainTextEdit#log {{ font-family: {MONO}; font-size: 9pt; }}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus {{ border: 1px solid {c['accent']}; }}
QLineEdit:disabled {{ color: {c['dim']}; background: {c['surface']}; }}

QComboBox {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px 8px; padding-right: 26px; }}
QComboBox:hover {{ background: {c['hover']}; }}
QComboBox:focus, QComboBox:on {{ border: 1px solid {c['accent']}; }}
QComboBox::drop-down {{ border: none; width: 24px; background: transparent; }}
QComboBox::down-arrow {{ image: url({chevron}); width: 14px; height: 14px; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['border']}; outline: 0;
  selection-background-color: {c['accent']}; selection-color: {c['accent_text']}; }}
QSpinBox, QDoubleSpinBox {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 5px 8px;
  selection-background-color: {c['accent']}; selection-color: {c['accent_text']}; }}
QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {c['accent']}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button {{ subcontrol-origin: border; subcontrol-position: top right; width: 22px; border: none; background: transparent; }}
QSpinBox::down-button, QDoubleSpinBox::down-button {{ subcontrol-origin: border; subcontrol-position: bottom right; width: 22px; border: none; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({chevron_up}); width: 12px; height: 12px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({chevron}); width: 12px; height: 12px; }}
QPushButton::menu-indicator {{ image: none; width: 0px; }}

QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: {c['dim']}; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 5px; min-width: 28px; }}
QScrollBar::handle:horizontal:hover {{ background: {c['dim']}; }}

QTableWidget, QTableView {{ background: {c['card']}; border: 1px solid {c['border']}; border-radius: 10px; gridline-color: {c['border']};
  selection-background-color: {rgba(c['accent'], 0.25)}; selection-color: {c['text']}; outline: 0; }}
QTableWidget::item:selected, QTableView::item:selected {{ background: {rgba(c['accent'], 0.25)}; color: {c['text']}; }}
QTableWidget QLineEdit, QTableView QLineEdit {{ padding: 1px 6px; border-radius: 6px; }}
QTableWidget QComboBox, QTableView QComboBox {{ padding: 1px 6px; padding-right: 26px; border-radius: 6px; }}
QHeaderView {{ background: {c['surface']}; border: none; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['dim']}; border: none; padding: 6px 8px; }}
QSplitter::handle {{ background: transparent; width: 14px; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['border']}; }}
QMessageBox {{ background: {c['surface']}; }}
QMenu {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px; padding: 6px; }}
QMenu::item {{ padding: 7px 22px; border-radius: 6px; }}
QMenu::item:selected {{ background: {c['hover']}; }}
QMenu::separator {{ height: 1px; background: {c['border']}; margin: 5px 8px; }}
"""


# --------------------------------------------------------------------------
# Helpers every app uses
# --------------------------------------------------------------------------
def base_font():
    """Application font: Segoe UI 10 pt. Call app.setFont(appstyle.base_font())."""
    from PySide6.QtGui import QFont
    return QFont("Segoe UI", 10)


def prop(widget, **props) -> None:
    """Set dynamic properties (tone, primary, dim, selected, kind) and re-apply the stylesheet."""
    for name, value in props.items():
        widget.setProperty(name, value)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


ROW_HEIGHT = 32


def style_table(table, row_height: int = ROW_HEIGHT) -> None:
    """Rows tall enough for the in-cell editor (a text field needs more than the default row)."""
    table.verticalHeader().setDefaultSectionSize(row_height)


def title_block(title: str, version: str):
    """The window header's left side: the title with the version in small grey text under it."""
    from PySide6.QtWidgets import QLabel, QVBoxLayout
    box = QVBoxLayout()
    box.setSpacing(0)
    t = QLabel(title)
    t.setObjectName("title")
    v = QLabel(f"v{version}")
    v.setObjectName("version")
    box.addWidget(t)
    box.addWidget(v)
    return box


def icon_from_svg(svg_text: str):
    """A multi-size QIcon from SVG text (so the exe needs no icon data file)."""
    from PySide6.QtCore import QByteArray, QRectF, Qt
    from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
    from PySide6.QtSvg import QSvgRenderer
    renderer = QSvgRenderer(QByteArray(svg_text.encode()))
    icon = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        img = QImage(size, size, QImage.Format_ARGB32)
        img.fill(Qt.transparent)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        renderer.render(p, QRectF(0, 0, size, size))
        p.end()
        icon.addPixmap(QPixmap.fromImage(img))
    return icon


def set_windows_app_id(app_id: str) -> None:
    """Give the app its own taskbar identity so Windows shows its icon, not Python's."""
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(app_id)
    except Exception:
        pass


def load_mode(org: str, app: str) -> str:
    """The saved theme ('dark' unless the person chose light), kept in QSettings(org, app)."""
    try:
        from PySide6.QtCore import QSettings
        return "light" if str(QSettings(org, app).value("theme", "dark")) == "light" else "dark"
    except Exception:
        return "dark"


def save_mode(mode: str, org: str, app: str) -> None:
    try:
        from PySide6.QtCore import QSettings
        QSettings(org, app).setValue("theme", mode)
    except Exception:
        pass


if __name__ == "__main__":
    print(f"appstyle {APPSTYLE_VERSION}")
