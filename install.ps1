#Requires -Version 5.1
param(
    [ValidateSet("install", "restore", "status")]
    [string]$Action = "install",
    [string]$GameDir = ""
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$ScriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$RegPaths = @(
    "HKLM:\SOFTWARE\Codemasters\F1_25",
    "HKLM:\SOFTWARE\WOW6432Node\Codemasters\F1_25"
)

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $p = New-Object Security.Principal.WindowsPrincipal($id)
    return $p.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Test-Admin) -and $Action -ne "status") {
    Write-Host "[안내] 레지스트리 언어 설정 변경을 위해 관리자 권한으로 다시 실행합니다..." -ForegroundColor Yellow
    $argList = "-NoProfile -ExecutionPolicy Bypass -File `"$PSCommandPath`" -Action $Action"
    if ($GameDir) { $argList += " -GameDir `"$GameDir`"" }
    Start-Process -FilePath "powershell.exe" -ArgumentList $argList -Verb RunAs
    exit 0
}

function Find-GameDir {
    if ($GameDir -and (Test-Path (Join-Path $GameDir "F1_25.exe"))) {
        return $GameDir.TrimEnd('\')
    }
    foreach ($rp in $RegPaths) {
        if (Test-Path $rp) {
            $val = (Get-ItemProperty -Path $rp -ErrorAction SilentlyContinue).'Install Dir'
            if ($val -and (Test-Path (Join-Path $val "F1_25.exe"))) {
                return $val.TrimEnd('\')
            }
        }
    }
    $defaults = @(
        "D:\EA Games\F1 25",
        "C:\Program Files\EA Games\F1 25",
        "D:\Program Files\EA Games\F1 25",
        "C:\XboxGames\F1 25\Content",
        "D:\XboxGames\F1 25\Content"
    )
    foreach ($d in $defaults) {
        if (Test-Path (Join-Path $d "F1_25.exe")) {
            return $d
        }
    }
    return ""
}

function Ensure-PythonDeps {
    $py = Get-Command python -ErrorAction SilentlyContinue
    if (-not $py) {
        $py = Get-Command py -ErrorAction SilentlyContinue
    }
    if (-not $py) {
        throw "Python 3.10 이상이 필요합니다. https://www.python.org/downloads/ 에서 설치 후 다시 실행하세요."
    }
    $pyExe = $py.Source
    Write-Host "[1/5] Python 확인 완료: $pyExe" -ForegroundColor Cyan
    $check = & $pyExe -c "import cryptography, zstandard, PIL, numpy" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Host "      필수 Python 패키지를 자동 설치합니다 (cryptography, zstandard, pillow, numpy)..." -ForegroundColor Yellow
        & $pyExe -m pip install --quiet cryptography zstandard pillow numpy
        if ($LASTEXITCODE -ne 0) {
            throw "필수 Python 패키지 설치 실패"
        }
    }
    return $pyExe
}

$targetDir = Find-GameDir
if (-not $targetDir) {
    Write-Host "F1 25 설치 폴더를 자동으로 찾지 못했습니다." -ForegroundColor Yellow
    $inputDir = Read-Host "F1 25 설치 폴더 경로를 입력하세요 (예: D:\EA Games\F1 25)"
    if (-not $inputDir -or -not (Test-Path (Join-Path $inputDir "F1_25.exe"))) {
        throw "유효한 F1 25 설치 폴더가 아닙니다 (F1_25.exe 없음): $inputDir"
    }
    $targetDir = $inputDir.TrimEnd('\')
}

$backupDir = Join-Path $targetDir "_KoreanPatchBackup"
$fontErp = Join-Path $targetDir "2025_asset_groups\ui_package\fonts_japanese.erp"
$lngDir = Join-Path $targetDir "localisation\2025_release"
$lngTarget = Join-Path $lngDir "language_jap.lng"
$transJson = Join-Path $ScriptRoot "data\translations_ko.json"

Write-Host "=====================================================" -ForegroundColor Green
Write-Host "  EA SPORTS F1 25 (Xbox Game Pass) 한글패치 도구" -ForegroundColor Green
Write-Host "  설치 폴더: $targetDir" -ForegroundColor Green
Write-Host "=====================================================" -ForegroundColor Green

if ($Action -eq "status") {
    $loc = (Get-ItemProperty -Path $RegPaths[0] -ErrorAction SilentlyContinue).Locale
    Write-Host "레지스트리 Locale : $loc"
    Write-Host "한글 LNG 존재     : $(Test-Path $lngTarget)"
    Write-Host "백업 폴더 존재    : $(Test-Path $backupDir)"
    exit 0
}

if ($Action -eq "restore") {
    Write-Host "[복구] 원본 파일 및 레지스트리를 복원합니다..." -ForegroundColor Cyan
    if (Test-Path (Join-Path $backupDir "fonts_japanese.erp.bak")) {
        Copy-Item -Force (Join-Path $backupDir "fonts_japanese.erp.bak") $fontErp
        Write-Host "  - fonts_japanese.erp 복원 완료"
    }
    if (Test-Path $lngTarget) {
        Remove-Item -Force $lngTarget
        Write-Host "  - language_jap.lng 제거 완료"
    }
    $localeBak = Join-Path $backupDir "locale.txt"
    $origLocale = "en_GB"
    if (Test-Path $localeBak) {
        $origLocale = (Get-Content $localeBak -Raw).Trim()
    }
    foreach ($rp in $RegPaths) {
        if (Test-Path $rp) {
            Set-ItemProperty -Path $rp -Name "Locale" -Value $origLocale
            Write-Host "  - $rp Locale -> $origLocale 복원 완료"
        }
    }
    Write-Host "`n[완료] F1 25 원본 상태 복구가 끝났습니다!" -ForegroundColor Green
    exit 0
}

# === INSTALL ===
if (-not (Test-Path $transJson)) {
    throw "번역 데이터 파일이 없습니다: $transJson"
}

$pyExe = Ensure-PythonDeps

# 1. Backup stock font & locale (only once)
New-Item -ItemType Directory -Force -Path $backupDir | Out-Null
$fontBak = Join-Path $backupDir "fonts_japanese.erp.bak"
if (-not (Test-Path $fontBak)) {
    Copy-Item -Force $fontErp $fontBak
    Write-Host "[2/5] 원본 fonts_japanese.erp 백업 완료" -ForegroundColor Cyan
} else {
    Write-Host "[2/5] 기존 백업 유지 ($fontBak)" -ForegroundColor Cyan
}

$localeBak = Join-Path $backupDir "locale.txt"
if (-not (Test-Path $localeBak)) {
    $curLocale = (Get-ItemProperty -Path $RegPaths[0] -ErrorAction SilentlyContinue).Locale
    if (-not $curLocale) { $curLocale = "en_GB" }
    Set-Content -Path $localeBak -Value $curLocale -Encoding UTF8
}

# 2. Extract stock language_eng.lng from local game.dat (read-only)
$tmpDir = Join-Path $env:TEMP "f1_25_ko_patch"
New-Item -ItemType Directory -Force -Path $tmpDir | Out-Null
$engLng = Join-Path $tmpDir "language_eng.lng"

Write-Host "[3/5] 게임 원본에서 영어 언어 파일 추출 중 (game.dat 읽기 전용)..." -ForegroundColor Cyan
& $pyExe (Join-Path $ScriptRoot "tools\extract_lng.py") --game-dir "$targetDir" --entry "localisation/2025_release/language_eng.lng" --out "$engLng"
if ($LASTEXITCODE -ne 0) { throw "language_eng.lng 추출 실패" }

# 3. Apply 100% Korean translations -> localisation/2025_release/language_jap.lng
New-Item -ItemType Directory -Force -Path $lngDir | Out-Null
Write-Host "[4/5] 100% 한글 번역본 language_jap.lng 빌드 및 해시 검증 중..." -ForegroundColor Cyan
& $pyExe (Join-Path $ScriptRoot "tools\lng_tool.py") apply --in "$engLng" --map "$transJson" --out "$lngTarget"
if ($LASTEXITCODE -ne 0) { throw "language_jap.lng 빌드 실패" }

# 4. Build Hangul SDF font ERP -> fonts_japanese.erp
Write-Host "[5/5] 한글 SDF 폰트 아틀라스(fonts_japanese.erp) 생성 및 적용 중 (약 20~40초 소요)..." -ForegroundColor Cyan
& $pyExe (Join-Path $ScriptRoot "tools\font_builder.py") --stock-erp "$fontBak" --out-erp "$fontErp" --translations "$transJson"
if ($LASTEXITCODE -ne 0) { throw "fonts_japanese.erp 생성 실패" }

# 5. Switch registry Locale -> ja_JP
foreach ($rp in $RegPaths) {
    if (Test-Path $rp) {
        Set-ItemProperty -Path $rp -Name "Locale" -Value "ja_JP"
    }
}

# Cleanup temp extracted eng file
Remove-Item -Recurse -Force $tmpDir -ErrorAction SilentlyContinue

Write-Host "`n=====================================================" -ForegroundColor Green
Write-Host "  [설치 완료] F1 25 한글패치가 적용되었습니다!" -ForegroundColor Green
Write-Host "  - 언어 파일: $lngTarget" -ForegroundColor Gray
Write-Host "  - 폰트 파일: $fontErp" -ForegroundColor Gray
Write-Host "  - 레지스트리 Locale: ja_JP (원본 백업: $localeBak)" -ForegroundColor Gray
Write-Host "  - 복구가 필요하면 F1_25_원본복구.bat 을 실행하세요." -ForegroundColor Gray
Write-Host "=====================================================" -ForegroundColor Green
