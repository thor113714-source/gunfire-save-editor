# -*- coding: utf-8 -*-
# 阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214） · 仅供学习交流，禁止售卖及变相收费。分享请保留署名和使用声明。详见使用声明.txt。
"""PySide6 对话框：修改对比、武器选择、自动找档、备份管理、预设。"""
from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QFrame, QGridLayout, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QPushButton, QScrollArea,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

import gunfire_qt_common as common
from gunfire_core import SaveError, load_presets
from gunfire_qt_common import ElidedLabel, ThemedDialog
from gunfire_qt_theme import TYPE_ORDER


def _clean_text(text):
    import re
    return " ".join(re.sub(r"<sprite[^>]*>", "", str(text or ""), flags=re.I).split())


def _weapon_stat(w):
    ammo = w.get("ammo")
    parts = ["弹夹 %s" % (ammo if ammo is not None else "—")]
    rmax = w.get("resource_max")
    if rmax:
        parts.append("资源 %s" % rmax)
    elif w.get("has_resource"):
        parts.append("有资源")
    return " · ".join(parts)


def _item(text, editable=False):
    item = QTableWidgetItem(str(text))
    if not editable:
        item.setFlags(item.flags() & ~Qt.ItemIsEditable)
    return item


def _style_table(table: QTableWidget):
    table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectRows)
    table.setSelectionMode(QAbstractItemView.SingleSelection)
    table.setAlternatingRowColors(True)
    table.verticalHeader().setVisible(False)
    table.horizontalHeader().setHighlightSections(False)
    table.setShowGrid(False)
    table.setTextElideMode(Qt.ElideMiddle)


class ChangeReviewDialog(ThemedDialog):
    """修前/修后对比。confirm=True 时确认后返回 Accepted。"""

    def __init__(self, parent, title, text, note="", confirm=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.resize(840, 590)
        self.setMinimumSize(640, 400)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(10)
        self.heading_label = QLabel(title)
        self.heading_label.setObjectName("DialogTitle")
        layout.addWidget(self.heading_label)
        if note:
            note_label = QLabel(note)
            note_label.setObjectName("DialogNote")
            note_label.setWordWrap(True)
            layout.addWidget(note_label)
        from PySide6.QtWidgets import QPlainTextEdit
        self.review_text = QPlainTextEdit()
        self.review_text.setObjectName("ReviewText")
        self.review_text.setReadOnly(True)
        self.review_text.setLineWrapMode(QPlainTextEdit.WidgetWidth)
        self.review_text.setPlainText(text)
        layout.addWidget(self.review_text, 1)
        bar = QFrame()
        bar.setObjectName("DialogButtonBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(0, 10, 0, 0)
        bar_layout.setSpacing(8)
        bar_layout.addStretch(1)
        if confirm:
            cancel_btn = QPushButton("取消")
            cancel_btn.setDefault(True)
            cancel_btn.clicked.connect(self.reject)
            bar_layout.addWidget(cancel_btn)
            accept_btn = QPushButton("继续保存")
            accept_btn.setProperty("variant", "primary")
            accept_btn.clicked.connect(self.accept)
            bar_layout.addWidget(accept_btn)
        else:
            close_btn = QPushButton("关闭")
            close_btn.setDefault(True)
            close_btn.clicked.connect(self.accept)
            bar_layout.addWidget(close_btn)
        layout.addWidget(bar)


class WeaponPickCard(QFrame):
    picked = Signal(int)
    hovered = Signal(int)

    def __init__(self, weapon, icons, parent=None):
        super().__init__(parent)
        self.weapon = weapon
        self.wid = int(weapon["id"])
        self.setObjectName("WeaponPickCard")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(160, 184)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(3)
        icon = QLabel()
        icon.setAlignment(Qt.AlignCenter)
        icon.setPixmap(icons.pixmap(self.wid, 76))
        layout.addWidget(icon, 0, Qt.AlignHCenter)
        name = QLabel(str(weapon.get("name") or ("武器 #%d" % self.wid)))
        name.setAlignment(Qt.AlignCenter)
        name.setFont(QFont("Microsoft YaHei UI", 9, QFont.DemiBold))
        name.setStyleSheet("color: %s; background: transparent;" % common.theme_color("#EFE7D8"))
        layout.addWidget(name)
        sub = QLabel(str(weapon.get("type") or ""))
        sub.setAlignment(Qt.AlignCenter)
        sub.setFont(QFont("Microsoft YaHei UI", 8))
        sub.setStyleSheet("color: %s; background: transparent;" % common.theme_color("#96A4B5"))
        layout.addWidget(sub)
        stat = QLabel(_weapon_stat(weapon))
        stat.setAlignment(Qt.AlignCenter)
        stat.setFont(QFont("Microsoft YaHei UI", 7))
        stat.setStyleSheet("color: %s; background: transparent;" % common.theme_color("#758292"))
        layout.addWidget(stat)
        desc = _clean_text(weapon.get("description") or "")
        self.setToolTip("<b>%s</b>（%s）<br>%s" % (
            weapon.get("name", ""), weapon.get("type", ""), desc or "（没有说明）"))
        for child in (icon, name, sub, stat):
            child.setAttribute(Qt.WA_TransparentForMouseEvents, True)

    def enterEvent(self, event):
        self.hovered.emit(self.wid)
        super().enterEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.picked.emit(self.wid)
        super().mouseReleaseEvent(event)


class WeaponPickerDialog(ThemedDialog):
    def __init__(self, parent, catalog, icons):
        super().__init__(parent)
        self.catalog = catalog
        self.icons = icons
        self.selected_weapon = None
        self.setWindowTitle("选择武器")
        self.setModal(True)
        self.resize(1010, 690)
        self.setMinimumSize(920, 540)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 16)
        layout.setSpacing(10)
        heading = QHBoxLayout()
        title = QLabel("选择武器")
        title.setObjectName("DialogTitle")
        heading.addWidget(title)
        heading.addSpacing(10)
        self.count_label = QLabel("")
        self.count_label.setProperty("small", True)
        self.count_label.setProperty("muted", True)
        heading.addWidget(self.count_label)
        heading.addStretch(1)
        layout.addLayout(heading)
        filters = QHBoxLayout()
        filters.setSpacing(8)
        search_box = QFrame()
        search_box.setObjectName("SearchBox")
        search_layout = QHBoxLayout(search_box)
        search_layout.setContentsMargins(8, 0, 8, 0)
        search_layout.setSpacing(4)
        search_icon = QLabel("⌕")
        search_layout.addWidget(search_icon)
        self.keyword_edit = QLineEdit()
        self.keyword_edit.setPlaceholderText("搜索武器名 / 编号…")
        self.keyword_edit.setClearButtonEnabled(True)
        search_layout.addWidget(self.keyword_edit, 1)
        filters.addWidget(search_box, 1)
        self.type_combo = QComboBox()
        self.type_combo.setMinimumWidth(130)
        filters.addWidget(self.type_combo)
        layout.addLayout(filters)
        self.type_combo.addItem("全部", "全部")
        seen = set()
        for t in TYPE_ORDER:
            if any(w.get("type") == t for w in catalog.weapons.values()):
                self.type_combo.addItem(t, t)
                seen.add(t)
        for t in sorted({w.get("type") for w in catalog.weapons.values()} - seen):
            if t:
                self.type_combo.addItem(t, t)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        layout.addWidget(self.scroll, 1)
        self.info_label = QLabel("鼠标移到武器上，这里会显示它的攻击方式")
        self.info_label.setObjectName("WeaponInfo")
        self.info_label.setWordWrap(True)
        self.info_label.setMinimumHeight(52)
        layout.addWidget(self.info_label)
        bar = QFrame()
        bar.setObjectName("DialogButtonBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(0, 10, 0, 0)
        bar_layout.addStretch(1)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        bar_layout.addWidget(cancel_btn)
        layout.addWidget(bar)
        self.keyword_edit.textChanged.connect(self.rebuild)
        self.type_combo.currentIndexChanged.connect(self.rebuild)
        self.rebuild()

    def rebuild(self):
        old = self.scroll.takeWidget()
        if old is not None:
            old.deleteLater()
        inner = QWidget()
        grid = QGridLayout(inner)
        grid.setContentsMargins(2, 2, 2, 2)
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        keyword = self.keyword_edit.text().strip().lower()
        want_type = self.type_combo.currentData() or "全部"
        shown = 0
        columns = 5
        for weapon in sorted(self.catalog.weapons.values(), key=lambda w: int(w["id"])):
            if want_type != "全部" and weapon.get("type") != want_type:
                continue
            if keyword and keyword not in str(weapon.get("name", "")).lower() and keyword not in str(weapon["id"]):
                continue
            card = WeaponPickCard(weapon, self.icons)
            card.picked.connect(self.pick)
            card.hovered.connect(self.show_info)
            grid.addWidget(card, shown // columns, shown % columns, Qt.AlignCenter)
            shown += 1
        if not shown:
            hint = QLabel("没找到匹配的武器")
            hint.setObjectName("EmptyHint")
            hint.setAlignment(Qt.AlignCenter)
            grid.addWidget(hint, 0, 0, 1, columns)
        grid.setRowStretch((shown + columns - 1) // columns + 1, 1)
        self.scroll.setWidget(inner)
        self.count_label.setText("共 %d 把" % shown)

    def show_info(self, wid):
        weapon = self.catalog.weapons.get(wid) or {}
        desc = _clean_text(weapon.get("description") or "")
        self.info_label.setText("%s（%s）\n%s" % (
            weapon.get("name", ""), weapon.get("type", ""), desc or "（没有说明）"))

    def pick(self, wid):
        self.selected_weapon = int(wid)
        self.accept()


class SavePickerDialog(ThemedDialog):
    def __init__(self, parent, candidates):
        super().__init__(parent)
        self.candidates = list(candidates)
        self.result = None
        self.setWindowTitle("自动寻找存档")
        self.setModal(True)
        self.resize(1040, 500)
        self.setMinimumSize(860, 380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(10)
        title = QLabel("自动寻找存档")
        title.setObjectName("DialogTitle")
        layout.addWidget(title)
        subtitle = QLabel("在 Steam 里找到这些存档，选一个打开：")
        subtitle.setObjectName("DialogSubtitle")
        layout.addWidget(subtitle)
        self.table = QTableWidget()
        _style_table(self.table)
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["账号", "角色", "修改时间", "存档路径"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setRowCount(len(self.candidates))
        for row, item in enumerate(self.candidates):
            who = item.get("persona") or item.get("account_name") or ""
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(item["mtime"]))
            path = str(item["path"])
            values = (str(item["account"]), who or "—", stamp, path)
            for col, value in enumerate(values):
                cell = _item(value)
                cell.setToolTip("账号：%s\n角色：%s\n路径：%s" % (
                    item["account"], who or "—", path))
                self.table.setItem(row, col, cell)
        self.table.cellDoubleClicked.connect(lambda *_: self.accept())
        layout.addWidget(self.table, 1)
        bar = QFrame()
        bar.setObjectName("DialogButtonBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(0, 10, 0, 0)
        bar_layout.setSpacing(8)
        bar_layout.addStretch(1)
        cancel_btn = QPushButton("取消")
        cancel_btn.clicked.connect(self.reject)
        bar_layout.addWidget(cancel_btn)
        browse_btn = QPushButton("浏览其他文件…")
        browse_btn.clicked.connect(self.browse)
        bar_layout.addWidget(browse_btn)
        open_btn = QPushButton("打开所选")
        open_btn.setProperty("variant", "primary")
        open_btn.clicked.connect(self.accept)
        bar_layout.addWidget(open_btn)
        layout.addWidget(bar)
        if self.candidates:
            self.table.selectRow(0)

    def accept(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.candidates):
            return
        self.result = str(self.candidates[row]["path"])
        super().accept()

    def browse(self):
        path = common.get_open_file(self, "选择枪火重生存档（user_*.dat）")
        if path:
            self.result = path
            super().accept()


class BackupDialog(ThemedDialog):
    def __init__(self, parent, save_path, backups):
        super().__init__(parent)
        self.save_path = Path(save_path)
        self.backups = list(backups)
        self.result = None
        self.setWindowTitle("备份管理")
        self.setModal(True)
        self.resize(1000, 520)
        self.setMinimumSize(780, 380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(8)
        title = QLabel("备份管理")
        title.setObjectName("DialogTitle")
        layout.addWidget(title)
        path_label = ElidedLabel(self, mode=Qt.ElideMiddle)
        path_label.setFullText("当前存档：%s" % self.save_path)
        path_label.setProperty("small", True)
        path_label.setProperty("muted", True)
        layout.addWidget(path_label)
        note = QLabel("恢复前会先把当前文件再备份一份。")
        note.setObjectName("DialogSubtitle")
        layout.addWidget(note)
        self.table = QTableWidget()
        _style_table(self.table)
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["修改时间", "大小", "备份文件"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        rows = []
        for backup in self.backups:
            try:
                stat = backup.stat()
            except OSError:
                continue
            rows.append((backup, stat))
        self._rows = rows
        self.table.setRowCount(len(rows))
        for row, (backup, stat) in enumerate(rows):
            values = (
                time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stat.st_mtime)),
                common_human_size(stat.st_size),
                backup.name,
            )
            for col, value in enumerate(values):
                cell = _item(value)
                cell.setToolTip(str(backup))
                self.table.setItem(row, col, cell)
        self.table.cellDoubleClicked.connect(lambda *_: self.accept())
        layout.addWidget(self.table, 1)
        bar = QFrame()
        bar.setObjectName("DialogButtonBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(0, 10, 0, 0)
        bar_layout.setSpacing(8)
        bar_layout.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.reject)
        bar_layout.addWidget(close_btn)
        folder_btn = QPushButton("打开备份文件夹")
        folder_btn.clicked.connect(lambda: common.open_folder(self, self.save_path.parent))
        bar_layout.addWidget(folder_btn)
        restore_btn = QPushButton("恢复所选")
        restore_btn.setProperty("variant", "primary")
        restore_btn.clicked.connect(self.accept)
        bar_layout.addWidget(restore_btn)
        layout.addWidget(bar)
        if rows:
            self.table.selectRow(0)

    def accept(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self._rows):
            return
        self.result = self._rows[row][0]
        super().accept()


def common_human_size(size):
    if size >= 1024 * 1024:
        return "%.1f MB" % (size / 1024.0 / 1024.0)
    if size >= 1024:
        return "%.0f KB" % (size / 1024.0)
    return "%d B" % size


class PresetDialog(ThemedDialog):
    """配置预设列表（非模态，可以一边换槽位）。"""

    def __init__(self, app, presets_path, catalog):
        super().__init__(app)
        self.app = app
        self.presets_path = Path(presets_path)
        self.catalog = catalog
        self.presets = []
        self.setWindowTitle("配置预设")
        self.setModal(False)
        self.resize(940, 520)
        self.setMinimumSize(720, 380)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 16)
        layout.setSpacing(9)
        title = QLabel("配置预设")
        title.setObjectName("DialogTitle")
        layout.addWidget(title)
        subtitle = QLabel("预设 = 武器 + 词条 + 前缀（以槽里已应用的配置为准）")
        subtitle.setObjectName("DialogSubtitle")
        layout.addWidget(subtitle)
        path_label = ElidedLabel(self, mode=Qt.ElideMiddle)
        path_label.setFullText("保存位置：%s" % self.presets_path)
        path_label.setProperty("tiny", True)
        layout.addWidget(path_label)
        self.table = QTableWidget()
        _style_table(self.table)
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["预设名", "武器", "词条", "前缀"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.table.setColumnWidth(0, 260)
        self.table.setColumnWidth(1, 180)
        self.table.cellDoubleClicked.connect(lambda *_: self.app.apply_selected_preset(self))
        layout.addWidget(self.table, 1)
        bar = QFrame()
        bar.setObjectName("DialogButtonBar")
        bar_layout = QHBoxLayout(bar)
        bar_layout.setContentsMargins(0, 10, 0, 0)
        bar_layout.setSpacing(8)
        save_btn = QPushButton("保存当前槽为预设…")
        save_btn.clicked.connect(lambda: self.app.save_preset_from_current(self))
        bar_layout.addWidget(save_btn)
        apply_btn = QPushButton("应用到当前槽")
        apply_btn.setProperty("variant", "accent")
        apply_btn.clicked.connect(lambda: self.app.apply_selected_preset(self))
        bar_layout.addWidget(apply_btn)
        delete_btn = QPushButton("删除所选")
        delete_btn.clicked.connect(lambda: self.app.delete_selected_preset(self))
        bar_layout.addWidget(delete_btn)
        refresh_btn = QPushButton("刷新")
        refresh_btn.clicked.connect(self.reload)
        bar_layout.addWidget(refresh_btn)
        bar_layout.addStretch(1)
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        bar_layout.addWidget(close_btn)
        layout.addWidget(bar)
        self.reload()

    def reload(self):
        try:
            self.presets = load_presets(self.presets_path, self.catalog)
        except SaveError as error:
            common.error(self, "预设读不了", str(error))
            self.presets = []
        self.table.setRowCount(0)
        self.table.setRowCount(len(self.presets))
        for row, preset in enumerate(self.presets):
            wid = preset.get("weapon")
            ins = preset.get("inscriptions") or []
            pid = preset.get("prefix_id")
            value = preset.get("prefix_value")
            info = self.catalog.prefixes.get(pid) or {}
            if not pid:
                prefix_text = "无前缀"
            elif not info:
                prefix_text = "未知前缀 #%s" % pid
            else:
                prefix_text = info.get("name", "前缀")
                if value is not None:
                    prefix_text += "=%g%s" % (value, info.get("unit", ""))
            values = (
                preset.get("name", "未命名"),
                self.catalog.weapon_name(wid),
                "%d 条" % len(ins),
                prefix_text,
            )
            for col, value_text in enumerate(values):
                self.table.setItem(row, col, _item(value_text))

    def selected_index(self):
        row = self.table.currentRow()
        return row if row >= 0 else None
