# CouponGuard 一键安装（Windows PowerShell，v0.63）
#
# 用法（普通 PowerShell 窗口即可，不需要管理员）：
#   irm https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/install.ps1 | iex
#
# 做什么：从 GitHub raw 下载单文件 couponguard.pyz 到用户目录
# （默认 %LOCALAPPDATA%\CouponGuard\），同名 .sha256 校验文件
# 可得时校验完整性，跑 --demo 四色灯自检通过后才替换旧版，
# 生成 couponguard.cmd 启动脚本，并把安装目录加入「当前用户」
# PATH（不改系统 PATH、无需管理员权限；新开的窗口生效）。
# 前提是本机已有 Python 3.11+（脚本只检查、不代装）。
# 可用环境变量覆盖：COUPONGUARD_PYZ_URL / COUPONGUARD_SHA256_URL /
# COUPONGUARD_HOME（安装目录）。
# 卸载：删掉安装目录，并从用户 PATH 里移除该目录。
$ErrorActionPreference = 'Stop'
# 老版本 PowerShell 默认 TLS 太旧，GitHub 会拒绝连接
try { [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12 } catch {}

$PyzUrl = if ($env:COUPONGUARD_PYZ_URL) { $env:COUPONGUARD_PYZ_URL } else { 'https://raw.githubusercontent.com/zfh278217606-spec/CouponGuard/main/dist/couponguard.pyz' }
$ShaUrl = if ($env:COUPONGUARD_SHA256_URL) { $env:COUPONGUARD_SHA256_URL } else { "$PyzUrl.sha256" }
$InstallDir = if ($env:COUPONGUARD_HOME) { $env:COUPONGUARD_HOME } else { Join-Path $env:LOCALAPPDATA 'CouponGuard' }
$Target = Join-Path $InstallDir 'couponguard.pyz'
$Launcher = Join-Path $InstallDir 'couponguard.cmd'

function Fail($Message) {
    Write-Host "❌ $Message" -ForegroundColor Red
    exit 1
}

# 1) 找 Python 3.11+（优先 py 启动器）
$PythonCmd = $null
$PythonArgs = @()
foreach ($cand in @(@('py', '-3'), @('python'), @('python3'))) {
    $exe = $cand[0]
    $pre = @($cand[1..($cand.Length - 1)] | Where-Object { $_ })
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    & $exe @pre -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' 2>$null
    if ($LASTEXITCODE -eq 0) { $PythonCmd = $exe; $PythonArgs = $pre; break }
}
if (-not $PythonCmd) {
    Fail '没找到 Python 3.11+。CouponGuard 零第三方依赖，但需要 Python 3.11 或更新版本，请先到 https://www.python.org/downloads/ 安装（勾选 Add python.exe to PATH）后重跑本脚本。'
}

# 2) 下载到临时文件（不直接覆盖旧版，自检过了才替换）
New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
$Tmp = Join-Path $InstallDir ('.couponguard.tmp.' + $PID + '.pyz')
$ShaTmp = Join-Path $InstallDir ('.couponguard.sha256.tmp.' + $PID)
try {
    Write-Host "⬇️  下载 CouponGuard：$PyzUrl"
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $PyzUrl -OutFile $Tmp
    } catch {
        Fail '下载失败（网络问题，或该版本的 dist/couponguard.pyz 尚未发布到仓库）。没有装上任何东西，旧版（如有）未被动过。可改用克隆方式：git clone https://github.com/zfh278217606-spec/CouponGuard.git'
    }
    if (-not (Test-Path $Tmp) -or (Get-Item $Tmp).Length -eq 0) {
        Fail '下载到的文件是空的，已放弃安装，旧版（如有）未被动过。'
    }

    # 3) sha256 校验（校验文件可得时；拿不到则明说未校验，不假装验过）
    $shaFetched = $false
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $ShaUrl -OutFile $ShaTmp
        $shaFetched = (Test-Path $ShaTmp) -and ((Get-Item $ShaTmp).Length -gt 0)
    } catch { $shaFetched = $false }
    if ($shaFetched) {
        $expected = ((Get-Content $ShaTmp -Raw).Trim() -split '\s+')[0]
        if ($expected -notmatch '^[0-9a-fA-F]{64}$') {
            Fail "校验文件内容不像 sha256（$ShaUrl），已放弃安装，旧版（如有）未被动过。"
        }
        $actual = (Get-FileHash -Algorithm SHA256 -Path $Tmp).Hash
        if ($actual -ne $expected.ToUpperInvariant()) {
            Fail 'sha256 校验不通过：下载文件与校验文件不一致（可能下载损坏或被篡改），已放弃安装，旧版（如有）未被动过。'
        }
        Write-Host '✅ sha256 校验通过'
    } else {
        Write-Host "⚠️  没能获取 sha256 校验文件（$ShaUrl），本次未校验完整性，请确认下载来源可信。" -ForegroundColor Yellow
    }

    # 4) --demo 自检（四色灯合成样本，退出码 0 才算装得上）
    Write-Host '🧪 自检：跑 --demo 四色灯冒烟…'
    & $PythonCmd @PythonArgs $Tmp --demo
    if ($LASTEXITCODE -ne 0) {
        Fail '自检未通过（--demo 退出码非 0），已放弃安装，旧版（如有）未被动过。请把上面的输出发到仓库 Issue。'
    }

    # 5) 替换旧版 + 生成启动脚本
    Move-Item -Force -Path $Tmp -Destination $Target
    $pyLine = (@($PythonCmd) + $PythonArgs) -join ' '
    Set-Content -Path $Launcher -Encoding ASCII -Value @(
        '@echo off',
        'rem CouponGuard 启动脚本（install.ps1 生成）',
        "$pyLine `"%~dp0couponguard.pyz`" %*"
    )

    # 6) 加入当前用户 PATH（不改系统 PATH，无需管理员）
    $userPath = [Environment]::GetEnvironmentVariable('Path', 'User')
    if (-not $userPath) { $userPath = '' }
    $entries = $userPath -split ';' | Where-Object { $_ }
    if ($entries -notcontains $InstallDir) {
        $newPath = (@($entries) + $InstallDir) -join ';'
        [Environment]::SetEnvironmentVariable('Path', $newPath, 'User')
        Write-Host "已把 $InstallDir 加入当前用户 PATH（新开的 PowerShell/CMD 窗口生效）。"
    }
    if (($env:Path -split ';') -notcontains $InstallDir) {
        $env:Path = "$env:Path;$InstallDir"
    }

    Write-Host ''
    Write-Host "✅ 安装完成：$Target"
    & $PythonCmd @PythonArgs $Target --version
    Write-Host '直接运行：couponguard 你的工程.epro'
    Write-Host "卸载：删掉 $InstallDir，并从用户 PATH 里移除该目录。"
} finally {
    Remove-Item -Force -ErrorAction SilentlyContinue $Tmp, $ShaTmp
}
