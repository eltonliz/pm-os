#!/usr/bin/env bash
# ==============================================================================
# PM-OS 3.0 一键安装脚本（macOS / Linux）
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

for arg in "$@"; do
  case "$arg" in
    --all) INSTALL_ALL=true ;;
    --dry-run) DRY_RUN=true ;;
    --uninstall) UNINSTALL=true ;;
    -h|--help)
      echo "用法: install.sh [--all] [--dry-run] [--uninstall]"
      echo "  默认自动检测本机已安装的 AI IDE 目录并安装全部 11 个 PM Skills（Claude Code 同步安装 Commands + Subagents）。"
      echo "  --all       : 强制安装到所有支持的全局 IDE 技能目录。"
      echo "  --dry-run   : 仅预览将执行的操作，不修改任何文件。"
      echo "  --uninstall : 从已安装的 IDE 目录卸载 PM-OS 的 pm-* Skills / Commands / Subagents。"
      exit 0
      ;;
  esac
done

IDE_LABELS=(
  "Universal / Antigravity / Codex"
  "Claude Code"
  "OpenAI Codex"
  "Cursor"
  "Windsurf"
  "Trae (字节)"
  "CodeBuddy (腾讯)"
  "Qoder (阿里)"
)
IDE_DIRS=(
  "$HOME/.agents/skills"
  "$HOME/.claude/skills"
  "$HOME/.codex/skills"
  "$HOME/.cursor/skills"
  "$HOME/.codeium/windsurf/skills"
  "$HOME/.trae/skills"
  "$HOME/.codebuddy/skills"
  "$HOME/.qoder/skills"
)

if [ "$UNINSTALL" = true ]; then
  echo "🧹 正在卸载 PM-OS 3.0 已安装的 Skills / Commands / Subagents..."
  for i in "${!IDE_DIRS[@]}"; do
    dir="${IDE_DIRS[$i]}"
    label="${IDE_LABELS[$i]}"
    if [ -d "$dir" ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "   [dry-run] 将清理 ${label} (${dir}/pm-*)"
      else
        rm -rf "$dir"/pm-*
        echo "   ✅ 已清理 ${label} → ${dir}"
      fi
    fi
  done
  for extra in "$HOME/.claude/commands/pm-"*.md "$HOME/.claude/agents/arch-reviewer.md" "$HOME/.claude/agents/redteam-breaker.md" "$HOME/.claude/agents/redteam-bypasser.md" "$HOME/.claude/agents/ux-reviewer.md" "$HOME/.claude/agents/ai-eval-reviewer.md" "$HOME/.claude/agents/compliance-reviewer.md" "$HOME/.agents/pm-os-rules.md"; do
    if [ -e "$extra" ]; then
      if [ "$DRY_RUN" = true ]; then
        echo "   [dry-run] 将删除 $extra"
      else
        rm -f "$extra"
      fi
    fi
  done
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

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || true)"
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
for d in "$SRC_SKILLS"/pm-*; do
  [ -f "$d/SKILL.md" ] && SKILL_LIST+=("$(basename "$d")")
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

  if [ "$DRY_RUN" = true ]; then
    echo "   [dry-run] ${label} → ${target_dir} (${#SKILL_LIST[@]} skills)"
    return 0
  fi

  mkdir -p "$target_dir"
  for s in "${SKILL_LIST[@]}"; do
    rm -rf "$target_dir/$s"
    cp -R "$SRC_SKILLS/$s" "$target_dir/$s"
  done
  chmod +x "$target_dir/pm-prd/scripts/domain_match.py" "$target_dir/pm-prd/scripts/spec_lint.py" "$target_dir/pm-prd/scripts/spec_to_prd.py" "$target_dir/pm-change/scripts/baseline_extract.py" "$target_dir/pm-change/scripts/spec_diff.py" "$target_dir/pm-redteam/scripts/gen_attack_tests.py" "$target_dir/pm-handoff/scripts/render_prd.py" 2>/dev/null || true
  echo "   ✅ ${label} → ${target_dir} (${#SKILL_LIST[@]} skills)"
}

echo ""
echo "🚀 正在安装 PM-OS 3.0 跨端核心套件（${#SKILL_LIST[@]} Skills；Claude Code 同步 Commands + Subagents）..."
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

# 同步 Claude Code 快捷命令与 6 个独立专业 Subagent（4 常驻 + 2 按需）
if [ -d "$HOME/.claude" ] || [ "$INSTALL_ALL" = true ]; then
  if [ -d "$SRC_ROOT/commands" ]; then
    if [ "$DRY_RUN" = true ]; then
      echo "   [dry-run] Claude Code Commands → $HOME/.claude/commands (7 commands)"
    else
      mkdir -p "$HOME/.claude/commands"
      cp "$SRC_ROOT"/commands/pm-*.md "$HOME/.claude/commands/"
      echo "   ✅ Claude Code Commands → $HOME/.claude/commands (7 commands)"
    fi
  fi
  if [ -d "$SRC_ROOT/agents" ]; then
    if [ "$DRY_RUN" = true ]; then
      echo "   [dry-run] Claude Code Subagents → $HOME/.claude/agents (6 reviewers)"
    else
      mkdir -p "$HOME/.claude/agents"
      cp "$SRC_ROOT"/agents/*.md "$HOME/.claude/agents/"
      echo "   ✅ Claude Code Subagents → $HOME/.claude/agents (6 reviewers)"
    fi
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
