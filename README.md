# 阿绮 × 小满 · 枪火重生存档编辑器

**v1.0.0 · 首次公开发布** ｜ Windows · Steam PC 版 · 中文界面

用这个离线工具整理《枪火重生》的神兵宝库。选择一个槽位就能查看前缀和词条，保存前可以逐项核对改动。工具只处理本地存档，不连接游戏进程。

![白天模式下的宝库与词条编辑区，使用模拟存档](day.png)

## 可以做什么

- **管理宝库**　调整精魄，替换、复制或清空槽位，保存和套用配置预设。
- **搭配词条**　按适配条件筛选候选项。当前词条按双子、橙色、蓝色、绿色排列，显示排序不改变存档中的原始顺序。
- **核对改动**　支持撤销、重做、另存为、写入前确认和备份恢复。
- **切换主题**　点顶栏开关切换白天和深夜，下次启动沿用上次的选择。

<details>
<summary>查看深夜模式</summary>

![深夜模式，使用模拟存档](night.png)
</details>

## 第一次运行

在 GitHub 点 **Code → Download ZIP**，解压后在含有 `gunfire_qt.py` 的目录打开 PowerShell。使用 64 位 Python 3.12 执行以下命令。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gunfire_qt.py
```

**请先退出游戏，等 Steam 云同步结束，再单独备份存档。** 只打开自己信任的存档。首次使用建议先“另存为”，再用编辑器重新打开副本核对内容。旧存档、跨账号存档及游戏更新后的新格式可能无法正常读取。遇到报错请保留原件。

更多操作见[使用说明](使用说明.txt)。截图和测试都使用模拟数据。公开源码用编号标识各个物品，不包含从游戏提取的图标。可选的自备图标放在 `icons/<编号>.png`。

## 测试和本地打包

在上面的虚拟环境中运行以下命令。测试会临时生成样例存档，无需安装游戏。

```powershell
.\.venv\Scripts\python.exe test_qt.py
.\.venv\Scripts\python.exe -m pip install pyinstaller==6.22.3
.\.venv\Scripts\python.exe -m PyInstaller GunfireSaveEditor.spec
```

生成的程序位于 `dist/GunfireSaveEditor.exe`。本仓库发布源码，运行依赖由用户在本机安装。PySide6、PyCryptodome 和 PyInstaller 各自的许可见对应项目。

## 反馈问题

请提供游戏版本、操作步骤、预期结果和实际结果。截图请遮住账号、角色名和本机路径，不要公开上传个人存档或备份。

阿绮与小满联合制作的非官方玩家工具，与游戏开发商和发行商无隶属关系。游戏名称、相关商标及游戏内容归各自权利人所有。
