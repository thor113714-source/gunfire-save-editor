# -*- coding: utf-8 -*-
# 阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214） · 仅供学习交流，禁止售卖及变相收费。分享请保留署名和使用声明。详见使用声明.txt。
"""PySide6 界面共用的小工具：暗色标题栏、图标、弹窗、文件选择。"""
from __future__ import annotations

import ctypes
import os
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QSettings
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QGuiApplication, QIcon, QPainter,
    QPalette, QPixmap,
)
from PySide6.QtCore import QUrl
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QHBoxLayout, QLabel,
    QLineEdit, QMessageBox, QPushButton, QSizePolicy, QVBoxLayout, QWidget,
)

from gunfire_qt_theme import (
    BG, GOLD, TEXT, TEXT_DIM, STYLESHEET, DAY_COLORS, DAY_STYLESHEET,
)


def switch_icon(day):
    """双倍分辨率的轨道和滑块，日间向右，夜间向左。"""
    pixmap = QPixmap(84, 48)
    pixmap.fill(Qt.transparent)
    with QPainter(pixmap) as painter:
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#AD711C" if day else "#506482"))
        painter.drawRoundedRect(0, 2, 84, 44, 22, 22)
        painter.setBrush(QColor("#FFFFFF"))
        painter.drawEllipse(44 if day else 4, 6, 36, 36)
    pixmap.setDevicePixelRatio(2)
    return QIcon(pixmap)


# ---------------------------------------------------------------- 外观 / DPI
def create_application(argv=None) -> QApplication:
    """创建样式统一的 QApplication。"""
    try:
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    except Exception:
        pass
    app = QApplication.instance()
    if app is None:
        app = QApplication(argv or sys.argv)
    app.setStyle("Fusion")
    app.setFont(QFont("Microsoft YaHei UI", 10))
    apply_theme(app, theme_settings().value("mode", "night") == "day")
    return app


def theme_settings():
    return QSettings(QSettings.IniFormat, QSettings.UserScope, "Xiaoman", "GunfireEditor")


def theme_color(color):
    return DAY_COLORS.get(color, color) if QApplication.instance().property("day") else color


def apply_theme(app, day):
    app.setProperty("day", day)
    palette = QPalette()
    colors = {
        QPalette.Window: BG, QPalette.WindowText: TEXT,
        QPalette.Base: "#0A1017", QPalette.AlternateBase: "#101923",
        QPalette.ToolTipBase: "#1B2633", QPalette.ToolTipText: TEXT,
        QPalette.Text: TEXT, QPalette.Button: "#18232F", QPalette.ButtonText: TEXT,
        QPalette.BrightText: "#FFF7E8", QPalette.Highlight: "#3A4E63",
        QPalette.HighlightedText: "#FFF7E8", QPalette.Link: GOLD,
        QPalette.PlaceholderText: TEXT_DIM,
    }
    for role, color in colors.items():
        palette.setColor(role, QColor(theme_color(color)))
    for role in (QPalette.Text, QPalette.ButtonText, QPalette.WindowText):
        palette.setColor(QPalette.Disabled, role, QColor(theme_color("#5D6A7A")))
    app.setPalette(palette)
    asset_base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    chevron = (asset_base / "ui_assets" / "chevron_down.png").as_posix()
    sheet = DAY_STYLESHEET if day else STYLESHEET
    app.setStyleSheet(sheet.replace("__UI_CHEVRON__", chevron))


def set_title_bar(window) -> None:
    """尽量给 Windows 原生标题栏配色（不支持的系统静默跳过）。"""
    if sys.platform != "win32":
        return
    try:
        hwnd = ctypes.c_void_p(int(window.winId()))
        dwm = ctypes.windll.dwmapi
        set_attr = dwm.DwmSetWindowAttribute
        set_attr.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        set_attr.restype = ctypes.c_long
        day = QApplication.instance().property("day")
        value = ctypes.c_int(int(not day))
        set_attr(hwnd, 20, ctypes.byref(value), ctypes.sizeof(value))
        # Windows 11：标题栏底色 + 文字色（Win10 会忽略）
        caption = ctypes.c_int(0x00F8F4F1 if day else 0x001D140D)  # COLORREF of #0D141D
        text = ctypes.c_int(0x00402A19 if day else 0x00E5EEF2)     # COLORREF of #F2EEE5
        set_attr(hwnd, 35, ctypes.byref(caption), ctypes.sizeof(caption))
        set_attr(hwnd, 36, ctypes.byref(text), ctypes.sizeof(text))
    except Exception:
        pass


def set_style_property(widget: QWidget, name: str, value) -> None:
    """动态改 QSS 属性并刷新样式。"""
    widget.setProperty(name, value)
    style = widget.style()
    if style is not None:
        style.unpolish(widget)
        style.polish(widget)
    widget.update()


# ---------------------------------------------------------------- 图标
class IconProvider:
    """按设备像素比缩放游戏图标，避免高分屏发糊。"""

    def __init__(self, icon_dir):
        self.icon_dir = Path(icon_dir)
        self._cache = {}

    def pixmap(self, wid, size):
        size = int(size)
        screen = QGuiApplication.primaryScreen()
        ratio = float(screen.devicePixelRatio()) if screen is not None else 1.0
        ratio = round(ratio * 4) / 4.0
        key = (int(wid or 0), size, ratio)
        if key in self._cache:
            return self._cache[key]
        path = self.icon_dir / ("%d.png" % wid) if wid else (self.icon_dir / "empty.png")
        if not path.exists():
            path = self.icon_dir / "empty.png"
        pix = QPixmap()
        if path.exists():
            pix = QPixmap(str(path))
        target = max(1, int(round(size * ratio)))
        if not pix.isNull():
            pix = pix.scaled(target, target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        else:
            pix = QPixmap(target, target)
            pix.fill(Qt.transparent)
            if wid:
                with QPainter(pix) as painter:
                    painter.setRenderHint(QPainter.Antialiasing)
                    painter.setPen(Qt.NoPen)
                    painter.setBrush(QColor("#304766"))
                    painter.drawRoundedRect(pix.rect(), target / 4, target / 4)
                    font = QFont("Segoe UI")
                    font.setPixelSize(max(1, target // 3))
                    font.setBold(True)
                    painter.setFont(font)
                    painter.setPen(QColor("#F7D899"))
                    painter.drawText(pix.rect(), Qt.AlignCenter, str(wid))
        pix.setDevicePixelRatio(ratio)
        self._cache[key] = pix
        return pix

    def icon(self, wid, size):
        return QIcon(self.pixmap(wid, size))


def app_icon(icon_dir) -> QIcon:
    """窗口/任务栏图标：深色圆角牌 + 金色符号。"""
    pix = QPixmap(256, 256)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    try:
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#0D141D"))
        painter.drawRoundedRect(8, 8, 240, 240, 48, 48)
        pen = painter.pen()
        pen.setColor(QColor("#D9B36C"))
        pen.setWidth(10)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(18, 18, 220, 220, 38, 38)
        font = QFont("Microsoft YaHei UI")
        font.setPixelSize(90)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("#F2D28A"))
        painter.drawText(pix.rect(), Qt.AlignCenter, "绮满")
    finally:
        painter.end()
    return QIcon(pix)


# ---------------------------------------------------------------- 文本组件
class ElidedLabel(QLabel):
    """太长时按指定方向省略，完整内容放 tooltip。"""

    def __init__(self, parent=None, mode=Qt.ElideMiddle):
        super().__init__(parent)
        self._full_text = ""
        self._mode = mode
        self.setTextFormat(Qt.PlainText)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

    def setFullText(self, text: str):
        self._full_text = "" if text is None else str(text)
        self.setToolTip(self._full_text)
        self._apply_elide()

    def fullText(self) -> str:
        return self._full_text

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._apply_elide()

    def _apply_elide(self):
        width = max(0, self.width() - 2)
        if width <= 0:
            self.setText("")
            return
        self.setText(self.fontMetrics().elidedText(self._full_text, self._mode, width))


# ---------------------------------------------------------------- 暗色标题栏对话框
class ThemedDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("DialogRoot")

    def showEvent(self, event):
        super().showEvent(event)
        set_title_bar(self)


def _button_box(parent, yes_text, no_text, default_no):
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Question)
    box.setTextFormat(Qt.PlainText)
    yes_btn = box.addButton(yes_text, QMessageBox.YesRole)
    no_btn = box.addButton(no_text, QMessageBox.NoRole)
    if default_no:
        box.setDefaultButton(no_btn)
        set_style_property(no_btn, "variant", "primary")
    else:
        box.setDefaultButton(yes_btn)
        set_style_property(yes_btn, "variant", "primary")
    return box, yes_btn, no_btn


def ask_yesno(parent, title, text, default_no=True, yes_text="确定", no_text="取消") -> bool:
    box, yes_btn, _no_btn = _button_box(parent, yes_text, no_text, default_no)
    box.setWindowTitle(title)
    box.setText(text)
    set_title_bar(box)
    box.exec()
    return box.clickedButton() is yes_btn


def info(parent, title, text) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Information)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.PlainText)
    box.setText(text)
    box.addButton("确定", QMessageBox.AcceptRole)
    set_title_bar(box)
    box.exec()


def error(parent, title, text) -> None:
    box = QMessageBox(parent)
    box.setIcon(QMessageBox.Critical)
    box.setWindowTitle(title)
    box.setTextFormat(Qt.PlainText)
    box.setText(text)
    box.addButton("确定", QMessageBox.AcceptRole)
    set_title_bar(box)
    box.exec()


def ask_text(parent, title, prompt, text="") -> str | None:
    dlg = ThemedDialog(parent)
    dlg.setWindowTitle(title)
    dlg.setMinimumWidth(460)
    layout = QVBoxLayout(dlg)
    layout.setContentsMargins(22, 18, 22, 16)
    layout.setSpacing(12)
    title_label = QLabel(prompt)
    title_label.setWordWrap(True)
    layout.addWidget(title_label)
    edit = QLineEdit(text)
    edit.selectAll()
    layout.addWidget(edit)
    bar = QHBoxLayout()
    bar.addStretch(1)
    cancel_btn = QPushButton("取消")
    ok_btn = QPushButton("确定")
    ok_btn.setProperty("variant", "primary")
    ok_btn.setDefault(True)
    bar.addWidget(cancel_btn)
    bar.addWidget(ok_btn)
    layout.addLayout(bar)
    cancel_btn.clicked.connect(dlg.reject)
    ok_btn.clicked.connect(dlg.accept)
    edit.returnPressed.connect(dlg.accept)
    set_title_bar(dlg)
    if dlg.exec() != QDialog.Accepted:
        return None
    return edit.text()


def get_open_file(parent, title, initial_dir="") -> str | None:
    path, _ = QFileDialog.getOpenFileName(
        parent, title, str(initial_dir or ""),
        "枪火重生存档 (*.dat);;所有文件 (*.*)")
    return path or None


def get_save_file(parent, title, initial_dir="", initial_name="") -> str | None:
    default = ""
    if initial_dir:
        default = str(Path(initial_dir) / (initial_name or ""))
    elif initial_name:
        default = str(initial_name)
    dialog = QFileDialog(parent, title, default)
    dialog.setAcceptMode(QFileDialog.AcceptSave)
    dialog.setFileMode(QFileDialog.AnyFile)
    dialog.setDefaultSuffix("dat")
    dialog.setNameFilter("枪火重生存档 (*.dat);;所有文件 (*.*)")
    if dialog.exec() != QDialog.Accepted:
        return None
    files = dialog.selectedFiles()
    return files[0] if files else None


def open_folder(parent, path) -> None:
    target = Path(path)
    try:
        if sys.platform == "win32":
            os.startfile(str(target))
        else:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
    except Exception as exc:
        error(parent, "打不开文件夹", str(exc))
