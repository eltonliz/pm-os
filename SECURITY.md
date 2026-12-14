# Security

## 安装脚本

`install.sh` / `install.ps1` 会把 Skills 复制到本机 AI IDE 的全局技能目录。运行前请先阅读脚本，或先用 dry-run 查看将写入的位置：

```bash
bash install.sh --dry-run
```

覆盖已有同名 Skill 时，脚本会先把旧目录改名为 `<name>.bak-<时间戳>`，不会直接删除。

不建议在未审查的情况下使用 `curl ... | bash` 或 `irm ... | iex`；更稳妥的方式是克隆仓库、审查后本地运行。

## MCP

默认 MCP 配置使用锁定版本的 Playwright 与 Context7 包。浏览器 MCP 能操作真实浏览器，请只在可信项目与可信页面中使用，不要让它处理生产账号、支付或敏感数据。

## 报告问题

发现安全问题时，请通过 GitHub Security Advisories 或仓库 Issue 私下联系维护者，不要在公开 Issue 中贴密钥、令牌或客户数据。
