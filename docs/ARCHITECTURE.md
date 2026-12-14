# PM-OS 2.3 体系架构与团队扩展指南

> 本文档面向技术型产品经理、研发负责人与效能工程师，说明 PM-OS 2.3 的**五层插件架构设计原理**、**跨 AI IDE 适配机制**以及**二次定制扩展规范**。

---

## 一、设计演进：从重型规则仓到五层轻盈插件

传统 AI 工作流常见问题是把所有提示词、门禁和标准塞进上万行 YAML，导致上下文爆炸、多文件同步断裂、且只能锁死在单一 IDE 中。PM-OS 2.3 通过以下 4 项核心架构重构解决这些痛点：

1. **自包含与渐进式披露（Progressive Disclosure）**：遵循 AAIF / `agentskills.io` 开放标准，平时仅注入轻量规则与 Skill 一句话元数据，真正命中阶段才加载对应 `SKILL.md`、模板与行业库，避免一次性加载全部参考资料。
2. **领域知识随 Skill 打包**：15 份实战行业知识 YAML 与零依赖检索器直接内嵌在 `skills/pm-prd/` 中，用户通过任何方式安装到任意目录都能直接运行，彻底告别固定工作区绑定。
3. **真多代理隔离评审**：用 4 个独立只读 Subagent 替代单对话“自问自答式角色扮演”，消除确认偏误。
4. **无感非阻塞护栏**：用轻量 Hook 取代僵硬卡死的重型 Gate 脚本——发现隐患温和提醒，零摩擦提升质量下限。

---

## 二、五层架构全景图

```mermaid
flowchart TD
    User["产品经理自然语言 / 斜杠命令"] --> L1["Layer 1: Commands (7个快捷入口)<br/>/pm-run 总控流水线 + 6个高频单点命令"]
    L1 --> L3["Layer 3: Skills (12个AAIF自包含技能)<br/>按需加载 SOP / 三档模板 / 16份行业知识库 / Python零依赖脚本"]
    L1 --> L2["Layer 2: Subagents (4个独立只读评审官)<br/>Breaker / Bypasser / Arch / UX 隔离上下文并行挑刺"]
    L3 --> L4["Layer 4: Hooks (非阻塞质量护栏)<br/>hooks/prd_guard.py 双端自适应检测占位符与Mermaid闭合"]
    L3 --> L5["Layer 5: MCP (浏览器与文档外挂)<br/>Playwright MCP 真点击测原型 + Context7 MCP 查框架文档"]
```

---

## 三、全平台能力兼容矩阵

同一份 GitHub 仓库无需任何分支或魔改，不同 AI IDE 按自身原生协议自动消费对应层级：

| 平台 | Layer 1 Commands | Layer 2 Subagents | Layer 3 Skills + 内置脚本 | Layer 4 Hooks | Layer 5 MCP |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Claude Code**（插件安装） | ✅ 原生 `.claude-plugin` | ✅ 原生 4 独立代理（`agents-claude/`） | ✅ 原生 | ✅ `hooks/hooks.json` | ✅ `.mcp.json` |
| **Google Antigravity**（插件安装） | ✅ 通过 `pm-workflow` 串联 | ✅ 原生 `agents/`（Antigravity 工具名格式） | ✅ 原生 `skills/` + `rules/` | ✅ 根级 `hooks.json` | ✅ `mcp_config.json` |
| **OpenAI Codex** | ⚡ `pm-workflow` 端到端串联 | ⚡ 隔离分步或子代理 | ✅ 原生 `.agents/skills` | — | ⚡ 按需配置 |
| **Cursor / Windsurf** | ⚡ `pm-workflow` 端到端串联 | ⚡ 隔离分步 | ✅ 原生 Skills | — | ⚡ 参考 `ecosystem/mcp.example.json` |
| **Trae / CodeBuddy / Qoder** | ⚡ `pm-workflow` 端到端串联 | ⚡ 隔离分步 | ✅ `install.sh` 一键同步 | — | ⚡ 参考 `ecosystem/mcp.example.json` |

---

## 四、关键技术实现说明

### 1. 双端自适应非阻塞 Hook（`hooks/prd_guard.py`）
同一个零依赖 Python 脚本根据 `stdin` JSON 字段自动识别宿主协议：
- **Claude Code 模式**（检测到 `tool_input` / `hook_event_name`）：在 `Write|Edit` 触发 `PostToolUse`，仅对 `*PRD*.md` 或 `docs/02-prd/*.md` 执行检查，发现问题时返回 `hookSpecificOutput.additionalContext` 温和提醒。
- **Antigravity 模式**（检测到 `hookEventName`）：在 `PreInvocation` 扫描工作区 `docs/02-prd/*.md` 及根级 `*PRD*.md`，通过 `artifactDirectoryPath/scratch/.pm_os_prd_guard.json` 记录 `文件路径+mtime_ns` 实现**严格防抖**（同一版本只提醒一次），仅返回合规 camelCase protojson 的 `injectSteps`，且 `terminationBehavior: ""` 保证永不阻断。

### 2. 零依赖内置脚本（跨环境无坑）
- `skills/pm-prd/scripts/domain_match.py`：使用标准库解析 `DOMAIN-REGISTRY.yml`，通过 `Path(__file__).resolve()` 相对自身定位 `references/domains/`，即使全局安装到 `~/.agents/skills/` 也能在任意目录秒级检索并返回规范化绝对路径。
- `skills/pm-handoff/scripts/render_prd.py`：零依赖将 Markdown 转换为单文件交互式 HTML PRD，内置 `jsdelivr → unpkg` 双 CDN 容灾及离线友好提示。

### 3. 自动化质量回归（`.github/workflows/validate.yml`）
每次更新或合并 PR 自动执行 5 项校验：
1. `install.sh` Shell 语法检查（`bash -n`）
2. 全仓 39 份 `.yml` 严格 YAML 语法解析
3. 全部 8 份 JSON 清单 + 9 Commands + 4 Subagents + 13 Skills Frontmatter 与内部文件引用检查
4. `domain_match.py` 与 `render_prd.py` 回归测试
5. `hooks/prd_guard.py` 双端协议（Claude Code + Antigravity）触发测试

---

## 五、团队二次定制与扩展指南

### 1. 新增公司专属行业知识库
1. 参考 `skills/pm-prd/references/domains/_TEMPLATE.yml` 编写新文件，放到 `skills/pm-prd/references/domains/<行业>/<名称>-knowledge.yml`。
2. 在 `skills/pm-prd/references/domains/DOMAIN-REGISTRY.yml` 中注册分类关键词、`standard_flows` 与 `knowledge_file`。
3. 运行验证：
   ```bash
   python3 skills/pm-prd/scripts/domain_match.py "<你的新行业代表关键词>"
   ```

### 2. 新增自定义 Skill
1. 在 `skills/` 下新建 `pm-<your-skill>/SKILL.md`，顶部包含标准 Frontmatter：
   ```yaml
   ---
   name: pm-your-skill
   description: 一句话说明做什么、什么时候触发（含中英文自然语言触发词）。
   ---
   ```
2. 如需配套参考文档、模板或脚本，分别放入该技能自己的 `references/`、`assets/`、`scripts/` 子目录，保持完全自包含。

### 3. 新增独立评审 Subagent
在 `agents/` 下新增 `<role-name>.md`，使用只读工具集（`tools: Read, Grep, Glob`）定义角色审查维度和输出结构，并在 `commands/pm-redteam.md` 与 `skills/pm-redteam/SKILL.md` 中挂载即可。

### 4. 修改后同步更新本机环境
```bash
bash install.sh
```
