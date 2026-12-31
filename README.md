# EA SPORTS F1 25 (Xbox Game Pass / EA App) 한글패치

EA SPORTS™ **F1® 25** Xbox Game Pass(EA App 연동) PC 버전을 위한 **100% 한글패치** 및 **원클릭 설치기**입니다.

> ⚠️ **저작권 안내**: 이 저장소에는 원본 게임 파일(`F1_25.exe`, `game.dat`, 원본 `fonts_japanese.erp`, 원본 `fonts_efigs_r_p.erp`, 원본 `.lng`)이 포함되어 있지 않습니다.  
> 설치기가 사용자의 PC에 설치된 게임 폴더에서 원본 데이터를 직접 읽어 한글 언어 데이터와 한글 SDF 폰트(내장 TTF 서브셋 포함)를 빌드·적용합니다.

---

## v1.2.0 주요 변경 사항 (실기 구동·렌더링 검증 완료)

- **Pretendard 폰트 기본 내장 (`assets/fonts/Pretendard-ExtraBold.otf`)**: 별도 폰트 설치 없이 원클릭 설치기 `.exe` 하나만으로 Pretendard 한글 폰트 자동 적용 (`.otf` → TrueType `.ttf` 자동 변환)
- **설치기 UI 전면 개편**: F1 25 다크 텔레메트리 테마, 다크 타이틀바/DPI 지원, 실시간 패치 상태 카드, 진행률 바, 컬러 작업 로그
- **`game.dat` 인플레이스(In-Place) AES-256 패치**:
  - `language_jap.lng` 슬롯: **100% 무손실 한글 전체 번역본** 적용
  - `language_eng.lng` 슬롯: 접미사 공유 최적화 한글 폴백 적용
  - 기존 `HSHS`/`HSHT`/`SIDB` 해시 버킷을 원본 그대로 보존하여 크래시 방지
- **내장 TTF(`ttf[2]`) 서브셋 교체 & SDF 아틀라스 전면 수정**:
  - `fonts_japanese.erp`와 `fonts_efigs_r_p.erp`의 내장 CJK fallback TTF(`ttf[2]`)를 기본 내장 **Pretendard** 서브셋으로 교체하여 한글 `□`(네모 깨짐) 해결
  - **2× 슈퍼샘플링 + 원본 SDF 곡선(`edge=128, slope=16/px`)** 적용으로 끊김·검은 구멍 없는 선명한 한글 렌더링
- **자동 백업 및 원클릭 복구 강화**: `game.dat.bak`, `fonts_japanese.erp.bak`, `fonts_efigs_r_p.erp.bak`, 기존 레지스트리 `Locale`을 `<게임폴더>\_KoreanPatchBackup\`에 자동 백업하고 언제든 원본 복구 가능

---

## 주요 특징

- **100% 텍스트 번역**: F1 25 `language_eng.lng` 전체 **56,134개 항목** (고유 문장 **45,179개**) 한국어 번역 데이터 포함 (`data/translations_ko.json`)
  - 메뉴, UI, 설정, 커리어, 마이 팀, 뉴스, 이메일, SNS, R&D, 튜토리얼, 경기 해설/라디오 자막까지 전 구간 포함
  - 포맷 토큰/태그(`%s`, `%d`, `{0}`, `[ACTION]`, `<font>`, `\n` 등) 보존 및 QA 검수 완료
  - 주요 F1 드라이버·팀명 및 용어 한국어 통일
- **PyInstaller 단일 실행 설치기**: Python/라이브러리 별도 설치 없이 `.exe` 실행만으로 설치·복구·상태 확인 완료
- **게임 설치 경로 자동 감지 & 관리자 권한 자동 상승(UAC)**

---

## 다운로드 방법

### 방법 1: 원클릭 설치기 `.exe` 다운로드 (추천 · Python 설치 불필요)
1. 이 저장소 우측의 **[Releases](https://github.com/dohunkr/XboxF1KoreanPatch/releases/latest)** 페이지로 이동합니다.
2. 최신 릴리즈(**`v1.2.0`**)의 **`F1_25_KoreanPatch_Installer.exe`** 를 다운로드합니다. *(PyInstaller 단일 실행 파일 — Python/라이브러리/폰트 설치 불필요)*

### 방법 2: 소스 코드 다운로드 / Git 클론 (개발자용)
```bash
git clone https://github.com/dohunkr/XboxF1KoreanPatch.git
cd XboxF1KoreanPatch
```

---

## 사전 준비

- **Windows 10 / 11 (64-bit)**
- **EA SPORTS F1 25** (Xbox Game Pass / EA App 설치본)
- `.exe` 설치기 사용 시 **별도 설치 필요 없음** (소스 직접 실행/빌드 시에만 Python 3.10+ 및 `pip install -r requirements.txt` 필요)

---

## 원클릭 설치기 실행법

1. 다운로드한 **`F1_25_KoreanPatch_Installer.exe`** 를 더블클릭합니다.
2. 관리자 권한(UAC) 창이 뜨면 **`예`** 를 클릭합니다. *(레지스트리 `Locale`을 `ja_JP`로 전환하기 위해 필요합니다.)*
3. 설치 폴더(예: `D:\EA Games\F1 25`)가 자동으로 감지됩니다. 다르게 표시되면 **`폴더 선택`** 버튼으로 직접 지정하세요.
4. **`한글패치 원클릭 설치`** 버튼을 클릭하면 자동으로 다음 단계가 진행됩니다:
   - 원본 `game.dat`, `fonts_japanese.erp`, `fonts_efigs_r_p.erp` 및 기존 레지스트리 `Locale` 백업 (`_KoreanPatchBackup`)
   - 로컬 `game.dat`에서 원본 `.lng` 추출 후 100% 한글 `language_jap.lng` / 폴백 `language_eng.lng` 인플레이스 AES-256 패치
   - `malgunbd.ttf` / `malgun.ttf` 서브셋을 내장한 한글 SDF 폰트 아틀라스(`fonts_japanese.erp`, `fonts_efigs_r_p.erp`) 빌드 및 적용
   - 레지스트리 `Locale`을 `ja_JP`로 설정
5. **`설치 완료`** 창이 뜨면 게임을 실행합니다.

---

## 원본 복구 (한글패치 제거)

1. **`F1_25_KoreanPatch_Installer.exe`** 를 실행합니다.
2. **`원본 복구`** 버튼을 클릭하면 백업해둔 원본 `game.dat`, `fonts_japanese.erp`, `fonts_efigs_r_p.erp`와 레지스트리 `Locale`을 원래 값(`en_GB` 등)으로 복원합니다.

현재 적용 상태를 보려면 **`상태 확인`** 버튼을 누르세요.

---

## 주의사항 (Xbox Game Pass / EA AntiCheat)

- **온라인 멀티플레이 / 랭크 모드** 이용 전에는 반드시 설치기의 **`원본 복구`** 버튼으로 원본 복구 후 실행하는 것을 권장합니다.
- 게임 타이틀 업데이트(패치)가 진행되면 EA App이 `game.dat` 또는 폰트 `.erp` 파일을 덮어쓸 수 있습니다. 업데이트 후에는 **`원본 복구`** 후 최신 버전에 맞춰 설치기를 다시 실행하세요.

---

## 프로젝트 구조

```text
XboxF1KoreanPatch/
├── installer_app.py            # PyInstaller GUI 원클릭 설치기
├── build_installer.bat         # PyInstaller 단일 .exe 빌드 스크립트
├── requirements.txt            # Python 의존성 (fonttools 포함)
├── data/
│   └── translations_ko.json    # F1 25 전체 56,134개 항목 한글 번역 매핑
└── tools/
    ├── extract_lng.py          # 로컬 F1_25.exe/game.dat(NeFS 1.6)에서 .lng 추출
    ├── game_dat_patcher.py     # game.dat 인플레이스 AES-256 .lng 패처
    ├── lng_tool.py             # LNGT 파싱/빌드/전체 해시 검증기
    ├── font_builder.py         # 내장 TTF + Bottom-up SDF 폰트 ERP 빌더 (jp / efigs)
    └── qa_audit.py             # 번역본 QA 검수 스크립트
```

---

## 직접 빌드 방법 (개발자용)

```bash
# 1. 의존성 설치
pip install -r requirements.txt

# 2. PyInstaller 단일 .exe 빌드
build_installer.bat
```

---

## 문제 해결

| 증상 | 해결 방법 |
| --- | --- |
| 실행 후에도 영어로 나옴 | 설치기에서 **`상태 확인`** 으로 `Locale: ja_JP` 여부와 `game.dat` 패치 상태를 확인하고, EA App 업데이트가 있었다면 설치기 재실행 |
| 글자가 네모(□)로 깨지거나 잘림 | `v1.0.0`의 구버전 폰트 빌더 이슈입니다. 최신 **`v1.1.0`** 설치기로 **`원본 복구`** 후 재설치 |
| 설치 중 오류 발생 | `_KoreanPatchBackup` 폴더 존재 확인 후 **`원본 복구`** 실행 및 재시도 |
