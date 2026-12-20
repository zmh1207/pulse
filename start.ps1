# Pulse 一键启动（Windows PowerShell）
# 用法：.\start.ps1
#       .\start.ps1 -Port 9000 -WebPort 4000
#       .\start.ps1 -SkipInstall        依赖已装好，跳过安装检查
#       .\start.ps1 -CheckOnly          只体检环境，不启动服务
#
# 如果提示「未对文件进行数字签名」：这是执行策略限制，用下面任一方式即可
#   powershell -ExecutionPolicy Bypass -File .\start.ps1
#   或直接双击同目录的 start.cmd（内部已带 Bypass）
#
# 运行全过程会写入 .dev-logs\startup.log，启动异常时把该文件发出来即可定位。
param(
    [int]$Port = 8000,
    [int]$WebPort = 5173,
    [switch]$SkipInstall,
    [switch]$CheckOnly
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogDir = Join-Path $Root '.dev-logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$Transcript = Join-Path $LogDir 'startup.log'

try { Start-Transcript -Path $Transcript -Force | Out-Null } catch { }

function Step([string]$msg) { Write-Host ''; Write-Host ("[{0}] {1}" -f (Get-Date -Format 'HH:mm:ss'), $msg) -ForegroundColor Cyan }
function Ok([string]$msg)   { Write-Host ("        OK  {0}" -f $msg) -ForegroundColor Green }
function Warn([string]$msg) { Write-Host ("        !!  {0}" -f $msg) -ForegroundColor Yellow }

$backend = $null

try {
    # ---------- 1. 解释器 ----------
    Step '1/5 查找 Python（需 3.10+，且带 pip）'
    $PythonExe = $null
    foreach ($cand in @('python', 'py')) {
        $cmd = Get-Command $cand -ErrorAction SilentlyContinue
        if (-not $cmd) { Write-Host "        跳过 $cand（未找到）" -ForegroundColor DarkGray; continue }
        & $cand -c "import sys; raise SystemExit(0 if sys.version_info >= (3,10) else 1)" 2>$null
        if ($LASTEXITCODE -ne 0) { Write-Host "        跳过 $cand（版本低于 3.10）" -ForegroundColor DarkGray; continue }
        & $cand -m pip --version 2>$null | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Host "        跳过 $cand（没有 pip）" -ForegroundColor DarkGray; continue }
        $PythonExe = $cand
        break
    }
    if (-not $PythonExe) { throw '没找到可用的 Python（3.10+ 且带 pip）。请安装 Python 并勾选 Add to PATH' }
    $pyVer = (& $PythonExe -c "import sys; print(sys.version.split()[0])").Trim()
    $pyPath = (Get-Command $PythonExe).Source
    Ok "Python $pyVer  →  $pyPath"

    Step '2/5 查找 Node / npm（需 18+）'
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw '找不到 npm，请先安装 Node 18+（https://nodejs.org）' }
    $nodeVer = (& node -v).Trim()
    $npmVer = (& npm -v).Trim()
    Ok "node $nodeVer / npm $npmVer"

    Step '3/5 检查依赖'
    $needPyDeps = $false
    & $PythonExe -c "import fastapi, uvicorn" 2>$null
    if ($LASTEXITCODE -ne 0) { $needPyDeps = $true }
    $needNodeDeps = -not (Test-Path (Join-Path $Root 'frontend\node_modules'))

    Write-Host ("        后端依赖：{0}" -f $(if ($needPyDeps) { '缺失' } else { '已就绪' }))
    Write-Host ("        前端依赖：{0}" -f $(if ($needNodeDeps) { '缺失' } else { '已就绪' }))

    if ($CheckOnly) {
        Step '体检结果'
        Ok '环境自检完成，未启动任何服务'
        Write-Host "        端口 $Port / $WebPort 占用情况："
        Get-NetTCPConnection -LocalPort $Port, $WebPort -ErrorAction SilentlyContinue |
            Select-Object LocalPort, State, OwningProcess | Format-Table -AutoSize | Out-String | Write-Host
        exit 0
    }

    if (-not $SkipInstall) {
        if ($needPyDeps) {
            Step "4/5 安装后端依赖（首次 30–90 秒，会滚动输出）"
            & $PythonExe -m pip install --disable-pip-version-check -r (Join-Path $Root 'backend\requirements.txt')
            if ($LASTEXITCODE -ne 0) { throw 'pip 安装失败，请检查网络或换用国内镜像：pip config set global.index-url https://pypi.tuna.tsinghua.edu.cn/simple' }
        } else { Write-Host ''; Write-Host '  4/5 后端依赖已就绪，跳过安装' -ForegroundColor DarkGray }

        if ($needNodeDeps) {
            Step "5/5 安装前端依赖（首次 1–5 分钟，会滚动输出，别关窗口）"
            Push-Location (Join-Path $Root 'frontend')
            try {
                & npm install --no-audit --no-fund
                if ($LASTEXITCODE -ne 0) { throw 'npm install 失败，可试：npm config set registry https://registry.npmmirror.com' }
            } finally { Pop-Location }
        } else { Write-Host ''; Write-Host '  5/5 前端依赖已就绪，跳过安装' -ForegroundColor DarkGray }
    }

    # ---------- 启动后端 ----------
    Step "启动后端 http://127.0.0.1:$Port"
    $backend = Start-Process -FilePath $PythonExe `
        -ArgumentList '-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$Port" `
        -WorkingDirectory (Join-Path $Root 'backend') `
        -RedirectStandardOutput (Join-Path $LogDir 'backend.log') `
        -RedirectStandardError (Join-Path $LogDir 'backend.err.log') `
        -PassThru -WindowStyle Hidden

    Write-Host '        等待健康检查' -NoNewline
    $ready = $false
    foreach ($i in 1..40) {
        try {
            Invoke-WebRequest -UseBasicParsing -TimeoutSec 1 "http://127.0.0.1:$Port/api/v1/health" | Out-Null
            $ready = $true; break
        } catch {
            if ($backend.HasExited) { Write-Host ' ✗'; break }
            Write-Host '.' -NoNewline
            Start-Sleep -Milliseconds 500
        }
    }
    if ($ready) { Write-Host ' ✓' -ForegroundColor Green }

    if (-not $ready) {
        Write-Host ''
        Warn '后端未就绪，最后 20 行日志：'
        Get-Content (Join-Path $LogDir 'backend.log') -Tail 20 -ErrorAction SilentlyContinue | Write-Host
        Get-Content (Join-Path $LogDir 'backend.err.log') -Tail 20 -ErrorAction SilentlyContinue | Write-Host
        throw "后端启动失败（多半是端口 $Port 被占用，换端口：start.cmd -Port 9000）"
    }

    Write-Host ''
    Write-Host '  ============================================' -ForegroundColor Green
    Write-Host '   Pulse 已启动' -ForegroundColor Green
    Write-Host ("   页面   http://127.0.0.1:{0}" -f $WebPort)
    Write-Host ("   接口   http://127.0.0.1:{0}/docs" -f $Port)
    Write-Host '   停止   Ctrl + C'
    Write-Host '  ============================================' -ForegroundColor Green
    Write-Host ''

    Push-Location (Join-Path $Root 'frontend')
    try {
        $env:VITE_PROXY_TARGET = "http://127.0.0.1:$Port"
        & npm run dev -- --port $WebPort
    } finally { Pop-Location }
}
catch {
    Write-Host ''
    Write-Host ("✗ 启动失败：" + $_.Exception.Message) -ForegroundColor Red
    Write-Host ("  完整日志：$Transcript") -ForegroundColor Yellow
    exit 1
}
finally {
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
    try { Stop-Transcript | Out-Null } catch { }
}
