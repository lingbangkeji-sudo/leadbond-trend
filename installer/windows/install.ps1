$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "   LeadBondTrend | 领邦观潮 Windows 一键安装程序 v2.1.0" -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$BundleRoot = Split-Path -Parent $ScriptDir
$SkillSrc = Join-Path $BundleRoot "leadbond-trend"
$InstallRoot = Join-Path $env:LOCALAPPDATA "LeadBondTrend"

if (-not (Test-Path (Join-Path $SkillSrc "SKILL.md"))) {
    Write-Host "[错误] 未找到 leadbond-trend 技能目录，请先完整解压 ZIP 安装包后再双击安装。" -ForegroundColor Red
    exit 1
}

function Find-Python39Plus {
    $candidates = @()
    foreach ($cmdName in @("python", "python3")) {
        $cmd = Get-Command $cmdName -ErrorAction SilentlyContinue
        if ($cmd -and $cmd.Source -and ($cmd.Source -notlike "*WindowsApps*")) {
            $candidates += $cmd.Source
        }
    }
    $pyLauncher = Get-Command "py" -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        try {
            $pyPath = (& py -3 -c "import sys; print(sys.executable)" 2>$null)
            if ($pyPath -and (Test-Path $pyPath.Trim())) {
                $candidates += $pyPath.Trim()
            }
        } catch {}
    }
    $localPy = Get-ChildItem -Path (Join-Path $env:LOCALAPPDATA "Programs\Python") -Filter "python.exe" -Recurse -Depth 2 -ErrorAction SilentlyContinue
    foreach ($f in $localPy) { $candidates += $f.FullName }

    foreach ($exe in ($candidates | Select-Object -Unique)) {
        try {
            $ok = (& $exe -c "import sys; print('OK' if sys.version_info >= (3, 9) else 'OLD')" 2>$null)
            if ($ok -and $ok.Trim() -eq "OK") {
                return $exe
            }
        } catch {}
    }
    return $null
}

Write-Host "[1/4] 正在检测 Python 3.9+ 运行环境..." -ForegroundColor Yellow
$PythonExe = Find-Python39Plus

if (-not $PythonExe) {
    Write-Host "未检测到 Python 3.9+。" -ForegroundColor Yellow
    $winget = Get-Command "winget" -ErrorAction SilentlyContinue
    if ($winget) {
        $ans = Read-Host "是否使用 Windows 内置 winget 自动安装 Python 3.12？(输入 Y 确认，其他键跳过)"
        if ($ans -match "^[Yy]$") {
            Write-Host "正在安装 Python 3.12，请稍候..." -ForegroundColor Cyan
            & winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
            $PythonExe = Find-Python39Plus
        }
    }
}

if (-not $PythonExe) {
    Write-Host "[提示] 请先安装 Python 3.9 或更高版本（安装时勾选 Add python.exe to PATH）：" -ForegroundColor Red
    Write-Host "       https://www.python.org/downloads/windows/" -ForegroundColor Cyan
    exit 1
}

$PythonDir = Split-Path -Parent $PythonExe
$PythonW = Join-Path $PythonDir "pythonw.exe"
if (-not (Test-Path $PythonW)) { $PythonW = $PythonExe }
Write-Host "      已找到 Python：$PythonExe" -ForegroundColor Green

Write-Host "[2/4] 正在安装程序文件到 $InstallRoot ..." -ForegroundColor Yellow
New-Item -ItemType Directory -Path $InstallRoot -Force | Out-Null
$DstSkill = Join-Path $InstallRoot "leadbond-trend"
$DstApp = Join-Path $InstallRoot "installer"

if (Test-Path $DstSkill) { Remove-Item -Path $DstSkill -Recurse -Force }
if (Test-Path $DstApp) { Remove-Item -Path $DstApp -Recurse -Force }

Copy-Item -Path $SkillSrc -Destination $DstSkill -Recurse -Force
Copy-Item -Path $ScriptDir -Destination $DstApp -Recurse -Force
Get-ChildItem -Path $InstallRoot -Include "__pycache__" -Recurse -Directory -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force
Write-Host "      程序文件部署完成。" -ForegroundColor Green

Write-Host "[3/4] 正在同步安装 Skill 到本机 AI 助手目录..." -ForegroundColor Yellow
$CodexHome = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE ".codex" }
$SkillTargets = @(
    @{ Name = "Codex"; Path = (Join-Path $CodexHome "skills\leadbond-trend"); Force = $true },
    @{ Name = "Antigravity"; Path = (Join-Path $env:USERPROFILE ".gemini\antigravity\skills\leadbond-trend"); Force = (Test-Path (Join-Path $env:USERPROFILE ".gemini\antigravity")) },
    @{ Name = "Claude Code"; Path = (Join-Path $env:USERPROFILE ".claude\skills\leadbond-trend"); Force = (Test-Path (Join-Path $env:USERPROFILE ".claude")) }
)

foreach ($t in $SkillTargets) {
    if ($t.Force) {
        $parent = Split-Path -Parent $t.Path
        New-Item -ItemType Directory -Path $parent -Force | Out-Null
        if (Test-Path $t.Path) { Remove-Item -Path $t.Path -Recurse -Force }
        Copy-Item -Path $DstSkill -Destination $t.Path -Recurse -Force
        Write-Host "      已同步至 $($t.Name)：$($t.Path)" -ForegroundColor Green
    }
}

Write-Host "[4/4] 正在创建桌面与开始菜单快捷方式..." -ForegroundColor Yellow
$WshShell = New-Object -ComObject WScript.Shell
$DesktopDir = [Environment]::GetFolderPath("Desktop")
$StartMenuDir = Join-Path ([Environment]::GetFolderPath("Programs")) "LeadBondTrend 领邦观潮"
New-Item -ItemType Directory -Path $StartMenuDir -Force | Out-Null

function New-Shortcut {
    param([string]$LinkPath, [string]$TargetPath, [string]$Arguments, [string]$WorkDir, [string]$Desc)
    $sc = $WshShell.CreateShortcut($LinkPath)
    $sc.TargetPath = $TargetPath
    $sc.Arguments = $Arguments
    $sc.WorkingDirectory = $WorkDir
    $sc.Description = $Desc
    $sc.IconLocation = "$env:SystemRoot\System32\shell32.dll,13"
    $sc.Save()
}

$AppPy = Join-Path $DstApp "app.py"
$QuickPy = Join-Path $DstApp "quick_run.py"
$UninstallPs1 = Join-Path $DstApp "uninstall.ps1"

New-Shortcut -LinkPath (Join-Path $DesktopDir "领邦观潮.lnk") `
    -TargetPath $PythonW -Arguments "`"$AppPy`"" -WorkDir $InstallRoot `
    -Desc "LeadBondTrend｜领邦观潮：8大公开热榜采集与全中文科技感态势大屏"

New-Shortcut -LinkPath (Join-Path $StartMenuDir "领邦观潮（桌面控制台）.lnk") `
    -TargetPath $PythonW -Arguments "`"$AppPy`"" -WorkDir $InstallRoot `
    -Desc "打开领邦观潮桌面控制台"

New-Shortcut -LinkPath (Join-Path $StartMenuDir "领邦观潮（极速一键出图）.lnk") `
    -TargetPath $PythonExe -Arguments "`"$QuickPy`"" -WorkDir $InstallRoot `
    -Desc "跳过界面，直接扫描 8 大平台并弹出全中文态势大屏"

New-Shortcut -LinkPath (Join-Path $StartMenuDir "卸载领邦观潮.lnk") `
    -TargetPath "powershell.exe" -Arguments "-NoProfile -ExecutionPolicy Bypass -File `"$UninstallPs1`"" -WorkDir $env:USERPROFILE `
    -Desc "卸载领邦观潮桌面程序"

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Green
Write-Host "   安装成功！桌面已生成「领邦观潮」快捷方式。" -ForegroundColor Green
Write-Host "   - 双击桌面「领邦观潮」即可使用桌面版并生成全中文大屏" -ForegroundColor Green
Write-Host "   - 在 Codex 中可直接发 `$leadbond-trend 调用最新 v2.1.0 技能" -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Green
Write-Host ""

$launch = Read-Host "是否现在启动「领邦观潮」桌面控制台？(直接回车立即启动，输入 N 退出)"
if ($launch -notmatch "^[Nn]$") {
    Start-Process -FilePath $PythonW -ArgumentList "`"$AppPy`"" -WorkingDirectory $InstallRoot
}
