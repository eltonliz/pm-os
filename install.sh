#!/usr/bin/env bash
# ==============================================================================
# PM-OS 2.1 一键安装脚本（macOS / Linux）
# 支持所有主流 AI IDE 直接从 GitHub 安装调用（Skills + Commands + Subagents）。
#
# 用法：
#   curl -fsSL https://raw.githubusercontent.com/eltonliz/pm-os/main/install.sh | bash
#   # 或者自定义仓库 / 安装到全部目标目录：
#   PM_OS_REPO="your-org/pm-os" bash install.sh --all
# ==============================================================================
set -euo pipefail

REPO="${PM_OS_REPO:-eltonliz/pm-os}"
BRANCH="${PM_OS_BRANCH:-main}"
INSTALL_ALL=false
DRY_RUN=false

for arg in "$@"; do
  case "$arg" in
    --all) INSTALL_ALL=true ;;
    --dry-run) DRY_RUN=true ;;
    -h|--help)
      echo "用法: install.sh [--all] [--dry-run]"
      echo "  默认自动检测本机已安装的 AI IDE 目录并安装全部 12 个 PM Skills（Claude Code 同步安装 Commands + Subagents）。"
      echo "  --all: 强制安装到所有支持的全局 IDE 技能目录。"
      exit 0
      ;;
  esac
done

TMP_DIR=""
cleanup() {
  if [ -n "$TMP_DIR" ] && [ -d "$TMP_DIR" ]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

# 优先检测是否已在本地目录内执行，否则从 GitHub 直接下载压缩包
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
    echo "   [dry-run] ${label} → ${target_dir} (${#SKILL_LIST[@]} skills，未写入)"
    return 0
  fi
  mkdir -p "$target_dir"
  for s in "${SKILL_LIST[@]}"; do
    if [ -d "$target_dir/$s" ]; then
      mv "$target_dir/$s" "$target_dir/$s.bak-$(date +%Y%m%d%H%M%S)"
    fi
    cp -R "$SRC_SKILLS/$s" "$target_dir/$s"
  done
  chmod +x "$target_dir/pm-prd/scripts/domain_match.py" "$target_dir/pm-handoff/scripts/render_prd.py" 2>/dev/null || true
  echo "   ✅ ${label} → ${target_dir} (${#SKILL_LIST[@]} skills)"
}

echo ""
echo "🚀 正在安装 PM-OS 2.1 五层工作流（${#SKILL_LIST[@]} Skills + Commands + Subagents）..."
install_to_dir "Universal / Antigravity / Codex" "$HOME/.agents/skills"
install_to_dir "Claude Code"                    "$HOME/.claude/skills"
install_to_dir "OpenAI Codex"                   "$HOME/.codex/skills"
install_to_dir "Cursor"                         "$HOME/.cursor/skills"
install_to_dir "Trae (字节)"                    "$HOME/.trae/skills"
install_to_dir "CodeBuddy (腾讯)"               "$HOME/.codebuddy/skills"
install_to_dir "Qoder (阿里)"                   "$HOME/.qoder/skills"

# 同步 Claude Code 快捷命令与 4 个独立专业 Subagent
if [ "$DRY_RUN" = false ] && { [ -d "$HOME/.claude" ] || [ "$INSTALL_ALL" = true ]; }; then
  if [ -d "$SRC_ROOT/commands" ]; then
    mkdir -p "$HOME/.claude/commands"
    cp "$SRC_ROOT"/commands/pm-*.md "$HOME/.claude/commands/"
    echo "   ✅ Claude Code Commands → $HOME/.claude/commands (8 commands)"
  fi
  if [ -d "$SRC_ROOT/agents-claude" ]; then
    mkdir -p "$HOME/.claude/agents"
    cp "$SRC_ROOT"/agents-claude/*.md "$HOME/.claude/agents/"
    echo "   ✅ Claude Code Subagents → $HOME/.claude/agents (4 reviewers)"
  fi
fi

echo ""
echo "💡 提示：如需启用完整 5 层插件模式（含无感质量护栏 Hooks + Playwright/Context7 MCP）："
echo "   - Claude Code : /plugin marketplace add ${REPO} && /plugin install pm-os"
echo "   - Antigravity : agy plugin install https://github.com/${REPO}"
echo ""
echo "🎉 安装完成！无需配置项目，现在打开任意文件夹直接对 AI 说："
echo "   「/pm-run 给会员积分体系跑一套完整产品流程」"
echo "   「用 pm-redteam 拉起 4 个独立角色给这份 PRD 挑刺」"
echo "   「用 pm-handoff 把这份 PRD 导出成交互式 HTML」"
