# EA SPORTS F1 25 (Xbox Game Pass / EA App) 한글패치

EA SPORTS™ **F1® 25** Xbox Game Pass(EA App 연동) PC 버전을 위한 **100% 한글패치** 및 **원클릭 설치기**입니다.

> ⚠️ **저작권 안내**: 이 저장소에는 원본 게임 파일(`F1_25.exe`, `game.dat`, 원본 `fonts_japanese.erp`, 원본 `.lng`)이 포함되어 있지 않습니다.  
> 설치기가 사용자의 PC에 설치된 게임 폴더에서 원본 데이터를 **읽기 전용**으로 읽어 한글 언어 파일(`language_jap.lng`)과 한글 SDF 폰트 아틀라스(`fonts_japanese.erp`)를 직접 빌드·적용합니다.

---

## 주요 특징

- **100% 텍스트 번역**: F1 25 `language_eng.lng` 전체 **56,134개 항목** (고유 문장 **45,179개**) 한국어 번역 데이터 포함 (`data/translations_ko.json`)
  - 메뉴, UI, 설정, 커리어, 마이 팀, 뉴스, 이메일, SNS, R&D, 튜토리얼, 경기 해설/라디오 자막까지 전 구간 포함
  - 포맷 토큰/태그(`%s`, `%d`, `{0}`, `[ACTION]`, `<font>`, `\n` 등) 보존 처리
  - 주요 F1 드라이버·팀명 및 용어 한국어 통일
- **한글 SDF 폰트 아틀라스 자동 생성**: `tools/font_builder.py`가 Windows 기본 한글 폰트(`malgunbd.ttf` 등)로 KS X 1001 2,350자 + 번역본에 등장하는 모든 한글 음절/기호를 SDF 아틀라스로 렌더링하여 `fonts_japanese.erp`에 패킹 (`2,450` 한글 글리프 + `315` 기존 라틴/아이콘 = `2,765` 글리프, `43`페이지)
- **원클릭 설치 / 원클릭 원본 복구**: `F1_25_한글패치_설치기.bat` / `F1_25_원본복구.bat`
  - 레지스트리(`HKLM:\SOFTWARE\Codemasters\F1_25`)에서 게임 설치 경로 자동 감지
  - 원본 `fonts_japanese.erp` 및 기존 `Locale` 자동 백업 (`<게임폴더>\_KoreanPatchBackup\`)
  - `game.dat` 원본 파일은 **전혀 수정하지 않음** (루즈 파일 배치 방식)
  - 관리자 권한 자동 상승(UAC)

---

## 다운로드 방법

### 방법 1: 원클릭 설치기 `.exe` 다운로드 (추천 · Python 설치 불필요)
1. 이 저장소 우측의 **[Releases](https://github.com/dohunkr/XboxF1KoreanPatch/releases/latest)** 페이지로 이동합니다.
2. **`F1_25_KoreanPatch_Installer.exe`** 를 다운로드합니다. *(PyInstaller 단일 실행 파일 — Python/라이브러리 설치 불필요)*

### 방법 2: 소스 코드 다운로드 / Git 클론 (개발자용)
```bash
git clone https://github.com/dohunkr/XboxF1KoreanPatch.git
cd XboxF1KoreanPatch
```

---

## 사전 준비

- **Windows 10 / 11 (64-bit)**
- **EA SPORTS F1 25** (Xbox Game Pass / EA App 설치본)
- `.exe` 설치기 사용 시 **별도 설치 필요 없음** (소스 직접 실행 시에만 Python 3.10+ 필요)

---

## 원클릭 설치기 실행법

1. 다운로드한 **`F1_25_KoreanPatch_Installer.exe`** 를 더블클릭합니다.
2. 관리자 권한(UAC) 창이 뜨면 **`예`** 를 클릭합니다. *(레지스트리 `Locale`을 `ja_JP`로 전환하기 위해 필요합니다.)*
3. 설치 폴더(예: `D:\EA Games\F1 25`)가 자동으로 감지됩니다. 다르게 표시되면 **`폴더 선택`** 버튼으로 직접 지정하세요.
4. **`한글패치 원클릭 설치`** 버튼을 클릭하면 자동으로 다음 단계가 진행됩니다:
   - `[1/5]` 원본 `fonts_japanese.erp` 백업 (`_KoreanPatchBackup`)
   - `[2/5]` 기존 레지스트리 `Locale` 백업
   - `[3/5]` 로컬 `game.dat`에서 영어 언어 파일(`language_eng.lng`) 읽기 전용 추출
   - `[4/5]` 100% 한글 번역본 `localisation\2025_release\language_jap.lng` 빌드 및 전체 해시 검증
   - `[5/5]` 한글 SDF 폰트 아틀라스 `2025_asset_groups\ui_package\fonts_japanese.erp` 생성 및 적용 *(약 10~30초 소요)*
5. **`설치 완료`** 창이 뜨면 게임을 실행합니다.

---

## 원본 복구 (한글패치 제거)

1. **`F1_25_KoreanPatch_Installer.exe`** 를 실행합니다.
2. **`원본 복구`** 버튼을 클릭하면 백업해둔 원본 `fonts_japanese.erp`와 레지스트리 `Locale`을 원래 값(`en_GB` 등)으로 복원하고, 생성된 `language_jap.lng`를 삭제합니다.

현재 적용 상태를 보려면 **`상태 확인`** 버튼을 누르세요.

---

## 주의사항 (Xbox Game Pass / EA AntiCheat)

- 이 패치는 `game.dat` 원본을 변조하지 않고 `localisation\2025_release\language_jap.lng`와 `fonts_japanese.erp`를 사용합니다.
- **온라인 멀티플레이 / 랭크 모드** 이용 전에는 반드시 **`F1_25_원본복구.bat`** 으로 원본 복구 후 실행하는 것을 권장합니다.
- 게임 타이틀 업데이트(패치)가 진행되면 EA App이 `fonts_japanese.erp`를 덮어쓸 수 있습니다. 업데이트 후에는 설치기를 다시 한 번 실행하면 최신 버전에 맞춰 재빌드됩니다.

---

## 프로젝트 구조

```text
XboxF1KoreanPatch/
├── F1_25_한글패치_설치기.bat   # 원클릭 설치 실행 파일
├── F1_25_원본복구.bat          # 원클릭 원본 복구 실행 파일
├── install.ps1                 # 설치/복구/상태확인 PowerShell 스크립트
├── requirements.txt            # Python 의존성
├── data/
│   └── translations_ko.json    # F1 25 전체 56,134개 항목 한글 번역 매핑
└── tools/
    ├── extract_lng.py          # 로컬 F1_25.exe/game.dat(NeFS 1.6)에서 .lng 추출
    ├── lng_tool.py             # LNGT 파싱/빌드/전체 해시 검증기
    ├── font_builder.py         # 한글 SDF 폰트 아틀라스(fonts_japanese.erp) 빌더
    └── translate_all.py        # 100% 배치 번역 스크립트 (재개 지원)
```

---

## 직접 빌드 / 재번역 방법 (개발자용)

```bash
# 1. 의존성 설치
pip install -r requirements.txt

# 2. 게임 폴더에서 영어 언어 파일 추출
python tools/extract_lng.py --game-dir "D:\EA Games\F1 25" --out work/language_eng.lng

# 3. LNGT 해시 라운드트립 검증
python tools/lng_tool.py roundtrip --in work/language_eng.lng

# 4. 번역 실행 (캐시 기반 재개 지원)
python tools/translate_all.py --lng work/language_eng.lng --cache work/ko_cache.jsonl --out data/translations_ko.json

# 5. 한글 언어 파일 & 폰트 ERP 수동 빌드
python tools/lng_tool.py apply --in work/language_eng.lng --map data/translations_ko.json --out work/language_jap.lng
python tools/font_builder.py --stock-erp "D:\EA Games\F1 25\2025_asset_groups\ui_package\fonts_japanese.erp" --out-erp work/fonts_japanese.erp --translations data/translations_ko.json
```

---

## 문제 해결

| 증상 | 해결 방법 |
| --- | --- |
| `Python 3.10 이상이 필요합니다` | [python.org](https://www.python.org/downloads/)에서 설치 시 **Add Python to PATH** 체크 후 PC 재시작 또는 터미널 재실행 |
| 실행 후에도 영어로 나옴 | `install.ps1 -Action status`로 `Locale: ja_JP` 여부 확인, EA App에서 언어 설정이 다시 덮어썼다면 설치기 재실행 |
| 글자가 네모(□)로 깨짐 | `2025_asset_groups\ui_package\fonts_japanese.erp`가 업데이트 등으로 초기화되었을 수 있음. 설치기 재실행 |
| 설치 중 오류 발생 | `_KoreanPatchBackup` 폴더 존재 확인 후 `F1_25_원본복구.bat` 실행 및 재시도 |
