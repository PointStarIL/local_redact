# -----------------------------------------------------------------------------
#  setup-new-pc.ps1 — התקנת MarcusRedact על מחשב Windows חדש ונקי.
#
#  מפעילים דרך setup-new-pc.bat (לחיצה כפולה). הסקריפט:
#    1. מתקין את מה שחסר: Python 3.12, Git, Tesseract OCR + חבילת השפה העברית.
#    2. מוריד את התוכנה מ-GitHub כעותק git (זה מה שמאפשר את העדכון האוטומטי).
#    3. מריץ את install.py: סביבה וירטואלית, ספריות, שרת הזיהוי, הסודות (.env),
#       קיצור דרך בשולחן העבודה ובדיקה סופית.
#
#  הסודות (מפתח RunPod וכו') נשמרים רק ב-%APPDATA%\MarcusRedact\.env,
#  מחוץ לתיקיית הקוד, ולכן לעולם לא נכנסים לגיט.
#
#  אפשר להריץ שוב בבטחה: מה שכבר מותקן מדולג, ותיקייה קיימת מתעדכנת.
#
#  הקובץ שמור ב-UTF-8 עם BOM — בלי ה-BOM, PowerShell 5.1 קורא את העברית כג'יבריש.
# -----------------------------------------------------------------------------
param(
    [string]$InstallDir = (Join-Path $env:USERPROFILE 'MarcusRedact'),
    [string]$Branch = 'main',
    [switch]$SkipPrereqs
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # מאיץ מאוד את Invoke-WebRequest ב-PowerShell 5.1
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$RepoUrl   = 'https://github.com/PointStarIL/local_redact.git'
$PyMinor   = @(10, 11, 12, 13)               # טווח הגרסאות ש-install.py תומך בו
$PyFallbackUrl = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe'
$HebUrl    = 'https://github.com/tesseract-ocr/tessdata/raw/main/heb.traineddata'
$TempDir   = Join-Path $env:TEMP 'MarcusRedact-setup'
New-Item -ItemType Directory -Force -Path $TempDir | Out-Null

function Title($t)  { Write-Host ''; Write-Host ('=' * 68) -ForegroundColor Cyan; Write-Host $t -ForegroundColor Cyan; Write-Host ('=' * 68) -ForegroundColor Cyan }
function Step($t)   { Write-Host ''; Write-Host "» $t" -ForegroundColor Yellow }
function Ok($t)     { Write-Host "  ✓ $t" -ForegroundColor Green }
function Warn($t)   { Write-Host "  ! $t" -ForegroundColor DarkYellow }
function Fail($t)   { Write-Host "  ✗ $t" -ForegroundColor Red }

function Refresh-Path {
    $m = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $u = [Environment]::GetEnvironmentVariable('Path', 'User')
    $env:Path = (@($m, $u) | Where-Object { $_ }) -join ';'
}

function Have-Winget { [bool](Get-Command winget -ErrorAction SilentlyContinue) }

function Winget-Install([string]$Id, [string[]]$Extra = @()) {
    if (-not (Have-Winget)) { return $false }
    Write-Host "  מתקין $Id דרך winget… (אם יופיע חלון הרשאות של Windows — אשרו)"
    $wargs = @('install', '--id', $Id, '-e', '--silent', '--source', 'winget',
               '--accept-package-agreements', '--accept-source-agreements') + $Extra
    & winget @wargs | Out-Host
    Refresh-Path
    return $true   # winget מחזיר קוד שגיאה גם כש"כבר מותקן"; ההצלחה נבדקת אחר כך
}

function Download([string]$Url, [string]$OutFile) {
    Write-Host "  מוריד $Url"
    Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $OutFile
}

function Latest-Asset([string]$Repo, [string]$Pattern) {
    $rel = Invoke-RestMethod -UseBasicParsing -Uri "https://api.github.com/repos/$Repo/releases/latest" `
                             -Headers @{ 'User-Agent' = 'MarcusRedact-setup' }
    $a = $rel.assets | Where-Object { $_.name -match $Pattern } | Select-Object -First 1
    if (-not $a) { throw "לא נמצא קובץ התקנה ב-$Repo" }
    return $a.browser_download_url
}

# ------------------------------------------------------------------- Python
function Test-Python([string]$Exe, [string[]]$Pre = @()) {
    try {
        $v = & $Exe @Pre -c "import sys,sysconfig;print('%d.%d %s' % (sys.version_info[0], sys.version_info[1], sysconfig.get_platform()))" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $v) { return $null }
        $ver, $plat = "$v".Trim().Split(' ')
        # במחשבי ARM (למשל Surface) אין ל-OpenCV חבילות מוכנות ל-Python של ARM64,
        # ולכן משתמשים ב-Python של x64, שרץ שם באמולציה.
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
        # מדלגים על "python" של Microsoft Store (קיצור ריק בתוך WindowsApps)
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
    if ($py) { Ok "נמצא: $py"; return $py }
    # x64 במפורש: גם במחשב ARM64 (ראו Test-Python)
    Winget-Install 'Python.Python.3.12' @('--scope', 'user', '--architecture', 'x64') | Out-Null
    $py = Find-Python
    if (-not $py) {
        Warn 'winget לא זמין או נכשל — מתקין ישירות מ-python.org'
        $f = Join-Path $TempDir 'python-setup.exe'
        Download $PyFallbackUrl $f
        Start-Process -FilePath $f -Wait -ArgumentList `
            '/quiet', 'InstallAllUsers=0', 'PrependPath=1', 'Include_launcher=1', 'Include_test=0'
        Refresh-Path
        $py = Find-Python
    }
    if (-not $py) { throw 'התקנת Python נכשלה.' }
    Ok "הותקן: $py"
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
    Step 'Git (נדרש לעדכון האוטומטי)'
    $g = Find-Git
    if ($g) { Ok "נמצא: $g"; return }
    Winget-Install 'Git.Git' | Out-Null
    $g = Find-Git
    if (-not $g) {
        Warn 'winget לא זמין או נכשל — מתקין ישירות מ-git-for-windows'
        $f = Join-Path $TempDir 'git-setup.exe'
        Download (Latest-Asset 'git-for-windows/git' '^Git-[\d.]+-64-bit\.exe$') $f
        Start-Process -FilePath $f -Wait -ArgumentList '/VERYSILENT', '/NORESTART', '/NOCANCEL', '/SP-'
        Refresh-Path
        $g = Find-Git
    }
    if (-not $g) { throw 'התקנת Git נכשלה.' }
    Ok "הותקן: $g"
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
    Step 'Tesseract OCR (קריאת מסמכים סרוקים)'
    $t = Find-Tesseract
    if (-not $t) {
        Winget-Install 'UB-Mannheim.TesseractOCR' | Out-Null
        $t = Find-Tesseract
    }
    if (-not $t) {
        Warn 'winget לא זמין או נכשל — מתקין ישירות מ-UB-Mannheim'
        $f = Join-Path $TempDir 'tesseract-setup.exe'
        Download (Latest-Asset 'UB-Mannheim/tesseract' 'w64-setup.*\.exe$') $f
        Start-Process -FilePath $f -Wait -ArgumentList '/S'
        $t = Find-Tesseract
    }
    if (-not $t) { Warn 'Tesseract לא הותקן. התוכנה תעבוד, אבל בלי OCR למסמכים סרוקים.'; return }
    Ok "נמצא: $t"

    # חבילת השפה העברית: ההתקנה השקטה מביאה רק אנגלית
    $tessdata = Join-Path (Split-Path $t) 'tessdata'
    $heb = Join-Path $tessdata 'heb.traineddata'
    if (Test-Path $heb) { Ok 'חבילת השפה העברית מותקנת.'; return }
    $tmp = Join-Path $TempDir 'heb.traineddata'
    Download $HebUrl $tmp
    try {
        Copy-Item $tmp $heb -Force
    } catch {
        # Program Files דורש הרשאת מנהל — מעתיקים בחלון מורשה (יופיע אישור של Windows)
        Write-Host '  מעתיק את חבילת העברית לתיקיית Tesseract (נדרש אישור מנהל)…'
        $cmd = "Copy-Item -LiteralPath '$($tmp -replace "'", "''")' -Destination '$($heb -replace "'", "''")' -Force"
        $enc = [Convert]::ToBase64String([Text.Encoding]::Unicode.GetBytes($cmd))
        Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden `
            -ArgumentList '-NoProfile', '-EncodedCommand', $enc
    }
    if (Test-Path $heb) { Ok 'חבילת השפה העברית הותקנה.' }
    else { Warn "לא הצלחתי להתקין את heb.traineddata. העתיקו ידנית מ-$HebUrl אל $tessdata" }
}

# ---------------------------------------------------------- הורדת התוכנה
function Ensure-Repo {
    Step "הורדת התוכנה אל $InstallDir"
    if (Test-Path (Join-Path $InstallDir '.git')) {
        Write-Host '  התוכנה כבר קיימת — מעדכן לגרסה האחרונה.'
        & git -C $InstallDir fetch --tags --prune origin | Out-Host
        & git -C $InstallDir pull --ff-only | Out-Host
        if ($LASTEXITCODE -ne 0) { Warn 'העדכון לא הצליח (אולי יש שינויים מקומיים). ממשיכים עם הקיים.' }
        else { Ok 'עודכן.' }
        return
    }
    if ((Test-Path $InstallDir) -and (Get-ChildItem -Force $InstallDir | Select-Object -First 1)) {
        throw "התיקייה $InstallDir קיימת ואינה ריקה (וגם אינה עותק git). שנו את שמה או מחקו אותה, והריצו שוב."
    }
    # autocrlf=true: קובצי ה-bat נשמרים עם סופי שורה של Windows, וגיט לא רואה בהם "שינוי מקומי"
    # שהיה חוסם את העדכון האוטומטי.
    & git clone -c core.autocrlf=true --branch $Branch $RepoUrl $InstallDir | Out-Host
    if ($LASTEXITCODE -ne 0) { throw 'ההורדה מ-GitHub נכשלה. בדקו חיבור לאינטרנט.' }
    Ok 'הורד.'
    if ($Branch -ne 'main') {
        Warn "הותקן מהענף '$Branch' (בדיקה). העדכון האוטומטי מיועד לענף main: אחרי המיזוג הריצו"
        Warn "  git -C `"$InstallDir`" checkout main"
    }
}

# --------------------------------------------------------------------- main
try {
    Title 'התקנת MarcusRedact — השחרת מסמכים'
    Write-Host "תיקיית ההתקנה: $InstallDir"

    if ($SkipPrereqs) {
        $py = Find-Python
        if (-not $py) { throw 'לא נמצא Python מתאים. הריצו בלי -SkipPrereqs.' }
        if (-not (Find-Git)) { throw 'לא נמצא Git. הריצו בלי -SkipPrereqs.' }
    } else {
        $py = Ensure-Python
        Ensure-Git
        Ensure-Tesseract
    }

    Ensure-Repo

    Step 'הגדרת התוכנה (סביבה, ספריות, שרת זיהוי וסודות)'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    Push-Location $InstallDir
    try { & $py (Join-Path $InstallDir 'install.py') } finally { Pop-Location }
    $rc = $LASTEXITCODE
    if ($rc -ne 0) { throw "שלב ההגדרה לא הסתיים (קוד $rc). ראו את ההודעות למעלה." }

    Title 'הכול מוכן'
    Write-Host "  התוכנה מותקנת ב-$InstallDir ונפתחת מקיצור הדרך 'השחרת מסמכים' בשולחן העבודה."
    Write-Host '  עדכונים: התוכנה בודקת בעצמה בכל הפעלה, ומתעדכנת בלחיצה על "עדכן".'
    Write-Host "  שינוי הסודות (מפתח RunPod וכו'): set_secrets.bat בתיקיית התוכנה."
    exit 0
} catch {
    Write-Host ''
    Fail $_.Exception.Message
    exit 1
}
