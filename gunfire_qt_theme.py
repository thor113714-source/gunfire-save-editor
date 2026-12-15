# -*- coding: utf-8 -*-
# 阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214） · 仅供学习交流，禁止售卖及变相收费。分享请保留署名和使用声明。详见使用声明.txt。
"""昼夜主题：枪火重生存档编辑器 · PySide6 界面用色与样式表"""
from __future__ import annotations

import re

# ---------------------------------------------------------------- 调色板
BG = "#0B1118"
BG_DEEP = "#080D13"
SURFACE = "#121A24"
SURFACE_2 = "#17212D"
SURFACE_3 = "#1D2936"
SURFACE_HOVER = "#223040"
BORDER = "#2A3645"
BORDER_SOFT = "#202B37"
BORDER_GOLD = "#7F6A45"
GOLD = "#D9B36C"
GOLD_BRIGHT = "#F2D28A"
GOLD_DIM = "#A98F5C"
TEXT = "#F2EEE5"
TEXT_SOFT = "#D3D9E1"
TEXT_MUTED = "#9AA7B8"
TEXT_DIM = "#6E7B8C"
GREEN = "#71D8A5"
AMBER = "#F1B96C"
RED = "#F08282"
BLUE = "#7FC8F2"

QUALITY_COLORS = {
    "双子": "#FF8CCB",
    "橙色": "#FFB15C",
    "紫色": "#C6A7FF",
    "蓝色": "#76C8FF",
    "绿色": "#83E3AB",
    "其它": "#BAC4D2",
}
QUALITY_ORDER = ["双子", "橙色", "蓝色", "绿色", "紫色", "其它"]
TYPE_ORDER = ["手枪", "冲锋枪", "步枪", "霰弹枪", "狙击枪", "喷射器", "发射器", "近战", "弓箭", "秘器/法杖"]


STYLESHEET = """
/* ---------- 全局 ---------- */
QWidget {
    color: #F2EEE5;
    font-family: "Microsoft YaHei UI";
    font-size: 10pt;
    outline: 0;
}
QMainWindow, QDialog {
    background-color: #0B1118;
}
QWidget#Root {
    background: qlineargradient(x1:0, y1:0, x2:0.9, y2:1,
                                stop:0 #0C121A, stop:0.55 #0D141D, stop:1 #111A24);
}
QLabel {
    background: transparent;
}
QLabel[muted="true"] { color: #9AA7B8; }
QLabel[small="true"] { font-size: 9pt; }
QLabel[tiny="true"] { font-size: 8pt; color: #7B8898; }

/* ---------- 菜单 ---------- */
QMenuBar {
    background-color: #0A1017;
    color: #CDD5DF;
    border-bottom: 1px solid #202B37;
    padding: 2px 8px;
}
QMenuBar::item {
    background: transparent;
    padding: 5px 11px;
    border-radius: 6px;
}
QMenuBar::item:selected {
    background: #182331;
    color: #F2D28A;
}
QMenu {
    background-color: #131C26;
    color: #ECE6DA;
    border: 1px solid #2C3948;
    padding: 6px;
}
QMenu::item {
    padding: 7px 30px 7px 14px;
    border-radius: 6px;
}
QMenu::item:selected {
    background: #223142;
    color: #F2D28A;
}
QMenu::item:disabled {
    color: #5D6A7A;
}
QMenu::separator {
    height: 1px;
    background: #26333F;
    margin: 6px 8px;
}

/* ---------- 顶栏 ---------- */
QFrame#Header {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                                stop:0 #0E1620, stop:0.55 #111B26, stop:1 #16212E);
    border-bottom: 1px solid #273443;
}
QLabel#BrandGlyph {
    color: #D9B36C;
    font-size: 20pt;
    font-weight: 700;
}
QLabel#BrandTitle {
    color: #F3E7CE;
    font-size: 20pt;
    font-weight: 700;
}
QLabel#BrandSub {
    color: #A89162;
    font-size: 8pt;
}
QLabel#StatusChip {
    border-radius: 12px;
    padding: 5px 12px;
    font-size: 9pt;
    font-weight: 600;
    border: 1px solid #2B3948;
    background: #121B25;
    color: #AEBACA;
}
QLabel#StatusChip[state="saved"] {
    color: #86E0B4;
    border-color: #2E5948;
    background: #10231D;
}
QLabel#StatusChip[state="dirty"] {
    color: #F5C477;
    border-color: #6D5633;
    background: #241D12;
}
QLabel#StatusChip[state="pending"] {
    color: #9CD7F7;
    border-color: #31566D;
    background: #10202A;
}
QLabel#StatusChip[state="empty"] {
    color: #7D8A9B;
    border-color: #25313E;
    background: #101822;
}
QFrame#CashPanel {
    background-color: #101923;
    border: 1px solid #2A3746;
    border-radius: 10px;
}
QFrame#CashPanel QLabel {
    color: #D8C08C;
    font-weight: 600;
}
QLineEdit#CashEdit {
    background: #0A1017;
    border: 1px solid #2E3C4C;
    border-radius: 7px;
    padding: 5px 9px;
    font-size: 11pt;
    font-weight: 600;
    color: #F6E9CC;
    selection-background-color: #40566D;
}
QLineEdit#CashEdit:focus { border-color: #D9B36C; }
QLineEdit#CashEdit[pending="true"] {
    border-color: #F1B96C;
    background: #17150E;
    color: #FFE2A8;
}

/* ---------- 路径与信息条 ---------- */
QFrame#PathBox {
    background: #0C141D;
    border: 1px solid #263341;
    border-radius: 8px;
}
QLabel#PathCaption {
    color: #8C7A55;
    font-size: 9pt;
}
QLabel#PathLabel {
    color: #D8DFE7;
    font-size: 10pt;
}
QLabel#PathLabel[empty="true"] { color: #738091; }
QFrame#InfoStrip {
    background: #0B121A;
    border-bottom: 1px solid #1E2936;
}
QFrame#InfoPill {
    background: #101923;
    border: 1px solid #212D3B;
    border-radius: 8px;
}
QFrame#InfoPill QLabel { color: #95A3B4; font-size: 9pt; }
QFrame#InfoPill QLabel[value="true"] { color: #E8E0D1; font-weight: 600; }

/* ---------- 卡片与标题 ---------- */
QFrame#Card {
    background-color: #121B25;
    border: 1px solid #263341;
    border-radius: 14px;
}
QFrame#HeroCard {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #17222F, stop:1 #111A24);
    border: 1px solid #2A3848;
    border-radius: 14px;
}
QFrame#WeaponIconBox {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #0D151E, stop:1 #1A2634);
    border: 1px solid #354456;
    border-radius: 12px;
}
QLabel#SectionTitle {
    color: #EFD08A;
    font-size: 12pt;
    font-weight: 700;
}
QLabel#SectionGlyph {
    color: #D9B36C;
    font-size: 11pt;
    font-weight: 700;
}
QLabel#CountBadge {
    color: #C4AC78;
    font-size: 9pt;
    font-weight: 600;
}
QLabel#WeaponTitle {
    color: #FFF4DE;
    font-size: 18pt;
    font-weight: 700;
}
QLabel#WeaponSub {
    color: #A9B5C4;
    font-size: 9pt;
}
QLabel#WeaponDesc {
    color: #BDC7D3;
    font-size: 9pt;
}
QLabel#RangeLabel {
    color: #8997A8;
    font-size: 8pt;
}
QFrame#InsRow {
    background: #0D151E;
    border: 1px solid #243140;
    border-radius: 8px;
}
QFrame#InsRow QLabel { background: transparent; }
QLabel#InsEmpty {
    color: #7E8C9C;
    font-size: 10pt;
    padding: 6px 2px;
}
QLabel#AddHint {
    color: #8997A8;
    font-size: 9pt;
}
QLabel#CandNotice {
    background: #241D12;
    border: 1px solid #6D5633;
    border-left: 2px solid #D9B36C;
    border-radius: 6px;
    padding: 6px 10px;
    color: #F5C477;
    font-size: 9pt;
    font-weight: 600;
}
QLabel#EmptyHint {
    color: #7E8C9C;
    font-size: 10pt;
}

/* ---------- 宝库槽位卡 ---------- */
QFrame#SlotCard {
    background-color: #111923;
    border: 1px solid #273444;
    border-radius: 12px;
}
/* 空槽规则必须在 hover/selected 之前，否则会盖掉选中金边。 */
QFrame#SlotCard[empty="true"] {
    background-color: #0E151D;
    border-color: #1D2732;
}
QFrame#SlotCard[hover="true"] {
    background-color: #182431;
    border-color: #5E5138;
}
QFrame#SlotCard[selected="true"] {
    background: qlineargradient(x1:0, y1:0, x2:0.8, y2:1,
                                stop:0 #1F2D3B, stop:1 #182431);
    border: 2px solid #E1BC78;
}
QFrame#SlotCard QLabel { background: transparent; }
QLabel#SlotIndex {
    color: #8E7B58;
    font-size: 8pt;
    font-weight: 700;
}
QFrame#SlotCard[selected="true"] QLabel#SlotIndex { color: #F0CF8B; }
QLabel#SlotName {
    color: #E9E3D7;
    font-size: 9pt;
    font-weight: 600;
}
QLabel#SlotPrefix {
    color: #C6A76D;
    font-size: 8pt;
}
QFrame#SlotCard[empty="true"] QLabel#SlotName { color: #647181; }
QFrame#SlotCard[empty="true"] QLabel#SlotPrefix { color: #3F4A57; }
/* ---------- 按钮 ---------- */
QPushButton {
    background-color: #18232F;
    color: #E6E0D4;
    border: 1px solid #2B3848;
    border-radius: 8px;
    padding: 6px 14px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #202E3D;
    border-color: #4B5C6F;
    color: #FFF6E6;
}
QPushButton:pressed { background-color: #141E29; }
QPushButton:disabled {
    background-color: #10171F;
    border-color: #1E2833;
    color: #596575;
}
QPushButton[variant="primary"] {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #E9C681, stop:1 #C99D56);
    color: #19130A;
    border: 1px solid #F3DDA6;
    font-weight: 700;
}
QPushButton[variant="primary"]:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:1,
                                stop:0 #F6D999, stop:1 #D8AA5F);
    color: #14100A;
}
QPushButton[variant="primary"]:pressed { background: #C49750; }
QPushButton[variant="accent"] {
    background-color: #161F1D;
    color: #F0D08A;
    border: 1px solid #806B45;
}
QPushButton[variant="accent"]:hover {
    background-color: #222D27;
    border-color: #E2BD78;
    color: #FFF1CC;
}
QPushButton[variant="ghost"] {
    background: transparent;
    border-color: transparent;
    color: #AEBACA;
    padding: 5px 9px;
}
QPushButton[variant="ghost"]:hover {
    background: #182331;
    border-color: #2A3848;
    color: #F0D08A;
}
QPushButton[variant="danger"] {
    color: #F0ADAD;
    border-color: #513236;
    background: #211619;
}
QPushButton[variant="danger"]:hover {
    background: #322023;
    border-color: #AD6167;
    color: #FFD5D5;
}
QPushButton[chip="true"] {
    background: transparent;
    border: 1px solid #2B3847;
    border-radius: 13px;
    padding: 3px 10px;
    color: #96A4B5;
    font-size: 9pt;
}
QPushButton[chip="true"]:hover {
    border-color: #6B5A3C;
    color: #E4CD98;
}
QPushButton[chip="true"]:checked {
    background: #2C2416;
    border-color: #C9A563;
    color: #F2D28A;
}
QPushButton[tab="true"] {
    background: transparent;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    padding: 6px 10px;
    color: #8D9AAA;
}
QPushButton[tab="true"]:checked {
    color: #F2D28A;
    border-bottom-color: #D9B36C;
}

/* ---------- 输入控件 ---------- */
QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox {
    background-color: #0A1017;
    border: 1px solid #2B3847;
    border-radius: 7px;
    padding: 5px 8px;
    color: #F0ECE4;
    selection-background-color: #40566D;
    selection-color: #FFF7E9;
}
QLineEdit:focus, QComboBox:focus, QDoubleSpinBox:focus, QSpinBox:focus {
    border-color: #D9B36C;
}
QLineEdit:disabled, QComboBox:disabled, QDoubleSpinBox:disabled, QSpinBox:disabled {
    color: #5E6B7B;
    background-color: #0D141B;
    border-color: #1D2833;
}
QComboBox { padding-right: 24px; }
QComboBox::drop-down {
    border: none;
    width: 22px;
}
QComboBox::down-arrow {
    image: url("__UI_CHEVRON__");
    width: 12px;
    height: 12px;
}
QComboBox QAbstractItemView {
    background-color: #131C26;
    color: #ECE6DA;
    border: 1px solid #2C3948;
    selection-background-color: #253547;
    selection-color: #F2D28A;
    outline: 0;
}
QLineEdit[placeholder="true"], QLineEdit#SearchEdit {
    color: #DCE3EB;
}
/* ---------- 列表 / 树 / 表格 ---------- */
QTreeWidget, QListWidget, QTableWidget, QTableView {
    background-color: #0D151E;
    alternate-background-color: #101923;
    border: 1px solid #24313F;
    border-radius: 10px;
    color: #DFE5EC;
    gridline-color: #1D2834;
    selection-background-color: #26394D;
    selection-color: #FFF3DA;
}
QTreeWidget::item {
    padding: 5px 4px;
    border: none;
}
QTreeWidget::item:hover { background-color: #172433; }
QTreeWidget::item:selected { background-color: #243649; color: #FFF3DA; }
QHeaderView::section {
    background-color: #111A24;
    color: #A7B4C4;
    border: none;
    border-bottom: 1px solid #263341;
    padding: 7px 8px;
    font-weight: 600;
}
QTableWidget {
    gridline-color: #1C2734;
}
QTableWidget::item { padding: 5px 6px; }
QTableWidget::item:selected { background-color: #243649; color: #FFF3DA; }
QTableCornerButton::section { background-color: #111A24; border: none; }

QTextBrowser#ReviewText {
    background-color: #0D151E;
    border: 1px solid #24313F;
    border-radius: 10px;
    padding: 10px;
    color: #DCE3EA;
}
QPlainTextEdit#ReviewText {
    background-color: #0D151E;
    border: 1px solid #24313F;
    border-radius: 10px;
    padding: 10px;
    color: #DCE3EA;
    selection-background-color: #40566D;
}

/* ---------- 滚动条 ---------- */
QScrollBar:vertical {
    background: transparent;
    width: 10px;
    margin: 2px 1px 2px 1px;
}
QScrollBar::handle:vertical {
    background: #2C3A4B;
    border-radius: 4px;
    min-height: 28px;
}
QScrollBar::handle:vertical:hover { background: #927A4E; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal {
    background: transparent;
    height: 10px;
    margin: 1px 2px 1px 2px;
}
QScrollBar::handle:horizontal {
    background: #2C3A4B;
    border-radius: 4px;
    min-width: 28px;
}
QScrollBar::handle:horizontal:hover { background: #927A4E; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }

/* ---------- 分割条 / 滚动区 ---------- */
QSplitter::handle { background: transparent; }
QSplitter::handle:hover { background: #2A3745; }
QScrollArea { background: transparent; border: none; }
QScrollArea > QWidget > QWidget { background: transparent; }
QFrame#Footer {
    background-color: #0B121A;
    border-top: 1px solid #24303D;
}
QLabel#StatusText {
    color: #A5B1BF;
    font-size: 9pt;
}
QToolTip {
    background-color: #1B2633;
    color: #F2EEE5;
    border: 1px solid #8A7247;
    padding: 6px 8px;
    font-family: "Microsoft YaHei UI";
    font-size: 9pt;
}

/* ---------- 对话框 ---------- */
QDialog#DialogRoot {
    background-color: #0E151E;
}
QLabel#DialogTitle {
    color: #F3E5C8;
    font-size: 16pt;
    font-weight: 700;
}
QLabel#DialogSubtitle {
    color: #98A6B6;
    font-size: 9pt;
}
QLabel#DialogNote {
    background: #131D27;
    border: 1px solid #293745;
    border-left: 2px solid #B39258;
    border-radius: 7px;
    padding: 8px 10px;
    color: #D3C7AD;
    font-size: 9pt;
}
QFrame#DialogButtonBar {
    background: transparent;
    border-top: 1px solid #202C39;
}
QLabel#WeaponInfo {
    background: #0D151E;
    border: 1px solid #24313F;
    border-radius: 8px;
    padding: 8px 10px;
    color: #BFCAD6;
    font-size: 9pt;
}
QFrame#WeaponPickCard {
    background-color: #111923;
    border: 1px solid #253241;
    border-radius: 10px;
}
QFrame#WeaponPickCard:hover {
    background-color: #182532;
    border-color: #C9A563;
}
QFrame#WeaponPickCard QLabel { background: transparent; }
QMessageBox { background-color: #111A24; }
QMessageBox QLabel { color: #E9E4DA; font-size: 10pt; }
QMessageBox QPushButton { min-width: 82px; }
QInputDialog { background-color: #111A24; }
"""


# 将现有深夜色按用途映射到白天色，QSS 和富文本共用。
_DAY_GROUPS = {
    "#F1F4F8": "080D13 0B1118 0B121A 0C121A 0D141D 0E151D 0E151E 0E1620 10171F 101822 111923 182331",
    "#FFFFFF": "0A1017 0C141D 0D141B 0D151E 111A24 121A24 121B25 131C26 131D27 18232F 1B2633 1D2833",
    "#F7F9FC": "101923 111B26 16212E 17212D 17222F 172433 182431 182532 1A2634 1C2734 1D2732 1D2834 1D2936",
    "#E7EEF7": "10202A 141E29 1E2936 1F2D3B 202E3D 212D3B 223040 223142 243649 253547 26394D",
    "#DCE4ED": "1E2833 202B37 202C39 24303D 24313F 243140 25313E 253241 26333F 263341",
    "#C4D0DD": "273443 273444 293745 2A3645 2A3745 2A3746 2A3848 2B3847 2B3848 2B3948 2C3948 2C3A4B 2E3C4C",
    "#8296AC": "31566D 354456 3F4A57 4B5C6F",
    "#C9E2FF": "40566D 3A4E63",
    "#FFF4DA": "161F1D 17150E 241D12 2C2416",
    "#FFE7B3": "222D27",
    "#A37122": "5E5138 6B5A3C 6D5633 7F6A45 806B45 8A7247 8C7A55 8E7B58 927A4E A89162 B39258 C6A76D C9A563",
    "#835209": "A98F5C C4AC78 D3C7AD D8C08C D9B36C E1BC78 E2BD78 E4CD98 EFD08A F0CF8B F0D08A F1B96C F2D28A F3E5C8 F3E7CE F5C477 F6E9CC FFE2A8 FFF1CC",
    "#FFECEE": "211619 322023",
    "#D39397": "513236 AD6167",
    "#AF303F": "F08282 F0ADAD FFD5D5",
    "#E5F6EF": "10231D",
    "#639E86": "2E5948",
    "#096746": "71D8A5 86E0B4",
    "#12649E": "7FC8F2 9CD7F7",
    "#748296": "596575 5D6A7A 5E6B7B 647181",
    "#56667B": "6E7B8C 738091 758292 7B8898 7D8A9B 7E8C9C 8997A8 8A97A8 8D9AAA 95A3B4 96A4B5 98A6B6 9AA7B8 A5B1BF A7B4C4 A9B5C4 AEBACA BAC4D2",
    "#33445B": "BDC7D3 BFCAD6 C6D0DB CDD5DF D3D9E1 D8DFE7 DCE3EA DCE3EB DFE5EC",
    "#192A40": "E6E0D4 E8E0D1 E9E3D7 E9E4DA ECE6DA EFE7D8 F0ECE4 F2EEE5 FFF3DA FFF4DE FFF6E6 FFF7E8 FFF7E9",
    "#B51C70": "FF8CCB",
    "#AC4C00": "FFB15C",
    "#7036AD": "C6A7FF",
    "#0866AD": "76C8FF",
    "#08734D": "83E3AB",
}
DAY_COLORS = {"#" + dark: light for light, group in _DAY_GROUPS.items() for dark in group.split()}
DAY_STYLESHEET = re.sub(r"#[0-9A-F]{6}", lambda m: DAY_COLORS.get(m[0], m[0]), STYLESHEET)
