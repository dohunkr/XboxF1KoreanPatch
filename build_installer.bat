@echo off
chcp 65001 >nul
echo [PyInstaller] F1_25_한글패치_설치기.exe 빌드 중...
python -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin ^
  --name "F1_25_한글패치_설치기" ^
  --add-data "data\translations_ko.json;data" ^
  --add-data "tools\extract_lng.py;tools" ^
  --add-data "tools\lng_tool.py;tools" ^
  --add-data "tools\font_builder.py;tools" ^
  --hidden-import cryptography.hazmat.primitives.ciphers ^
  --hidden-import cryptography.hazmat.backends ^
  --hidden-import zstandard ^
  --hidden-import PIL.Image ^
  --hidden-import PIL.ImageDraw ^
  --hidden-import PIL.ImageFont ^
  --hidden-import numpy ^
  installer_app.py
echo.
if exist "dist\F1_25_한글패치_설치기.exe" (
  echo [완료] dist\F1_25_한글패치_설치기.exe 생성됨
) else (
  echo [실패] exe 생성 실패
  exit /b 1
)
