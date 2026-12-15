# 阿绮（GPT 6.3 Astra）× 小满（DS V4.1 Flash 1214） · 仅供学习交流，禁止售卖及变相收费。分享请保留署名和使用声明。详见使用声明.txt。
"""从本机安装的 Steam 游戏读取图标。只在编辑器目录写入 PNG。"""
from pathlib import Path
from tempfile import NamedTemporaryFile

from gunfire_core import _steam_library_folders, _steam_roots_from_registry


def find_bundles(folder=None):
    """接受安装目录或 assetbundles 目录，也可从 Steam 库自动定位。"""
    if folder is not None:
        roots = [Path(folder)]
    else:
        libraries = set()
        for steam in _steam_roots_from_registry():
            libraries.add(steam)
            libraries.update(map(Path, _steam_library_folders(steam)))
        roots = [p / "steamapps/common/Gunfire Reborn" for p in sorted(libraries)]
    for root in roots:
        for path in (root / "Gunfire Reborn_Data/StreamingAssets/assetbundles", root):
            if all((path / name).is_file() for name in ("data448", "data509")):
                return path
    return None


def read_images(folder, wanted):
    # UnityPy 1.25.4 在导入贴图模块时会连带加载音频导出器。
    # 便携版只读取 Texture2D，不打包 FMOD 和音频导出器。
    import sys
    from types import ModuleType
    if getattr(sys, "frozen", False):
        audio = "UnityPy.export.AudioClipConverter"
        sys.modules.setdefault(audio, ModuleType(audio))
    import UnityPy

    for name in ("data448", "data509"):
        with (folder / name).open("rb") as stream:
            raw = stream.read(8 * 1024 * 1024 + 1)
        start = raw.find(b"UnityFS\0", 0, 1024)
        if start < 0 or len(raw) > 8 * 1024 * 1024:
            raise ValueError("游戏资源格式不匹配，请检查游戏版本。")
        bundle = UnityPy.load(raw[start:])
        for obj in bundle.objects:
            if obj.type.name != "Texture2D":
                continue
            key = obj.peek_name()
            if key not in wanted:
                continue
            texture = obj.read()
            if (texture.m_Width, texture.m_Height) == (300, 300):
                yield key, texture.image


def import_icons(folder, target, weapon_ids):
    """只生成目录内缺失的图标，保留用户自备的图片。"""
    wanted = {str(int(wid)) for wid in weapon_ids}
    wanted = {key for key in wanted if not (target / (key + ".png")).exists()}
    if not wanted:
        return 0, 0
    added = 0
    for key, image in read_images(folder, wanted):
        if key not in wanted:
            continue
        target.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target, delete=False) as out:
            temp = Path(out.name)
        try:
            image.save(temp, format="PNG")
            dest = target / (key + ".png")
            if not dest.exists():
                temp.rename(dest)
                added += 1
            wanted.remove(key)
        finally:
            temp.unlink(missing_ok=True)
    return added, len(wanted)
