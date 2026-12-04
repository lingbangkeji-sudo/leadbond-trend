$ErrorActionPreference = "Continue"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host ""
Write-Host "=== 卸载 LeadBondTrend｜领邦观潮 ===" -ForegroundColor Cyan
$confirm = Read-Host "确认卸载领邦观潮桌面程序及快捷方式？(输入 Y 确认)"
if ($confirm -notmatch "^[Yy]$") {
    Write-Host "已取消卸载。"
    exit 0
}

$DesktopLink = Join-Path ([Environment]::GetFolderPath("Desktop")) "领邦观潮.lnk"
$StartMenuDir = Join-Path ([Environment]::GetFolderPath("Programs")) "LeadBondTrend 领邦观潮"
$InstallRoot = Join-Path $env:LOCALAPPDATA "LeadBondTrend"

if (Test-Path $DesktopLink) { Remove-Item -Path $DesktopLink -Force }
if (Test-Path $StartMenuDir) { Remove-Item -Path $StartMenuDir -Recurse -Force }
if (Test-Path $InstallRoot) { Remove-Item -Path $InstallRoot -Recurse -Force }

$rmSkill = Read-Host "是否同时移除 Codex Skills 目录中的 leadbond-trend？(输入 Y 移除，直接回车保留)"
if ($rmSkill -match "^[Yy]$") {
    $CodexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
    $SkillDir = Join-Path $CodexHome "skills\leadbond-trend"
    if (Test-Path $SkillDir) { Remove-Item -Path $SkillDir -Recurse -Force }
    Write-Host "已移除 Codex Skill。" -ForegroundColor Yellow
}

Write-Host "卸载完成。" -ForegroundColor Green
Start-Sleep -Seconds 2
