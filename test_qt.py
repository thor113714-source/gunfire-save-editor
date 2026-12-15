# 阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214） · 仅供学习交流，禁止售卖及变相收费。分享请保留署名和使用声明。详见使用声明.txt。
"""阿绮 × 小满 · 编辑器界面测试。仅使用临时合成存档。"""
from __future__ import annotations

import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog

import gunfire_core as gc
import gunfire_qt as q
import gunfire_qt_common as common
from gunfire_qt_dialogs import (
    BackupDialog, ChangeReviewDialog, PresetDialog, SavePickerDialog,
    WeaponPickerDialog,
)


# 当前目录里 slot 1 / slot 2 的已知合法配置；合成测试档用它们。
SIX_A = [4820, 4849, 4889, 4821, 4827, 4839]
SIX_B = [4820, 13084, 4839, 13081, 4866, 4967]

APP = None
CATALOG = None


def get_app():
    global APP
    if APP is None:
        APP = common.create_application(sys.argv)
    return APP


def get_catalog():
    global CATALOG
    if CATALOG is None:
        CATALOG = gc.Catalog(SRC / "catalog.json")
    return CATALOG


def flush(ms=25):
    QApplication.processEvents()
    if ms:
        QTest.qWait(ms)
    QApplication.processEvents()


def make_fixture(path: Path) -> Path:
    """两把满配置武器 + 14 个空槽的合成档。"""
    cat = get_catalog()
    data = {
        "基础": {"Name": "测试角色", "BirAccount": 123456789},
        "活动": {"Cash": 25000, "Grade": 77, "OnlineTime": 7200},
    }
    path.write_bytes(gc.encode_save(data))
    doc = gc.SaveDoc.load(path, cat)
    doc.apply(1, 1209, SIX_A, 13805, 1.1936)
    doc.apply(2, 1701, SIX_B, 13801, 44.61)
    doc.save_to(path)
    return path


def new_window(tmp: Path, show=False):
    win = q.EditorWindow()
    win.preset_path = tmp / "presets.json"
    if show:
        win.show()
        win.raise_()
        win.activateWindow()
        flush(80)
    return win


def load_window(win, path):
    assert win._load_save_file(path)
    flush(40)


def close_window(win, fake):
    if win._has_unsaved():
        fake.answers = [True]
    win.close()
    flush(30)
    fake.answers = []


def widget_inside(win, widget):
    pos = widget.mapTo(win, QPoint(0, 0))
    return (pos.x() >= 0 and pos.y() >= 0
            and pos.x() + widget.width() <= win.width()
            and pos.y() + widget.height() <= win.height())


class FakeCommon:
    def __init__(self):
        self.calls = []
        self.answers = []
        self.texts = []
        self.open_paths = []
        self.save_paths = []
        self._orig = {}

    def reset(self):
        self.calls = []
        self.answers = []
        self.texts = []
        self.open_paths = []
        self.save_paths = []

    def ask_yesno(self, parent, title, text, default_no=True, yes_text="确定", no_text="取消"):
        self.calls.append(("yesno", title, text))
        if not self.answers:
            raise AssertionError("意外的 ask_yesno：%s\n%s" % (title, text))
        return self.answers.pop(0)

    def info(self, parent, title, text):
        self.calls.append(("info", title, text))

    def error(self, parent, title, text):
        self.calls.append(("error", title, text))

    def ask_text(self, parent, title, prompt, text=""):
        self.calls.append(("text", title, prompt))
        return self.texts.pop(0) if self.texts else None

    def get_open_file(self, parent, title, initial_dir=""):
        self.calls.append(("open", title, initial_dir))
        return self.open_paths.pop(0) if self.open_paths else None

    def get_save_file(self, parent, title, initial_dir="", initial_name=""):
        self.calls.append(("save", title, initial_dir, initial_name))
        return self.save_paths.pop(0) if self.save_paths else None

    def open_folder(self, parent, path):
        self.calls.append(("folder", str(path)))

    def install(self):
        for name in ("ask_yesno", "info", "error", "ask_text",
                     "get_open_file", "get_save_file", "open_folder"):
            self._orig[name] = getattr(common, name)
            setattr(common, name, getattr(self, name))

    def restore(self):
        for name, fn in self._orig.items():
            setattr(common, name, fn)
        self._orig = {}

    def titles(self):
        return [c[1] for c in self.calls if c[0] in ("yesno", "info", "error", "text")]


# ---------------------------------------------------------------- tests
def test_empty_window(fake):
    with tempfile.TemporaryDirectory() as td:
        win = new_window(Path(td))
        assert len(win.slot_cards) == 16
        assert win.slot_count_label.text() == "已用 0 / 16"
        assert win.path_label.fullText() == "（还没有打开存档）"
        assert win.status_chip.text() == "未打开存档"
        assert win.open_btn.isEnabled()
        assert not win.cash_edit.isEnabled()
        assert not win.clear_slot_btn.isEnabled()
        assert not win.save_btn.isEnabled()
        assert not win.undo_btn.isEnabled()
        assert win.diff_btn.isEnabled() is False
        assert win._delete_buttons == {}
        assert win.add_notice.isHidden()
        assert all(widgets["frame"].isHidden() for widgets in win.add_widgets.values())
        close_window(win, fake)


def test_window_metrics_fit_small_screens(fake):
    for geo_w, geo_h in ((1707, 928), (1366, 728), (1280, 680), (1024, 728), (1000, 600)):
        min_w, min_h, width, height = q._window_metrics(geo_w, geo_h, 982, 364)
        assert min_w >= 982 and min_h >= 364
        assert min_w <= geo_w - 16
        assert min_h <= geo_h - 30
        assert width <= geo_w - 16
        assert height <= geo_h - 30
        assert min_h <= height <= 980


def test_empty_slot_selected_style(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp, show=True)
        load_window(win, fixture)
        win.select_slot(3)
        flush(80)
        card = win.slot_cards[3]
        assert win.current_slot == 3
        assert card.property("selected") == "true"
        assert card.property("empty") == "true"
        img = card.grab().toImage()
        gold = img.pixelColor(img.width() // 2, 1)
        assert gold.red() > 180 and gold.green() > 140 and gold.blue() < 180, gold.getRgb()
        other = win.slot_cards[4].grab().toImage()
        dark = other.pixelColor(other.width() // 2, 1)
        assert dark.red() < 120, dark.getRgb()
        close_window(win, fake)


def test_open_save_populates_ui(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        fake.open_paths = [str(fixture)]
        win.open_save()
        flush(60)
        assert win.doc is not None
        assert win.doc.cash == 25000
        assert win.doc.slots() == [1, 2]
        assert win.current_slot == 1
        assert win.path_label.fullText() == str(fixture)
        assert win.slot_count_label.text() == "已用 2 / 16"
        assert win.info_values["name"].text() == "测试角色"
        assert win.info_values["account"].text() == "123456789"
        assert win.info_values["grade"].text() == "77"
        assert win.info_values["time"].text() == "2.0 小时"
        assert win.info_values["vault"].text() == "2 / 16"
        assert win.slot_cards[1].property("selected") == "true"
        assert win.slot_cards[3].property("selected") == "false"
        assert win.cur_count_label.text() == "已装备 6 / 6"
        assert len(win._delete_buttons) == 6
        assert all(not btn.isHidden() for btn in win._delete_buttons.values())
        assert not win.add_notice.isHidden()
        assert "已装备 6 / 6" in win.add_notice.text()
        assert not win.add_widgets["双子"]["frame"].isHidden()
        assert not win.add_widgets["双子"]["button"].isEnabled()
        assert win.status_chip.text() == "● 已保存"
        assert win.undo_btn.isEnabled() is False
        assert win.save_btn.isEnabled()
        assert win.change_weapon_btn.isEnabled()
        close_window(win, fake)


def test_cash_pending_apply_undo_redo(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        flush(20)
        assert win._cash_input_dirty()
        assert win.cash_edit.property("pending") == "true"
        assert win.status_chip.text() == "● 待应用"
        win.apply_cash()
        flush(20)
        assert win.doc.cash == 25250
        assert win._dirty
        assert win.cash_edit.property("pending") == "false"
        assert win.status_chip.text() == "● 未保存（1 项）"
        assert win.undo_btn.isEnabled() and win.act_undo.isEnabled()
        assert "精魄：25000 → 25250" in win.describe_changes()
        win.undo()
        flush(20)
        assert win.doc.cash == 25000
        assert not win._dirty
        assert win.status_chip.text() == "● 已保存"
        assert win.undo_btn.isEnabled() is False
        assert win.redo_btn.isEnabled()
        win.redo()
        flush(20)
        assert win.doc.cash == 25250
        assert win._dirty
        close_window(win, fake)


def test_immediate_add_delete_and_limits(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        cat = win.catalog
        initial = list(win.doc.inscriptions_of(1))
        assert len(initial) == 6
        assert not win.add_notice.isHidden()
        assert "已装备 6 / 6" in win.add_notice.text()
        assert all(not widgets["button"].isEnabled()
                   for widgets in win.add_widgets.values() if not widgets["frame"].isHidden())
        assert len(win._delete_buttons) == 6
        # 删掉最后一条（操作立即写进当前槽，不等“应用”）
        removed = initial[-1]
        quality = cat.inscriptions[removed]["quality"]
        win._delete_buttons[removed].click()
        flush(40)
        assert win.doc.inscriptions_of(1) == initial[:-1]
        assert win._dirty
        assert win.status_chip.text().startswith("● 未保存")
        assert len(win._delete_buttons) == 5
        assert not win._delete_buttons.get(removed)
        group = win.add_widgets[quality]
        assert group["button"].isEnabled()
        idx = group["combo"].findData(removed)
        assert idx >= 0, "被删除的词条应重新出现在对应品质的添加下拉里"
        group["combo"].setCurrentIndex(idx)
        group["button"].click()
        flush(40)
        assert win.doc.inscriptions_of(1) == initial
        assert not win._dirty
        assert win.status_chip.text() == "● 已保存"
        assert len(win._delete_buttons) == 6
        # 撤销/重做在立即模式下仍然可用
        win.undo()
        flush(40)
        assert win.doc.inscriptions_of(1) == initial[:-1]
        assert win._dirty
        win.undo()
        flush(40)
        assert win.doc.inscriptions_of(1) == initial
        assert not win._dirty
        close_window(win, fake)


def test_immediate_edits_persist_across_slots(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        initial = list(win.doc.inscriptions_of(1))
        removed = initial[-1]
        win._delete_buttons[removed].click()
        flush(30)
        assert win.doc.inscriptions_of(1) == initial[:-1]
        win.select_slot(2)
        flush(30)
        assert win.current_slot == 2
        win.select_slot(1)
        flush(30)
        assert win.current_slot == 1
        assert win.doc.inscriptions_of(1) == initial[:-1]
        assert len(win._delete_buttons) == 5
        assert win.status_chip.text().startswith("● 未保存")
        close_window(win, fake)


def test_slot_actions_duplicate_clear_reset(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        win.duplicate_slot()
        flush(30)
        assert win.doc.weapon_id(3) == 1209
        assert win.doc.inscriptions_of(3) == SIX_A
        win.select_slot(3)
        flush(20)
        fake.answers = [True]
        win.clear_slot()
        flush(30)
        assert win.doc.weapon_id(3) is None
        win.undo()
        flush(30)
        assert win.doc.weapon_id(3) == 1209
        assert win.doc.inscriptions_of(3) == SIX_A
        win.select_slot(1)
        flush(20)
        fake.answers = [True]
        win.reset_slot_config()
        flush(30)
        assert win.doc.weapon_id(1) == 1209
        assert win.doc.inscriptions_of(1) == []
        assert win.doc.prefix_of(1) == (None, None)
        win.undo()
        flush(30)
        assert win.doc.inscriptions_of(1) == SIX_A
        assert win.doc.prefix_of(1) == (13805, 1.1936)
        close_window(win, fake)


def test_prefix_applies_immediately_and_undo(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        target = None
        for i in range(win.prefix_combo.count()):
            if "猛攻" in win.prefix_combo.itemText(i):
                target = i
                break
        assert target is not None
        win.prefix_combo.setCurrentIndex(target)
        flush(40)
        assert win.doc.prefix_of(1) == (13801, 45.0)
        assert win._dirty
        assert win.status_chip.text().startswith("● 未保存")
        assert "前缀" in win._status_text
        assert abs(win.prefix_spin.value() - 45.0) < 1e-6
        win.prefix_spin.setValue(40.0)
        win.prefix_spin.editingFinished.emit()
        flush(40)
        assert win.doc.prefix_of(1) == (13801, 40.0)
        assert win._dirty
        win.undo()
        flush(40)
        assert win.doc.prefix_of(1) == (13801, 45.0)
        assert win._dirty
        win.undo()
        flush(40)
        assert win.doc.prefix_of(1) == (13805, 1.1936)
        assert not win._dirty
        assert win.prefix_combo.currentText().startswith("暴击")
        close_window(win, fake)


def test_out_of_range_prefix_survives_other_edits(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        doc = gc.SaveDoc.load(fixture, get_catalog())
        doc.vault[1]["Com"]["Enhance"]["EH"][13805]["CrazyEff"] = (0, 12001)
        doc.save_to(fixture)
        win = new_window(tmp)
        load_window(win, fixture)
        assert abs(win.prefix_spin.value() - 1.2001) < 1e-6
        assert abs(win.prefix_spin.maximum() - 1.2001) < 1e-6
        assert not win._dirty
        assert win.status_chip.text() == "● 已保存"
        selected = list(win.doc.inscriptions_of(1))
        removed = selected[-1]
        win._delete_buttons[removed].click()
        flush(40)
        assert win.doc.inscriptions_of(1) == selected[:-1]
        assert win.doc.prefix_of(1) == (13805, 1.2001)
        assert win._dirty
        win.undo()
        flush(40)
        assert win.doc.inscriptions_of(1) == selected
        assert win.doc.prefix_of(1) == (13805, 1.2001)
        assert not win._dirty
        close_window(win, fake)


class StubWeaponPicker:
    def __init__(self, parent, catalog, icons):
        self.parent = parent
        self.selected_weapon = 1002

    def exec(self):
        # 模拟旧 bug：选择窗口还开着时，主界面换了当前槽。
        self.parent.current_slot = 2
        return QDialog.Accepted


def test_weapon_picker_captures_target_slot(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        old_picker = q.WeaponPickerDialog
        q.WeaponPickerDialog = StubWeaponPicker
        try:
            fake.answers = [True]
            win.open_weapon_picker()
            flush(30)
        finally:
            q.WeaponPickerDialog = old_picker
        assert win.doc.weapon_id(1) == 1002
        assert win.doc.weapon_id(2) == 1701
        assert any(c[0] == "yesno" and c[1] == "确认更换武器" for c in fake.calls)
        close_window(win, fake)


class StubSavePicker:
    def __init__(self, parent, candidates):
        self.candidates = candidates
        self.result = None

    def exec(self):
        self.result = self.candidates[0]["path"]
        return QDialog.Accepted


def test_auto_find_flow(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        old_picker = q.SavePickerDialog
        old_find = q.find_steam_saves
        q.SavePickerDialog = StubSavePicker
        q.find_steam_saves = lambda: [{
            "path": str(fixture), "account": "123456789", "persona": "测试角色",
            "mtime": time.time(), "size": fixture.stat().st_size,
        }]
        try:
            win.open_found_saves()
            flush(50)
        finally:
            q.SavePickerDialog = old_picker
            q.find_steam_saves = old_find
        assert win.doc is not None
        assert win.path_label.fullText() == str(fixture)
        assert win.current_slot == 1
        assert QApplication.overrideCursor() is None
        assert win.open_btn.isEnabled() and win.find_btn.isEnabled()
        close_window(win, fake)


def test_save_overwrite_with_backup(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        win.apply_cash()
        flush(20)
        seen = []
        win._show_changes_dialog = lambda title, text, note="", confirm=False: (
            seen.append((title, text, note, confirm)) or True)
        fake.calls = []
        fake.answers = [True]
        win.save_overwrite()
        flush(40)
        assert seen and "精魄：25000 → 25250" in seen[0][1]
        assert seen[0][3] is True
        assert "bak" in seen[0][2]
        assert win.doc.cash == 25250
        assert not win._dirty
        assert win.path_label.fullText() == str(fixture)
        assert win.status_chip.text() == "● 已保存"
        reloaded = gc.SaveDoc.load(fixture, get_catalog())
        assert reloaded.cash == 25250
        backups = gc.list_backups(fixture)
        assert backups, "覆盖保存后应生成 .bak"
        assert any(c[0] == "info" and c[1] == "好了" for c in fake.calls)
        assert "确认保存" in fake.titles()
        close_window(win, fake)


def test_save_as_switches_path(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        target = tmp / "另存为测试.dat"
        win = new_window(tmp)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        win.apply_cash()
        flush(20)
        win._show_changes_dialog = lambda *a, **k: True
        fake.save_paths = [str(target)]
        fake.calls = []
        fake.answers = [True]
        win.save_as()
        flush(40)
        assert target.exists()
        assert win.doc.path == target
        assert win.path_label.fullText() == str(target)
        assert not win._dirty
        assert win.status_chip.text() == "● 已保存"
        assert "已保存并切换到" in win._status_text
        assert gc.SaveDoc.load(target, get_catalog()).cash == 25250
        # 原文件没被另存动作改动
        assert gc.SaveDoc.load(fixture, get_catalog()).cash == 25000
        assert any(c[0] == "info" and c[1] == "好了" for c in fake.calls)
        assert "确认保存" in fake.titles()
        close_window(win, fake)


def test_review_reconfirm_loop(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        win.apply_cash()
        flush(20)
        calls = []

        def fake_dialog(title, text, note="", confirm=False):
            calls.append(text)
            if len(calls) == 1:
                win.doc.cash = 25251
            return True

        win._show_changes_dialog = fake_dialog
        fake.answers = [True, True]  # 内容变化后重新确认 + 最终保存确认
        win.save_overwrite()
        flush(40)
        assert len(calls) == 2
        assert "内容发生变化" in fake.titles()
        assert "确认保存" in fake.titles()
        assert "25251" in calls[1]
        assert gc.SaveDoc.load(fixture, get_catalog()).cash == 25251
        assert not win._dirty
        close_window(win, fake)


def test_restore_invalid_backup_keeps_state(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        bad = tmp / "bad.bak"
        bad.write_bytes(b"not a save file")
        win = new_window(tmp)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        win.apply_cash()
        flush(20)
        doc_before = win.doc
        state_before = win._snapshot()
        raw_before = fixture.read_bytes()
        undo_before = list(win._undo_stack)
        fake.calls = []
        fake.answers = [True, True]  # 未保存确认 + 恢复确认
        win.restore_backup(bad)
        flush(40)
        assert any(c[0] == "error" and c[1] == "恢复失败" for c in fake.calls)
        assert fixture.read_bytes() == raw_before
        assert win.doc is doc_before
        assert win._snapshot() == state_before
        assert win._undo_stack == undo_before
        assert win.doc.cash == 25250
        close_window(win, fake)


def test_restore_valid_backup_loads(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        backup = tmp / "save.good.bak"
        shutil.copy2(fixture, backup)
        win = new_window(tmp)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        win.apply_cash()
        flush(20)
        fake.calls = []
        fake.answers = [True, True]
        win.restore_backup(backup)
        flush(40)
        assert win.doc.cash == 25000
        assert win.doc.slots() == [1, 2]
        assert win.current_slot == 1
        assert not win._dirty
        assert win.status_chip.text() == "● 已保存"
        assert win.status_label.fullText().startswith("已从备份恢复")
        assert "精魄" not in win.describe_changes()
        close_window(win, fake)


def test_preset_dialog_flow(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        dialog = PresetDialog(win, win.preset_path, win.catalog)
        try:
            fake.texts = ["测试预设"]
            win.save_preset_from_current(dialog)
            flush(20)
            assert win.preset_path.exists()
            presets = gc.load_presets(win.preset_path, win.catalog)
            assert len(presets) == 1 and presets[0]["name"] == "测试预设"
            assert dialog.table.rowCount() == 1
            win.select_slot(2)
            flush(20)
            dialog.table.selectRow(0)
            fake.answers = [True]
            win.apply_selected_preset(dialog)
            flush(40)
            assert win.doc.weapon_id(2) == 1209
            assert win.doc.inscriptions_of(2) == SIX_A
            assert win.doc.prefix_of(2) == (13805, 1.1936)
            assert win._dirty
            # 删除
            dialog.table.selectRow(0)
            fake.answers = [True]
            win.delete_selected_preset(dialog)
            flush(20)
            assert gc.load_presets(win.preset_path, win.catalog) == []
            assert dialog.table.rowCount() == 0
        finally:
            dialog.close()
        close_window(win, fake)


def make_legacy_fixture(path: Path) -> Path:
    """把合成档的 TEHI 全删掉，模拟旧档。"""
    make_fixture(path)
    doc = gc.SaveDoc.load(path, get_catalog())
    for rec in doc.vault.values():
        rec.setdefault("Com", {}).setdefault("Enhance", {}).pop("TEHI", None)
    doc.save_to(path)
    return path


def test_legacy_without_tehi_loads(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        legacy = make_legacy_fixture(tmp / "legacy.dat")
        raw = legacy.read_bytes()
        win = new_window(tmp)
        load_window(win, legacy)
        assert win.doc.cash == 25000
        assert win.doc.slots() == [1, 2]
        assert win.current_slot == 1
        assert win.cash_edit.text() == "25000"
        assert win.status_chip.text() == "● 已保存"
        # 没改东西时按原字节写回，旧档结构原样保留
        assert win.doc.build_bytes() == raw
        close_window(win, fake)


def test_legacy_save_metadata(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        copy = tmp / "legacy1.dat"
        make_legacy_fixture(copy)
        expected = gc.SaveDoc.load(copy, get_catalog())
        win = new_window(tmp)
        load_window(win, copy)
        assert win.doc.cash == expected.cash
        assert len(win.doc.slots()) == len(expected.slots())
        assert win.current_slot == 1
        assert win.info_values["name"].text() == str(expected.base("Name"))
        assert win.info_values["account"].text() == str(expected.base("BirAccount"))
        assert win.slot_count_label.text() == "已用 %d / 16" % len(expected.slots())
        close_window(win, fake)


def test_long_path_and_small_window(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        deep = tmp
        for name in ("long_folder_name_aaaaaaaaaaaaaaaaaaaaaaaa",
                     "另一个很长的文件夹名字_bbbbbbbbbbbbbbbbbbbb",
                     "third_long_directory_cccccccccccccccccccc"):
            deep = deep / name
        deep.mkdir(parents=True, exist_ok=True)
        long_path = deep / ("user_" + "x" * 70 + ".dat")
        shutil.copy2(fixture, long_path)
        win = new_window(tmp, show=True)
        geo = win.screen().availableGeometry()
        assert win.minimumWidth() <= geo.width()
        assert win.minimumHeight() <= geo.height() - 20
        win.resize(1000, 600)
        flush(60)
        load_window(win, long_path)
        win.resize(1000, 600)
        flush(80)
        assert win.width() == 1000 and win.height() == 600
        assert win.path_label.fullText() == str(long_path)
        assert win.path_label.text() != win.path_label.fullText()
        assert win.path_label.toolTip() == str(long_path)
        for widget in (win.cash_edit, win.open_btn, win.diff_btn,
                       win.clear_slot_btn, win.duplicate_btn, win.reset_btn,
                       win.save_btn, win.save_as_btn, win.presets_btn):
            assert widget.isVisible()
            assert widget_inside(win, widget), widget.objectName()
        close_window(win, fake)


def test_keyboard_scope(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp, show=True)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        win.apply_cash()
        flush(30)
        win.cash_edit.setFocus()
        flush(30)
        QTest.keyClick(win.cash_edit, Qt.Key_Z, Qt.ControlModifier)
        flush(40)
        assert win.doc.cash == 25000
        assert win._undo_stack == []
        assert win._redo_stack
        # 弹窗打开时 Ctrl+Z 不能改主窗口文档
        dialog = ChangeReviewDialog(win, "修改前后对比", "精魄：25000 → 25250", confirm=False)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        flush(80)
        before = (win.doc.cash, list(win._undo_stack), list(win._redo_stack))
        QTest.keyClick(dialog.review_text, Qt.Key_Z, Qt.ControlModifier)
        flush(50)
        assert (win.doc.cash, win._undo_stack, win._redo_stack) == before
        dialog.close()
        flush(20)
        close_window(win, fake)


def test_close_prompt(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp, show=True)
        load_window(win, fixture)
        win.cash_edit.setText("25250")
        win.apply_cash()
        flush(30)
        fake.calls = []
        fake.answers = [False]
        win.close()
        flush(40)
        assert win.isVisible()
        assert any(c[0] == "yesno" and c[1] == "还没保存" for c in fake.calls)
        fake.answers = [True]
        win.close()
        flush(40)
        assert not win.isVisible()


def test_final_save_confirm_and_pending_input_note(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        target = tmp / "final-save.dat"
        win = new_window(tmp)
        load_window(win, fixture)
        initial = list(win.doc.inscriptions_of(1))
        win._delete_buttons[initial[-1]].click()
        flush(30)
        assert win._has_real_changes()
        win.cash_edit.setText("25250")  # 只改精魄输入，还没点应用
        flush(20)
        win._show_changes_dialog = lambda *a, **k: True
        fake.save_paths = [str(target), str(target)]
        fake.calls = []
        fake.answers = [False]
        win.save_as()
        flush(30)
        assert not target.exists()
        assert win.path_label.fullText() == str(fixture)
        prompts = [c for c in fake.calls if c[0] == "yesno"]
        assert prompts and prompts[-1][1] == "确认保存"
        assert "精魄输入还没点" in prompts[-1][2]
        fake.answers = [True]
        win.save_as()
        flush(40)
        assert target.exists()
        assert win.doc.path == target
        assert win.doc.cash == 25000  # 未点应用的输入不写盘
        assert gc.SaveDoc.load(target, get_catalog()).cash == 25000
        assert not win._dirty
        assert win._cash_input_dirty()
        assert win.status_chip.text() == "● 待应用"
        close_window(win, fake)


def test_dialog_smoke(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        catalog = win.catalog
        picker = WeaponPickerDialog(win, catalog, win.icons)
        try:
            assert picker.isModal()
            assert picker.minimumWidth() >= 920
            assert picker.count_label.text().startswith("共 ")
            picker.keyword_edit.setText("1209")
            flush(20)
            assert picker.count_label.text() == "共 1 把"
            picker.pick(1209)
            assert picker.selected_weapon == 1209
        finally:
            picker.close()
        review = ChangeReviewDialog(win, "保存前 · 修改前后对比", "精魄：25000 → 25250",
                                    confirm=True)
        try:
            assert review.heading_label.text() == "保存前 · 修改前后对比"
        finally:
            review.close()
        box, yes_btn, no_btn = common._button_box(None, "确定", "取消", True)
        try:
            assert box.defaultButton().text() == "取消"
            assert no_btn.property("variant") == "primary"
            assert yes_btn.property("variant") != "primary"
        finally:
            box.deleteLater()
        sp = SavePickerDialog(win, [{
            "path": str(fixture), "account": "123456789", "persona": "测试角色",
            "mtime": time.time(), "size": fixture.stat().st_size,
        }])
        try:
            assert sp.table.rowCount() == 1
            sp.accept()
            assert sp.result == str(fixture)
        finally:
            sp.close()
        backups = [tmp / "save.dat.20261215-000000.bak", tmp / "save.dat.20261215-000001.bak"]
        for b in backups:
            shutil.copy2(fixture, b)
        bd = BackupDialog(win, fixture, backups)
        try:
            assert bd.table.rowCount() == 2
            bd.accept()
            assert bd.result == backups[0]
        finally:
            bd.close()
        win.close()
        flush(20)


def test_add_selection_survives_prefix_and_delete(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        initial = list(win.doc.inscriptions_of(1))
        win._delete_buttons[initial[-1]].click()
        flush(40)
        assert len(win.doc.inscriptions_of(1)) == 5
        group = win.add_widgets["绿色"]
        assert group["button"].isEnabled()
        assert group["combo"].count() >= 3
        group["combo"].setCurrentIndex(2)
        chosen = group["combo"].currentData()
        assert chosen is not None
        # 再删一条别的：已经选好的下拉项不能被重置
        remaining = list(win.doc.inscriptions_of(1))
        keep_id = remaining[0]
        win._delete_buttons[remaining[-1]].click()
        flush(40)
        assert len(win.doc.inscriptions_of(1)) == 4
        assert group["combo"].currentData() == chosen
        # 改前缀只做轻量刷新：词条行和添加下拉都不重建
        button_before = id(win._delete_buttons[keep_id])
        win.prefix_spin.setValue(1.1)
        win.prefix_spin.editingFinished.emit()
        flush(40)
        assert abs(win.doc.prefix_of(1)[1] - 1.1) < 1e-6
        assert id(win._delete_buttons[keep_id]) == button_before
        assert win.add_widgets["绿色"]["combo"].currentData() == chosen
        # 此时点“添加”，应该加入选中的那条，而不是下拉第一项
        win.add_widgets["绿色"]["button"].click()
        flush(40)
        assert chosen in win.doc.inscriptions_of(1)
        assert len(win.doc.inscriptions_of(1)) == 5
        close_window(win, fake)


def test_uncommitted_prefix_is_pending_and_undo_discards(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        win = new_window(tmp)
        load_window(win, fixture)
        original = win.doc.prefix_of(1)
        assert not win._prefix_input_dirty()
        assert win.status_chip.text() == "● 已保存"
        assert not win.undo_btn.isEnabled()
        win.prefix_spin.setValue(1.1)
        flush(20)
        assert win._prefix_input_dirty()
        assert win._has_unsaved()
        assert win.status_chip.text() == "● 待提交"
        assert win.undo_btn.isEnabled()
        assert win.doc.prefix_of(1) == original
        assert not win._dirty
        # 打开别的存档时点“取消”，输入框里的前缀数值不能被悄悄提交
        fake.calls = []
        fake.answers = [False]
        win.open_save()
        flush(20)
        assert win.doc.prefix_of(1) == original
        assert win._prefix_input_dirty()
        assert "前缀数值还没提交" in fake.calls[0][2]
        # 另存为在文件选择框点取消，也不能先把前缀值提交掉
        fake.calls = []
        fake.save_paths = []
        win.save_as()
        flush(20)
        assert win.doc.prefix_of(1) == original
        assert win._prefix_input_dirty()
        # Ctrl+Z 先撤掉输入框里未提交的数值，不写进文档
        win.undo()
        flush(40)
        assert win.doc.prefix_of(1) == original
        assert not win._prefix_input_dirty()
        assert abs(win.prefix_spin.value() - 1.1936) < 1e-6
        assert win.status_chip.text() == "● 已保存"
        assert win._undo_stack == []
        assert win._redo_stack == []
        assert "前缀" in win._status_text
        close_window(win, fake)


def test_legacy_invalid_inscriptions_can_be_repaired(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        cat = get_catalog()
        doc = gc.SaveDoc.load(fixture, cat)
        legal = [4820, 4849, 4889, 4821, 4827]
        incompatible = []
        for info in cat.inscriptions.values():
            allowed = info.get("weapon_ids")
            if allowed is not None and 1209 not in allowed:
                incompatible.append(info["id"])
                if len(incompatible) == 3:
                    break
        assert len(incompatible) == 3
        doc.vault[1]["Com"]["Inscription"]["Inscription"] = legal + incompatible
        doc.save_to(fixture)
        win = new_window(tmp)
        load_window(win, fixture)
        assert len(win.doc.inscriptions_of(1)) == 8
        bad = incompatible[0]
        assert bad in win._delete_buttons
        win._delete_buttons[bad].click()
        flush(40)
        assert len(win.doc.inscriptions_of(1)) == 7
        assert bad not in win.doc.inscriptions_of(1)
        # 旧档里还有 7 条（且含不适配词条）时，改前缀仍应可用
        target = None
        for i in range(win.prefix_combo.count()):
            if "猛攻" in win.prefix_combo.itemText(i):
                target = i
                break
        assert target is not None
        win.prefix_combo.setCurrentIndex(target)
        flush(40)
        assert win.doc.prefix_of(1) == (13801, 45.0)
        assert len(win.doc.inscriptions_of(1)) == 7
        # 把剩余不适配词条逐条删掉，最后回到合法集合
        for ins_id in incompatible[1:]:
            assert ins_id in win._delete_buttons
            win._delete_buttons[ins_id].click()
            flush(30)
        assert win.doc.inscriptions_of(1) == legal
        assert len(win.doc.inscriptions_of(1)) == 5
        close_window(win, fake)


def test_save_without_changes_still_confirms(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        fixture = make_fixture(tmp / "fixture.dat")
        raw = fixture.read_bytes()
        win = new_window(tmp)
        load_window(win, fixture)
        fake.calls = []
        fake.answers = [False]
        win.save_overwrite()
        flush(30)
        prompts = [c for c in fake.calls if c[0] == "yesno"]
        assert prompts and prompts[0][1] == "确认保存"
        assert "确认写入当前存档" in prompts[0][2]
        assert fixture.read_bytes() == raw
        fake.answers = [True]
        win.save_overwrite()
        flush(40)
        assert any(c[0] == "info" and c[1] == "好了" for c in fake.calls)
        assert not win._dirty
        close_window(win, fake)


# ---------------------------------------------------------------- runner
def cleanup_top_widgets():
    old_ask = common.ask_yesno
    common.ask_yesno = lambda *a, **k: True
    try:
        for top in list(QApplication.topLevelWidgets()):
            if isinstance(top, (q.EditorWindow, QDialog)):
                try:
                    top.close()
                except Exception:
                    top.deleteLater()
        flush(20)
    finally:
        common.ask_yesno = old_ask


def test_theme_switch(fake):
    from PySide6.QtCore import QSettings
    from unittest.mock import patch

    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        settings = QSettings(str(tmp / "theme.ini"), QSettings.IniFormat)
        with patch.object(common, "theme_settings", return_value=settings):
            win = new_window(tmp, show=True)
            load_window(win, make_fixture(tmp / "test.dat"))
            win.cash_edit.setText("123")
            original = win.theme_switch.isChecked()
            for day in (not original, original):
                QTest.mouseClick(win.theme_switch, Qt.LeftButton)
                assert win.theme_switch.isChecked() == day
                flush()
                assert settings.value("mode") == ("day" if day else "night")
                brightness = get_app().palette().window().color().lightness()
                assert (brightness > 150) if day else (brightness < 100)
                assert win.cash_edit.text() == "123"
                assert not win._undo_stack
            close_window(win, fake)


def test_display_order(fake):
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        win = new_window(tmp)
        load_window(win, make_fixture(tmp / "test.dat"))
        assert list(win._delete_buttons) == [4839, 4820, 4849, 4889, 4821, 4827]
        assert win.doc.inscriptions_of(1) == SIX_A
        assert not win._has_unsaved()
        ids = {}
        for key, info in win.catalog.inscriptions.items():
            ids.setdefault(info["quality"], key)
        expected = [ids[q] for q in ("双子", "橙色", "蓝色", "绿色")]
        assert win._display_inscriptions([999999] + expected[::-1]) == expected + [999999]
        win._delete_buttons[4839].click()
        assert win.doc.inscriptions_of(1) == SIX_A[:-1]
        win.undo()
        assert list(win._delete_buttons)[0] == 4839
        assert win.doc.inscriptions_of(1) == SIX_A
        close_window(win, fake)


def test_notice_and_local_icons(fake):
    from unittest.mock import patch
    from PIL import Image
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        win = new_window(tmp, show=True)
        win.icon_dir = tmp / "icons"
        save = make_fixture(tmp / "demo.dat")
        load_window(win, save)
        before = save.read_bytes()
        win.cash_edit.setText("123")
        win.act_about.trigger()
        assert gc.USE_NOTICE in fake.calls[-1][2]
        assert gc.USE_NOTICE in (SRC / "使用声明.txt").read_text(encoding="utf8")
        assert gc.PROJECT_CREDITS in fake.calls[-1][2]
        assert gc.PROJECT_CREDITS in win.findChild(q.QLabel, "BrandSub").text()
        assert "禁止售卖" in win.findChild(q.QLabel, "BrandSub").text()
        wid = str(win.doc.weapon_id(win.current_slot))
        red = Image.new("RGBA", (300, 300), "red")
        with patch.object(q.gunfire_icons, "find_bundles", return_value=tmp), \
                patch.object(q.gunfire_icons, "read_images", return_value=[(wid, red)]):
            win.act_icons.trigger()
            assert "新增 1 张" in fake.calls[-1][2]
            assert win.weapon_icon.pixmap().toImage().pixelColor(1, 1).red() == 255
            win.act_icons.trigger()
            assert "新增 0 张" in fake.calls[-1][2]
        assert save.read_bytes() == before and win.cash_edit.text() == "123"
        close_window(win, fake)


def test_icon_discovery(fake):
    from unittest.mock import patch
    icons = q.gunfire_icons
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        game = tmp / "额外库/steamapps/common/Gunfire Reborn"
        folder = game / "Gunfire Reborn_Data/StreamingAssets/assetbundles"
        folder.mkdir(parents=True)
        assert icons.find_bundles(game) is None
        for name in ("data448", "data509"):
            (folder / name).write_bytes(b"invalid")
        with patch.object(icons, "_steam_roots_from_registry", return_value=[tmp]), \
                patch.object(icons, "_steam_library_folders", return_value=[tmp / "额外库"]):
            assert icons.find_bundles() == icons.find_bundles(game) == folder
        try:
            icons.import_icons(folder, tmp / "icons", [1002])
        except ValueError:
            assert not (tmp / "icons").exists()
        else:
            raise AssertionError("应拒绝格式不符的资源")


TESTS = [
    test_notice_and_local_icons,
    test_icon_discovery,
    test_theme_switch,
    test_display_order,
    test_empty_window,
    test_window_metrics_fit_small_screens,
    test_empty_slot_selected_style,
    test_open_save_populates_ui,
    test_cash_pending_apply_undo_redo,
    test_immediate_add_delete_and_limits,
    test_immediate_edits_persist_across_slots,
    test_slot_actions_duplicate_clear_reset,
    test_prefix_applies_immediately_and_undo,
    test_out_of_range_prefix_survives_other_edits,
    test_weapon_picker_captures_target_slot,
    test_auto_find_flow,
    test_save_overwrite_with_backup,
    test_save_as_switches_path,
    test_review_reconfirm_loop,
    test_restore_invalid_backup_keeps_state,
    test_restore_valid_backup_loads,
    test_preset_dialog_flow,
    test_legacy_without_tehi_loads,
    test_legacy_save_metadata,
    test_long_path_and_small_window,
    test_keyboard_scope,
    test_close_prompt,
    test_final_save_confirm_and_pending_input_note,
    test_add_selection_survives_prefix_and_delete,
    test_uncommitted_prefix_is_pending_and_undo_discards,
    test_legacy_invalid_inscriptions_can_be_repaired,
    test_save_without_changes_still_confirms,
    test_dialog_smoke,
]


def main():
    get_app()
    fake = FakeCommon()
    fake.install()
    failures = []
    try:
        for test in TESTS:
            fake.reset()
            cleanup_top_widgets()
            start = time.time()
            try:
                test(fake)
            except Exception:
                failures.append(test.__name__)
                print("FAIL %s" % test.__name__)
                traceback.print_exc()
            else:
                print("PASS %s (%.2fs)" % (test.__name__, time.time() - start))
            finally:
                cleanup_top_widgets()
    finally:
        fake.restore()
    print("-" * 60)
    print("Qt tests: %d passed, %d failed" % (len(TESTS) - len(failures), len(failures)))
    if failures:
        print("failed:", ", ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
