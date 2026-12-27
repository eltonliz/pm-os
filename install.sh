#!/usr/bin/env bash
# ==============================================================================
# PM-OS 3.8 一键安装脚本（macOS / Linux）
# 支持所有主流 AI IDE 从 GitHub 或本地源码安装 Skills（Claude Code 同步安装 Commands + Subagents）。
# 如需完整 5 层原生插件（含 Hooks + MCP），请使用 /plugin install 或 agy plugin install。
#
# 用法：
#   curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash
#   bash install.sh [--all] [--dry-run] [--uninstall]
# ==============================================================================
set -euo pipefail

REPO="${PM_OS_REPO:-eltonliz/pm-os}"
BRANCH="${PM_OS_BRANCH:-main}"
INSTALL_ALL=false
DRY_RUN=false
UNINSTALL=false
AUTO_UPDATE=false
FORCE_AGENTS=false

for arg in "$@"; do
  case "$arg" in
    --all) INSTALL_ALL=true ;;
    --dry-run) DRY_RUN=true ;;
    --uninstall) UNINSTALL=true ;;
    --auto-update) AUTO_UPDATE=true ;;
    --force-agents) FORCE_AGENTS=true ;;
    -h|--help)
      echo "用法: install.sh [--all] [--force-agents] [--dry-run] [--auto-update] [--uninstall]"
      echo "  默认自动检测本机已安装的 AI IDE 目录并安装全部 PM-OS Skills（Claude Code 同步安装 Commands + Subagents）。"
      echo "  --all         : 强制安装到所有支持的全局 IDE 技能目录。"
      echo "  --auto-update : 同步写入 ~/.pm-os-update.json 开启每 24h 自动后台检查升级。"
      echo "  --dry-run     : 仅预览将执行的操作，不修改任何文件。"
      echo "  --uninstall   : 从已安装的 IDE 目录卸载 PM-OS 的 pm-* Skills / Commands / Subagents。"
      exit 0
      ;;
    *)
      echo "❌ 未知参数：$arg（使用 --help 查看用法）" >&2
      exit 1
      ;;
  esac
done

PM_OS_SKILLS=(
  "pm-change"
  "pm-demo-qa"
  "pm-discover"
  "pm-domain-learn"
  "pm-handoff"
  "pm-launch"
  "pm-memory"
  "pm-pitfalls"
  "pm-plan"
  "pm-prd"
  "pm-prototype"
  "pm-redteam"
  "pm-upgrade"
  "pm-ux"
  "pm-workflow"
)
PM_OS_LEGACY_SKILLS=(
  "pm-run"
)
PM_OS_COMMANDS=(
  "pm-brainstorm.md"
  "pm-change.md"
  "pm-handoff.md"
  "pm-learn.md"
  "pm-launch.md"
  "pm-pitfalls.md"
  "pm-prd.md"
  "pm-prototype.md"
  "pm-qa.md"
  "pm-redteam.md"
  "pm-run.md"
  "pm-save.md"
  "pm-upgrade.md"
)
PM_OS_AGENTS=(
  "ai-eval-reviewer.md"
  "arch-reviewer.md"
  "compliance-reviewer.md"
  "redteam-breaker.md"
  "redteam-bypasser.md"
  "ux-reviewer.md"
)

IDE_LABELS=(
  "Universal / Antigravity / Codex"
  "Claude Code"
  "OpenAI Codex"
  "Cursor"
  "Windsurf"
  "Trae (字节)"
  "Trae CN (字节国内版)"
  "CodeBuddy (腾讯)"
  "WorkBuddy (腾讯)"
  "Qoder (阿里)"
)
IDE_DIRS=(
  "$HOME/.agents/skills"
  "$HOME/.claude/skills"
  "$HOME/.codex/skills"
  "$HOME/.cursor/skills"
  "$HOME/.codeium/windsurf/skills"
  "$HOME/.trae/skills"
  "$HOME/.trae-cn/skills"
  "$HOME/.codebuddy/skills"
  "$HOME/.workbuddy/skills"
  "$HOME/.qoder/skills"
)

if [ "$UNINSTALL" = true ]; then
  echo "🧹 正在卸载 PM-OS 已安装的 Skills / Commands / Subagents..."
  for i in "${!IDE_DIRS[@]}"; do
    dir="${IDE_DIRS[$i]}"
    label="${IDE_LABELS[$i]}"
    if [ -d "$dir" ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "   [dry-run] 将清理 ${label} (${dir} 下的 PM-OS ${#PM_OS_SKILLS[@]} 个技能)"
      else
        for s in "${PM_OS_SKILLS[@]}" "${PM_OS_LEGACY_SKILLS[@]}"; do
          rm -rf "${dir:?}/$s"
        done
        echo "   ✅ 已清理 ${label} → ${dir}"
      fi
    fi
  done
  EXTRA_UNINSTALL=("$HOME/.agents/pm-os-rules.md" "$HOME/.pm-os-update.json")
  for cmd in "${PM_OS_COMMANDS[@]}"; do
    EXTRA_UNINSTALL+=("$HOME/.claude/commands/$cmd")
  done
  for ag in "${PM_OS_AGENTS[@]}"; do
    EXTRA_UNINSTALL+=("$HOME/.claude/agents/$ag")
  done
  for extra in "${EXTRA_UNINSTALL[@]}"; do
    if [ -e "$extra" ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "   [dry-run] 将删除 $extra"
      else
        rm -f "$extra"
      fi
    fi
  done
  if [ -d "$HOME/.pm-os-updater" ]; then
    if [ "$DRY_RUN" = true ]; then
      echo "   [dry-run] 将删除 $HOME/.pm-os-updater"
    else
      rm -rf "$HOME/.pm-os-updater"
      echo "   ✅ 已清理 $HOME/.pm-os-updater"
    fi
  fi
  echo "🎉 卸载完成。"
  exit 0
fi

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

SCRIPT_DIR=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd || true)"
fi
if [ -n "$SCRIPT_DIR" ] && [ -d "$SCRIPT_DIR/skills/pm-prd" ]; then
  SRC_ROOT="$SCRIPT_DIR"
  echo "📦 检测到本地 PM-OS 源码：${SRC_ROOT}"
else
  TMP_DIR="$(mktemp -d)"
  TAR_URL="https://github.com/${REPO}/archive/refs/heads/${BRANCH}.tar.gz"
  echo "⬇️  正在从 GitHub 下载 PM-OS (${REPO}@${BRANCH})..."
  curl -fsSL "$TAR_URL" -o "$TMP_DIR/pm-os.tar.gz"
  tar -xzf "$TMP_DIR/pm-os.tar.gz" -C "$TMP_DIR"
  FOUND_SKILLS="$(find "$TMP_DIR" -maxdepth 2 -type d -name "skills" | head -n 1 || true)"
  SRC_ROOT="${FOUND_SKILLS:+$(dirname "$FOUND_SKILLS")}"
  if [ -z "$SRC_ROOT" ] || [ ! -d "$SRC_ROOT/skills" ]; then
    echo "❌ 下载包中未找到 skills/ 目录，请检查仓库地址：${REPO}" >&2
    exit 1
  fi
fi

SRC_SKILLS="$SRC_ROOT/skills"
SKILL_LIST=()
for d in "$SRC_SKILLS"/*; do
  [ -d "$d" ] && [ -f "$d/SKILL.md" ] && SKILL_LIST+=("$(basename "$d")")
done

if [ "${#SKILL_LIST[@]}" -eq 0 ]; then
  echo "❌ 未在 $SRC_SKILLS 中找到任何 pm-* Skill" >&2
  exit 1
fi

install_to_dir() {
  local label="$1"
  local target_dir="$2"
  local parent_dir
  parent_dir="$(dirname "$target_dir")"

  if [ "$INSTALL_ALL" = false ] && [ "$target_dir" != "$HOME/.agents/skills" ] && [ ! -d "$parent_dir" ]; then
    echo "   ⏭  跳过 ${label}（未检测到 ${parent_dir}）"
    return 0
  fi

  # 避免与 Antigravity 原生插件产生 15 对重名 Skill 冲突：检测到原生插件时默认去重并清理旧 ~/.agents/skills/pm-* 副本
  if [ "$target_dir" = "$HOME/.agents/skills" ] && [ "$INSTALL_ALL" = false ] && [ "$FORCE_AGENTS" = false ] && [ -f "$HOME/.gemini/config/plugins/pm-os/skills/pm-prd/SKILL.md" ]; then
    if [ "$DRY_RUN" = true ]; then
      echo "   [dry-run] 检测到 Antigravity 原生插件，跳过双写 ${target_dir} 并清理重复 pm-* 副本"
    else
      if [ -d "$target_dir" ]; then
        for s in "${PM_OS_SKILLS[@]}" "${PM_OS_LEGACY_SKILLS[@]}"; do
          rm -rf "${target_dir:?}/$s"
        done
      fi
      echo "   ⏭  已检测到 Antigravity 原生插件（~/.gemini/config/plugins/pm-os），跳过双写 ${target_dir} 并清理旧重复副本（如需强制双写请加 --force-agents）"
    fi
    return 0
  fi

  if [ "$DRY_RUN" = true ]; then
    echo "   [dry-run] ${label} → ${target_dir} (${#SKILL_LIST[@]} skills)"
    return 0
  fi

  mkdir -p "$target_dir"
  for legacy in "${PM_OS_LEGACY_SKILLS[@]}"; do
    rm -rf "${target_dir:?}/$legacy"
  done
  for s in "${SKILL_LIST[@]}"; do
    rm -rf "${target_dir:?}/$s"
    cp -R "$SRC_SKILLS/$s" "$target_dir/$s"
    find "$target_dir/$s" \( -name '.DS_Store' -o -name '__pycache__' \) -exec rm -rf {} + 2>/dev/null || true
  done
  # 跨端安装没有仓库根 scripts/，把避坑引擎复制到技能内部供 spec_lint / pm-pitfalls 定位。
  if [ -f "$SRC_ROOT/scripts/pitfall_engine.py" ]; then
    for s in pm-prd pm-pitfalls; do
      if [ -d "$target_dir/$s" ]; then
        mkdir -p "$target_dir/$s/scripts"
        cp "$SRC_ROOT/scripts/pitfall_engine.py" "$target_dir/$s/scripts/pitfall_engine.py"
      fi
    done
  fi
  find "$target_dir" -path '*/scripts/*.py' -exec chmod +x {} + 2>/dev/null || true
  echo "   ✅ ${label} → ${target_dir} (${#SKILL_LIST[@]} skills)"
}

PM_OS_VER="$(tr -d '[:space:]' < "$SRC_ROOT/VERSION" 2>/dev/null || echo "3.8")"
echo ""
echo "🚀 正在安装 PM-OS ${PM_OS_VER} 跨端核心套件（${#SKILL_LIST[@]} Skills；Claude Code 同步 Commands + Subagents）..."
for i in "${!IDE_DIRS[@]}"; do
  install_to_dir "${IDE_LABELS[$i]}" "${IDE_DIRS[$i]}"
done

# 同步核心协作规则参考（不覆盖用户已有 AGENTS.md）
if [ -f "$SRC_ROOT/rules/AGENTS.md" ]; then
  if [ "$DRY_RUN" = true ]; then
    echo "   [dry-run] 协作规则参考 → $HOME/.agents/pm-os-rules.md"
  else
    mkdir -p "$HOME/.agents"
    cp "$SRC_ROOT/rules/AGENTS.md" "$HOME/.agents/pm-os-rules.md"
    echo "   ✅ 协作规则参考 → $HOME/.agents/pm-os-rules.md"
  fi
fi

# 同步 Claude Code 快捷命令与独立专业 Subagent（4 常驻 + 2 按需）
if [ -d "$HOME/.claude" ] || [ "$INSTALL_ALL" = true ]; then
  if [ -d "$SRC_ROOT/commands" ]; then
    CMD_FILES=()
    for f in "$SRC_ROOT"/commands/pm-*.md; do
      [ -f "$f" ] && CMD_FILES+=("$f")
    done
    if [ "${#CMD_FILES[@]}" -gt 0 ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "   [dry-run] Claude Code Commands → $HOME/.claude/commands (${#CMD_FILES[@]} commands)"
      else
        mkdir -p "$HOME/.claude/commands"
        cp "${CMD_FILES[@]}" "$HOME/.claude/commands/"
        echo "   ✅ Claude Code Commands → $HOME/.claude/commands (${#CMD_FILES[@]} commands)"
      fi
    fi
  fi
  if [ -d "$SRC_ROOT/agents" ]; then
    AGENT_FILES=()
    for f in "$SRC_ROOT"/agents/*.md; do
      [ -f "$f" ] && AGENT_FILES+=("$f")
    done
    if [ "${#AGENT_FILES[@]}" -gt 0 ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "   [dry-run] Claude Code Subagents → $HOME/.claude/agents (${#AGENT_FILES[@]} reviewers)"
      else
        mkdir -p "$HOME/.claude/agents"
        cp "${AGENT_FILES[@]}" "$HOME/.claude/agents/"
        echo "   ✅ Claude Code Subagents → $HOME/.claude/agents (${#AGENT_FILES[@]} reviewers)"
      fi
    fi
  fi
fi

  # 同步保留 ~/.pm-os-updater/pm_os_update.py 供跨端自更新（并按 --auto-update 写入策略）
  if [ -f "$SRC_ROOT/scripts/pm_os_update.py" ] && [ "$DRY_RUN" = false ]; then
    mkdir -p "$HOME/.pm-os-updater"
    cp "$SRC_ROOT/scripts/pm_os_update.py" "$HOME/.pm-os-updater/pm_os_update.py"
    [ -f "$SRC_ROOT/VERSION" ] && cp "$SRC_ROOT/VERSION" "$HOME/.pm-os-updater/VERSION"
    if [ "$AUTO_UPDATE" = true ]; then
      python3 "$HOME/.pm-os-updater/pm_os_update.py" --enable-auto || true
    fi
  fi

echo ""
echo "💡 提示：本脚本安装 Skills / Rules / Commands / Subagents；如需完整 5 层原生插件（含 Hooks + Playwright/Context7 MCP）："
echo "   - Claude Code : /plugin marketplace add ${REPO} && /plugin install pm-os"
echo "   - Antigravity : agy plugin install https://github.com/${REPO}"
echo ""
echo "🎉 安装完成！无需配置项目，现在打开任意文件夹直接对 AI 说："
echo "   「/pm-run 给会员积分体系跑一套完整产品流程」"
echo "   「用 pm-redteam 拉起独立红队给这份 PRD 挑刺」"
echo "   「用 pm-handoff 把这份 PRD 导出成交互式 HTML」"
