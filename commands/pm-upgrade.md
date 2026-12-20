---
description: 一键检查并升级本机 PM-OS 插件/Skills 至 GitHub 最新版，并支持开启或关闭 24h 自动后台升级。
argument-hint: "[--enable-auto | --disable-auto | --check]"
---

请执行 PM-OS 自升级工具检查/更新本机插件与所有已安装 IDE 的 `pm-*` Skills（按当前宿主定位 `<PM-OS插件根目录>/scripts/pm_os_update.py`；若找不到则执行全局 `curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash`）：

- 若用户未指定参数：执行 `python3 <PM-OS插件根目录>/scripts/pm_os_update.py --apply --force` 立即更新全部位置，并询问是否运行 `--enable-auto` 开启 24h 自动升级。
- 若参数含 `--enable-auto` / `--disable-auto` / `--check`：透传对应参数执行。

用户输入：$ARGUMENTS
