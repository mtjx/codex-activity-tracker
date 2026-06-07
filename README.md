# Codex Tracker

本地 Codex 行为追踪器，用于记录和查看 Codex 会话、项目文件变化、Git 状态和手动任务记录。

## 快速开始

```powershell
conda activate codex-tracker
python -m codex_tracker.app
```

启动后打开：

```text
http://127.0.0.1:8765
```

也可以双击项目根目录下的 `Codex Tracker.cmd` 打开桌面启动器。

## 当前能力

- 导入 `C:\Users\<你>\.codex\sessions` 下的 Codex 会话 JSONL 文件
- 扫描当前项目目录的文件快照
- 读取 Git 状态和 diff 摘要
- 使用 SQLite 保存在本项目的 `data\tracker.sqlite`
- 提供本地 Web UI：时间线、搜索、来源筛选、项目筛选
- 提供日历视图：按天查看任务摘要，点击日期查看详情
- 提供项目视图：按 `project_path` 自动归档项目，查看项目当前情况和历史进展
- 提供 API 手动触发扫描和导入

## 常用命令

```powershell
# 启动服务
conda activate codex-tracker
python -m codex_tracker.app

# 只导入 Codex 会话
python -m codex_tracker.cli import-codex

# 扫描当前项目
python -m codex_tracker.cli scan-project .

# 安装桌面快捷方式
powershell -ExecutionPolicy Bypass -File scripts\install_desktop_shortcut.ps1
```

## 说明

第一版采用旁路采集策略：读取 Codex 本地会话文件，同时扫描项目文件和 Git 状态。后续可以继续扩展为后台常驻监听、托盘程序、自动摘要和全文检索。
