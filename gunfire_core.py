# -*- coding: utf-8 -*-
# 阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214） · 仅供学习交流，禁止售卖及变相收费。分享请保留署名和使用声明。详见使用声明.txt。
"""阿绮 × 小满 · 枪火重生存档编辑器（本地、离线）

存档容器：EF2S v1
  头: b'EF2S' + 版本(1) + uint16LE 校验(对密文) + AES-256-CBC(PKCS7) 密文
  明文: Python marshal 字典（基础 / 活动 / 英雄 / ...）
神兵宝库: 基础["WeaponStore"]
  DES-CBC，key = md5("GUNFIRE<账号>")[:8]，IV = md5("QIANGHUO")[-8:]
  明文: marshal 字典(slot -> 武器记录) + 8 位 crc32 十六进制
"""
from __future__ import annotations

import hashlib
import io
import json
import marshal
import os
import re
import shutil
import struct
import sys
import tempfile
import time
import zlib
from collections import Counter
from copy import deepcopy
from pathlib import Path

from Crypto.Cipher import AES, DES
from Crypto.Util.Padding import pad, unpad

APP_TITLE = "阿绮 × 小满 · 枪火重生存档编辑器"
APP_VERSION = "v1.0.2"
PROJECT_CREDITS = "阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214）"
USE_NOTICE = """仅供学习交流，禁止售卖

本工具及项目原创源码仅供个人非商业学习、研究与交流。未经权利人书面许可，不得出售、出租、收费下载、捆绑销售或以付费入群、代安装等形式变相收费。修改、改名或重新打包后也不得用于上述用途。免费分享时请保留作者署名和本声明。

本项目为非官方玩家工具，与游戏开发商、发行商无隶属关系。游戏名称、图标及相关内容归各自权利人所有。图标功能仅供从本人合法安装的游戏中读取并在本机使用，请勿随包传播。第三方组件适用各自许可，本声明不限制其许可已授予的权利。

游戏更新、云同步或操作失误可能造成存档异常。请先退出游戏，备份原件，只处理本人可信的本地存档。工具不保证兼容所有版本。请勿用于破坏公平游戏或损害他人权益。"""

AES_KEY = "jwnnAS92nfe9Sas92nrSDdsn83Sd2w8".ljust(32, " ").encode("utf-8")
AES_IV = "ai9d9vjnSNSd8f3w".ljust(16, " ").encode("utf-8")
DES_IV = hashlib.md5(b"QIANGHUO").hexdigest()[-8:].encode("ascii")


# ---------------------------------------------------------------- 基础工具
def base_dir() -> Path:
    if getattr(sys, "_MEIPASS", None):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent


def app_dir() -> Path:
    """可写数据（预设等）所在目录：EXE 旁边，或源码目录。"""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _crc_table():
    table = []
    for byte in range(256):
        crc = byte
        for _ in range(8):
            crc = (crc >> 1) ^ (0xA002 if crc & 1 else 0)
        table.append(crc)
    return tuple(table)


_CRC = _crc_table()


def container_checksum(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc = (crc >> 8) ^ _CRC[(crc ^ byte) & 255]
    return crc


class SaveError(Exception):
    pass


# ---------------------------------------------------------------- 外层容器
def decode_save(raw: bytes) -> dict:
    if len(raw) > 64 * 1024 * 1024:
        raise SaveError("存档超过 64 MB，暂不支持。")
    if raw[:4] != b"EF2S":
        raise SaveError("不是枪火重生的 PC 存档（应以 EF2S 开头），请选 user_*.dat。")
    if len(raw) < 23 or raw[4] != 1 or (len(raw) - 7) % 16:
        raise SaveError("存档版本或长度不对，文件可能不完整。")
    encrypted = raw[7:]
    if struct.unpack_from("<H", raw, 5)[0] != container_checksum(encrypted):
        raise SaveError("存档校验失败，请重新复制一份完整的存档。")
    try:
        plain = unpad(AES.new(AES_KEY, AES.MODE_CBC, AES_IV).decrypt(encrypted), 16)
    except ValueError:
        raise SaveError("解密失败：版本可能已更新。")
    stream = io.BytesIO(plain)
    try:
        data = marshal.load(stream)
    except (EOFError, TypeError, ValueError):
        raise SaveError("存档内容无法解析。")
    if stream.read(1) or not isinstance(data, dict) or not isinstance(data.get("活动"), dict):
        raise SaveError("存档结构不受支持。")
    return data


def encode_save(data: dict) -> bytes:
    encrypted = AES.new(AES_KEY, AES.MODE_CBC, AES_IV).encrypt(pad(marshal.dumps(data, 4), 16))
    return b"EF2S\x01" + struct.pack("<H", container_checksum(encrypted)) + encrypted


# ---------------------------------------------------------------- 宝库
def account_keys(basic: dict):
    candidates = [basic.get("BirAccount")]
    birth = basic.get("ArchiveBirthInfo")
    if isinstance(birth, dict):
        candidates.append(birth.get("Creator"))
    seen = set()
    for account in candidates:
        if isinstance(account, bool):
            continue
        if isinstance(account, str):
            if not account.isascii() or not account.isdecimal():
                continue
            account = int(account)
        if not isinstance(account, int) or account <= 0:
            continue
        key = ("GUNFIRE%d" % account).encode("ascii")
        if key not in seen:
            seen.add(key)
            yield key


def _vault_cipher(account_key: bytes):
    return DES.new(hashlib.md5(account_key).hexdigest()[:8].encode("ascii"), DES.MODE_CBC, DES_IV)


def _vault_checksum(payload: bytes, account_key: bytes) -> bytes:
    value = zlib.crc32(account_key, zlib.crc32(payload)) & 0xFFFFFFFF
    return ("%08x" % value).encode("ascii")


def _unique_backup_path(path: Path) -> Path:
    """同一秒内多次保存也不会覆盖之前的备份。"""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    candidate = Path("%s.%s.bak" % (path, stamp))
    number = 1
    while candidate.exists():
        candidate = Path("%s.%s-%d.bak" % (path, stamp, number))
        number += 1
    return candidate


def prefix_from_record(rec: dict, catalog):
    """从宝库记录里取前缀 id 和显示值。"""
    eh = ((rec.get("Com") or {}).get("Enhance") or {}).get("EH") or {}
    if not eh:
        return None, None
    pid = next(iter(eh))
    info = catalog.prefixes.get(pid)
    props = eh.get(pid) or {}
    value = None
    if info and info.get("stat_key") in props:
        pair = props[info["stat_key"]]
        value = pair[int(info.get("component_index", 0))] / float(info.get("raw_scale", 1))
    return pid, value


# ---------------------------------------------------------------- 备份 / 预设
def list_backups(path: Path):
    """当前存档旁边的 .bak 历史备份，按修改时间从新到旧。"""
    path = Path(path)
    if not path.parent.exists():
        return []
    backups = []
    for item in path.parent.glob(path.name + "*.bak*"):
        if not item.is_file() or item == path:
            continue
        try:
            backups.append((item.stat().st_mtime, item))
        except OSError:
            pass
    backups.sort(key=lambda pair: (pair[0], pair[1].name), reverse=True)
    return [item for _, item in backups]


def restore_backup(path: Path, backup_path: Path, catalog):
    """先验证备份，成功后才备份并替换当前文件；返回已验证的 SaveDoc。"""
    path = Path(path)
    backup_path = Path(backup_path)
    if not backup_path.is_file():
        raise SaveError("备份文件不存在。")
    staged = None
    try:
        fd, temp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".restore.tmp",
                                         dir=str(path.parent))
        os.close(fd)
        staged = Path(temp_name)
        shutil.copy2(backup_path, staged)
        doc = SaveDoc.load(staged, catalog)
        if path.exists():
            shutil.copy2(path, _unique_backup_path(path))
        os.replace(staged, path)
        doc.path = path
        return doc
    except SaveError:
        raise
    except Exception as error:
        raise SaveError("恢复备份失败：%s" % error)
    finally:
        if staged is not None:
            try:
                if staged.exists():
                    staged.unlink()
            except OSError:
                pass


def validate_presets(items, catalog=None):
    """校验并规范预设列表；读取和写入共用这一套规则。"""
    if not isinstance(items, list):
        raise SaveError("预设文件格式不对：presets 必须是列表。")
    errors = []
    clean = []
    seen_names = {}
    for index, item in enumerate(items, 1):
        where = "第 %d 条" % index
        if not isinstance(item, dict):
            errors.append("%s：不是对象。" % where)
            continue
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append("%s：name 必须是非空字符串。" % where)
            name = None
        else:
            name = name.strip()
            if name in seen_names:
                errors.append("%s：预设名「%s」重复（与第 %d 条重名）。" % (
                    where, name, seen_names[name]))
            else:
                seen_names[name] = index
        weapon = item.get("weapon")
        if type(weapon) is not int or weapon <= 0:
            errors.append("%s：weapon 必须是正整数。" % where)
            weapon = None
        elif catalog is not None and weapon not in catalog.weapons:
            errors.append("%s：武器 #%s 不在目录里。" % (where, weapon))
            weapon = None
        ins_raw = item.get("inscriptions")
        if not isinstance(ins_raw, list):
            errors.append("%s：inscriptions 必须是整数列表。" % where)
            inscriptions = None
        else:
            inscriptions = []
            bad = False
            for pos, iid in enumerate(ins_raw, 1):
                if type(iid) is not int:
                    errors.append("%s：第 %d 个词条不是整数（%r）。" % (where, pos, iid))
                    bad = True
                    break
                inscriptions.append(iid)
            if bad:
                inscriptions = None
            else:
                if len(set(inscriptions)) != len(inscriptions):
                    errors.append("%s：词条有重复。" % where)
                max_inscriptions = catalog.max_inscriptions if catalog is not None else 6
                if len(inscriptions) > max_inscriptions:
                    errors.append("%s：最多 %d 条词条。" % (where, max_inscriptions))
                if catalog is not None:
                    for iid in inscriptions:
                        info = catalog.inscriptions.get(iid)
                        if info is None:
                            errors.append("%s：词条 #%d 不在目录里。" % (where, iid))
                        elif weapon is not None:
                            allowed = info.get("weapon_ids")
                            if allowed is not None and weapon not in allowed:
                                errors.append("%s：词条 #%d 不适配武器 #%d。" % (
                                    where, iid, weapon))
                    gemini = orange = 0
                    seen_ids = set(inscriptions)
                    conflict_pairs = set()
                    for iid in inscriptions:
                        info = catalog.inscriptions.get(iid)
                        if info is None:
                            continue
                        if info.get("quality") == "双子":
                            gemini += 1
                        if info.get("quality") == "橙色":
                            orange += 1
                        for other in info.get("exclude_ids") or []:
                            if other not in seen_ids:
                                continue
                            pair = tuple(sorted((iid, other)))
                            if pair in conflict_pairs:
                                continue
                            conflict_pairs.add(pair)
                            errors.append("%s：词条 #%d 和 #%d 互斥。" % (
                                where, iid, other))
                    if gemini > catalog.max_gemini:
                        errors.append("%s：最多 %d 条双子词条。" % (
                            where, catalog.max_gemini))
                    if orange > catalog.max_exclusive:
                        errors.append("%s：最多 %d 条橙色词条。" % (
                            where, catalog.max_exclusive))
        prefix_id = item.get("prefix_id", 0)
        if type(prefix_id) is not int or prefix_id < 0:
            errors.append("%s：prefix_id 必须是非负整数。" % where)
            prefix_id = None
        elif prefix_id and catalog is not None and prefix_id not in catalog.prefixes:
            errors.append("%s：前缀 #%d 不在目录里。" % (where, prefix_id))
            prefix_id = None
        value = item.get("prefix_value")
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            errors.append("%s：prefix_value 必须是数字或 null。" % where)
            value = None
        elif value is not None:
            value = float(value)
        if prefix_id:
            if value is None:
                errors.append("%s：prefix_id 非 0 时必须给 prefix_value。" % where)
            elif catalog is not None and prefix_id in catalog.prefixes:
                info = catalog.prefixes[prefix_id]
                if not (float(info["min"]) - 1e-9 <= value <= float(info["max"]) + 1e-9):
                    errors.append("%s：%s 的数值超出范围。" % (where, info.get("name")))
                if weapon is not None:
                    allowed = info.get("weapon_ids")
                    if allowed is not None and weapon not in allowed:
                        errors.append("%s：前缀 #%d 不适配武器 #%d。" % (
                            where, prefix_id, weapon))
        elif value is not None:
            errors.append("%s：没有前缀时 prefix_value 应为 null。" % where)
        clean.append({
            "name": name,
            "weapon": weapon,
            "inscriptions": inscriptions,
            "prefix_id": prefix_id if prefix_id is not None else 0,
            "prefix_value": value,
        })
    if errors:
        raise SaveError("预设文件有问题：\n" + "\n".join(errors))
    return clean


def load_presets(path: Path, catalog=None):
    """读取 presets.json；没有就返回空列表；有问题逐条报错，不静默丢记录。"""
    path = Path(path)
    if not path.exists():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise SaveError("预设文件读不了：%s" % error)
    items = raw.get("presets") if isinstance(raw, dict) else raw
    return validate_presets(items, catalog)


def save_presets(path: Path, presets: list, catalog=None):
    path = Path(path)
    clean = validate_presets(presets, catalog)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        payload = {"version": 1, "presets": clean}
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)
    except OSError as error:
        raise SaveError("预设文件写不了：%s" % error)


# ---------------------------------------------------------------- Steam 自动找存档
def _unescape_vdf(value: str) -> str:
    return value.replace('\\\\', '\\').replace('\\"', '"')


def _vdf_tokens(text: str):
    for match in re.finditer(r'"((?:[^"\\]|\\.)*)"|([{}])', text):
        if match.group(1) is not None:
            yield "str", _unescape_vdf(match.group(1))
        else:
            yield "brace", match.group(2)


def _vdf_library_paths(text: str):
    """只取库根节点的旧式绝对路径，以及现代库对象里的 path 字段。"""
    tokens = list(_vdf_tokens(text))
    index = 0
    while index < len(tokens) and tokens[index] != ("brace", "{"):
        index += 1
    if index >= len(tokens):
        return []
    index += 1
    depth = 1
    found = []
    while index < len(tokens) and depth > 0:
        kind, value = tokens[index]
        if kind == "brace":
            if value == "{":
                depth += 1
            else:
                depth -= 1
            index += 1
            continue
        if depth in (1, 2) and index + 1 < len(tokens):
            next_kind, next_value = tokens[index + 1]
            if next_kind == "str":
                if depth == 1 and value.isdigit() and os.path.isabs(next_value):
                    found.append(next_value)
                elif depth == 2 and value.lower() == "path" and os.path.isabs(next_value):
                    found.append(next_value)
                index += 2
                continue
        index += 1
    return found


def _steam_roots_from_registry():
    roots = []
    if os.name == "nt":
        try:
            import winreg
        except ImportError:
            winreg = None
        if winreg is not None:
            sources = [
                (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam"),
            ]
            for hive, key_path in sources:
                try:
                    with winreg.OpenKey(hive, key_path) as key:
                        for name in ("SteamPath", "InstallPath", "SteamExe"):
                            try:
                                value, _kind = winreg.QueryValueEx(key, name)
                            except OSError:
                                continue
                            if not isinstance(value, str) or not value:
                                continue
                            path = Path(value)
                            if name == "SteamExe":
                                path = path.parent
                            roots.append(path)
                except OSError:
                    continue
    for path in (Path(r"C:\Program Files (x86)\Steam"), Path(r"C:\Program Files\Steam")):
        if path.is_dir():
            roots.append(path)
    return roots


def _steam_library_folders(steam_root: Path):
    vdf = Path(steam_root) / "steamapps" / "libraryfolders.vdf"
    if not vdf.is_file():
        return []
    try:
        text = vdf.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return []
    found = []
    seen = set()
    for value in _vdf_library_paths(text):
        key = os.path.normcase(os.path.abspath(value))
        if key not in seen:
            seen.add(key)
            found.append(value)
    return found


def _steam_account_names(steam_roots):
    names = {}
    for root in steam_roots:
        login = Path(root) / "config" / "loginusers.vdf"
        if not login.is_file():
            continue
        try:
            text = login.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for match in re.finditer(r'"(7656119\d{10})"\s*\{(.*?)\}', text, re.DOTALL):
            try:
                account_id = int(match.group(1)) - 76561197960265728
            except ValueError:
                continue
            block = match.group(2)
            persona = re.search(r'"PersonaName"\s+"((?:[^"\\]|\\.)*)"', block)
            account = re.search(r'"AccountName"\s+"((?:[^"\\]|\\.)*)"', block)
            names[account_id] = {
                "persona": _unescape_vdf(persona.group(1)) if persona else "",
                "account": _unescape_vdf(account.group(1)) if account else "",
            }
    return names


def find_steam_saves(steam_roots=None):
    """在 Steam 安装目录和各库目录里找 1217060 的 user_*.dat。"""
    if steam_roots is None:
        roots = _steam_roots_from_registry()
    else:
        roots = [Path(root) for root in steam_roots]
    unique_roots = []
    seen = set()
    for root in roots:
        key = os.path.normcase(os.path.abspath(str(root)))
        if key not in seen:
            seen.add(key)
            unique_roots.append(root)
    names = _steam_account_names(unique_roots)
    bases = list(unique_roots)
    for root in unique_roots:
        for library in _steam_library_folders(root):
            lib_path = Path(library)
            key = os.path.normcase(os.path.abspath(str(lib_path)))
            if key not in seen:
                seen.add(key)
                bases.append(lib_path)
    saves = []
    seen_files = set()
    for base in bases:
        userdata = base / "userdata"
        if not userdata.is_dir():
            continue
        try:
            account_dirs = list(userdata.iterdir())
        except OSError:
            continue
        for account_dir in account_dirs:
            if not account_dir.is_dir():
                continue
            try:
                account_id = int(account_dir.name)
            except ValueError:
                continue
            remote = account_dir / "1217060" / "remote"
            if not remote.is_dir():
                continue
            for save in sorted(remote.glob("user_*.dat")):
                if not save.is_file():
                    continue
                key = os.path.normcase(os.path.abspath(str(save)))
                if key in seen_files:
                    continue
                seen_files.add(key)
                try:
                    stat = save.stat()
                except OSError:
                    continue
                info = names.get(account_id, {})
                saves.append({
                    "path": save,
                    "account": str(account_id),
                    "persona": info.get("persona", ""),
                    "account_name": info.get("account", ""),
                    "mtime": stat.st_mtime,
                    "size": stat.st_size,
                })
    saves.sort(key=lambda item: item["mtime"], reverse=True)
    return saves


def decode_vault(data: dict):
    basic = data.get("基础") or {}
    if not isinstance(basic, dict):
        raise SaveError("存档的基础数据格式不对。")
    keys = list(account_keys(basic))
    value = basic.get("WeaponStore", ...)
    if value is ...:
        return {}, ("absent", keys[0] if keys else None, None, {})
    if isinstance(value, dict):
        return deepcopy(value), ("plain", keys[0] if keys else None, deepcopy(value), deepcopy(value))
    if not isinstance(value, bytes):
        raise SaveError("宝库的存储格式不认识。")
    if not keys:
        raise SaveError("存档里没有账号标识，无法解宝库。")
    last = None
    for key in keys:
        try:
            if not value or len(value) % 8:
                raise SaveError("宝库密文长度不对。")
            body = unpad(_vault_cipher(key).decrypt(value), 8)
            if len(body) < 9 or body[-8:] != _vault_checksum(body[:-8], key):
                raise SaveError("宝库校验失败。")
            stream = io.BytesIO(body[:-8])
            vault = marshal.load(stream)
            if stream.read(1) or not isinstance(vault, dict):
                raise SaveError("宝库内容无法解析。")
            return vault, ("encrypted", key, value, deepcopy(vault))
        except (SaveError, ValueError) as error:
            last = error
    raise SaveError("宝库解密失败：%s" % last)


def encode_vault(data: dict, vault: dict, ctx) -> None:
    kind, key, original_value, original_vault = ctx
    basic = data.setdefault("基础", {})
    if vault == original_vault:
        if kind == "absent":
            basic.pop("WeaponStore", None)
        else:
            basic["WeaponStore"] = deepcopy(original_value)
        return
    if kind == "plain":
        basic["WeaponStore"] = deepcopy(vault)
        return
    if not key:
        raise SaveError("缺少宝库密钥，无法写入。")
    payload = marshal.dumps(vault, 4)
    blob = _vault_cipher(key).encrypt(pad(payload + _vault_checksum(payload, key), 8))
    basic["WeaponStore"] = blob


def new_weapon_record(weapon_id: int) -> dict:
    return {"SID": weapon_id,
            "Com": {"Enhance": {"EH": {}, "TEHI": {}},
                    "Inscription": {"Inscription": [], "SealedIns": []}}}


def validate_save_structure(data: dict, vault: dict, catalog) -> None:
    """校验编辑器会访问到的存档内部结构；通过后才能载入或恢复备份。"""
    basic = data.get("基础")
    if not isinstance(basic, dict):
        raise SaveError("存档的基础数据格式不对。")
    activity = data.get("活动")
    if not isinstance(activity, dict):
        raise SaveError("存档的活动数据格式不对。")
    online = activity.get("OnlineTime")
    if online is not None and (isinstance(online, bool) or not isinstance(online, (int, float))):
        raise SaveError("存档里的游戏时长格式不对。")
    if not isinstance(vault, dict):
        raise SaveError("宝库数据格式不对。")
    for slot, rec in vault.items():
        if type(slot) is not int or slot <= 0:
            raise SaveError("宝库槽位号格式不对。")
        if not isinstance(rec, dict):
            raise SaveError("宝库槽位 %d 的记录格式不对。" % slot)
        sid = rec.get("SID")
        if type(sid) is not int or sid <= 0:
            raise SaveError("宝库槽位 %d 的武器 ID 格式不对。" % slot)
        com = rec.get("Com")
        if not isinstance(com, dict):
            raise SaveError("宝库槽位 %d 的 Com 字段格式不对。" % slot)
        inscription = com.get("Inscription")
        if not isinstance(inscription, dict):
            raise SaveError("宝库槽位 %d 的词条字段格式不对。" % slot)
        for key in ("Inscription", "SealedIns"):
            ids = inscription.get(key)
            if not isinstance(ids, list) or any(type(i) is not int for i in ids):
                raise SaveError("宝库槽位 %d 的 %s 格式不对。" % (slot, key))
        enhance = com.get("Enhance")
        if not isinstance(enhance, dict):
            raise SaveError("宝库槽位 %d 的前缀字段格式不对。" % slot)
        eh = enhance.get("EH")
        if not isinstance(eh, dict):
            raise SaveError("宝库槽位 %d 的前缀列表格式不对。" % slot)
        tehi = enhance.get("TEHI", {})
        if not isinstance(tehi, dict):
            raise SaveError("宝库槽位 %d 的 TEHI 字段格式不对。" % slot)
        for pid, props in eh.items():
            if type(pid) is not int or not isinstance(props, dict):
                raise SaveError("宝库槽位 %d 的前缀记录格式不对。" % slot)
            info = catalog.prefixes.get(pid)
            if info is None:
                continue
            stat_key = info.get("stat_key")
            pair = props.get(stat_key)
            index = int(info.get("component_index", 0))
            if not isinstance(pair, (list, tuple)) or len(pair) <= index:
                raise SaveError("宝库槽位 %d 的前缀数值格式不对。" % slot)
            for value in pair:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise SaveError("宝库槽位 %d 的前缀数值格式不对。" % slot)


# ---------------------------------------------------------------- 目录数据
class Catalog:
    def __init__(self, path: Path):
        raw = json.loads(path.read_text(encoding="utf-8"))
        self.weapons = {int(w["id"]): w for w in raw.get("weapons", [])}
        self.inscriptions = {int(i["id"]): i for i in raw.get("inscriptions", [])}
        self.prefixes = {int(p["id"]): p for p in raw.get("prefixes", [])}
        limits = raw.get("limits") or {}
        self.max_inscriptions = int(limits.get("max_inscriptions", 6))
        self.max_exclusive = int(limits.get("max_exclusive", 3))
        self.max_gemini = int(limits.get("max_gemini", 1))
        meta = raw.get("metadata") or {}
        self.capacity = int(meta.get("base_vault_capacity", 16))

    def weapon_name(self, wid: int) -> str:
        w = self.weapons.get(wid)
        return w["name"] if w else "未知武器 #%d" % wid

    def inscriptions_for(self, wid: int):
        out = []
        for iid, info in self.inscriptions.items():
            allowed = info.get("weapon_ids")
            if allowed is None or wid in allowed:
                out.append(info)
        order = {"双子": 0, "橙色": 1, "紫色": 2, "蓝色": 3, "绿色": 4}
        out.sort(key=lambda x: (order.get(x.get("quality"), 9), x["id"]))
        return out


# ---------------------------------------------------------------- 文档
class SaveDoc:
    def __init__(self, path: Path, raw: bytes, data: dict, catalog: Catalog):
        self.path = path
        self.original_raw = raw
        self.original = deepcopy(data)
        self.data = data
        self.catalog = catalog
        self.vault, self.ctx = decode_vault(data)
        self.vault_backup = deepcopy(self.vault)
        self.cash = (data.get("活动") or {}).get("Cash", 0)

    @classmethod
    def load(cls, path: Path, catalog: Catalog):
        raw = path.read_bytes()
        data = decode_save(raw)
        doc = cls(path, raw, data, catalog)
        if type((data.get("活动") or {}).get("Cash")) is not int:
            raise SaveError("存档里的精魄字段格式不对。")
        validate_save_structure(doc.data, doc.vault, catalog)
        return doc

    # -- 查询
    def base(self, key, default=None):
        return (self.data.get("基础") or {}).get(key, default)

    def active(self, key, default=None):
        return (self.data.get("活动") or {}).get(key, default)

    def slots(self):
        return sorted(self.vault)

    def weapon_in(self, slot):
        rec = self.vault.get(slot)
        return rec if rec else None

    def weapon_id(self, slot):
        rec = self.weapon_in(slot)
        return rec.get("SID") if rec else None

    def inscriptions_of(self, slot):
        rec = self.weapon_in(slot) or {}
        return list(((rec.get("Com") or {}).get("Inscription") or {}).get("Inscription") or [])

    def prefix_of(self, slot):
        return prefix_from_record(self.weapon_in(slot) or {}, self.catalog)

    def new_slot(self):
        cap = max(self.catalog.capacity, max(self.vault, default=0))
        for slot in range(1, cap + 1):
            if not self.vault.get(slot):
                return slot
        raise SaveError("宝库 %d 个槽位都满了，先删一把。" % cap)

    # -- 修改
    def apply(self, slot, weapon_id, inscriptions, prefix_id, prefix_value,
              tolerate_existing=False):
        self._validate(slot, weapon_id, inscriptions, prefix_id, prefix_value,
                       tolerate_existing=tolerate_existing)
        old_rec = self.vault.get(slot)
        same_weapon = bool(old_rec and old_rec.get("SID") == weapon_id)
        rec = deepcopy(old_rec) if same_weapon else new_weapon_record(weapon_id)
        com = rec.setdefault("Com", {})
        ins = com.setdefault("Inscription", {})
        old_ins = list(ins.get("Inscription") or [])
        if list(inscriptions) != old_ins:
            ins["Inscription"] = list(inscriptions)
            sealed = ins.get("SealedIns") or []
            if set(inscriptions) & set(sealed):
                ins["SealedIns"] = []
        enhance = com.setdefault("Enhance", {})
        cur_pid, cur_val = self.prefix_of(slot) if same_weapon else (None, None)
        if prefix_id != cur_pid or prefix_value != cur_val:
            if not prefix_id:
                enhance["EH"] = {}
            else:
                info = self.catalog.prefixes.get(prefix_id)
                if info is None:
                    raise SaveError("这个前缀不在目录里。")
                raw_value = int(round(float(prefix_value) * float(info.get("raw_scale", 1))))
                entries = deepcopy(enhance.get("EH") or {}) if prefix_id == cur_pid else {}
                props = deepcopy(entries.get(prefix_id) or {})
                pair = list(props.get(info["stat_key"], (0, 0)))
                pair[int(info.get("component_index", 0))] = raw_value
                props[info["stat_key"]] = tuple(pair)
                entries[prefix_id] = props
                enhance["EH"] = entries
        self.vault[slot] = rec

    def delete(self, slot):
        if not self.vault.get(slot):
            raise SaveError("这个槽是空的。")
        del self.vault[slot]

    # -- 校验
    def _validate(self, slot, weapon_id, inscriptions, prefix_id, prefix_value,
                  tolerate_existing=False):
        cat = self.catalog
        if type(weapon_id) is not int or weapon_id <= 0:
            raise SaveError("请先选一把武器。")
        if weapon_id not in cat.weapons:
            old = self.vault.get(slot) or {}
            if old.get("SID") != weapon_id:
                raise SaveError("武器 #%d 不在目录里。" % weapon_id)
        if not isinstance(inscriptions, (list, tuple)):
            raise SaveError("词条列表格式不对。")
        old_rec = self.vault.get(slot) or {}
        old_ins = self.inscriptions_of(slot) if old_rec else []
        tolerant = False
        if tolerate_existing and old_rec and old_rec.get("SID") == weapon_id:
            try:
                tolerant = Counter(inscriptions) <= Counter(old_ins)
            except TypeError:
                tolerant = False
        if len(inscriptions) > cat.max_inscriptions and not tolerant:
            raise SaveError("最多 %d 条词条。" % cat.max_inscriptions)
        if len(set(inscriptions)) != len(inscriptions) and not tolerant:
            raise SaveError("同一条词条不能重复。")
        gemini = orange = 0
        for iid in inscriptions:
            if type(iid) is not int:
                raise SaveError("词条 ID 必须是整数。")
            info = cat.inscriptions.get(iid)
            if info is None:
                if iid not in self.inscriptions_of(slot) or old_rec.get("SID") != weapon_id:
                    raise SaveError("词条 #%d 不在目录里，不能新增。" % iid)
                continue
            allowed = info.get("weapon_ids")
            if allowed is not None and weapon_id not in allowed and not tolerant:
                raise SaveError("“%s”不适配这把武器。" % (info.get("name") or iid))
            if info.get("quality") == "双子":
                gemini += 1
            if info.get("quality") == "橙色":
                orange += 1
            for other in info.get("exclude_ids") or []:
                if other in inscriptions and not tolerant:
                    raise SaveError("“%s”和“%s”互斥。" % (
                        info.get("name") or iid,
                        (cat.inscriptions.get(other) or {}).get("name") or other))
        if gemini > cat.max_gemini and not tolerant:
            raise SaveError("最多 %d 条双子词条。" % cat.max_gemini)
        if orange > cat.max_exclusive and not tolerant:
            raise SaveError("最多 %d 条橙色词条。" % cat.max_exclusive)
        if prefix_id:
            info = cat.prefixes.get(prefix_id)
            if not info:
                # 未来版本的前缀：目录里还不认识，原样保留（不能改数值，也不能换武器）
                rec = self.vault.get(slot) or {}
                eh = ((rec.get("Com") or {}).get("Enhance") or {}).get("EH") or {}
                if prefix_id not in eh or rec.get("SID") != weapon_id or prefix_value is not None:
                    raise SaveError("这个前缀不在目录里。")
                return
            allowed = info.get("weapon_ids")
            if allowed is not None and weapon_id not in allowed:
                raise SaveError("这个前缀不适配这把武器。")
            if prefix_value is None:
                raise SaveError("请填前缀数值。")
            try:
                value = float(prefix_value)
            except (TypeError, ValueError):
                raise SaveError("前缀数值要填数字。")
            old_pid, old_val = prefix_from_record(old_rec, cat)
            unchanged = False
            if prefix_id == old_pid and old_val is not None:
                try:
                    unchanged = abs(float(prefix_value) - float(old_val)) <= 1e-9
                except (TypeError, ValueError):
                    unchanged = False
            if not (float(info["min"]) - 1e-9 <= value <= float(info["max"]) + 1e-9) and not unchanged:
                raise SaveError("%s 的范围是 %s–%s%s。" % (
                    info.get("name"), info["min"], info["max"], info.get("unit", "")))

    # -- 导出
    def build_bytes(self):
        if int(self.cash) == self.original.get("活动", {}).get("Cash") and self.vault == self.vault_backup:
            return self.original_raw
        out = deepcopy(self.original)
        out.setdefault("活动", {})["Cash"] = int(self.cash)
        encode_vault(out, self.vault, self.ctx)
        raw = encode_save(out)
        check = decode_save(raw)
        vault2, _ = decode_vault(check)
        if vault2 != self.vault:
            raise SaveError("导出后回读校验失败，未保存。")
        check.setdefault("活动", {})["Cash"] = self.original.get("活动", {}).get("Cash")
        if "WeaponStore" in (self.original.get("基础") or {}):
            check["基础"]["WeaponStore"] = self.original["基础"]["WeaponStore"]
        else:
            check.get("基础", {}).pop("WeaponStore", None)
        if check != self.original:
            raise SaveError("检测到目标之外的数据被改动了，未保存。")
        return raw

    def save_to(self, path: Path, backup: bool = False):
        raw = self.build_bytes()
        path = Path(path)
        if backup and path.exists():
            shutil.copy2(path, _unique_backup_path(path))
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_bytes(raw)
        os.replace(tmp, path)
        return raw
