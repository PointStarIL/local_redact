# -----------------------------------------------------------------------------
#  setup-new-pc.ps1 - install MarcusRedact on a new, clean Windows PC.
#
#  Run it through setup-new-pc.bat (double-click). It:
#    1. Installs what is missing: Python 3.12 (x64), Git, Tesseract OCR + Hebrew.
#    2. Downloads the app from GitHub as a git copy (this is what makes the
#       in-app auto-update work).
#    3. Runs install.py: virtual environment, libraries, detection server,
#       secrets (.env), desktop shortcut and a final check.
#
#  Secrets (RunPod key etc.) are stored only in %APPDATA%\MarcusRedact\.env,
#  outside the code folder, so they never reach git.
#
#  Safe to run again: anything already installed is skipped and an existing
#  folder is updated.
#
#  ENGLISH / ASCII ONLY for console text: Hebrew is not displayed correctly in
#  the Windows console.
# -----------------------------------------------------------------------------
param(
    [string]$InstallDir = (Join-Path $env:USERPROFILE 'MarcusRedact'),
    [string]$Branch = 'main',
    [switch]$SkipPrereqs
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # makes Invoke-WebRequest much faster in PowerShell 5.1
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$RepoUrl   = 'https://github.com/PointStarIL/local_redact.git'
$PyMinor   = @(10, 11, 12, 13)               # versions install.py supports
$PyFallbackUrl = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
$HebUrl    = 'https://github.com/tesseract-ocr/tessdata/raw/main/heb.traineddata'
$TempDir   = Join-Path $env:TEMP 'MarcusRedact-setup'
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

function Title($t)  { Write-Host ''; Write-Host ('=' * 68) -ForegroundColor Cyan; Write-Host $t -ForegroundColor Cyan; Write-Host ('=' * 68) -ForegroundColor Cyan }
function Step($t)   { Write-Host ''; Write-Host ">> $t" -ForegroundColor Yellow }
function Ok($t)     { Write-Host "  [OK] $t" -ForegroundColor Green }
function Warn($t)   { Write-Host "  [!]  $t" -ForegroundColor DarkYellow }
function Fail($t)   { Write-Host "  [X]  $t" -ForegroundColor Red }

function Refresh-Path {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = (@($m, $u) | Where-Object { $_ }) -join ';'
}

function Have-Winget { [bool](Get-Command winget -ErrorAction SilentlyContinue) }

function Winget-Install([string]$Id, [string[]]$Extra = @()) {
    if (-not (Have-Winget)) { return $false }
    Write-Host "  Installing $Id with winget... (approve the Windows permission prompt if it appears)"
    $wargs = @('install', '--id', $Id, '-e', '--silent', '--source', 'winget',
               '--accept-package-agreements', '--accept-source-agreements') + $Extra
    & winget @wargs | Out-Host
    Refresh-Path
    return $true   # winget returns an error code even for "already installed"; success is checked afterwards
}

function Download([string]$Url, [string]$OutFile) {
    Write-Host "  Downloading $Url"
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $OutFile
}

function Latest-Asset([string]$Repo, [string]$Pattern) {
    $rel = Invoke-RestMethod -UseBasicParsing -Uri "https://api.github.com/repos/$Repo/releases/latest" `
                             -Headers @{ 'User-Agent' = 'MarcusRedact-setup' }
    $a = $rel.assets | Where-Object { $_.name -match $Pattern } | Select-Object -First 1
    if (-not $a) { throw "No installer found in $Repo" }
    return $a.browser_download_url
}

# ------------------------------------------------------------------- Python
function Test-Python([string]$Exe, [string[]]$Pre = @()) {
    try {
        $v = & $Exe @Pre -c "import sys,sysconfig;print('%d.%d %s' % (sys.version_info[0], sys.version_info[1], sysconfig.get_platform()))" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $v) { return $null }
        $ver, $plat = "$v".Trim().Split(' ')
        # On ARM PCs (e.g. Surface) OpenCV has no ready-made packages for ARM64 Python,
        # so we use x64 Python, which runs there under emulation.
        if ($plat -ne 'win-amd64') { return $null }
        $parts = $ver.Split('.')
        if ([int]$parts[0] -eq 3 -and $PyMinor -contains [int]$parts[1]) {
            return (& $Exe @Pre -c "import sys;print(sys.executable)" 2>$null | Select-Object -First 1).Trim()
        }
    } catch { }
    return $null
}

function Find-Python {
    foreach ($m in ($PyMinor | Sort-Object -Descending)) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            $p = Test-Python 'py' @("-3.$m"); if ($p) { return $p }
        }
    }
    foreach ($name in 'python', 'python3') {
        $c = Get-Command $name -ErrorAction SilentlyContinue
        # skip the Microsoft Store "python" stub inside WindowsApps
        if ($c -and $c.Source -notmatch 'WindowsApps') {
            $p = Test-Python $c.Source; if ($p) { return $p }
        }
    }
    foreach ($m in ($PyMinor | Sort-Object -Descending)) {
        foreach ($cand in @(
                (Join-Path $env:LOCALAPPDATA "Programs\Python\Python3$m\python.exe"),
                (Join-Path $env:ProgramFiles "Python3$m\python.exe"),
                "C:\Python3$m\python.exe")) {
            if (Test-Path $cand) { $p = Test-Python $cand; if ($p) { return $p } }
        }
    }
    return $null
}

function Ensure-Python {
    Step 'Python'
    $py = Find-Python
    if ($py) { Ok "Found: $py"; return $py }
    # x64 explicitly, also on ARM64 (see Test-Python)
    Winget-Install 'Python.Python.3.12' @('--scope', 'user', '--architecture', 'x64') | Out-Null
    $py = Find-Python
    if (-not $py) {
        Warn 'winget not available or failed - installing directly from python.org'
        $f = Join-Path $TempDir 'python-setup.exe'
        Download $PyFallbackUrl $f
        Start-Process -FilePath $f -Wait -ArgumentList `
            '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1', 'Include_test=0'
        Refresh-Path
        $py = Find-Python
    }
    if (-not $py) { throw 'Installing Python failed.' }
    Ok "Installed: $py"
    return $py
}

# ---------------------------------------------------------------------- Git
function Find-Git {
    $c = Get-Command git -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($cand in @((Join-Path $env:ProgramFiles 'Git\cmd\git.exe'),
                        (Join-Path $env:LOCALAPPDATA 'Programs\Git\cmd\git.exe'))) {
        if (Test-Path $cand) { $env:Path += ';' + (Split-Path $cand); return $cand }
    }
    return $null
}

function Ensure-Git {
    Step 'Git (needed for auto-update)'
    $g = Find-Git
    if ($g) { Ok "Found: $g"; return }
    Winget-Install 'Git.Git' | Out-Null
    $g = Find-Git
    if (-not $g) {
        Warn 'winget not available or failed - installing directly from git-for-windows'
        $f = Join-Path $TempDir 'git-setup.exe'
        Download (Latest-Asset 'git-for-windows/git' '^Git-[\d.]+-64-bit\.exe$') $f
        Start-Process -FilePath $f -Wait -ArgumentList '/VERYSILENT', '/NORESTART', '/NOCANCEL', '/SP-'
        Refresh-Path
        $g = Find-Git
    }
    if (-not $g) { throw 'Installing Git failed.' }
    Ok "Installed: $g"
}

# ---------------------------------------------------------------- Tesseract
function Find-Tesseract {
    $c = Get-Command tesseract -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($cand in @((Join-Path $env:ProgramFiles 'Tesseract-OCR\tesseract.exe'),
                        (Join-Path ${env:ProgramFiles(x86)} 'Tesseract-OCR\tesseract.exe'),
                        (Join-Path $env:LOCALAPPDATA 'Programs\Tesseract-OCR\tesseract.exe'),
                        (Join-Path $env:LOCALAPPDATA 'Tesseract-OCR\tesseract.exe'))) {
        if ($cand -and (Test-Path $cand)) { return $cand }
    }
    return $null
}

function Ensure-Tesseract {
    Step 'Tesseract OCR (reading scanned documents)'
    $t = Find-Tesseract
    if (-not $t) {
        Winget-Install 'UB-Mannheim.TesseractOCR' | Out-Null
        $t = Find-Tesseract
    }
    if (-not $t) {
        Warn 'winget not available or failed - installing directly from UB-Mannheim'
        $f = Join-Path $TempDir 'tesseract-setup.exe'
        Download (Latest-Asset 'UB-Mannheim/tesseract' 'w64-setup.*\.exe$') $f
        Start-Process -FilePath $f -Wait -ArgumentList '/S'
        $t = Find-Tesseract
    }
    if (-not $t) { Warn 'Tesseract was not installed. The app will work, but without OCR for scanned documents.'; return }
    Ok "Found: $t"

    # Hebrew language pack: the silent install brings only English
    $tessdata = Join-Path (Split-Path $t) 'tessdata'
    $heb = Join-Path $tessdata 'heb.traineddata'
    if (Test-Path $heb) { Ok 'Hebrew language pack is installed.'; return }
    $tmp = Join-Path $TempDir 'heb.traineddata'
    Download $HebUrl $tmp
    try {
        Copy-Item $tmp $heb -Force
    } catch {
        # Program Files needs admin rights - copy in an elevated window (Windows will ask)
        Write-Host '  Copying the Hebrew pack into the Tesseract folder (administrator approval needed)...'
        $cmd = "Copy-Item -LiteralPath '$($tmp -replace "'", "''")' -Destination '$($heb -replace "'", "''")' -Force"
        $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
        Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden `
            -ArgumentList '-NoProfile', '-EncodedCommand', $enc
    }
    if (Test-Path $heb) { Ok 'Hebrew language pack installed.' }
    else { Warn "Could not install heb.traineddata. Copy it manually from $HebUrl to $tessdata" }
}

# ------------------------------------------------------ download the app
function Ensure-Repo {
    Step "Downloading the app to $InstallDir"
    if (Test-Path (Join-Path $InstallDir '.git')) {
        Write-Host '  The app is already there - updating to the latest version.'
        & git -C $InstallDir fetch --tags --prune origin | Out-Host
        & git -C $InstallDir pull --ff-only | Out-Host
        if ($LASTEXITCODE -ne 0) { Warn 'Update failed (maybe local changes). Continuing with the existing copy.' }
        else { Ok 'Updated.' }
        return
    }
    if ((Test-Path $InstallDir) -and (Get-ChildItem -Force $InstallDir | Select-Object -First 1)) {
        throw "The folder $InstallDir exists, is not empty and is not a git copy. Rename or delete it, then run again."
    }
    # autocrlf=true: .bat files get Windows line endings and git does not see a "local change"
    # that would block the auto-update.
    & git clone -c core.autocrlf=true --branch $Branch $RepoUrl $InstallDir | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'Download from GitHub failed. Check the internet connection.' }
    Ok 'Downloaded.'
    if ($Branch -ne 'main') {
        Warn "Installed from branch '$Branch' (test). Auto-update follows main: after the merge run"
        Warn "  git -C `"$InstallDir`" checkout main"
    }
}

# --------------------------------------------------------------------- main
try {
    Title 'MarcusRedact setup - document redaction'
    Write-Host "Install folder: $InstallDir"

    if ($SkipPrereqs) {
        $py = Find-Python
        if (-not $py) { throw 'No suitable Python found. Run without -SkipPrereqs.' }
        if (-not (Find-Git)) { throw 'Git not found. Run without -SkipPrereqs.' }
    } else {
        $py = Ensure-Python
        Ensure-Git
        Ensure-Tesseract
    }

    Ensure-Repo

    Step 'Configuring the app (environment, libraries, detection server, secrets)'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    Push-Location $InstallDir
    try { & $py (Join-Path $InstallDir 'install.py') } finally { Pop-Location }
    $rc = $LASTEXITCODE
    if ($rc -ne 0) { throw "The configuration step did not finish (code $rc). See the messages above." }

    Title 'All done'
    Write-Host "  The app is installed in $InstallDir and opens from the desktop shortcut."
    Write-Host '  Updates: the app checks on every start and updates with one click.'
    Write-Host "  To change secrets (RunPod key etc.): run set_secrets.bat in the app folder."
    exit 0
} catch {
    Write-Host ''
    Fail $_.Exception.Message
    exit 1
}
