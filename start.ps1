# Pramaan DMS: start (or stop) the whole app with one command.
#   .\start.cmd              start everything and open the browser
#   .\start.cmd -Build       rebuild the images first (after code changes)
#   .\start.cmd -NoBrowser   start without opening the browser
#   .\start.cmd -Stop        stop the app (all data is kept)
param([switch]$Build, [switch]$NoBrowser, [switch]$Stop)

Set-Location $PSScriptRoot

function Write-Step($text) { Write-Host "`n==> $text" -ForegroundColor Cyan }
function Stop-WithError($text) { Write-Host "`nERROR: $text" -ForegroundColor Red; exit 1 }
function Test-Docker { docker info *> $null; return $LASTEXITCODE -eq 0 }

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { Stop-WithError "Docker is not installed." }

if (-not (Test-Docker)) {
    if ($Stop) { Write-Host "Docker is not running, so the app is already stopped."; exit 0 }
    Write-Step "Starting Docker Desktop (this can take a minute or two)"
    # Docker Desktop installs for one user (LocalAppData) or for everyone (Program Files).
    $desktop = "$env:LOCALAPPDATA\Programs\DockerDesktop\Docker Desktop.exe",
               "$env:ProgramFiles\Docker\Docker\Docker Desktop.exe" |
        Where-Object { Test-Path $_ } | Select-Object -First 1
    if (-not $desktop) { Stop-WithError "Docker Desktop was not found. Start Docker yourself, then run this again." }
    Start-Process $desktop
    $deadline = (Get-Date).AddMinutes(4)
    while (-not (Test-Docker)) {
        if ((Get-Date) -gt $deadline) { Stop-WithError "Docker did not start in 4 minutes. Open Docker Desktop and check it." }
        Start-Sleep -Seconds 5
    }
}

if ($Stop) {
    Write-Step "Stopping the app (data is kept)"
    docker compose down
    exit $LASTEXITCODE
}

$python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) { $python = "python" }

if (-not (Test-Path ".env")) {
    Write-Step "First run: creating local secrets"
    & $python tools/setup_env.py
    if ($LASTEXITCODE -ne 0) { Stop-WithError "setup_env.py failed. It needs Python with the 'cryptography' package." }
}

# Images are built one by one: 'compose up --build' fails on some Docker versions (D135).
$images = @(
    @{ Tag = "pramaan-worker:dev";   Args = @("-f", "docker/api.Dockerfile", "--target", "worker", ".") },
    @{ Tag = "pramaan-api:dev";      Args = @("-f", "docker/api.Dockerfile", "--target", "api", ".") },
    @{ Tag = "pramaan-tsa:dev";      Args = @("-f", "docker/tsa.Dockerfile", ".") },
    @{ Tag = "pramaan-frontend:dev"; Args = @("./frontend") }
)
foreach ($image in $images) {
    docker image inspect $image.Tag *> $null
    if ($Build -or $LASTEXITCODE -ne 0) {
        Write-Step "Building $($image.Tag)"
        $buildArgs = $image.Args
        docker build -t $image.Tag @buildArgs
        if ($LASTEXITCODE -ne 0) { Stop-WithError "Build of $($image.Tag) failed." }
    }
}

# The plain HTTP port (it only redirects to HTTPS) is sometimes taken by another program.
$running = docker compose ps -q --status running frontend 2>$null
if ($running) {
    $current = docker compose port frontend 8080 2>$null
    if ($current -match ":(\d+)$") { $env:PRAMAAN_HTTP_PORT = $Matches[1] }
} elseif (Get-NetTCPConnection -LocalPort 8080 -State Listen -ErrorAction SilentlyContinue) {
    $free = 8081..8099 | Where-Object { -not (Get-NetTCPConnection -LocalPort $_ -State Listen -ErrorAction SilentlyContinue) } | Select-Object -First 1
    $env:PRAMAAN_HTTP_PORT = "$free"
    Write-Host "Port 8080 is busy, using $free for the redirect."
}

Write-Step "Starting services and waiting until they are healthy (the first run can take 10 minutes)"
docker compose up -d --wait --wait-timeout 900
if ($LASTEXITCODE -ne 0) {
    docker compose ps -a
    Stop-WithError "The app did not become healthy. See: docker compose logs --tail 50 api worker"
}

$accounts = "data\demo_accounts.txt"
if (-not (Test-Path $accounts)) {
    Write-Step "Creating the demo accounts"
    $out = docker compose exec -T api python -m app.auth.cli seed-demo
    if ($LASTEXITCODE -eq 0 -and ($out -match "password:")) {
        New-Item -ItemType Directory -Force data | Out-Null
        # UTF-8 without a byte order mark, so tools/demo_code.py can read it.
        [IO.File]::WriteAllLines((Join-Path $PSScriptRoot $accounts), [string[]]$out)
    } else {
        Write-Host "No new demo accounts were saved (they may exist already)." -ForegroundColor Yellow
    }
}

$port = "8443"
$published = docker compose port frontend 8443 2>$null
if ($published -match ":(\d+)$") { $port = $Matches[1] }
$url = "https://127.0.0.1:$port"

Write-Host "`nPramaan DMS is running." -ForegroundColor Green
Write-Host "  App:           $url   (accept the local certificate warning)"
Write-Host "  Public check:  $url/check"
Write-Host "  Accounts:      $accounts"
Write-Host "  Sign-in code:  .venv\Scripts\python tools\demo_code.py USR-IO-4491"
Write-Host "  Stop:          .\start.cmd -Stop"
if (-not $NoBrowser) { Start-Process $url }
