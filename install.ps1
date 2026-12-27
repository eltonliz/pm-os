# PM-OS 3.8 Windows 一键安装脚本（PowerShell）
# 用法：
#   irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex
#   .\install.ps1 [-All] [-DryRun] [-Uninstall]

param(
    [string]$Repo = $(if ($env:PM_OS_REPO) { $env:PM_OS_REPO } else { "eltonliz/pm-os" }),
    [string]$Branch = $(if ($env:PM_OS_BRANCH) { $env:PM_OS_BRANCH } else { "main" }),
    [switch]$All,
    [switch]$ForceAgents,
    [switch]$AutoUpdate,
    [switch]$DryRun,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"

try {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
} catch {
    # PowerShell Core / 受限策略下忽略
}

$PmOsSkills = @(
    "pm-change",
    "pm-demo-qa",
    "pm-discover",
    "pm-domain-learn",
    "pm-handoff",
    "pm-launch",
    "pm-memory",
    "pm-pitfalls",
    "pm-plan",
    "pm-prd",
    "pm-prototype",
    "pm-redteam",
    "pm-upgrade",
    "pm-ux",
    "pm-workflow"
)
$PmOsLegacySkills = @(
    "pm-run"
)
$PmOsCommands = @(
    "pm-brainstorm.md",
    "pm-change.md",
    "pm-handoff.md",
    "pm-learn.md",
    "pm-launch.md",
    "pm-pitfalls.md",
    "pm-prd.md",
    "pm-prototype.md",
    "pm-qa.md",
    "pm-redteam.md",
    "pm-run.md",
    "pm-save.md",
    "pm-upgrade.md"
)
$PmOsAgents = @(
    "ai-eval-reviewer.md",
    "arch-reviewer.md",
    "compliance-reviewer.md",
    "redteam-breaker.md",
    "redteam-bypasser.md",
    "ux-reviewer.md"
)

$Targets = @(
    @{ Label = "Universal / Antigravity / Codex"; Path = (Join-Path (Join-Path $HOME ".agents") "skills"); Always = $true },
    @{ Label = "Claude Code";                     Path = (Join-Path (Join-Path $HOME ".claude") "skills"); Always = $false },
    @{ Label = "OpenAI Codex";                    Path = (Join-Path (Join-Path $HOME ".codex") "skills"); Always = $false },
    @{ Label = "Cursor";                          Path = (Join-Path (Join-Path $HOME ".cursor") "skills"); Always = $false },
    @{ Label = "Windsurf";                        Path = (Join-Path (Join-Path (Join-Path $HOME ".codeium") "windsurf") "skills"); Always = $false },
    @{ Label = "Trae (字节)";                     Path = (Join-Path (Join-Path $HOME ".trae") "skills"); Always = $false },
    @{ Label = "Trae CN (字节国内版)";             Path = (Join-Path (Join-Path $HOME ".trae-cn") "skills"); Always = $false },
    @{ Label = "CodeBuddy (腾讯)";                Path = (Join-Path (Join-Path $HOME ".codebuddy") "skills"); Always = $false },
    @{ Label = "WorkBuddy (腾讯)";                Path = (Join-Path (Join-Path $HOME ".workbuddy") "skills"); Always = $false },
    @{ Label = "Qoder (阿里)";                    Path = (Join-Path (Join-Path $HOME ".qoder") "skills"); Always = $false }
)

if ($Uninstall) {
    Write-Host "🧹 正在卸载 PM-OS 已安装的 Skills / Commands / Subagents..."
    foreach ($t in $Targets) {
        if (Test-Path $t.Path) {
            if ($DryRun) {
                Write-Host "   [dry-run] 将清理 $($t.Label) ($($t.Path) 下的 PM-OS $($PmOsSkills.Count) 个技能)"
            } else {
                foreach ($skillName in ($PmOsSkills + $PmOsLegacySkills)) {
                    $SkillDst = Join-Path $t.Path $skillName
                    if (Test-Path $SkillDst) {
                        Remove-Item -Path $SkillDst -Recurse -Force
                    }
                }
                Write-Host "   ✅ 已清理 $($t.Label) -> $($t.Path)"
            }
        }
    }
    $ExtraPaths = @((Join-Path (Join-Path $HOME ".agents") "pm-os-rules.md"), (Join-Path $HOME ".pm-os-update.json"))
    foreach ($cmdFile in $PmOsCommands) {
        $ExtraPaths += (Join-Path (Join-Path (Join-Path $HOME ".claude") "commands") $cmdFile)
    }
    foreach ($agFile in $PmOsAgents) {
        $ExtraPaths += (Join-Path (Join-Path (Join-Path $HOME ".claude") "agents") $agFile)
    }
    foreach ($ep in $ExtraPaths) {
        if (Test-Path $ep) {
            if ($DryRun) {
                Write-Host "   [dry-run] 将删除 $ep"
            } else {
                Remove-Item -Force $ep
            }
        }
    }
    $UpdaterDir = Join-Path $HOME ".pm-os-updater"
    if (Test-Path $UpdaterDir) {
        if ($DryRun) {
            Write-Host "   [dry-run] 将删除 $UpdaterDir"
        } else {
            Remove-Item -Recurse -Force $UpdaterDir
            Write-Host "   ✅ 已清理 $UpdaterDir"
        }
    }
    Write-Host "🎉 卸载完成。"
    return
}

$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("pm-os-" + [Guid]::NewGuid().ToString("N"))

try {
    $LocalSkills = if ($PSScriptRoot) { Join-Path $PSScriptRoot "skills" } else { "" }
    if ($PSScriptRoot -and (Test-Path (Join-Path (Join-Path $LocalSkills "pm-prd") "SKILL.md"))) {
        $SrcRoot = $PSScriptRoot
        $SrcSkills = $LocalSkills
        Write-Host "📦 检测到本地 PM-OS 源码：$SrcRoot"
    } else {
        New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
        $ZipPath = Join-Path $TempDir "pm-os.zip"
        $ZipUrl = "https://github.com/$Repo/archive/refs/heads/$Branch.zip"
        Write-Host "⬇️  正在从 GitHub 下载 PM-OS ($Repo@$Branch)..."
        Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipPath -UseBasicParsing
        Expand-Archive -Path $ZipPath -DestinationPath $TempDir -Force
        $SkillsFolder = Get-ChildItem -Path $TempDir -Directory |
            ForEach-Object { Join-Path $_.FullName "skills" } |
            Where-Object { Test-Path $_ } |
            Select-Object -First 1
        if (-not $SkillsFolder) {
            if (Test-Path (Join-Path $TempDir "skills")) {
                $SkillsFolder = Join-Path $TempDir "skills"
            }
        }
        if (-not $SkillsFolder) { throw "未在压缩包中找到 skills 目录" }
        $SrcSkills = $SkillsFolder
        $SrcRoot = Split-Path -Parent $SrcSkills
    }

    $SkillDirs = @(Get-ChildItem -Path $SrcSkills -Directory | Where-Object {
        Test-Path (Join-Path $_.FullName "SKILL.md")
    })
    if ($SkillDirs.Count -eq 0) {
        throw "未在 $SrcSkills 中找到任何 pm-* Skill"
    }

    $VerFile = Join-Path $SrcRoot "VERSION"
    $PmOsVer = if (Test-Path $VerFile) { (Get-Content $VerFile -Raw).Trim() } else { "3.8" }
    Write-Host "`n🚀 正在安装 PM-OS $PmOsVer 跨端核心套件 ($($SkillDirs.Count) Skills；Claude Code 同步 Commands + Subagents)..."
    foreach ($t in $Targets) {
        $Parent = Split-Path -Parent $t.Path
        if (-not $All -and -not $t.Always -and -not (Test-Path $Parent)) {
            Write-Host "   ⏭  跳过 $($t.Label)（未检测到 $Parent）"
            continue
        }
        $NativeAgySkill = Join-Path (Join-Path (Join-Path (Join-Path (Join-Path (Join-Path (Join-Path $HOME ".gemini") "config") "plugins") "pm-os") "skills") "pm-prd") "SKILL.md"
        $AgentsSkillsDir = Join-Path (Join-Path $HOME ".agents") "skills"
        if (-not $All -and -not $ForceAgents -and $t.Path -eq $AgentsSkillsDir -and (Test-Path $NativeAgySkill)) {
            if ($DryRun) {
                Write-Host "   [dry-run] 检测到 Antigravity 原生插件，跳过双写 $($t.Path) 并清理重复 pm-* 副本"
            } else {
                if (Test-Path $t.Path) {
                    foreach ($skillName in ($PmOsSkills + $PmOsLegacySkills)) {
                        $Dup = Join-Path $t.Path $skillName
                        if (Test-Path $Dup) { Remove-Item -Recurse -Force $Dup }
                    }
                }
                Write-Host "   ⏭  已检测到 Antigravity 原生插件，跳过双写 $($t.Path) 并清理重复副本（如需强制双写请加 -ForceAgents）"
            }
            continue
        }
        if ($DryRun) {
            Write-Host "   [dry-run] $($t.Label) -> $($t.Path) ($($SkillDirs.Count) skills)"
            continue
        }
        New-Item -ItemType Directory -Path $t.Path -Force | Out-Null
        foreach ($legacy in $PmOsLegacySkills) {
            $LegacyDst = Join-Path $t.Path $legacy
            if (Test-Path $LegacyDst) { Remove-Item -Recurse -Force $LegacyDst }
        }
        foreach ($sd in $SkillDirs) {
            $Dst = Join-Path $t.Path $sd.Name
            if (Test-Path $Dst) { Remove-Item -Recurse -Force $Dst }
            Copy-Item -Recurse -Force $sd.FullName $Dst
            Get-ChildItem -Path $Dst -Recurse -Force -Include ".DS_Store","__pycache__" -ErrorAction SilentlyContinue |
                Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        }
        # 跨端安装不含仓库根 scripts/，把避坑引擎复制进 skill 内部供 spec_lint / pm-pitfalls 定位。
        $PitfallEngineSrc = Join-Path (Join-Path $SrcRoot "scripts") "pitfall_engine.py"
        if (Test-Path $PitfallEngineSrc) {
            foreach ($ps in @("pm-prd", "pm-pitfalls")) {
                $PsSkillDir = Join-Path $t.Path $ps
                if (Test-Path $PsSkillDir) {
                    $PsScripts = Join-Path $PsSkillDir "scripts"
                    New-Item -ItemType Directory -Path $PsScripts -Force | Out-Null
                    Copy-Item -Force $PitfallEngineSrc (Join-Path $PsScripts "pitfall_engine.py")
                }
            }
        }
        Write-Host "   ✅ $($t.Label) -> $($t.Path) ($($SkillDirs.Count) skills)"
    }

    $SrcRules = Join-Path (Join-Path $SrcRoot "rules") "AGENTS.md"
    if (Test-Path $SrcRules) {
        $DstRules = Join-Path (Join-Path $HOME ".agents") "pm-os-rules.md"
        if ($DryRun) {
            Write-Host "   [dry-run] 协作规则参考 -> $DstRules"
        } else {
            New-Item -ItemType Directory -Path (Split-Path -Parent $DstRules) -Force | Out-Null
            Copy-Item -Force $SrcRules $DstRules
            Write-Host "   ✅ 协作规则参考 -> $DstRules"
        }
    }

    $ClaudeHome = Join-Path $HOME ".claude"
    if ($All -or (Test-Path $ClaudeHome)) {
        $SrcCmds = Join-Path $SrcRoot "commands"
        $SrcAgents = Join-Path $SrcRoot "agents"
        if (Test-Path $SrcCmds) {
            $CmdFiles = @(Get-ChildItem -Path $SrcCmds -Filter "pm-*.md" -File)
            $DstCmds = Join-Path $ClaudeHome "commands"
            if ($CmdFiles.Count -gt 0) {
                if ($DryRun) {
                    Write-Host "   [dry-run] Claude Code Commands -> $DstCmds ($($CmdFiles.Count) commands)"
                } else {
                    New-Item -ItemType Directory -Path $DstCmds -Force | Out-Null
                    foreach ($cf in $CmdFiles) { Copy-Item -Force $cf.FullName $DstCmds }
                    Write-Host "   ✅ Claude Code Commands -> $DstCmds ($($CmdFiles.Count) commands)"
                }
            }
        }
        if (Test-Path $SrcAgents) {
            $AgentFiles = @(Get-ChildItem -Path $SrcAgents -Filter "*.md" -File)
            $DstAgents = Join-Path $ClaudeHome "agents"
            if ($AgentFiles.Count -gt 0) {
                if ($DryRun) {
                    Write-Host "   [dry-run] Claude Code Subagents -> $DstAgents ($($AgentFiles.Count) reviewers)"
                } else {
                    New-Item -ItemType Directory -Path $DstAgents -Force | Out-Null
                    foreach ($af in $AgentFiles) { Copy-Item -Force $af.FullName $DstAgents }
                    Write-Host "   ✅ Claude Code Subagents -> $DstAgents ($($AgentFiles.Count) reviewers)"
                }
            }
        }
    }

    $UpdaterSrc = Join-Path (Join-Path $SrcRoot "scripts") "pm_os_update.py"
    if (Test-Path $UpdaterSrc) {
        $UpdaterDir = Join-Path $HOME ".pm-os-updater"
        if ($DryRun) {
            Write-Host "   [dry-run] 自更新器 -> $UpdaterDir"
        } else {
            New-Item -ItemType Directory -Path $UpdaterDir -Force | Out-Null
            Copy-Item -Force $UpdaterSrc (Join-Path $UpdaterDir "pm_os_update.py")
            $VersionSrc = Join-Path $SrcRoot "VERSION"
            if (Test-Path $VersionSrc) {
                Copy-Item -Force $VersionSrc (Join-Path $UpdaterDir "VERSION")
            }
            if ($AutoUpdate) {
                $PyCmd = $null
                $PyArgs = @()
                foreach ($cand in @(@("py", "-3"), @("python"), @("python3"))) {
                    $cmdInfo = Get-Command $cand[0] -ErrorAction SilentlyContinue
                    if ($cmdInfo -and ($cmdInfo.Source -notmatch "WindowsApps")) {
                        $PyCmd = $cmdInfo.Source
                        if ($cand.Count -gt 1) { $PyArgs = $cand[1..($cand.Count - 1)] }
                        break
                    }
                }
                if ($PyCmd) {
                    & $PyCmd @PyArgs (Join-Path $UpdaterDir "pm_os_update.py") --enable-auto
                    if ($LASTEXITCODE -ne 0) { Write-Warning "自动更新策略写入失败（exit=$LASTEXITCODE），可稍后运行 pm_os_update.py --enable-auto 重试。" }
                } else {
                    Write-Warning "未找到有效 Python（已跳过 WindowsApps 空壳），无法写入自动更新策略。"
                }
            }
            Write-Host "   ✅ 自更新器 -> $UpdaterDir"
        }
    }

    Write-Host "`n💡 如需完整 5 层原生插件（含 Hooks + Playwright/Context7 MCP）："
    Write-Host "   - Claude Code : /plugin marketplace add $Repo && /plugin install pm-os"
    Write-Host "   - Antigravity : agy plugin install https://github.com/$Repo"
    Write-Host "🎉 安装完成！打开任意文件夹即可用 /pm-run 或自然语言直接调用 PM-OS 工作流。"
} finally {
    if (Test-Path $TempDir) { Remove-Item -Recurse -Force $TempDir }
}
