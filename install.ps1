# PM-OS 2.0 Windows 一键安装脚本（PowerShell）
# 用法：irm https://raw.githubusercontent.com/eltonliz/pm-os/main/install.ps1 | iex

param(
    [string]$Repo = $(if ($env:PM_OS_REPO) { $env:PM_OS_REPO } else { "eltonliz/pm-os" }),
    [string]$Branch = $(if ($env:PM_OS_BRANCH) { $env:PM_OS_BRANCH } else { "main" }),
    [switch]$All
)

$ErrorActionPreference = "Stop"
$TempDir = Join-Path ([System.IO.Path]::GetTempPath()) ("pm-os-" + [Guid]::NewGuid().ToString("N"))

try {
    $LocalSkills = Join-Path $PSScriptRoot "skills"
    if ($PSScriptRoot -and (Test-Path (Join-Path $LocalSkills "pm-prd\SKILL.md"))) {
        $SrcRoot = $PSScriptRoot
        $SrcSkills = $LocalSkills
        Write-Host "📦 检测到本地 PM-OS 源码：$SrcRoot"
    } else {
        New-Item -ItemType Directory -Path $TempDir -Force | Out-Null
        $ZipPath = Join-Path $TempDir "pm-os.zip"
        $ZipUrl = "https://github.com/$Repo/archive/refs/heads/$Branch.zip"
        Write-Host "⬇️  正在从 GitHub 下载 PM-OS ($Repo@$Branch)..."
        Invoke-WebRequest -Uri $ZipUrl -OutFile $ZipPath
        Expand-Archive -Path $ZipPath -DestinationPath $TempDir -Force
        $SkillsFolder = Get-ChildItem -Path $TempDir -Directory -Recurse -Filter "skills" | Select-Object -First 1
        if (-not $SkillsFolder) { throw "未在压缩包中找到 skills 目录" }
        $SrcSkills = $SkillsFolder.FullName
        $SrcRoot = Split-Path -Parent $SrcSkills
    }

    $SkillDirs = Get-ChildItem -Path $SrcSkills -Directory -Filter "pm-*" | Where-Object {
        Test-Path (Join-Path $_.FullName "SKILL.md")
    }

    $Targets = @(
        @{ Label = "Universal / Antigravity / Codex"; Path = (Join-Path $HOME ".agents\skills"); Always = $true },
        @{ Label = "Claude Code";                     Path = (Join-Path $HOME ".claude\skills"); Always = $false },
        @{ Label = "OpenAI Codex";                    Path = (Join-Path $HOME ".codex\skills"); Always = $false },
        @{ Label = "Cursor";                          Path = (Join-Path $HOME ".cursor\skills"); Always = $false },
        @{ Label = "Trae (字节)";                     Path = (Join-Path $HOME ".trae\skills"); Always = $false },
        @{ Label = "CodeBuddy (腾讯)";                Path = (Join-Path $HOME ".codebuddy\skills"); Always = $false },
        @{ Label = "Qoder (阿里)";                    Path = (Join-Path $HOME ".qoder\skills"); Always = $false }
    )

    Write-Host "`n🚀 正在安装 PM-OS 2.0 五层工作流 ($($SkillDirs.Count) Skills + Commands + Subagents)..."
    foreach ($t in $Targets) {
        $Parent = Split-Path -Parent $t.Path
        if (-not $All -and -not $t.Always -and -not (Test-Path $Parent)) {
            Write-Host "   ⏭  跳过 $($t.Label)（未检测到 $Parent）"
            continue
        }
        New-Item -ItemType Directory -Path $t.Path -Force | Out-Null
        foreach ($sd in $SkillDirs) {
            $Dst = Join-Path $t.Path $sd.Name
            if (Test-Path $Dst) { Remove-Item -Recurse -Force $Dst }
            Copy-Item -Recurse -Force $sd.FullName $Dst
        }
        Write-Host "   ✅ $($t.Label) -> $($t.Path)"
    }

    $ClaudeHome = Join-Path $HOME ".claude"
    if ($All -or (Test-Path $ClaudeHome)) {
        $SrcCmds = Join-Path $SrcRoot "commands"
        $SrcAgents = Join-Path $SrcRoot "agents"
        if (Test-Path $SrcCmds) {
            $DstCmds = Join-Path $ClaudeHome "commands"
            New-Item -ItemType Directory -Path $DstCmds -Force | Out-Null
            Copy-Item -Force (Join-Path $SrcCmds "pm-*.md") $DstCmds
            Write-Host "   ✅ Claude Code Commands -> $DstCmds"
        }
        if (Test-Path $SrcAgents) {
            $DstAgents = Join-Path $ClaudeHome "agents"
            New-Item -ItemType Directory -Path $DstAgents -Force | Out-Null
            Copy-Item -Force (Join-Path $SrcAgents "*.md") $DstAgents
            Write-Host "   ✅ Claude Code Subagents -> $DstAgents"
        }
    }

    Write-Host "`n🎉 安装完成！打开任意文件夹即可用 /pm-run 或自然语言直接调用 PM-OS 工作流。"
} finally {
    if (Test-Path $TempDir) { Remove-Item -Recurse -Force $TempDir }
}
