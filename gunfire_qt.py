# -*- coding: utf-8 -*-
# 阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214） · 仅供学习交流，禁止售卖及变相收费。分享请保留署名和使用声明。详见使用声明.txt。
"""阿绮 × 小满 · 枪火重生存档编辑器 —— PySide6 昼夜界面"""
from __future__ import annotations

import html
import os
import re
import sys
from copy import deepcopy
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import (
    QAction, QCloseEvent, QGuiApplication, QKeySequence,
)
from PySide6.QtWidgets import (
    QAbstractSpinBox, QApplication, QComboBox, QDialog, QFileDialog,
    QDoubleSpinBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QPushButton, QScrollArea, QSizePolicy, QSplitter,
    QVBoxLayout, QWidget,
)

import gunfire_qt_common as common
import gunfire_icons
from gunfire_core import (
    APP_TITLE, APP_VERSION, PROJECT_CREDITS, USE_NOTICE, Catalog, SaveDoc, SaveError, app_dir, base_dir,
    find_steam_saves, list_backups, load_presets, prefix_from_record,
    restore_backup as restore_backup_file, save_presets,
)
from gunfire_qt_common import ElidedLabel, IconProvider
from gunfire_qt_dialogs import (
    BackupDialog, ChangeReviewDialog, PresetDialog, SavePickerDialog,
    WeaponPickerDialog,
)
from gunfire_qt_theme import GOLD, QUALITY_COLORS, QUALITY_ORDER, TEXT_DIM, TEXT_MUTED

_SPRITE_RE = re.compile(r"<sprite[^>]*>", re.I)


def clean_text(text):
    if not text:
        return ""
    return " ".join(_SPRITE_RE.sub("", str(text)).split())


def weapon_stat(w):
    ammo = w.get("ammo")
    parts = ["弹夹 %s" % (ammo if ammo is not None else "—")]
    rmax = w.get("resource_max")
    if rmax:
        parts.append("资源 %s" % rmax)
    elif w.get("has_resource"):
        parts.append("有资源")
    return " · ".join(parts)


def _esc(text):
    return html.escape(str(text if text is not None else ""), quote=True)


def _quality(info):
    q = (info or {}).get("quality")
    return q if q in QUALITY_COLORS else "其它"


def _quality_color(quality):
    return common.theme_color(QUALITY_COLORS[quality])


def _decimal_places(value, limit=8):
    text = ("%.*f" % (limit, float(value))).rstrip("0").rstrip(".")
    return len(text.split(".", 1)[1]) if "." in text else 0


def _window_metrics(geo_w, geo_h, hint_w, hint_h):
    """按屏幕可用区域算最小/默认窗口尺寸，避免小屏把底栏裁到屏外。"""
    geo_w = int(geo_w or 0)
    geo_h = int(geo_h or 0)
    if geo_w > 0:
        min_w = min(1000, max(int(hint_w), geo_w - 20))
        width = min(1440, max(min_w, geo_w - 80))
    else:
        min_w, width = max(1000, int(hint_w)), 1440
    if geo_h > 0:
        min_h = min(600, max(int(hint_h), geo_h - 40))
        height = min(980, max(min_h, geo_h - 80))
    else:
        min_h, height = max(600, int(hint_h)), 980
    return min_w, min_h, width, height


class SlotCard(QFrame):
    """宝库槽位卡片：图标 + 槽号 + 名字 + 前缀，悬停看详情。"""

    clicked = Signal(int)

    def __init__(self, slot: int, parent=None):
        super().__init__(parent)
        self.slot = int(slot)
        self.setObjectName("SlotCard")
        self.setProperty("selected", "false")
        self.setProperty("hover", "false")
        self.setProperty("empty", "true")
        self.setCursor(Qt.PointingHandCursor)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(94, 112)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 6, 9, 7)
        layout.setSpacing(1)
        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(3)
        self.index_label = QLabel("%02d" % self.slot)
        self.index_label.setObjectName("SlotIndex")
        top.addWidget(self.index_label)
        top.addStretch(1)
        layout.addLayout(top)
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        self.icon_label.setMinimumHeight(64)
        layout.addWidget(self.icon_label, 1)
        self.name_label = ElidedLabel(self, mode=Qt.ElideRight)
        self.name_label.setAlignment(Qt.AlignCenter)
        self.name_label.setObjectName("SlotName")
        layout.addWidget(self.name_label)
        self.prefix_label = ElidedLabel(self, mode=Qt.ElideRight)
        self.prefix_label.setAlignment(Qt.AlignCenter)
        self.prefix_label.setObjectName("SlotPrefix")
        layout.addWidget(self.prefix_label)
        for child in (self.index_label, self.icon_label,
                      self.name_label, self.prefix_label):
            child.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def set_weapon(self, wid, name, prefix_text, tooltip, empty, icons):
        self.icon_label.setPixmap(icons.pixmap(wid, 66))
        self.name_label.setFullText(name)
        self.prefix_label.setFullText(prefix_text)
        self.setToolTip(tooltip)
        common.set_style_property(self, "empty", "true" if empty else "false")

    def set_selected(self, selected: bool):
        common.set_style_property(self, "selected", "true" if selected else "false")

    def enterEvent(self, event):
        common.set_style_property(self, "hover", "true")
        super().enterEvent(event)

    def leaveEvent(self, event):
        common.set_style_property(self, "hover", "false")
        super().leaveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit(self.slot)
        super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space):
            self.clicked.emit(self.slot)
            event.accept()
            return
        super().keyPressEvent(event)


class EditorWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        _ensure_shortcut_filter()
        self.catalog = Catalog(base_dir() / "catalog.json")
        self.icon_dir = app_dir() / "icons"
        self.icons = IconProvider(self.icon_dir)
        self.doc: SaveDoc | None = None
        self.current_slot: int | None = None
        self._dirty = False
        self._saved_state: dict | None = None
        self._undo_stack: list[dict] = []
        self._redo_stack: list[dict] = []
        self._prefix_items: list[tuple[int, str]] = [(0, "无前缀")]
        self._prefix_syncing = False
        self.add_widgets: dict[str, dict] = {}
        self._delete_buttons: dict[int, QPushButton] = {}
        self.preset_path = app_dir() / "presets.json"
        self._preset_dialog = None
        self._status_text = "把游戏退出，然后打开存档开始"
        if not self.icon_dir.is_dir():
            self._status_text = "图标显示为编号？点击「工具 → 一键获取武器图标」"
        self._file_path: Path | None = None
        self.info_values: dict[str, QLabel] = {}
        self.slot_cards: dict[int, SlotCard] = {}

        self.setWindowTitle("%s   %s" % (APP_TITLE, APP_VERSION))
        self.setWindowIcon(common.app_icon(self.icon_dir))
        self._build_actions()
        self._build_ui()
        self._wire_signals()
        self._initial_state()
        self._apply_default_geometry()

    # ---------------------------------------------------------------- 几何 / 关闭
    def _apply_default_geometry(self):
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            self.setMinimumSize(1000, 600)
            self.resize(1400, 960)
            return
        geo = screen.availableGeometry()
        hint = self.minimumSizeHint()
        min_w, min_h, width, height = _window_metrics(geo.width(), geo.height(),
                                                     hint.width(), hint.height())
        self.setMinimumSize(min_w, min_h)
        self.resize(width, height)
        self.move(geo.x() + max(0, (geo.width() - width) // 2),
                  geo.y() + max(0, (geo.height() - height) // 2))

    def showEvent(self, event):
        super().showEvent(event)
        common.set_title_bar(self)

    def closeEvent(self, event: QCloseEvent):
        if self._has_unsaved():
            message = "还有没保存的东西，确定直接退出吗？\n\n（%s）" % self._pending_text()
            if not common.ask_yesno(self, "还没保存", message, default_no=True):
                event.ignore()
                return
        if self._preset_dialog is not None:
            try:
                self._preset_dialog.close()
            except Exception:
                pass
        event.accept()

    # ---------------------------------------------------------------- 小工具
    def _make_button(self, text, variant=None, tip=None, checkable=False):
        button = QPushButton(text)
        if variant:
            button.setProperty("variant", variant)
        if checkable:
            button.setCheckable(True)
        if tip:
            button.setToolTip(tip)
        button.setCursor(Qt.PointingHandCursor)
        return button

    def _update_theme_switch(self, day):
        self.theme_switch.setIcon(common.switch_icon(day))
        self.theme_switch.setText("白天" if day else "深夜")
        self.theme_switch.setAccessibleName("白天模式")
        self.theme_switch.setToolTip("切换到深夜模式" if day else "切换到白天模式")

    def _switch_theme(self, day):
        self._update_theme_switch(day)
        common.apply_theme(QApplication.instance(), day)
        common.set_title_bar(self)
        for quality, widgets in self.add_widgets.items():
            self._style_quality(widgets["label"], quality)
        if self.doc:
            self.refresh_slots()
            self._refresh_current_rows()
        common.theme_settings().setValue("mode", "day" if day else "night")

    @staticmethod
    def _style_quality(label, quality):
        label.setStyleSheet("color: %s; font-weight: 700; background: transparent;"
                            % _quality_color(quality))

    def _set_status_chip(self, state: str, text: str):
        if self.status_chip.property("state") != state:
            common.set_style_property(self.status_chip, "state", state)
        self.status_chip.setText(text)

    def _status(self, text: str):
        self._status_text = str(text or "")
        self.status_label.setFullText(self._status_text)

    # ---------------------------------------------------------------- 动作 / 菜单
    def _build_actions(self):
        self.act_open = QAction("打开存档…", self)
        self.act_open.setShortcut(QKeySequence("Ctrl+O"))
        self.act_open.triggered.connect(self.open_save)
        self.act_find = QAction("自动寻找存档…", self)
        self.act_find.triggered.connect(self.open_found_saves)
        self.act_save_as = QAction("另存为…", self)
        self.act_save_as.setShortcut(QKeySequence("Ctrl+Shift+S"))
        self.act_save_as.triggered.connect(self.save_as)
        self.act_save = QAction("覆盖当前存档（自动备份）…", self)
        self.act_save.setShortcut(QKeySequence("Ctrl+S"))
        self.act_save.triggered.connect(self.save_overwrite)
        self.act_diff = QAction("修改前后对比…", self)
        self.act_diff.setShortcut(QKeySequence("Ctrl+Shift+D"))
        self.act_diff.triggered.connect(self.show_changes)
        self.act_undo = QAction("撤销", self)
        self.act_undo.setShortcut(QKeySequence("Ctrl+Z"))
        self.act_undo.triggered.connect(self.undo)
        self.act_redo = QAction("重做", self)
        self.act_redo.setShortcut(QKeySequence("Ctrl+Y"))
        self.act_redo.triggered.connect(self.redo)
        self.act_backup = QAction("备份管理…", self)
        self.act_backup.triggered.connect(self.open_backup_manager)
        self.act_presets = QAction("配置预设…", self)
        self.act_presets.triggered.connect(self.open_presets)
        self.act_guide = QAction("使用说明", self)
        self.act_guide.triggered.connect(self.open_guide)
        self.act_about = QAction("关于", self)
        self.act_about.triggered.connect(self.show_about)
        self.act_exit = QAction("退出", self)
        self.act_exit.setShortcut(QKeySequence("Ctrl+Q"))
        self.act_exit.triggered.connect(self.close)

    def _build_menu(self):
        menubar = self.menuBar()
        file_menu = menubar.addMenu("文件")
        file_menu.addAction(self.act_open)
        file_menu.addAction(self.act_find)
        file_menu.addSeparator()
        file_menu.addAction(self.act_save_as)
        file_menu.addAction(self.act_save)
        file_menu.addSeparator()
        file_menu.addAction(self.act_exit)
        edit_menu = menubar.addMenu("编辑")
        edit_menu.addAction(self.act_undo)
        edit_menu.addAction(self.act_redo)
        edit_menu.addSeparator()
        edit_menu.addAction(self.act_diff)
        tools_menu = menubar.addMenu("工具")
        tools_menu.addAction(self.act_backup)
        tools_menu.addAction(self.act_presets)
        self.act_icons = tools_menu.addAction("一键获取武器图标…")
        self.act_icons.triggered.connect(self.import_weapon_icons)
        help_menu = menubar.addMenu("帮助")
        help_menu.addAction(self.act_guide)
        help_menu.addAction("使用声明", lambda: common.info(self, "使用声明", USE_NOTICE))
        help_menu.addAction(self.act_about)

    # ---------------------------------------------------------------- 界面搭建
    def _build_ui(self):
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(self._build_header())
        outer.addWidget(self._build_info_strip())
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(14, 12, 14, 10)
        body_layout.setSpacing(0)
        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(8)
        splitter.setChildrenCollapsible(False)
        left = self._build_left_panel()
        right = self._build_right_panel()
        splitter.addWidget(left)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([500, 850])
        body_layout.addWidget(splitter)
        outer.addWidget(body, 1)
        outer.addWidget(self._build_footer())
        self._build_menu()

    def _build_header(self):
        header = QFrame()
        header.setObjectName("Header")
        outer = QVBoxLayout(header)
        outer.setContentsMargins(20, 11, 20, 9)
        outer.setSpacing(8)

        top = QHBoxLayout()
        top.setSpacing(12)
        brand_box = QVBoxLayout()
        brand_box.setSpacing(0)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(8)
        glyph = QLabel("◆")
        glyph.setObjectName("BrandGlyph")
        brand_title = QLabel("枪火重生存档编辑器")
        brand_title.setObjectName("BrandTitle")
        brand_row.addWidget(glyph)
        brand_row.addWidget(brand_title)
        brand_row.addStretch(1)
        brand_box.addLayout(brand_row)
        brand_sub = QLabel(f"{PROJECT_CREDITS}\n{APP_VERSION} · 仅供学习交流，禁止售卖")
        brand_sub.setObjectName("BrandSub")
        brand_sub.setToolTip(USE_NOTICE)
        brand_box.addWidget(brand_sub)
        top.addLayout(brand_box)
        top.addStretch(1)
        day = QApplication.instance().property("day")
        self.theme_switch = self._make_button("", "ghost", checkable=True)
        self.theme_switch.setChecked(day)
        self.theme_switch.setIconSize(QSize(42, 24))
        self._update_theme_switch(day)
        self.theme_switch.toggled.connect(self._switch_theme)
        top.addWidget(self.theme_switch, 0, Qt.AlignVCenter)
        self.status_chip = QLabel("未打开存档")
        self.status_chip.setObjectName("StatusChip")
        self.status_chip.setProperty("state", "empty")
        self.status_chip.setAlignment(Qt.AlignCenter)
        top.addWidget(self.status_chip, 0, Qt.AlignVCenter)
        top.addSpacing(4)
        cash_panel = QFrame()
        cash_panel.setObjectName("CashPanel")
        cash_layout = QHBoxLayout(cash_panel)
        cash_layout.setContentsMargins(12, 5, 8, 5)
        cash_layout.setSpacing(8)
        cash_label = QLabel("精魄")
        self.cash_edit = QLineEdit()
        self.cash_edit.setObjectName("CashEdit")
        self.cash_edit.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.cash_edit.setFixedWidth(104)
        self.cash_edit.setPlaceholderText("0")
        self.cash_edit.setToolTip("改完点「应用」才会进入未保存状态")
        self.cash_apply_btn = self._make_button("应用", "accent", "把精魄改动应用到内存（还没写盘）")
        cash_layout.addWidget(cash_label)
        cash_layout.addWidget(self.cash_edit)
        cash_layout.addWidget(self.cash_apply_btn)
        top.addWidget(cash_panel, 0, Qt.AlignVCenter)
        outer.addLayout(top)

        row2 = QHBoxLayout()
        row2.setSpacing(8)
        self.open_btn = self._make_button("打开存档…", "accent", "选择 user_*.dat（Ctrl+O）")
        self.find_btn = self._make_button("自动找存档…", None, "从 Steam 目录寻找存档")
        row2.addWidget(self.open_btn)
        row2.addWidget(self.find_btn)
        path_box = QFrame()
        path_box.setObjectName("PathBox")
        path_layout = QHBoxLayout(path_box)
        path_layout.setContentsMargins(10, 4, 10, 4)
        path_layout.setSpacing(8)
        path_caption = QLabel("当前存档")
        path_caption.setObjectName("PathCaption")
        self.path_label = ElidedLabel(path_box, mode=Qt.ElideMiddle)
        self.path_label.setObjectName("PathLabel")
        self.path_label.setProperty("empty", "true")
        self.path_label.setFullText("（还没有打开存档）")
        self.path_label.setMinimumWidth(120)
        path_layout.addWidget(path_caption)
        path_layout.addWidget(self.path_label, 1)
        row2.addWidget(path_box, 1)
        self.diff_btn = self._make_button("修改对比", "ghost", "查看相对上次载入/保存的变化（Ctrl+Shift+D）")
        row2.addWidget(self.diff_btn)
        outer.addLayout(row2)
        return header

    def _make_info_pill(self, caption):
        frame = QFrame()
        frame.setObjectName("InfoPill")
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(10, 4, 10, 4)
        layout.setSpacing(6)
        cap = QLabel(caption)
        cap.setProperty("small", True)
        val = QLabel("—")
        val.setProperty("value", "true")
        layout.addWidget(cap)
        layout.addWidget(val)
        return frame, val

    def _build_info_strip(self):
        strip = QFrame()
        strip.setObjectName("InfoStrip")
        layout = QHBoxLayout(strip)
        layout.setContentsMargins(20, 6, 20, 6)
        layout.setSpacing(8)
        for key, caption in (
                ("name", "角色"), ("account", "账号"), ("grade", "等级"),
                ("time", "游戏时长"), ("vault", "宝库")):
            pill, value_label = self._make_info_pill(caption)
            self.info_values[key] = value_label
            layout.addWidget(pill)
        layout.addStretch(1)
        return strip

    def _build_left_panel(self):
        panel = QFrame()
        panel.setObjectName("Card")
        panel.setMinimumWidth(450)
        panel.setMaximumWidth(610)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(14, 11, 14, 14)
        layout.setSpacing(9)
        head = QHBoxLayout()
        head.setSpacing(7)
        glyph = QLabel("◆")
        glyph.setObjectName("SectionGlyph")
        title = QLabel("神兵宝库")
        title.setObjectName("SectionTitle")
        self.slot_count_label = QLabel("已用 0 / 16")
        self.slot_count_label.setObjectName("CountBadge")
        head.addWidget(glyph)
        head.addWidget(title)
        head.addStretch(1)
        head.addWidget(self.slot_count_label)
        layout.addLayout(head)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setHorizontalSpacing(9)
        grid.setVerticalSpacing(10)
        for slot in range(1, 17):
            card = SlotCard(slot)
            card.clicked.connect(self.click_slot)
            row, col = divmod(slot - 1, 4)
            grid.addWidget(card, row, col)
            self.slot_cards[slot] = card
            try:
                card.setToolTip("槽 %d · 空槽位" % slot)
            except Exception:
                pass
        for i in range(4):
            grid.setColumnStretch(i, 1)
            grid.setRowStretch(i, 1)
        scroll.setWidget(grid_widget)
        layout.addWidget(scroll, 1)
        return panel

    def _build_right_panel(self):
        panel = QWidget()
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.setSpacing(10)
        self.right_scroll = QScrollArea()
        self.right_scroll.setWidgetResizable(True)
        self.right_scroll.setFrameShape(QFrame.NoFrame)
        self.right_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.right_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.right_scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        # --- 武器主卡（图标 / 名称 / 说明 / 前缀）
        hero = QFrame()
        hero.setObjectName("HeroCard")
        hero_layout = QVBoxLayout(hero)
        hero_layout.setContentsMargins(14, 10, 14, 10)
        hero_layout.setSpacing(9)
        top = QHBoxLayout()
        top.setSpacing(13)
        icon_box = QFrame()
        icon_box.setObjectName("WeaponIconBox")
        icon_box.setFixedSize(104, 104)
        icon_layout = QHBoxLayout(icon_box)
        icon_layout.setContentsMargins(0, 0, 0, 0)
        self.weapon_icon = QLabel()
        self.weapon_icon.setAlignment(Qt.AlignCenter)
        self.weapon_icon.setPixmap(self.icons.pixmap(0, 84))
        icon_layout.addWidget(self.weapon_icon, 0, Qt.AlignCenter)
        top.addWidget(icon_box)
        info = QVBoxLayout()
        info.setSpacing(2)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        self.weapon_title = QLabel("（还没选武器）")
        self.weapon_title.setObjectName("WeaponTitle")
        self.change_weapon_btn = self._make_button("更换武器…", "accent", "选择当前槽的武器")
        title_row.addWidget(self.weapon_title, 1)
        title_row.addWidget(self.change_weapon_btn, 0, Qt.AlignTop)
        info.addLayout(title_row)
        self.weapon_sub = QLabel("")
        self.weapon_sub.setObjectName("WeaponSub")
        info.addWidget(self.weapon_sub)
        self.weapon_desc = QLabel("")
        self.weapon_desc.setObjectName("WeaponDesc")
        self.weapon_desc.setWordWrap(True)
        self.weapon_desc.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        info.addWidget(self.weapon_desc)
        info.addStretch(1)
        top.addLayout(info, 1)
        hero_layout.addLayout(top)

        prefix_row = QHBoxLayout()
        prefix_row.setSpacing(7)
        prefix_caption = QLabel("前缀")
        prefix_caption.setProperty("small", True)
        prefix_caption.setProperty("muted", True)
        self.prefix_combo = QComboBox()
        self.prefix_combo.setMinimumWidth(190)
        self.prefix_combo.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        self.prefix_combo.setToolTip("选择前缀会立即写入当前槽；可 Ctrl+Z 撤销")
        value_caption = QLabel("数值")
        value_caption.setProperty("small", True)
        value_caption.setProperty("muted", True)
        self.prefix_spin = QDoubleSpinBox()
        self.prefix_spin.setButtonSymbols(QAbstractSpinBox.NoButtons)
        self.prefix_spin.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.prefix_spin.setFixedWidth(112)
        self.prefix_spin.setToolTip("改完按 Enter 或点别处立即生效；可 Ctrl+Z 撤销")
        self.prefix_range = QLabel("")
        self.prefix_range.setObjectName("RangeLabel")
        prefix_row.addWidget(prefix_caption)
        prefix_row.addWidget(self.prefix_combo)
        prefix_row.addSpacing(6)
        prefix_row.addWidget(value_caption)
        prefix_row.addWidget(self.prefix_spin)
        prefix_row.addWidget(self.prefix_range)
        prefix_row.addStretch(1)
        hero_layout.addLayout(prefix_row)
        layout.addWidget(hero)

        # --- 当前词条
        cur = QFrame()
        cur.setObjectName("Card")
        cur_layout = QVBoxLayout(cur)
        cur_layout.setContentsMargins(14, 9, 14, 10)
        cur_layout.setSpacing(6)
        cur_head = QHBoxLayout()
        cur_head.setSpacing(7)
        cg = QLabel("◆")
        cg.setObjectName("SectionGlyph")
        ct = QLabel("当前词条")
        ct.setObjectName("SectionTitle")
        self.cur_count_label = QLabel("已装备 0 / 6")
        self.cur_count_label.setObjectName("CountBadge")
        cur_head.addWidget(cg)
        cur_head.addWidget(ct)
        cur_head.addStretch(1)
        cur_head.addWidget(self.cur_count_label)
        cur_layout.addLayout(cur_head)
        self.current_rows_host = QWidget()
        self.current_rows_layout = QVBoxLayout(self.current_rows_host)
        self.current_rows_layout.setContentsMargins(0, 0, 0, 0)
        self.current_rows_layout.setSpacing(6)
        cur_layout.addWidget(self.current_rows_host)
        layout.addWidget(cur)

        # --- 增加词条（按品质下拉 + 添加，直接生效）
        cand = QFrame()
        cand.setObjectName("Card")
        cand_layout = QVBoxLayout(cand)
        cand_layout.setContentsMargins(14, 9, 14, 10)
        cand_layout.setSpacing(7)
        cand_head = QHBoxLayout()
        cand_head.setSpacing(7)
        cg2 = QLabel("◆")
        cg2.setObjectName("SectionGlyph")
        ct2 = QLabel("增加词条")
        ct2.setObjectName("SectionTitle")
        cand_head.addWidget(cg2)
        cand_head.addWidget(ct2)
        cand_head.addStretch(1)
        self.show_dead_btn = self._make_button("显示废弃/不投放", "ghost", "下拉里也列出官方停用的词条", checkable=True)
        self.show_dead_btn.setProperty("chip", "true")
        cand_head.addWidget(self.show_dead_btn)
        cand_layout.addLayout(cand_head)

        self.add_hint = QLabel("只列适配且当前可添加的词条（互斥/已满项已隐藏）；添加/删除、前缀下拉立即生效，前缀数值按 Enter 或点别处生效；可 Ctrl+Z 撤销；保存前会再确认。")
        self.add_hint.setObjectName("AddHint")
        self.add_hint.setWordWrap(True)
        cand_layout.addWidget(self.add_hint)

        self.add_notice = QLabel("")
        self.add_notice.setObjectName("CandNotice")
        self.add_notice.setWordWrap(True)
        self.add_notice.setVisible(False)
        cand_layout.addWidget(self.add_notice)

        self.add_grid = QGridLayout()
        self.add_grid.setContentsMargins(0, 0, 0, 0)
        self.add_grid.setHorizontalSpacing(12)
        self.add_grid.setVerticalSpacing(8)
        self.add_grid.setColumnStretch(0, 1)
        self.add_grid.setColumnStretch(1, 1)
        for index, quality in enumerate(QUALITY_ORDER):
            frame, label, combo, button = self._make_add_group(quality)
            self.add_widgets[quality] = {
                "frame": frame, "label": label, "combo": combo, "button": button,
            }
            self.add_grid.addWidget(frame, index // 2, index % 2)
        cand_layout.addLayout(self.add_grid)
        layout.addWidget(cand)
        self.right_scroll.setWidget(content)
        panel_layout.addWidget(self.right_scroll, 1)

        # --- 槽位操作行（固定在最下面，不跟着右侧内容滚动）
        act = QHBoxLayout()
        act.setSpacing(8)
        self.clear_slot_btn = self._make_button("清空此槽", None, "清空当前槽的武器、词条和前缀")
        self.duplicate_btn = self._make_button("复制到空槽", None, "把当前槽复制到第一个空槽")
        self.reset_btn = self._make_button("重置词条/前缀…", None, "保留武器，清空词条和前缀")
        act.addWidget(self.clear_slot_btn)
        act.addWidget(self.duplicate_btn)
        act.addWidget(self.reset_btn)
        act.addStretch(1)
        panel_layout.addLayout(act)
        return panel

    def _make_add_group(self, quality):
        frame = QWidget()
        frame.setObjectName("AddGroup")
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        label = QLabel("%s词条" % quality)
        label.setObjectName("AddGroupLabel")
        self._style_quality(label, quality)
        layout.addWidget(label)
        row = QHBoxLayout()
        row.setSpacing(6)
        combo = QComboBox()
        combo.setMinimumWidth(120)
        combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        combo.setMaxVisibleItems(24)
        button = self._make_button("添加", "accent", "把选中的词条加到当前槽（立即生效，可 Ctrl+Z 撤销）")
        button.setMinimumWidth(58)
        row.addWidget(combo, 1)
        row.addWidget(button)
        layout.addLayout(row)
        button.clicked.connect(lambda _checked=False, q=quality: self.add_inscription(q))
        return frame, label, combo, button

    def _build_footer(self):
        footer = QFrame()
        footer.setObjectName("Footer")
        layout = QHBoxLayout(footer)
        layout.setContentsMargins(16, 7, 16, 7)
        layout.setSpacing(8)
        self.save_as_btn = self._make_button("另存为…", None, "另存并切换当前编辑文件（Ctrl+Shift+S）")
        self.save_btn = self._make_button("覆盖当前存档（自动备份）", "primary",
                                          "写回当前存档并自动留 .bak（Ctrl+S）")
        self.backup_btn = self._make_button("备份管理…", None, "查看并恢复当前存档旁的 .bak")
        self.presets_btn = self._make_button("配置预设…", None, "保存/套用/删除常用搭配")
        self.undo_btn = self._make_button("撤销", "ghost", "撤销（Ctrl+Z）")
        self.redo_btn = self._make_button("重做", "ghost", "重做（Ctrl+Y）")
        layout.addWidget(self.save_as_btn)
        layout.addWidget(self.save_btn)
        layout.addWidget(self.backup_btn)
        layout.addWidget(self.presets_btn)
        layout.addSpacing(8)
        layout.addWidget(self.undo_btn)
        layout.addWidget(self.redo_btn)
        layout.addSpacing(8)
        self.status_label = ElidedLabel(footer, mode=Qt.ElideRight)
        self.status_label.setObjectName("StatusText")
        self.status_label.setFullText(self._status_text)
        self.status_label.setMinimumWidth(120)
        layout.addWidget(self.status_label, 1)
        return footer

    # ---------------------------------------------------------------- 信号
    def _wire_signals(self):
        self.open_btn.clicked.connect(self.open_save)
        self.find_btn.clicked.connect(self.open_found_saves)
        self.diff_btn.clicked.connect(self.show_changes)
        self.change_weapon_btn.clicked.connect(self.open_weapon_picker)
        self.cash_edit.textChanged.connect(self._on_cash_text_changed)
        self.cash_edit.returnPressed.connect(self.apply_cash)
        self.cash_apply_btn.clicked.connect(self.apply_cash)
        self.prefix_combo.currentIndexChanged.connect(self._on_prefix_changed)
        self.prefix_spin.editingFinished.connect(self._on_prefix_value_edited)
        self.prefix_spin.valueChanged.connect(self._on_prefix_value_changed)
        self.show_dead_btn.toggled.connect(self._on_show_dead_toggled)
        self.clear_slot_btn.clicked.connect(self.clear_slot)
        self.duplicate_btn.clicked.connect(self.duplicate_slot)
        self.reset_btn.clicked.connect(self.reset_slot_config)
        self.save_as_btn.clicked.connect(self.save_as)
        self.save_btn.clicked.connect(self.save_overwrite)
        self.backup_btn.clicked.connect(self.open_backup_manager)
        self.presets_btn.clicked.connect(self.open_presets)
        self.undo_btn.clicked.connect(self.undo)
        self.redo_btn.clicked.connect(self.redo)

    # ---------------------------------------------------------------- 初始状态
    def _initial_state(self):
        self._show_empty_tiles()
        self._refresh_current_rows()
        self._refresh_add_groups()
        self._refresh_prefixes(None, None)
        self.path_label.setFullText("（还没有打开存档）")
        common.set_style_property(self.path_label, "empty", "true")
        self.refresh_info()
        self._refresh_state_ui()

    def _show_empty_tiles(self):
        for slot in range(1, 17):
            card = self.slot_cards[slot]
            card.set_weapon(0, "空槽位", "", "槽 %d · 空槽位" % slot, True, self.icons)
            card.set_selected(False)
        self.slot_count_label.setText("已用 0 / %d" % self.catalog.capacity)

    # ---------------------------------------------------------------- 状态 / 草稿
    @staticmethod
    def _same_path(a, b):
        try:
            if Path(a).exists() and Path(b).exists():
                return os.path.samefile(a, b)
        except OSError:
            pass
        return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))

    def _selected_prefix_id(self):
        if self.prefix_combo.currentIndex() < 0:
            return 0
        value = self.prefix_combo.currentData()
        try:
            return int(value or 0)
        except (TypeError, ValueError):
            return 0

    def _current_prefix_value(self):
        pid = self._selected_prefix_id()
        if pid and pid in self.catalog.prefixes and self.prefix_spin.isEnabled():
            return float(self.prefix_spin.value())
        return None

    def _prefix_input_dirty(self):
        """数值框里改了但还没按 Enter / 失焦提交的前缀数值。"""
        if not self.doc or not self.current_slot:
            return False
        if not self.doc.weapon_id(self.current_slot):
            return False
        pid = self._selected_prefix_id()
        doc_pid, doc_val = self.doc.prefix_of(self.current_slot)
        if pid != (doc_pid or 0):
            return True
        if pid and pid in self.catalog.prefixes:
            value = self._current_prefix_value()
            if value is None:
                return False
            if doc_val is None:
                return True
            try:
                return abs(float(value) - float(doc_val)) > 1e-6
            except (TypeError, ValueError):
                return True
        return False

    def _cash_input_dirty(self):
        if not self.doc:
            return False
        text = self.cash_edit.text().strip().replace(",", "")
        try:
            value = int(text)
        except ValueError:
            return True
        return value != self.doc.cash

    def _pending_form_text(self):
        parts = []
        if self._cash_input_dirty():
            parts.append("精魄输入还没点「应用」")
        if self._prefix_input_dirty():
            parts.append("前缀数值还没提交（按 Enter 或点别处）")
        return "；".join(parts)

    def _pending_text(self):
        parts = []
        if self._dirty:
            parts.append("存档改了还没写盘")
        form = self._pending_form_text()
        if form:
            parts.append(form)
        return "；".join(parts)

    def _has_unsaved(self):
        return self._dirty or self._cash_input_dirty() or self._prefix_input_dirty()

    def _snapshot(self):
        if not self.doc:
            return {"cash": 0, "vault": {}}
        return {"cash": self.doc.cash, "vault": deepcopy(self.doc.vault)}

    def _record_change(self, before):
        after = self._snapshot()
        if after == before:
            return False
        self._undo_stack.append(before)
        if len(self._undo_stack) > 50:
            del self._undo_stack[0]
        self._redo_stack.clear()
        self._dirty = (after != self._saved_state) if self._saved_state is not None else True
        self.refresh_info()
        self._refresh_state_ui()
        return True

    def _warn_discard_pending(self, action):
        pending = self._pending_form_text()
        if pending:
            return common.ask_yesno(
                self, "还有没应用的输入",
                "%s会丢掉：%s。继续吗？" % (action, pending), default_no=True)
        return True

    def _restore_state(self, state):
        self.doc.cash = state["cash"]
        self.doc.vault = deepcopy(state["vault"])
        self.cash_edit.blockSignals(True)
        self.cash_edit.setText(str(self.doc.cash))
        self.cash_edit.blockSignals(False)
        self.refresh_info()
        self.refresh_slots()
        self.select_slot(self.current_slot or 1)
        self._dirty = (self._snapshot() != self._saved_state) if self._saved_state is not None else True
        self._refresh_state_ui()

    def _discard_prefix_input(self):
        if not self.doc or not self.current_slot:
            return
        pid, pval = self.doc.prefix_of(self.current_slot)
        self._refresh_prefixes(pid, pval)
        self._refresh_state_ui()

    def undo(self):
        if not self.doc:
            return
        if self._prefix_input_dirty():
            # 第一次 Ctrl+Z 先撤掉输入框里还没提交的数值，不把它写进文档。
            self._discard_prefix_input()
            self._status("已撤销输入框里未提交的前缀数值")
            return
        if not self._undo_stack:
            self._status("没有可以撤销的操作")
            return
        if not self._warn_discard_pending("撤销"):
            return
        current = self._snapshot()
        before = self._undo_stack.pop()
        self._redo_stack.append(current)
        self._restore_state(before)
        self._status("已撤销，还能撤销 %d 步" % len(self._undo_stack))

    def redo(self):
        if not self.doc:
            return
        if self._prefix_input_dirty():
            self._status("先提交或撤销输入框里的前缀数值，再重做")
            return
        if not self._redo_stack:
            self._status("没有可以重做的操作")
            return
        if not self._warn_discard_pending("重做"):
            return
        current = self._snapshot()
        after = self._redo_stack.pop()
        self._undo_stack.append(current)
        self._restore_state(after)
        self._status("已重做，还能重做 %d 步" % len(self._redo_stack))

    # ---------------------------------------------------------------- 文档 / 槽位
    def _set_save_path(self, path):
        self._file_path = Path(path)
        self.path_label.setFullText(str(path))
        common.set_style_property(self.path_label, "empty", "false")

    def _adopt_document(self, doc, path):
        doc.path = Path(path)
        self.doc = doc
        self._saved_state = self._snapshot()
        self._undo_stack = []
        self._redo_stack = []
        self._dirty = False
        self.current_slot = None
        self._set_save_path(path)
        self.cash_edit.blockSignals(True)
        self.cash_edit.setText(str(self.doc.cash))
        self.cash_edit.blockSignals(False)
        self.refresh_info()
        self.refresh_slots()
        self._status("载入完成，改完记得保存")
        self.select_slot(1)
        self._refresh_state_ui()
        return True

    def _load_save_file(self, path):
        try:
            doc = SaveDoc.load(Path(path), self.catalog)
        except Exception as exc:
            common.error(self, "打不开", str(exc))
            return False
        return self._adopt_document(doc, path)

    def open_save(self):
        if self._has_unsaved():
            message = "当前还有没保存的东西：\n%s\n\n确定打开另一个存档吗？" % self._pending_text()
            if not common.ask_yesno(self, "切换存档", message, default_no=True):
                return
        initial = ""
        if self.doc:
            initial = str(Path(self.doc.path).parent)
        path = common.get_open_file(self, "选择枪火重生存档（user_*.dat）", initial)
        if path:
            self._load_save_file(path)

    def open_found_saves(self):
        # Steam 库可能挂在离线网络盘上；扫描期间至少给出等待光标并暂时禁用按钮。
        self.open_btn.setEnabled(False)
        self.find_btn.setEnabled(False)
        QApplication.setOverrideCursor(Qt.WaitCursor)
        QApplication.processEvents()
        candidates = None
        error = None
        try:
            candidates = find_steam_saves()
        except Exception as exc:
            error = exc
        finally:
            QApplication.restoreOverrideCursor()
            self.open_btn.setEnabled(True)
            self.find_btn.setEnabled(True)
        if error is not None:
            common.error(self, "找存档失败", str(error))
            return
        if not candidates:
            common.info(self, "没找到", "没在 Steam 目录里找到 user_*.dat。\n可以用「打开存档…」手动选。")
            return
        dialog = SavePickerDialog(self, candidates)
        if dialog.exec() != QDialog.Accepted or not dialog.result:
            return
        if self._has_unsaved():
            message = "当前还有没保存的东西：\n%s\n\n确定打开这个存档吗？" % self._pending_text()
            if not common.ask_yesno(self, "切换存档", message, default_no=True):
                return
        self._load_save_file(dialog.result)

    def click_slot(self, slot):
        if slot == self.current_slot:
            return
        if not self._flush_prefix_edit():
            return
        self.select_slot(slot)

    def _refresh_enabled(self):
        has_doc = self.doc is not None
        has_slot = has_doc and self.current_slot is not None
        has_weapon = has_slot and bool(self.doc.weapon_id(self.current_slot))
        prefix_pending = has_doc and self._prefix_input_dirty()
        for action in (self.act_save_as, self.act_save, self.act_backup, self.act_diff):
            action.setEnabled(has_doc)
        self.act_undo.setEnabled(has_doc and (bool(self._undo_stack) or prefix_pending))
        self.act_redo.setEnabled(has_doc and bool(self._redo_stack) and not prefix_pending)
        for button in (self.save_as_btn, self.save_btn, self.backup_btn, self.diff_btn):
            button.setEnabled(has_doc)
        self.cash_edit.setEnabled(has_doc)
        self.cash_apply_btn.setEnabled(has_doc)
        self.undo_btn.setEnabled(has_doc and (bool(self._undo_stack) or prefix_pending))
        self.redo_btn.setEnabled(has_doc and bool(self._redo_stack) and not prefix_pending)
        self.change_weapon_btn.setEnabled(has_slot)
        for button in (self.clear_slot_btn, self.duplicate_btn, self.reset_btn):
            button.setEnabled(has_weapon)
        self.prefix_combo.setEnabled(has_weapon)
        pid = self._selected_prefix_id() if has_weapon else 0
        self.prefix_spin.setEnabled(bool(pid and pid in self.catalog.prefixes))
        self.show_dead_btn.setEnabled(has_weapon)
        self.presets_btn.setEnabled(True)

    def _refresh_state_ui(self):
        has_doc = self.doc is not None
        if not has_doc:
            state, text = "empty", "未打开存档"
        else:
            lines = [line for line in self._changes_text(self._snapshot()).splitlines() if line.strip()]
            pending = bool(self._pending_form_text())
            cash_pending = self._cash_input_dirty()
            prefix_pending = self._prefix_input_dirty()
            if lines and pending:
                if cash_pending and prefix_pending:
                    state, text = "dirty", "● 未保存 · 输入待提交"
                elif prefix_pending:
                    state, text = "dirty", "● 未保存 · 前缀待提交"
                else:
                    state, text = "dirty", "● 未保存 · 精魄待应用"
            elif lines:
                state, text = "dirty", "● 未保存（%d 项）" % len(lines)
            elif pending:
                if prefix_pending and not cash_pending:
                    state, text = "pending", "● 待提交"
                else:
                    state, text = "pending", "● 待应用"
            else:
                state, text = "saved", "● 已保存"
        self._set_status_chip(state, text)
        cash_pending = has_doc and self._cash_input_dirty()
        wanted = "true" if cash_pending else "false"
        if self.cash_edit.property("pending") != wanted:
            common.set_style_property(self.cash_edit, "pending", wanted)
        self._refresh_enabled()

    def refresh_slots(self):
        if not self.doc:
            self._show_empty_tiles()
            return
        used = 0
        for slot in range(1, 17):
            card = self.slot_cards[slot]
            rec = self.doc.weapon_in(slot)
            if not rec:
                card.set_weapon(0, "空槽位", "", "槽 %d · 空槽位" % slot, True, self.icons)
                card.set_selected(slot == self.current_slot)
                continue
            used += 1
            wid = rec.get("SID")
            name = self.catalog.weapon_name(wid) if wid else "未知武器"
            prefix = self._prefix_summary(rec)
            tooltip = self._slot_tooltip(slot, rec)
            card.set_weapon(wid, name, prefix, tooltip, False, self.icons)
            card.set_selected(slot == self.current_slot)
        self.slot_count_label.setText("已用 %d / %d" % (used, self.catalog.capacity))

    def refresh_info(self):
        if not self.doc:
            for label in self.info_values.values():
                label.setText("—")
            return
        doc = self.doc
        hours = float(doc.active("OnlineTime") or 0) / 3600.0
        used = len([slot for slot in doc.slots() if doc.weapon_id(slot)])
        values = {
            "name": str(doc.base("Name", "?")),
            "account": str(doc.base("BirAccount", "?")),
            "grade": str(doc.active("Grade", "?")),
            "time": "%.1f 小时" % hours,
            "vault": "%d / %d" % (used, self.catalog.capacity),
        }
        for key, value in values.items():
            label = self.info_values.get(key)
            if label is not None:
                label.setText(value)

    def _display_inscriptions(self, ids):
        # 稳定排序仅用于呈现，保留存档、预设和撤销快照中的原始顺序。
        def rank(iid):
            return QUALITY_ORDER.index(_quality(self.catalog.inscriptions.get(iid)))

        return sorted(ids, key=rank)

    def _slot_tooltip(self, slot, rec):
        if not rec:
            return "槽 %d · 空槽位" % slot
        sid = rec.get("SID")
        weapon = self.catalog.weapons.get(sid) or {}
        name = self.catalog.weapon_name(sid) if sid else "未知武器"
        lines = [
            "<b>槽 %d · %s</b>" % (slot, _esc(name)),
            "<span style='color:%s'>%s · %s</span>" % (
                common.theme_color(TEXT_MUTED), _esc(weapon.get("type", "?")), _esc(weapon_stat(weapon))),
            "<span style='color:%s'>前缀：%s</span>" % (common.theme_color(GOLD), _esc(self._prefix_summary(rec))),
        ]
        ins = (((rec.get("Com") or {}).get("Inscription") or {}).get("Inscription") or [])
        if ins:
            pieces = []
            for iid in self._display_inscriptions(ins):
                info = self.catalog.inscriptions.get(iid)
                if info:
                    q = _quality(info)
                    pieces.append("<span style='color:%s'>[%s]</span> %s" % (
                        _quality_color(q), _esc(q), _esc(info.get("name", iid))))
                else:
                    pieces.append("未知词条 #%s" % iid)
            lines.append("词条：" + "　".join(pieces))
        else:
            lines.append("<span style='color:%s'>无词条</span>" % common.theme_color(TEXT_DIM))
        return "<br>".join(lines)

    def _paint_slot_selection(self):
        for slot, card in self.slot_cards.items():
            card.set_selected(slot == self.current_slot)

    def select_slot(self, slot):
        if not self.doc:
            return
        self.current_slot = slot
        self._paint_slot_selection()
        wid = self.doc.weapon_id(slot)
        if not wid:
            self.weapon_icon.setPixmap(self.icons.pixmap(0, 84))
            self.weapon_title.setText("空槽位")
            self.weapon_sub.setText("按「更换武器…」放一把进来")
            self.weapon_desc.setText("")
            self._refresh_current_rows()
            self._refresh_add_groups()
            self._refresh_prefixes(None, None)
            self._status("槽 %d 是空的" % slot)
            self._refresh_state_ui()
            return
        self.weapon_icon.setPixmap(self.icons.pixmap(wid, 84))
        self.weapon_title.setText(self.catalog.weapon_name(wid))
        weapon = self.catalog.weapons.get(wid) or {}
        self.weapon_sub.setText("%s  ·  %s" % (weapon.get("type", "?"), weapon_stat(weapon)))
        self.weapon_desc.setText(clean_text(weapon.get("description") or ""))
        self._refresh_current_rows()
        self._refresh_add_groups()
        pid, pval = self.doc.prefix_of(slot)
        self._refresh_prefixes(pid, pval)
        self._status("正在看槽 %d：%s" % (slot, self.catalog.weapon_name(wid)))
        self._refresh_state_ui()

    # ---------------------------------------------------------------- 当前词条 / 增加词条
    def _refresh_current_rows(self):
        """把当前槽已装备的词条画成可逐条删除的行。"""
        while self.current_rows_layout.count():
            item = self.current_rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._delete_buttons = {}
        if not self.doc or not self.current_slot:
            self.cur_count_label.setText("已装备 0 / %d" % self.catalog.max_inscriptions)
            self._add_current_empty("打开存档后在这里管理词条")
            return
        wid = self.doc.weapon_id(self.current_slot)
        if not wid:
            self.cur_count_label.setText("已装备 0 / %d" % self.catalog.max_inscriptions)
            self._add_current_empty("这个槽还没有武器；先点「更换武器…」")
            return
        ids = self.doc.inscriptions_of(self.current_slot)
        self.cur_count_label.setText("已装备 %d / %d" % (len(ids), self.catalog.max_inscriptions))
        if not ids:
            self._add_current_empty("还没有词条；在下面按品质选一条，点「添加」")
            return
        for iid in self._display_inscriptions(ids):
            info = self.catalog.inscriptions.get(iid)
            row = QFrame()
            row.setObjectName("InsRow")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(10, 6, 10, 6)
            row_layout.setSpacing(8)
            text = QLabel()
            text.setObjectName("InsText")
            text.setWordWrap(True)
            text.setTextFormat(Qt.RichText)
            text.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            if info:
                quality = _quality(info)
                color = _quality_color(quality)
                name = info.get("name") or ("词条 #%d" % iid)
                desc = info.get("description") or "（没有效果说明）"
                text.setText(
                    "<span style='color:%s; font-weight:600;'>%s</span> "
                    "<span style='color:%s;'>%s</span>" % (
                        color, _esc(name), common.theme_color("#C6D0DB"), _esc(desc)))
                tip = "%s（%s）\n%s" % (name, quality, desc)
            else:
                text.setText(
                    "<span style='color:%s; font-weight:600;'>未知词条 #%s</span> "
                    "<span style='color:%s;'>（会原样保留）</span>" % (
                        _quality_color("其它"), iid, common.theme_color("#8A97A8")))
                tip = "未知词条 #%s（会原样保留）" % iid
            text.setToolTip(tip)
            delete_btn = self._make_button("删除", "danger", "从当前槽删除这条词条（立即生效，可 Ctrl+Z 撤销）")
            delete_btn.setMinimumWidth(54)
            delete_btn.clicked.connect(lambda _checked=False, i=iid: self.delete_inscription(i))
            self._delete_buttons[iid] = delete_btn
            row_layout.addWidget(text, 1)
            row_layout.addWidget(delete_btn, 0, Qt.AlignTop)
            self.current_rows_layout.addWidget(row)
        self.current_rows_layout.addStretch(1)

    def _add_current_empty(self, text):
        label = QLabel(text)
        label.setObjectName("InsEmpty")
        label.setWordWrap(True)
        self.current_rows_layout.addWidget(label)
        self.current_rows_layout.addStretch(1)

    def _addable_for_quality(self, wid, quality, show_dead=False):
        """当前槽此刻还能添加的品质词条（已过滤已选、互斥、上限、停用）。"""
        if not self.doc or not self.current_slot:
            return []
        ids = self.doc.inscriptions_of(self.current_slot)
        if len(ids) >= self.catalog.max_inscriptions:
            return []
        counts = {}
        for iid in ids:
            q = _quality(self.catalog.inscriptions.get(iid))
            counts[q] = counts.get(q, 0) + 1
        if quality == "双子" and counts.get("双子", 0) >= self.catalog.max_gemini:
            return []
        if quality == "橙色" and counts.get("橙色", 0) >= self.catalog.max_exclusive:
            return []
        selected = set(ids)
        result = []
        for info in self.catalog.inscriptions_for(wid):
            iid = info["id"]
            if iid in selected or _quality(info) != quality:
                continue
            if not show_dead and info.get("available") is False:
                continue
            conflict = False
            for cid in ids:
                other = self.catalog.inscriptions.get(cid)
                if not other:
                    continue
                if cid in (info.get("exclude_ids") or []) or iid in (other.get("exclude_ids") or []):
                    conflict = True
                    break
            if not conflict:
                result.append(info)
        return result

    def _refresh_add_groups(self, preserve=False):
        previous = {}
        if preserve:
            for quality, widgets in self.add_widgets.items():
                previous[quality] = widgets["combo"].currentData()
        for widgets in self.add_widgets.values():
            self.add_grid.removeWidget(widgets["frame"])
        if not self.doc or not self.current_slot or not self.doc.weapon_id(self.current_slot):
            for widgets in self.add_widgets.values():
                widgets["frame"].setVisible(False)
            self._update_add_notice()
            return
        wid = self.doc.weapon_id(self.current_slot)
        show_dead = self.show_dead_btn.isChecked()
        all_by_quality = {}
        for info in self.catalog.inscriptions_for(wid):
            if not show_dead and info.get("available") is False:
                continue
            all_by_quality.setdefault(_quality(info), []).append(info)
        visible = []
        for quality in QUALITY_ORDER:
            widgets = self.add_widgets.get(quality)
            if not widgets:
                continue
            total_items = all_by_quality.get(quality) or []
            addable = self._addable_for_quality(wid, quality, show_dead)
            show = bool(total_items or addable)
            widgets["frame"].setVisible(show)
            widgets["label"].setText("%s词条（可添加 %d）" % (quality, len(addable)))
            combo = widgets["combo"]
            button = widgets["button"]
            combo.blockSignals(True)
            try:
                combo.clear()
                if addable:
                    for info in addable:
                        effect = info.get("description") or info.get("name") or ("词条 #%s" % info["id"])
                        combo.addItem(effect, info["id"])
                        tip = "%s（%s）\n%s" % (
                            info.get("name", ""), info.get("quality", ""), effect)
                        combo.setItemData(combo.count() - 1, tip, Qt.ToolTipRole)
                else:
                    combo.addItem("（当前没有可添加的）", None)
                target = 0
                previous_id = previous.get(quality)
                if previous_id is not None:
                    index = combo.findData(previous_id)
                    if index >= 0:
                        target = index
                combo.setCurrentIndex(target)
            finally:
                combo.blockSignals(False)
            button.setEnabled(bool(addable))
            combo.setEnabled(bool(addable))
            if show:
                visible.append(widgets["frame"])
        for index, frame in enumerate(visible):
            self.add_grid.addWidget(frame, index // 2, index % 2)
        self._update_add_notice()

    def _update_add_notice(self):
        if not self.doc or not self.current_slot or not self.doc.weapon_id(self.current_slot):
            self.add_notice.setText("")
            self.add_notice.setVisible(False)
            return
        ids = self.doc.inscriptions_of(self.current_slot)
        total = len(ids)
        limit = self.catalog.max_inscriptions
        counts = {}
        for iid in ids:
            q = _quality(self.catalog.inscriptions.get(iid))
            counts[q] = counts.get(q, 0) + 1
        bits = []
        if counts.get("双子", 0) >= self.catalog.max_gemini:
            bits.append("双子已满 %d / %d" % (counts.get("双子", 0), self.catalog.max_gemini))
        if counts.get("橙色", 0) >= self.catalog.max_exclusive:
            bits.append("橙色已满 %d / %d" % (counts.get("橙色", 0), self.catalog.max_exclusive))
        if total >= limit:
            if total > limit:
                head = "已装备 %d / %d，超过上限" % (total, limit)
            else:
                head = "已装备 %d / %d" % (total, limit)
            extra = "（%s）" % "、".join(bits) if bits else ""
            text = "⚠ %s%s；先删除一条才能继续添加。" % (head, extra)
        elif bits:
            text = "⚠ %s；只能从其它品质里再选。" % "、".join(bits)
        else:
            self.add_notice.setText("")
            self.add_notice.setVisible(False)
            return
        self.add_notice.setText(text)
        self.add_notice.setVisible(True)

    def _on_show_dead_toggled(self, checked=False):
        self._refresh_add_groups(preserve=True)

    def add_inscription(self, quality):
        if not self.doc or not self.current_slot or not self.doc.weapon_id(self.current_slot):
            return
        widgets = self.add_widgets.get(quality)
        if not widgets:
            return
        iid = widgets["combo"].currentData()
        if iid is None:
            return
        iid = int(iid)
        if not self._flush_prefix_edit():
            return
        info = self.catalog.inscriptions.get(iid)
        selected = self.doc.inscriptions_of(self.current_slot)
        if iid in selected:
            return
        self._commit_slot_edit(selected + [iid],
                               "已添加「%s」" % (info.get("name") if info else iid))

    def delete_inscription(self, ins_id):
        if not self.doc or not self.current_slot:
            return
        if not self._flush_prefix_edit():
            return
        selected = [i for i in self.doc.inscriptions_of(self.current_slot) if i != ins_id]
        info = self.catalog.inscriptions.get(ins_id)
        name = info.get("name") if info else ("未知词条 #%s" % ins_id)
        self._commit_slot_edit(selected, "已删除「%s」（Ctrl+Z 可撤销）" % name)

    def _refresh_after_edit(self, prefix_only=False):
        """即时编辑后的轻量刷新：前缀变更不重建词条行和添加下拉。"""
        if not self.doc or not self.current_slot or not self.doc.weapon_id(self.current_slot):
            self.select_slot(self.current_slot or 1)
            return
        self.refresh_info()
        self.refresh_slots()
        if prefix_only:
            pid, pval = self.doc.prefix_of(self.current_slot)
            self._refresh_prefixes(pid, pval)
        else:
            self._refresh_current_rows()
            self._refresh_add_groups(preserve=True)
        self._refresh_state_ui()

    def _commit_slot_edit(self, ins, status, prefix_change=False, pid=None, pval=None):
        slot = self.current_slot
        if not self.doc or not slot:
            return False
        wid = self.doc.weapon_id(slot)
        if not wid:
            return False
        if not prefix_change:
            pid, pval = self.doc.prefix_of(slot)
            pid = pid or 0
        before = self._snapshot()
        try:
            self.doc.apply(slot, wid, ins, pid, pval, tolerate_existing=True)
        except SaveError as exc:
            common.error(self, "不能这么改", str(exc))
            self.select_slot(slot)
            return False
        changed = self._record_change(before)
        self._refresh_after_edit(prefix_only=prefix_change)
        if changed:
            self._status(status + "（还没写盘）")
        else:
            self._status("没有变化")
        return True

    # ---------------------------------------------------------------- 前缀（立即生效）
    def _on_prefix_changed(self, index):
        if self._prefix_syncing:
            return
        pid = self._selected_prefix_id()
        self._configure_prefix_spin(pid, None)
        self._commit_prefix_change("前缀已更新")

    def _on_prefix_value_edited(self):
        if self._prefix_syncing:
            return
        self._flush_prefix_edit()

    def _on_prefix_value_changed(self, *args):
        if self._prefix_syncing:
            return
        self._refresh_state_ui()

    def _flush_prefix_edit(self):
        """把输入框里已改但还没触发编辑完成的数值提交掉。"""
        if not self.doc or not self.current_slot or not self.doc.weapon_id(self.current_slot):
            return True
        pid = self._selected_prefix_id()
        doc_pid, doc_val = self.doc.prefix_of(self.current_slot)
        if pid != (doc_pid or 0):
            return self._commit_prefix_change("前缀已更新")
        if pid and pid in self.catalog.prefixes:
            val = self._current_prefix_value()
            if val is None or doc_val is None:
                return True
            if abs(float(val) - float(doc_val)) > 1e-6:
                return self._commit_prefix_change("前缀数值已更新")
        return True

    def _commit_prefix_change(self, status="前缀已更新"):
        if not self.doc or not self.current_slot or not self.doc.weapon_id(self.current_slot):
            return True
        pid = self._selected_prefix_id()
        pval = self._current_prefix_value() if pid and pid in self.catalog.prefixes else None
        doc_pid, doc_val = self.doc.prefix_of(self.current_slot)
        if pid == (doc_pid or 0):
            if pid and pid in self.catalog.prefixes:
                if doc_val is None and pval is None:
                    return True
                if doc_val is not None and pval is not None and abs(float(doc_val) - float(pval)) <= 1e-6:
                    return True
            else:
                return True
        ins = self.doc.inscriptions_of(self.current_slot)
        return self._commit_slot_edit(ins, status, prefix_change=True, pid=pid, pval=pval)

    def _configure_prefix_spin(self, pid, value):
        pid = int(pid or 0)
        info = self.catalog.prefixes.get(pid)
        self.prefix_spin.blockSignals(True)
        try:
            if not pid:
                self.prefix_spin.setRange(0.0, 0.0)
                self.prefix_spin.setDecimals(0)
                self.prefix_spin.setSuffix("")
                self.prefix_spin.setValue(0.0)
                self.prefix_spin.setEnabled(False)
                self.prefix_range.setText("")
            elif info is None:
                self.prefix_spin.setRange(0.0, 0.0)
                self.prefix_spin.setDecimals(0)
                self.prefix_spin.setSuffix("")
                self.prefix_spin.setValue(0.0)
                self.prefix_spin.setEnabled(False)
                self.prefix_range.setText("未知前缀（原样保留，数值不改）")
            else:
                step = float(info.get("step") or 0.01)
                raw_scale = float(info.get("raw_scale") or 1)
                decimals = 0
                while decimals < 8 and abs(step * (10 ** decimals) - round(step * (10 ** decimals))) > 1e-9:
                    decimals += 1
                while decimals < 8 and abs(raw_scale * (10 ** decimals) - round(raw_scale * (10 ** decimals))) > 1e-9:
                    decimals += 1
                low, high = float(info["min"]), float(info["max"])
                spin_low, spin_high = low, high
                if value is not None:
                    value = float(value)
                    decimals = max(decimals, _decimal_places(value, 8))
                    spin_low = min(spin_low, value)
                    spin_high = max(spin_high, value)
                else:
                    value = high
                self.prefix_spin.setDecimals(min(decimals, 8))
                self.prefix_spin.setRange(spin_low, spin_high)
                self.prefix_spin.setSingleStep(step)
                self.prefix_spin.setSuffix(str(info.get("unit") or ""))
                self.prefix_spin.setValue(float(value))
                self.prefix_spin.setEnabled(True)
                unit = info.get("unit", "")
                self.prefix_range.setText("范围 %g–%g%s" % (low, high, unit))
        finally:
            self.prefix_spin.blockSignals(False)

    def _refresh_prefixes(self, pid, pval):
        self._prefix_syncing = True
        try:
            wid = self.doc.weapon_id(self.current_slot) if self.doc and self.current_slot else None
            items = [(0, "无前缀")]
            if pid and pid not in self.catalog.prefixes:
                items.append((pid, "未知前缀 #%d（原样保留）" % pid))
            if wid:
                for p in self.catalog.prefixes.values():
                    if not p.get("weapon_ids") or wid in p.get("weapon_ids"):
                        items.append((p["id"], "%s（%s–%s%s）" % (
                            p["name"], p["min"], p["max"], p.get("unit", ""))))
            self._prefix_items = items
            self.prefix_combo.blockSignals(True)
            try:
                self.prefix_combo.clear()
                for item_pid, text in items:
                    self.prefix_combo.addItem(text, item_pid)
                index = 0
                for i, (item_pid, _text) in enumerate(items):
                    if item_pid == (pid or 0):
                        index = i
                        break
                self.prefix_combo.setCurrentIndex(index)
            finally:
                self.prefix_combo.blockSignals(False)
            self._configure_prefix_spin(pid or 0, pval)
        finally:
            self._prefix_syncing = False


    def _on_cash_text_changed(self, text=""):
        self._refresh_state_ui()

    # ---------------------------------------------------------------- 编辑动作
    def apply_cash(self):
        if not self.doc:
            return
        text = self.cash_edit.text().strip().replace(",", "")
        try:
            value = int(text)
        except ValueError:
            common.error(self, "不对", "精魄要填整数。")
            return
        if not 0 <= value <= 2147483647:
            common.error(self, "不对", "范围 0 – 2147483647。")
            return
        before = self._snapshot()
        self.doc.cash = value
        if self._record_change(before):
            self._status("精魄已改为 %d（还没写盘）" % value)
        else:
            self._status("精魄没有变化")
        if self.cash_edit.text().strip() != str(value):
            self.cash_edit.blockSignals(True)
            self.cash_edit.setText(str(value))
            self.cash_edit.blockSignals(False)
        self._refresh_state_ui()

    def open_weapon_picker(self):
        if not self.doc or not self.current_slot:
            common.info(self, "提示", "先在左边点一个槽位。")
            return
        slot = self.current_slot
        doc = self.doc
        dialog = WeaponPickerDialog(self, self.catalog, self.icons)
        if dialog.exec() == QDialog.Accepted and dialog.selected_weapon:
            self.on_pick_weapon(dialog.selected_weapon, slot=slot, doc=doc)

    def on_pick_weapon(self, wid, slot=None, doc=None):
        if not self.doc:
            return
        if doc is not None and doc is not self.doc:
            common.info(self, "提示", "存档已经切换，这个选择作废了。")
            return
        if slot is None:
            slot = self.current_slot
        if not slot:
            return
        old_wid = self.doc.weapon_id(slot)
        if old_wid == wid:
            self._status("还是槽 %d 的「%s」，原来的词条和前缀都保留着" % (
                slot, self.catalog.weapon_name(wid)))
            return
        pending_prefix = bool(slot == self.current_slot and self._prefix_input_dirty())
        old_has = bool(self.doc.inscriptions_of(slot) or self.doc.prefix_of(slot)[0] or pending_prefix)
        if old_wid and old_has:
            message = "槽 %d 要从「%s」换成「%s」。" % (
                slot, self.catalog.weapon_name(old_wid), self.catalog.weapon_name(wid))
            if pending_prefix:
                message += "\n原有词条、前缀和输入框里没提交的前缀数值会被清空，继续吗？"
            else:
                message += "\n原有词条和前缀会被清空，继续吗？"
            if not common.ask_yesno(self, "确认更换武器", message, default_no=True):
                return
        before = self._snapshot()
        try:
            self.doc.apply(slot, wid, [], None, None)
        except SaveError as exc:
            common.error(self, "换不了", str(exc))
            return
        self._record_change(before)
        if self.current_slot == slot:
            self.refresh_info()
            self.refresh_slots()
            self.select_slot(slot)
        else:
            self.refresh_info()
            self.refresh_slots()
            self._refresh_state_ui()
        self._status("槽 %d 换成了 %s，再挑词条吧" % (slot, self.catalog.weapon_name(wid)))

    def clear_slot(self):
        if not self.doc or not self.current_slot:
            return
        slot = self.current_slot
        wid = self.doc.weapon_id(slot)
        if not wid:
            return
        name = self.catalog.weapon_name(wid)
        message = "确定清空槽 %d 中的「%s」吗？" % (slot, name)
        if self._prefix_input_dirty():
            message += "\n（输入框里还没提交的前缀数值也会一起丢掉。）"
        if not common.ask_yesno(
                self, "确认清空槽位",
                message,
                default_no=True):
            return
        before = self._snapshot()
        try:
            self.doc.delete(slot)
        except SaveError as exc:
            common.error(self, "不能删", str(exc))
            return
        self._record_change(before)
        self.refresh_info()
        self.refresh_slots()
        self.select_slot(slot)
        self._status("槽 %d 已清空（还没写盘）" % slot)

    def duplicate_slot(self):
        if not self.doc or not self.current_slot:
            return
        if not self.doc.weapon_id(self.current_slot):
            common.info(self, "提示", "这个槽是空的。")
            return
        if not self._flush_prefix_edit():
            return
        before = self._snapshot()
        try:
            target = self.doc.new_slot()
            self.doc.vault[target] = deepcopy(self.doc.vault[self.current_slot])
        except SaveError as exc:
            common.error(self, "复制失败", str(exc))
            return
        self._record_change(before)
        self.refresh_info()
        self.refresh_slots()
        self._refresh_state_ui()
        self._status("已复制到槽 %d（还没写盘）" % target)

    def reset_slot_config(self):
        if not self.doc or not self.current_slot:
            return
        slot = self.current_slot
        wid = self.doc.weapon_id(slot)
        if not wid:
            common.info(self, "提示", "这个槽是空的。")
            return
        name = self.catalog.weapon_name(wid)
        message = "清空槽 %d 中「%s」的词条和前缀吗？\n（武器保留）" % (slot, name)
        if self._prefix_input_dirty():
            message += "\n（输入框里还没提交的前缀数值也会一起丢掉。）"
        if not common.ask_yesno(
                self, "确认重置配置",
                message,
                default_no=True):
            return
        before = self._snapshot()
        try:
            self.doc.apply(slot, wid, [], None, None)
        except SaveError as exc:
            common.error(self, "重置失败", str(exc))
            return
        changed = self._record_change(before)
        self.refresh_info()
        self.refresh_slots()
        self.select_slot(slot)
        if changed:
            self._status("槽 %d 的词条和前缀已重置（还没写盘）" % slot)
        else:
            self._status("槽 %d 本来就没有词条和前缀" % slot)

    # ---------------------------------------------------------------- 修改对比
    def _prefix_summary(self, rec):
        pid, value = prefix_from_record(rec, self.catalog)
        if not pid:
            return "无前缀"
        info = self.catalog.prefixes.get(pid)
        if not info:
            return "未知前缀 #%d" % pid
        name = info.get("name", "前缀 #%d" % pid)
        if value is None:
            return name
        return "%s=%g%s" % (name, value, info.get("unit", ""))

    def _ins_name(self, iid):
        info = self.catalog.inscriptions.get(iid)
        return info["name"] if info else "未知词条 #%s" % iid

    def _slot_changes(self, slot, old_vault, new_vault):
        old_rec = old_vault.get(slot) or {}
        new_rec = new_vault.get(slot) or {}
        old_wid = old_rec.get("SID")
        new_wid = new_rec.get("SID")
        if not old_wid and not new_wid:
            return []
        lines = []
        if old_wid != new_wid:
            old_name = self.catalog.weapon_name(old_wid) if old_wid else "空"
            new_name = self.catalog.weapon_name(new_wid) if new_wid else "空"
            lines.append("槽 %d 武器：%s → %s" % (slot, old_name, new_name))
        old_ins = (((old_rec.get("Com") or {}).get("Inscription") or {}).get("Inscription") or [])
        new_ins = (((new_rec.get("Com") or {}).get("Inscription") or {}).get("Inscription") or [])
        if list(old_ins) != list(new_ins):
            old_set, new_set = set(old_ins), set(new_ins)
            added = [i for i in new_ins if i not in old_set]
            removed = [i for i in old_ins if i not in new_set]
            pieces = []
            if added:
                pieces.append("新增 " + "、".join(self._ins_name(i) for i in added))
            if removed:
                pieces.append("移除 " + "、".join(self._ins_name(i) for i in removed))
            if not pieces:
                pieces.append("顺序变化")
            lines.append("槽 %d 词条：%s" % (slot, "；".join(pieces)))
        old_sealed = (((old_rec.get("Com") or {}).get("Inscription") or {}).get("SealedIns") or [])
        new_sealed = (((new_rec.get("Com") or {}).get("Inscription") or {}).get("SealedIns") or [])
        if list(old_sealed) != list(new_sealed):
            lines.append("槽 %d 封印词条：%s → %s" % (
                slot,
                "、".join(self._ins_name(i) for i in old_sealed) or "（空）",
                "、".join(self._ins_name(i) for i in new_sealed) or "（空）",
            ))
        old_prefix = self._prefix_summary(old_rec)
        new_prefix = self._prefix_summary(new_rec)
        if old_prefix != new_prefix:
            lines.append("槽 %d 前缀：%s → %s" % (slot, old_prefix, new_prefix))
        return lines

    def _changes_text(self, snapshot):
        if not snapshot or not self._saved_state:
            return ""
        lines = []
        old_cash = self._saved_state.get("cash", 0)
        new_cash = snapshot.get("cash", 0)
        if old_cash != new_cash:
            lines.append("精魄：%s → %s" % (old_cash, new_cash))
        old_vault = self._saved_state.get("vault") or {}
        new_vault = snapshot.get("vault") or {}
        for slot in sorted(set(old_vault) | set(new_vault)):
            lines.extend(self._slot_changes(slot, old_vault, new_vault))
        return "\n".join(lines)

    def describe_changes(self):
        return self._changes_text(self._snapshot())

    def _has_real_changes(self):
        return bool(self._changes_text(self._snapshot()))

    def _pending_input_note(self):
        pending = self._pending_form_text()
        if pending:
            return "\n\n注意：还有未应用的输入：%s。保存不会带上它。" % pending
        return ""

    def _show_changes_dialog(self, title, text, note="", confirm=False):
        dialog = ChangeReviewDialog(self, title, text, note=note, confirm=confirm)
        return dialog.exec() == QDialog.Accepted

    def _review_changes(self, title, note=""):
        while True:
            snapshot = self._snapshot()
            text = self._changes_text(snapshot)
            if not text:
                return True
            if not self._show_changes_dialog(title, text, note=note, confirm=True):
                return False
            if self._snapshot() == snapshot:
                return True
            if not common.ask_yesno(
                    self, "内容发生变化",
                    "对比窗口打开期间，存档内容又变了。\n要按最新内容重新确认吗？",
                    default_no=True):
                return False

    def show_changes(self):
        if not self.doc:
            common.info(self, "提示", "先打开一个存档。")
            return
        if not self._flush_prefix_edit():
            return
        snapshot = self._snapshot()
        text = self._changes_text(snapshot) or "（当前没有改动）"
        self._show_changes_dialog("修改前后对比", text, note="相对上次载入/保存的变化：", confirm=False)

    # ---------------------------------------------------------------- 保存
    def save_as(self):
        if not self.doc:
            return
        default = Path(self.doc.path).with_name(Path(self.doc.path).stem + "-副本.dat")
        path = common.get_save_file(self, "另存为", str(default.parent), default.name)
        if not path:
            return
        if not self._flush_prefix_edit():
            return
        target = Path(path)
        same = self._same_path(target, self.doc.path)
        exists = target.exists()
        pending_note = self._pending_input_note()
        if self._has_real_changes():
            if same:
                note = "你选的正是当前打开的存档，继续会覆盖它（先备份一份 .bak）。"
            elif exists:
                note = "这个文件已经存在，会覆盖它（先备份一份 .bak）。"
            else:
                note = "将保存到：%s" % target
            note += pending_note
            if not self._review_changes("保存前 · 修改前后对比", note=note):
                return
        final = "确认另存为？\n\n目标：%s" % target
        if same:
            final += "\n（会覆盖当前打开的存档，先备份一份 .bak）"
        elif exists:
            final += "\n（文件已存在，会覆盖并先备份一份 .bak）"
        final += pending_note
        if not common.ask_yesno(self, "确认保存", final, default_no=True):
            return
        backup = exists
        try:
            self.doc.save_to(target, backup=backup)
        except (SaveError, OSError) as exc:
            common.error(self, "保存失败", str(exc))
            return
        self.doc.path = target
        self._set_save_path(target)
        self._saved_state = self._snapshot()
        self._dirty = False
        self._status("已保存并切换到 %s" % target)
        self._refresh_state_ui()
        common.info(self, "好了",
                    "已保存：\n%s\n\n当前编辑的存档已经切换到这个文件；"
                    "之后「覆盖当前存档」会写它。" % target)

    def save_overwrite(self):
        if not self.doc:
            return
        if not self._flush_prefix_edit():
            return
        pending_note = self._pending_input_note()
        if self._has_real_changes():
            note = "直接覆盖当前存档？会先备份一个 .bak。\n\n%s%s" % (
                Path(self.doc.path), pending_note)
            if not self._review_changes("保存前 · 修改前后对比", note=note):
                return
        final = "确认写入当前存档？\n\n目标：%s\n会先备份一份 .bak。" % self.doc.path
        final += pending_note
        if not common.ask_yesno(self, "确认保存", final, default_no=True):
            return
        try:
            self.doc.save_to(Path(self.doc.path), backup=True)
        except (SaveError, OSError) as exc:
            common.error(self, "保存失败", str(exc))
            return
        self._saved_state = self._snapshot()
        self._dirty = False
        self._status("已覆盖当前存档（并留了 .bak）")
        self._refresh_state_ui()
        common.info(self, "好了", "已写回当前存档，.bak 备份在旁边。")

    # ---------------------------------------------------------------- 备份 / 预设
    def open_backup_manager(self):
        if not self.doc:
            common.info(self, "提示", "先打开一个存档。")
            return
        current = Path(self.doc.path)
        backups = list_backups(current)
        if not backups:
            common.info(self, "没有备份", "当前存档旁边没有找到 .bak 备份。\n（覆盖保存时会自动生成）")
            return
        dialog = BackupDialog(self, current, backups)
        if dialog.exec() == QDialog.Accepted and dialog.result:
            self.restore_backup(dialog.result)

    def restore_backup(self, backup_path):
        if not self.doc:
            return
        if self._has_unsaved():
            if not common.ask_yesno(
                    self, "确认恢复备份",
                    "当前存档还有没保存/没应用的修改，恢复备份会丢掉它们。继续吗？",
                    default_no=True):
                return
        current = Path(self.doc.path)
        if not common.ask_yesno(
                self, "确认恢复备份",
                "用这个备份覆盖当前存档？\n\n备份：%s\n当前：%s\n\n会先把当前文件再备份一份。" % (
                    Path(backup_path).name, current), default_no=True):
            return
        try:
            doc = restore_backup_file(current, backup_path, self.catalog)
        except SaveError as exc:
            common.error(self, "恢复失败", str(exc))
            return
        self._adopt_document(doc, current)
        self._status("已从备份恢复：%s" % Path(backup_path).name)
        common.info(self, "好了", "已经恢复并重新载入。\n备份的是：%s" % Path(backup_path).name)

    def open_presets(self):
        if self._preset_dialog is not None:
            try:
                if self._preset_dialog.isVisible():
                    self._preset_dialog.raise_()
                    self._preset_dialog.activateWindow()
                    return
                self._preset_dialog.reload()
                self._preset_dialog.show()
                self._preset_dialog.raise_()
                self._preset_dialog.activateWindow()
                return
            except RuntimeError:
                self._preset_dialog = None
        self._preset_dialog = PresetDialog(self, self.preset_path, self.catalog)
        self._preset_dialog.show()

    def save_preset_from_current(self, dialog=None):
        if not self.doc or not self.current_slot:
            common.info(self, "提示", "先打开存档并选一个槽位。")
            return
        if not self._flush_prefix_edit():
            return
        slot = self.current_slot
        wid = self.doc.weapon_id(slot)
        if not wid:
            common.info(self, "提示", "这个槽是空的。")
            return
        if wid not in self.catalog.weapons:
            common.info(self, "不能存预设", "当前槽的武器不在目录里，先不存成预设。")
            return
        ins = self.doc.inscriptions_of(slot)
        pid, pval = self.doc.prefix_of(slot)
        if any(i not in self.catalog.inscriptions for i in ins) or (
                pid and pid not in self.catalog.prefixes):
            common.info(self, "不能存预设", "当前槽里有工具不认识的词条/前缀，先不存成预设。")
            return
        if pid and pval is None:
            common.info(self, "不能存预设", "当前槽的前缀没有可用的数值。")
            return
        default_name = "%s · %d 条词条" % (self.catalog.weapon_name(wid), len(ins))
        parent = dialog if dialog is not None else self
        name = common.ask_text(parent, "保存预设", "给这个搭配起个名字：", default_name)
        if not name or not name.strip():
            return
        name = name.strip()
        try:
            presets = load_presets(self.preset_path, self.catalog)
        except SaveError as exc:
            common.error(parent, "预设读不了", str(exc))
            return
        preset = {"name": name, "weapon": int(wid),
                  "inscriptions": [int(i) for i in ins],
                  "prefix_id": int(pid or 0), "prefix_value": pval}
        existing = None
        for index, item in enumerate(presets):
            if item.get("name") == name:
                existing = index
                break
        if existing is not None:
            if not common.ask_yesno(parent, "覆盖预设",
                                    "已经有叫「%s」的预设了，覆盖它吗？" % name, default_no=True):
                return
            presets[existing] = preset
        else:
            presets.append(preset)
        try:
            save_presets(self.preset_path, presets, self.catalog)
        except SaveError as exc:
            common.error(parent, "预设存不了", str(exc))
            return
        self._status("已保存预设「%s」" % name)
        if dialog is not None:
            dialog.reload()

    def apply_selected_preset(self, dialog):
        index = dialog.selected_index()
        if index is None:
            common.info(dialog, "提示", "先在列表里选一个预设。")
            return
        if 0 <= index < len(dialog.presets):
            self.apply_preset(dialog.presets[index], parent=dialog)

    def apply_preset(self, preset, parent=None):
        if not self.doc or not self.current_slot:
            common.info(parent or self, "提示", "先打开存档并选一个槽位。")
            return
        slot = self.current_slot
        name = preset.get("name") or "未命名"
        old_wid = self.doc.weapon_id(slot)
        message = "把预设「%s」应用到槽 %d 吗？" % (name, slot)
        if old_wid:
            message += "\n\n这会替换槽里现有的武器、词条和前缀。"
        if self._prefix_input_dirty():
            message += "\n（输入框里还没提交的前缀数值也会一起丢掉。）"
        if not common.ask_yesno(parent or self, "应用预设", message, default_no=True):
            return
        before = self._snapshot()
        try:
            self.doc.apply(slot, preset.get("weapon"), preset.get("inscriptions"),
                           preset.get("prefix_id", 0), preset.get("prefix_value"))
        except (SaveError, TypeError, ValueError) as exc:
            common.error(parent or self, "预设不能应用", str(exc))
            return
        changed = self._record_change(before)
        self.refresh_info()
        self.refresh_slots()
        self.select_slot(slot)
        if changed:
            self._status("槽 %d 已套用预设「%s」（还没写盘）" % (slot, name))
        else:
            self._status("槽 %d 本来就是预设「%s」" % (slot, name))

    def delete_selected_preset(self, dialog):
        index = dialog.selected_index()
        if index is None:
            common.info(dialog, "提示", "先在列表里选一个预设。")
            return
        preset = dialog.presets[index] if 0 <= index < len(dialog.presets) else None
        if preset is None:
            return
        name = preset.get("name") or "未命名"
        if not common.ask_yesno(dialog, "删除预设", "删除预设「%s」吗？" % name, default_no=True):
            return
        try:
            presets = load_presets(self.preset_path, self.catalog)
        except SaveError as exc:
            common.error(dialog, "预设读不了", str(exc))
            return
        if 0 <= index < len(presets):
            del presets[index]
        else:
            presets = [item for item in presets if item.get("name") != name]
        try:
            save_presets(self.preset_path, presets, self.catalog)
        except SaveError as exc:
            common.error(dialog, "预设存不了", str(exc))
            return
        dialog.reload()
        self._status("已删除预设「%s」" % name)

    # ---------------------------------------------------------------- 帮助
    def open_guide(self):
        candidates = [
            app_dir() / "使用说明.txt",
            app_dir().parent / "使用说明.txt",
            base_dir() / "使用说明.txt",
            Path(__file__).resolve().parent.parent / "使用说明.txt",
        ]
        for path in candidates:
            if path.exists():
                try:
                    os.startfile(str(path))
                except (OSError, AttributeError) as exc:
                    common.error(self, "打不开使用说明", str(exc))
                return
        common.info(self, "没有找到", "没找到 使用说明.txt。")

    def import_weapon_icons(self):
        folder = gunfire_icons.find_bundles()
        if folder is None:
            choice = QFileDialog.getExistingDirectory(self, "选择本机 Gunfire Reborn 游戏安装目录")
            if not choice:
                return
            folder = gunfire_icons.find_bundles(choice)
        if folder is None:
            common.error(self, "找不到图标资源", "请检查游戏目录及版本。仍可使用编号编辑存档。")
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            added, missing = gunfire_icons.import_icons(folder, self.icon_dir, self.catalog.weapons)
            message = f"新增 {added} 张图标，仍缺 {missing} 张。已有图片已保留。"
            if missing:
                message += "请检查游戏版本。"
        except Exception as exc:
            message = f"读取失败，请检查游戏版本、运行依赖及目录写入权限。\n{exc}"
        finally:
            QApplication.restoreOverrideCursor()
        self.icons = IconProvider(self.icon_dir)
        self.refresh_slots()
        if self.doc and self.current_slot:
            self.weapon_icon.setPixmap(self.icons.pixmap(self.doc.weapon_id(self.current_slot), 84))
        common.info(self, "本地图标", message + "\n图片仅供本机使用，请勿随包传播。")

    def show_about(self):
        try:
            from PySide6 import __version__ as qt_version
        except Exception:
            qt_version = "?"
        common.info(
            self, "关于",
            "%s\n版本：%s\n界面：PySide6 %s\n\n"
            "《枪火重生》本地离线存档编辑器。\n"
            "不联网、不写注册表、不碰游戏进程。\n\n"
            "项目署名 · %s\n\n%s" % (APP_TITLE, APP_VERSION, qt_version, PROJECT_CREDITS, USE_NOTICE))


def run_selftest() -> None:
    index = sys.argv.index("--selftest")
    save = Path(sys.argv[index + 1]) if len(sys.argv) > index + 1 else None
    report = Path(sys.argv[index + 2]) if len(sys.argv) > index + 2 else Path("selftest.txt")
    lines = []
    try:
        from PySide6 import __version__ as qt_version
    except Exception:
        qt_version = "?"
    try:
        cat = Catalog(base_dir() / "catalog.json")
        lines.append("version: %s" % APP_VERSION)
        lines.append("ui: PySide6 %s" % qt_version)
        lines.append("catalog OK: weapons=%d inscriptions=%d prefixes=%d capacity=%d" % (
            len(cat.weapons), len(cat.inscriptions), len(cat.prefixes), cat.capacity))
        icons = app_dir() / "icons"
        lines.append("icons: %d" % (len(list(icons.glob("*.png"))) if icons.exists() else 0))
        if save and save.exists():
            doc = SaveDoc.load(save, cat)
            lines.append("save OK: name=%s account=%s cash=%d slots=%d" % (
                doc.base("Name"), doc.base("BirAccount"), doc.cash, len(doc.slots())))
            lines.append("roundtrip identical: %s" % (doc.build_bytes() == save.read_bytes()))
    except Exception as exc:
        lines.append("FAIL: %r" % (exc,))
    report.write_text("\n".join(lines), encoding="utf-8")


Editor = EditorWindow

_shortcut_filter = None


class _EditorShortcutFilter(QObject):
    """Ctrl+Z / Ctrl+Y：主窗口里即使焦点在输入框，也按编辑器的撤销/重做走。

    旧 Tk 版就是窗口级快捷键；这里用应用级事件过滤器补上 QLineEdit 会吞掉
    Ctrl+Z 的情况。只对当前活动窗口是 EditorWindow 时生效，弹窗里不会触发。
    """

    def eventFilter(self, obj, event):
        if event.type() == QEvent.KeyPress and event.modifiers() == Qt.ControlModifier:
            if event.key() in (Qt.Key_Z, Qt.Key_Y):
                active = QApplication.activeWindow()
                if isinstance(active, EditorWindow):
                    if event.key() == Qt.Key_Z:
                        active.undo()
                    else:
                        active.redo()
                    return True
        return False


def _ensure_shortcut_filter():
    global _shortcut_filter
    app = QApplication.instance()
    if app is not None and _shortcut_filter is None:
        _shortcut_filter = _EditorShortcutFilter()
        app.installEventFilter(_shortcut_filter)


def main():
    if "--import-icons" in sys.argv:
        folder = gunfire_icons.find_bundles()
        if folder is None:
            sys.exit(2)
        _, missing = gunfire_icons.import_icons(folder, app_dir() / "icons",
                                               Catalog(base_dir() / "catalog.json").weapons)
        sys.exit(1 if missing else 0)
    if "--selftest" in sys.argv:
        run_selftest()
        return
    app = common.create_application(sys.argv)
    window = EditorWindow()
    window.show()
    # 可选：把存档拖到 EXE 上，或命令行传一个 .dat 路径，启动后直接打开。
    for arg in sys.argv[1:]:
        if arg.startswith("-"):
            continue
        candidate = Path(arg)
        if candidate.exists():
            window._load_save_file(candidate)
            break
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
