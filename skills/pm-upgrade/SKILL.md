---
name: pm-upgrade
description: 一键检查并升级 PM-OS 至最新版本，或开启/关闭 24h 后台自动升级（兼容 Claude Code Marketplace、Antigravity 原生插件及 Cursor/Codex/Windsurf 等 IDE 技能目录）。当用户说“升级 pm-os”“更新工作流”“开启自动升级”“/pm-upgrade”时使用。
---

# PM-OS 升级与自动更新向导

请按用户诉求定位并运行本插件自带脚本 `../../scripts/pm_os_update.py`（若跨端复制安装找不到 `scripts/` 目录，可直接执行远程一键覆盖升级脚本）：

1. **检查与立即升级（默认）**：
   ```bash
   python3 <插件根目录>/scripts/pm_os_update.py --apply --force
   ```
   若无本地 `pm_os_update.py`，则在 macOS/Linux 运行 `curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash`（Windows 运行 `irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex`）。
2. **开启 / 关闭 24h 自动后台升级**：
   - 开启：`python3 <插件根目录>/scripts/pm_os_update.py --enable-auto`（将在 `~/.pm-os-update.json` 记录 `auto_update: true`，后续每 24h 检测到新版时自动后台同步，下一会话生效）
   - 关闭：`python3 <插件根目录>/scripts/pm_os_update.py --disable-auto`
3. **Claude Code 官方 Marketplace 自动更新提示**：
   告知用户若通过 `/plugin marketplace add eltonliz/pm-os` 安装，还可在 Claude Code `/plugin` → Marketplaces → `pm-os-marketplace` 中打开原生 **Auto-update** 开关。
