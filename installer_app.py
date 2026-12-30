#!/usr/bin/env python3
"""Standalone PyInstaller One-Click Installer for EA SPORTS F1 25 (Xbox Game Pass / EA App) Korean Patch."""
from __future__ import annotations

import ctypes
import os
import shutil
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext
import winreg

# Resolve bundled resources (PyInstaller _MEIPASS or source directory)
def resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


# Ensure tools/ is importable both from source and PyInstaller bundle
TOOLS_DIR = resource_path("tools")
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from extract_lng import extract_lng  # noqa: E402
from font_builder import build_font_erp, pick_korean_font  # noqa: E402
from lng_tool import LngFile, verify_all_lookups  # noqa: E402

import json  # noqa: E402

REG_PATHS = [
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Codemasters\F1_25"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Codemasters\F1_25"),
]


def is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def relaunch_as_admin() -> None:
    if getattr(sys, "frozen", False):
        exe = sys.executable
        params = " ".join(f'"{a}"' for a in sys.argv[1:])
    else:
        exe = sys.executable
        params = " ".join(f'"{a}"' for a in [__file__, *sys.argv[1:]])
    ctypes.windll.shell32.ShellExecuteW(None, "runas", exe, params, None, 1)


def detect_game_dir() -> str:
    for root, sub in REG_PATHS:
        try:
            with winreg.OpenKey(root, sub) as k:
                val, _ = winreg.QueryValueEx(k, "Install Dir")
                if val and (Path(val) / "F1_25.exe").is_file():
                    return str(Path(val))
        except OSError:
            continue
    for cand in (
        r"D:\EA Games\F1 25",
        r"C:\Program Files\EA Games\F1 25",
        r"D:\Program Files\EA Games\F1 25",
        r"C:\XboxGames\F1 25\Content",
        r"D:\XboxGames\F1 25\Content",
    ):
        if (Path(cand) / "F1_25.exe").is_file():
            return cand
    return ""


def get_registry_locale() -> str:
    for root, sub in REG_PATHS:
        try:
            with winreg.OpenKey(root, sub) as k:
                val, _ = winreg.QueryValueEx(k, "Locale")
                if val:
                    return str(val)
        except OSError:
            continue
    return ""


def set_registry_locale(locale: str) -> None:
    changed = 0
    for root, sub in REG_PATHS:
        try:
            with winreg.OpenKey(root, sub, 0, winreg.KEY_SET_VALUE) as k:
                winreg.SetValueEx(k, "Locale", 0, winreg.REG_SZ, locale)
                changed += 1
        except OSError:
            continue
    if changed == 0:
        raise RuntimeError("레지스트리 Locale 변경 실패 (관리자 권한 및 F1 25 설치 여부를 확인하세요).")


class PatchApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("F1 25 한글패치 원클릭 설치기 (Xbox Game Pass)")
        self.root.geometry("680x480")
        self.root.minsize(640, 440)
        self.root.configure(bg="#15181e")

        fg = "#eef1f6"
        muted = "#98a2b3"
        accent = "#e10600"  # F1 red
        card = "#1e232c"

        header = tk.Frame(root, bg="#15181e")
        header.pack(fill="x", padx=20, pady=(16, 8))
        tk.Label(
            header,
            text="EA SPORTS F1 25 한글패치",
            font=("Malgun Gothic", 18, "bold"),
            fg=fg,
            bg="#15181e",
        ).pack(anchor="w")
        tk.Label(
            header,
            text="Xbox Game Pass / EA App 전용 · 100% 한국어 번역 + 한글 SDF 폰트 자동 빌드",
            font=("Malgun Gothic", 9),
            fg=muted,
            bg="#15181e",
        ).pack(anchor="w", pady=(2, 0))

        path_frame = tk.Frame(root, bg=card, padx=12, pady=10)
        path_frame.pack(fill="x", padx=20, pady=(6, 10))
        tk.Label(
            path_frame,
            text="F1 25 설치 폴더",
            font=("Malgun Gothic", 9, "bold"),
            fg=muted,
            bg=card,
        ).pack(anchor="w")

        row = tk.Frame(path_frame, bg=card)
        row.pack(fill="x", pady=(4, 0))
        self.dir_var = tk.StringVar(value=detect_game_dir())
        entry = tk.Entry(
            row,
            textvariable=self.dir_var,
            font=("Consolas", 10),
            bg="#101318",
            fg=fg,
            insertbackground=fg,
            relief="flat",
        )
        entry.pack(side="left", fill="x", expand=True, ipady=5)
        tk.Button(
            row,
            text="폴더 선택",
            command=self.browse_dir,
            bg="#2d3442",
            fg=fg,
            relief="flat",
            padx=12,
            pady=4,
            font=("Malgun Gothic", 9),
            cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        btn_row = tk.Frame(root, bg="#15181e")
        btn_row.pack(fill="x", padx=20, pady=(0, 10))

        self.install_btn = tk.Button(
            btn_row,
            text="한글패치 원클릭 설치",
            command=lambda: self.run_task(self.do_install),
            bg=accent,
            fg="#ffffff",
            activebackground="#b80500",
            relief="flat",
            padx=20,
            pady=9,
            font=("Malgun Gothic", 10, "bold"),
            cursor="hand2",
        )
        self.install_btn.pack(side="left")

        self.restore_btn = tk.Button(
            btn_row,
            text="원본 복구",
            command=lambda: self.run_task(self.do_restore),
            bg="#2d3442",
            fg=fg,
            relief="flat",
            padx=16,
            pady=9,
            font=("Malgun Gothic", 10),
            cursor="hand2",
        )
        self.restore_btn.pack(side="left", padx=(10, 0))

        self.status_btn = tk.Button(
            btn_row,
            text="상태 확인",
            command=lambda: self.run_task(self.do_status),
            bg="#232934",
            fg=muted,
            relief="flat",
            padx=14,
            pady=9,
            font=("Malgun Gothic", 9),
            cursor="hand2",
        )
        self.status_btn.pack(side="left", padx=(10, 0))

        self.log_box = scrolledtext.ScrolledText(
            root,
            bg="#0f1217",
            fg="#d0d7e2",
            font=("Consolas", 9),
            relief="flat",
            state="disabled",
            wrap="word",
        )
        self.log_box.pack(fill="both", expand=True, padx=20, pady=(0, 16))

        self.log("준비 완료. 설치 폴더를 확인하고 [한글패치 원클릭 설치] 버튼을 눌러주세요.")
        if self.dir_var.get():
            self.log(f"자동 감지된 경로: {self.dir_var.get()}")
        else:
            self.log("경로를 자동으로 찾지 못했습니다. [폴더 선택]으로 F1 25 폴더를 지정하세요.")
        if not is_admin():
            self.log("[주의] 관리자 권한이 아닙니다. 설치/복구 시 관리자 권한이 필요합니다.")

    def log(self, msg: str) -> None:
        def _append() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n")
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.root.after(0, _append)

    def set_busy(self, busy: bool) -> None:
        state = "disabled" if busy else "normal"
        self.root.after(0, lambda: self.install_btn.configure(state=state))
        self.root.after(0, lambda: self.restore_btn.configure(state=state))
        self.root.after(0, lambda: self.status_btn.configure(state=state))

    def browse_dir(self) -> None:
        chosen = filedialog.askdirectory(title="F1 25 설치 폴더 선택 (F1_25.exe가 있는 폴더)")
        if chosen:
            self.dir_var.set(str(Path(chosen)))

    def get_valid_dir(self) -> Path:
        raw = self.dir_var.get().strip()
        if not raw:
            raise ValueError("F1 25 설치 폴더를 선택하세요.")
        p = Path(raw)
        if not (p / "F1_25.exe").is_file():
            raise FileNotFoundError(f"F1_25.exe 를 찾을 수 없습니다:\n{p}")
        return p

    def run_task(self, fn) -> None:
        self.set_busy(True)

        def _wrap() -> None:
            try:
                fn()
            except Exception as e:
                self.log(f"[오류] {e}")
                self.root.after(0, lambda err=str(e): messagebox.showerror("오류", err))
            finally:
                self.set_busy(False)

        threading.Thread(target=_wrap, daemon=True).start()

    def do_status(self) -> None:
        game_dir = self.get_valid_dir()
        lng_target = game_dir / "localisation" / "2025_release" / "language_jap.lng"
        backup_dir = game_dir / "_KoreanPatchBackup"
        loc = get_registry_locale()
        self.log("----- 현재 상태 -----")
        self.log(f"설치 폴더      : {game_dir}")
        self.log(f"레지스트리Locale: {loc or '(없음)'}")
        self.log(f"한글 LNG 설치됨 : {'예' if lng_target.is_file() else '아니오'}")
        self.log(f"백업 폴더 존재  : {'예' if backup_dir.is_dir() else '아니오'}")
        self.log("--------------------")

    def do_install(self) -> None:
        game_dir = self.get_valid_dir()
        backup_dir = game_dir / "_KoreanPatchBackup"
        font_erp = game_dir / "2025_asset_groups" / "ui_package" / "fonts_japanese.erp"
        font_bak = backup_dir / "fonts_japanese.erp.bak"
        locale_bak = backup_dir / "locale.txt"
        lng_target = game_dir / "localisation" / "2025_release" / "language_jap.lng"
        trans_json = resource_path(r"data\translations_ko.json")

        if not trans_json.is_file():
            raise FileNotFoundError(f"번역 데이터를 찾을 수 없습니다: {trans_json}")
        if not font_erp.is_file():
            raise FileNotFoundError(f"원본 폰트 파일을 찾을 수 없습니다: {font_erp}")

        self.log("\n=== 한글패치 설치 시작 ===")
        backup_dir.mkdir(parents=True, exist_ok=True)
        if not font_bak.is_file():
            shutil.copy2(font_erp, font_bak)
            self.log("[1/5] 원본 fonts_japanese.erp 백업 완료")
        else:
            self.log("[1/5] 기존 fonts_japanese.erp 백업 유지")

        if not locale_bak.is_file():
            cur_loc = get_registry_locale() or "en_GB"
            locale_bak.write_text(cur_loc, encoding="utf-8")
            self.log(f"[2/5] 기존 Locale({cur_loc}) 백업 완료")
        else:
            self.log(f"[2/5] 기존 Locale 백업 유지 ({locale_bak.read_text(encoding='utf-8').strip()})")

        with tempfile.TemporaryDirectory(prefix="f125_ko_") as tmp:
            eng_lng = Path(tmp) / "language_eng.lng"
            self.log("[3/5] game.dat에서 영어 언어 파일 추출 중 (읽기 전용)...")
            extract_lng(game_dir, "localisation/2025_release/language_eng.lng", eng_lng)

            self.log("[4/5] 100% 한글 번역본 language_jap.lng 빌드 및 해시 검증 중...")
            raw_eng = eng_lng.read_bytes()
            lng = LngFile.parse(raw_eng)
            mapping = json.loads(trans_json.read_text(encoding="utf-8"))
            new_entries = [(k, mapping.get(v, mapping.get(k, v))) for k, v in lng.entries]
            rebuilt = LngFile(entries=new_entries, buckets=lng.buckets, seed=lng.seed, mult=lng.mult).build()
            checked, errs = verify_all_lookups(rebuilt, dict(new_entries))
            if errs:
                raise RuntimeError(f"LNGT 해시 검증 실패: {errs[:3]}")
            lng_target.parent.mkdir(parents=True, exist_ok=True)
            lng_target.write_bytes(rebuilt)
            self.log(f"      -> {checked:,}개 항목 검증 완료 ({len(rebuilt):,} bytes)")

        self.log("[5/5] 한글 SDF 폰트 아틀라스(fonts_japanese.erp) 생성 중...")
        ko_font = pick_korean_font(None)
        stats = build_font_erp(font_bak, font_erp, ko_font, trans_json)
        self.log(
            f"      -> 폰트: {ko_font.name} | 한글 글리프 {stats['hangul_glyphs']:,}개 "
            f"| 전체 {stats['total_pages']}페이지 ({stats['output_bytes']:,} bytes)"
        )

        set_registry_locale("ja_JP")
        self.log("[완료] 레지스트리 Locale -> ja_JP 전환 완료!")
        self.log("=== F1 25 한글패치 설치가 완료되었습니다! ===\n")
        self.root.after(
            0,
            lambda: messagebox.showinfo(
                "설치 완료",
                "F1 25 한글패치 설치가 완료되었습니다!\n"
                "이제 게임을 실행하시면 한국어로 플레이할 수 있습니다.\n\n"
                "(온라인 멀티플레이 전에는 [원본 복구]를 권장합니다.)",
            ),
        )

    def do_restore(self) -> None:
        game_dir = self.get_valid_dir()
        backup_dir = game_dir / "_KoreanPatchBackup"
        font_erp = game_dir / "2025_asset_groups" / "ui_package" / "fonts_japanese.erp"
        font_bak = backup_dir / "fonts_japanese.erp.bak"
        locale_bak = backup_dir / "locale.txt"
        lng_target = game_dir / "localisation" / "2025_release" / "language_jap.lng"

        self.log("\n=== 원본 복구 시작 ===")
        if font_bak.is_file():
            shutil.copy2(font_bak, font_erp)
            self.log(" - fonts_japanese.erp 복원 완료")
        if lng_target.is_file():
            lng_target.unlink()
            self.log(" - language_jap.lng 제거 완료")
        orig_loc = locale_bak.read_text(encoding="utf-8").strip() if locale_bak.is_file() else "en_GB"
        set_registry_locale(orig_loc)
        self.log(f" - 레지스트리 Locale -> {orig_loc} 복원 완료")
        self.log("=== 원본 복구가 완료되었습니다! ===\n")
        self.root.after(0, lambda: messagebox.showinfo("복구 완료", f"원본 상태({orig_loc})로 복구되었습니다."))


def main() -> None:
    if os.name == "nt" and not is_admin() and "--no-elevate" not in sys.argv:
        try:
            relaunch_as_admin()
            return
        except Exception:
            pass
    root = tk.Tk()
    PatchApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
