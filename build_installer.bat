@echo off
chcp 65001 >nul
echo [PyInstaller] Building F1_25_KoreanPatch_Installer.exe...
python -m PyInstaller --noconfirm --clean --onefile --windowed --uac-admin ^
  --name "F1_25_KoreanPatch_Installer" ^
  --add-data "data\translations_ko.json;data" ^
  --add-data "assets\fonts\Pretendard-ExtraBold.otf;assets\fonts" ^
  --add-data "tools\extract_lng.py;tools" ^
  --add-data "tools\lng_tool.py;tools" ^
  --add-data "tools\font_builder.py;tools" ^
  --add-data "tools\game_dat_patcher.py;tools" ^
  --hidden-import cryptography.hazmat.primitives.ciphers ^
  --hidden-import cryptography.hazmat.backends ^
  --hidden-import zstandard ^
  --hidden-import PIL.Image ^
  --hidden-import PIL.ImageDraw ^
  --hidden-import PIL.ImageFont ^
  --hidden-import numpy ^
  --hidden-import fontTools.ttLib ^
  --hidden-import fontTools.subset ^
  --hidden-import fontTools.fontBuilder ^
  --hidden-import fontTools.pens.cu2quPen ^
  --hidden-import fontTools.pens.ttGlyphPen ^
  installer_app.py
echo.
if exist "dist\F1_25_KoreanPatch_Installer.exe" (
  echo [OK] dist\F1_25_KoreanPatch_Installer.exe built.
) else (
  echo [FAIL] exe build failed.
  exit /b 1
)
