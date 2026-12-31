#!/usr/bin/env python3
"""Standalone PyInstaller One-Click Installer for EA SPORTS F1 25 (Xbox Game Pass / EA App) Korean Patch."""
from __future__ import annotations

import ctypes
import os
import shutil
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox
import winreg

APP_VERSION = "v1.2.0"


def resource_path(rel: str) -> Path:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return base / rel


TOOLS_DIR = resource_path("tools")
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from font_builder import build_efigs_erp, build_font_erp, pick_korean_font  # noqa: E402
from game_dat_patcher import patch_game_dat  # noqa: E402

REG_PATHS = [
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Codemasters\F1_25"),
    (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Codemasters\F1_25"),
]

# F1 25 Telemetry Dark Palette
BG = "#0b0d11"
CARD = "#131720"
CARD_ALT = "#181d28"
BORDER = "#232a38"
INPUT_BG = "#0d1016"
FG = "#f4f6fa"
MUTED = "#8c96a8"
DIM = "#5c6678"
RED = "#e10600"
RED_HOVER = "#ff1f19"
RED_DARK = "#9e0400"
BTN_SEC = "#1f2634"
BTN_SEC_HOVER = "#2a3346"
GREEN = "#22c55e"
AMBER = "#f59e0b"
ERR = "#ef4444"
CYAN = "#38bdf8"


def enable_dpi_awareness() -> None:
    if os.name != "nt":
        return
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def enable_dark_titlebar(root: tk.Tk) -> None:
    if os.name != "nt":
        return
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        val = ctypes.c_int(1)
        # DWMWA_USE_IMMERSIVE_DARK_MODE (20 on Win11/20H1+, 19 on older Win10)
        for attr in (20, 19):
            res = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, attr, ctypes.byref(val), ctypes.sizeof(val)
            )
            if res == 0:
                break
    except Exception:
        pass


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


def ui_font_name(root: tk.Tk) -> str:
    import tkinter.font as tkfont

    fams = set(tkfont.families(root))
    for name in ("Pretendard", "Pretendard ExtraBold", "Malgun Gothic", "Segoe UI"):
        if name in fams:
            return name
    return "Malgun Gothic"


class HoverButton(tk.Button):
    def __init__(
        self,
        master,
        bg_normal: str,
        bg_hover: str,
        fg_normal: str = FG,
        border_color: str | None = None,
        **kwargs,
    ) -> None:
        self._bg_normal = bg_normal
        self._bg_hover = bg_hover
        self._fg_normal = fg_normal
        super().__init__(
            master,
            bg=bg_normal,
            fg=fg_normal,
            activebackground=bg_hover,
            activeforeground=fg_normal,
            disabledforeground=DIM,
            relief="flat",
            bd=0,
            highlightthickness=1 if border_color else 0,
            highlightbackground=border_color or bg_normal,
            highlightcolor=border_color or bg_normal,
            cursor="hand2",
            **kwargs,
        )
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _on_enter(self, _e=None) -> None:
        if str(self["state"]) != "disabled":
            self.configure(bg=self._bg_hover)

    def _on_leave(self, _e=None) -> None:
        if str(self["state"]) != "disabled":
            self.configure(bg=self._bg_normal)


class PatchApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title(f"F1 25 한글패치 원클릭 설치기 {APP_VERSION}")
        self.root.geometry("760x620")
        self.root.minsize(720, 560)
        self.root.configure(bg=BG)

        self.font = ui_font_name(root)
        self.mono = "Consolas"
        self._busy = False
        self._progress = 0.0

        self._center_window(760, 620)
        self._build_ui()
        enable_dark_titlebar(root)

        self.refresh_status_badge()
        self.log("준비 완료. 설치 폴더를 확인한 뒤 [한글패치 원클릭 설치]를 눌러주세요.", "info")
        if self.dir_var.get():
            self.log(f"자동 감지된 경로: {self.dir_var.get()}", "ok")
        else:
            self.log("게임 폴더를 자동으로 찾지 못했습니다. [폴더 선택]으로 직접 지정하세요.", "warn")
        try:
            picked = pick_korean_font(None, bold=True)
            is_bundled = "assets" in picked.parts or "_MEI" in str(picked)
            tag = "내장" if is_bundled else "시스템"
            self.log(f"적용 폰트 ({tag}): {picked.name}", "info")
        except Exception as e:
            self.log(f"폰트 확인 실패: {e}", "warn")
        if not is_admin():
            self.log("관리자 권한이 아닙니다. 설치/복구 시 권한 상승이 필요합니다.", "warn")

    def _center_window(self, w: int, h: int) -> None:
        self.root.update_idletasks()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2)
        self.root.geometry(f"{w}x{h}+{x}+{y}")

    def _build_ui(self) -> None:
        # 1. Hero Header Canvas
        hero = tk.Canvas(self.root, height=96, bg="#0e1118", highlightthickness=0)
        hero.pack(fill="x")
        hero.bind("<Configure>", self._draw_hero)
        self.hero = hero

        # Thin crimson divider line under hero
        tk.Frame(self.root, bg=RED, height=2).pack(fill="x")

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=22, pady=(16, 14))

        # 2. Info Pills / Stat Cards Row
        stats_row = tk.Frame(body, bg=BG)
        stats_row.pack(fill="x", pady=(0, 14))
        for i in range(3):
            stats_row.columnconfigure(i, weight=1, uniform="stat")

        self._make_stat_card(stats_row, 0, "번역률", "100%", "56,134개 항목", FG)
        self._make_stat_card(stats_row, 1, "내장 폰트", "Pretendard", "SDF v2 (2× SS)", CYAN)
        self.state_val_lbl, self.state_sub_lbl = self._make_stat_card(
            stats_row, 2, "패치 상태", "확인 중", "레지스트리 감지", MUTED, return_labels=True
        )

        # 3. Game Path Card
        path_card = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        path_card.pack(fill="x", pady=(0, 14))
        path_inner = tk.Frame(path_card, bg=CARD)
        path_inner.pack(fill="x", padx=16, pady=12)

        top_line = tk.Frame(path_inner, bg=CARD)
        top_line.pack(fill="x")
        tk.Label(
            top_line,
            text="게임 설치 폴더",
            font=(self.font, 10, "bold"),
            fg=FG,
            bg=CARD,
        ).pack(side="left")
        self.path_hint_lbl = tk.Label(
            top_line,
            text="",
            font=(self.font, 8),
            fg=MUTED,
            bg=CARD,
        )
        self.path_hint_lbl.pack(side="right")

        input_row = tk.Frame(path_inner, bg=CARD)
        input_row.pack(fill="x", pady=(8, 0))

        self.dir_var = tk.StringVar(value=detect_game_dir())
        self.dir_var.trace_add("write", lambda *_: self.refresh_status_badge())

        entry_wrap = tk.Frame(input_row, bg=INPUT_BG, highlightbackground=BORDER, highlightthickness=1)
        entry_wrap.pack(side="left", fill="x", expand=True)
        self.dir_entry = tk.Entry(
            entry_wrap,
            textvariable=self.dir_var,
            font=(self.mono, 10),
            bg=INPUT_BG,
            fg=FG,
            insertbackground=FG,
            relief="flat",
            bd=0,
        )
        self.dir_entry.pack(fill="x", padx=10, pady=8)

        self.browse_btn = HoverButton(
            input_row,
            text="폴더 선택",
            command=self.browse_dir,
            bg_normal=BTN_SEC,
            bg_hover=BTN_SEC_HOVER,
            border_color=BORDER,
            font=(self.font, 9, "bold"),
            padx=16,
            pady=7,
        )
        self.browse_btn.pack(side="left", padx=(10, 0))

        # 4. Action Buttons Row
        btn_row = tk.Frame(body, bg=BG)
        btn_row.pack(fill="x", pady=(0, 12))

        self.install_btn = HoverButton(
            btn_row,
            text="한글패치 원클릭 설치",
            command=lambda: self.run_task(self.do_install),
            bg_normal=RED,
            bg_hover=RED_HOVER,
            fg_normal="#ffffff",
            font=(self.font, 11, "bold"),
            padx=26,
            pady=11,
        )
        self.install_btn.pack(side="left")

        self.restore_btn = HoverButton(
            btn_row,
            text="원본 복구",
            command=lambda: self.run_task(self.do_restore),
            bg_normal=BTN_SEC,
            bg_hover=BTN_SEC_HOVER,
            fg_normal=FG,
            border_color=BORDER,
            font=(self.font, 10, "bold"),
            padx=18,
            pady=11,
        )
        self.restore_btn.pack(side="left", padx=(10, 0))

        self.status_btn = HoverButton(
            btn_row,
            text="상태 확인",
            command=lambda: self.run_task(self.do_status),
            bg_normal=CARD,
            bg_hover=CARD_ALT,
            fg_normal=MUTED,
            border_color=BORDER,
            font=(self.font, 9),
            padx=16,
            pady=11,
        )
        self.status_btn.pack(side="right")

        # 5. Progress Bar Section
        prog_frame = tk.Frame(body, bg=BG)
        prog_frame.pack(fill="x", pady=(0, 12))
        prog_head = tk.Frame(prog_frame, bg=BG)
        prog_head.pack(fill="x", pady=(0, 5))
        self.step_lbl = tk.Label(
            prog_head, text="대기 중", font=(self.font, 9), fg=MUTED, bg=BG
        )
        self.step_lbl.pack(side="left")
        self.pct_lbl = tk.Label(
            prog_head, text="0%", font=(self.mono, 9, "bold"), fg=MUTED, bg=BG
        )
        self.pct_lbl.pack(side="right")

        self.prog_canvas = tk.Canvas(prog_frame, height=6, bg=CARD_ALT, highlightthickness=0)
        self.prog_canvas.pack(fill="x")
        self.prog_canvas.bind("<Configure>", lambda _e: self._redraw_progress())

        # 6. Log Console Card
        log_card = tk.Frame(body, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        log_card.pack(fill="both", expand=True)

        log_head = tk.Frame(log_card, bg=CARD_ALT, height=34)
        log_head.pack(fill="x")
        log_head.pack_propagate(False)
        tk.Label(
            log_head,
            text="작업 로그",
            font=(self.font, 9, "bold"),
            fg=MUTED,
            bg=CARD_ALT,
        ).pack(side="left", padx=14)
        HoverButton(
            log_head,
            text="지우기",
            command=self.clear_log,
            bg_normal=CARD_ALT,
            bg_hover=BTN_SEC,
            fg_normal=DIM,
            font=(self.font, 8),
            padx=10,
            pady=2,
        ).pack(side="right", padx=8)

        tk.Frame(log_card, bg=BORDER, height=1).pack(fill="x")

        log_body = tk.Frame(log_card, bg=INPUT_BG)
        log_body.pack(fill="both", expand=True)

        self.log_scroll = tk.Scrollbar(
            log_body, bg=CARD_ALT, troughcolor=INPUT_BG, activebackground=DIM, relief="flat", width=10
        )
        self.log_scroll.pack(side="right", fill="y")

        self.log_box = tk.Text(
            log_body,
            bg=INPUT_BG,
            fg="#c9d3e3",
            font=(self.mono, 9),
            relief="flat",
            bd=0,
            padx=12,
            pady=10,
            state="disabled",
            wrap="word",
            yscrollcommand=self.log_scroll.set,
        )
        self.log_box.pack(side="left", fill="both", expand=True)
        self.log_scroll.configure(command=self.log_box.yview)

        self.log_box.tag_configure("info", foreground="#c9d3e3")
        self.log_box.tag_configure("ok", foreground=GREEN)
        self.log_box.tag_configure("warn", foreground=AMBER)
        self.log_box.tag_configure("err", foreground=ERR)
        self.log_box.tag_configure("head", foreground="#ffffff")
        self.log_box.tag_configure("dim", foreground=MUTED)

        # 7. Footer
        footer = tk.Frame(self.root, bg=BG)
        footer.pack(fill="x", padx=22, pady=(0, 12))
        tk.Label(
            footer,
            text="Xbox Game Pass / EA App 전용  ·  온라인 멀티플레이 전 [원본 복구] 권장",
            font=(self.font, 8),
            fg=DIM,
            bg=BG,
        ).pack(side="left")
        tk.Label(
            footer,
            text=f"github.com/dohunkr/XboxF1KoreanPatch  ·  {APP_VERSION}",
            font=(self.font, 8),
            fg=DIM,
            bg=BG,
        ).pack(side="right")

    def _draw_hero(self, event=None) -> None:
        c = self.hero
        c.delete("all")
        w = event.width if event else c.winfo_width()
        h = 96

        # Diagonal racing speed stripes on right side
        for offset, color in ((140, "#151a24"), (190, "#191520"), (232, "#241117"), (258, RED_DARK)):
            pts = [w - offset + 38, 0, w - offset + 76, 0, w - offset + 22, h, w - offset - 16, h]
            c.create_polygon(pts, fill=color, outline="")

        # Subtle top glow strip
        c.create_rectangle(0, 0, w, 2, fill="#1f2533", outline="")

        # Left F1 25 slanted badge
        c.create_polygon([24, 22, 108, 22, 98, 70, 14, 70], fill=RED, outline="")
        c.create_text(61, 46, text="F1 25", fill="#ffffff", font=(self.font, 17, "bold"))

        # Main title & subtitle
        c.create_text(
            122, 36, anchor="w", text="한글패치 원클릭 설치기", fill=FG, font=(self.font, 18, "bold")
        )
        c.create_text(
            122,
            62,
            anchor="w",
            text="100% 한국어 번역  ·  Pretendard 기본 내장  ·  game.dat 인플레이스 패치",
            fill=MUTED,
            font=(self.font, 9),
        )

        # Right-side version pill
        pill_x1, pill_y1, pill_x2, pill_y2 = w - 94, 34, w - 24, 62
        c.create_rectangle(pill_x1, pill_y1, pill_x2, pill_y2, fill="#191e2a", outline="#323b4e")
        c.create_text(
            (pill_x1 + pill_x2) // 2,
            (pill_y1 + pill_y2) // 2,
            text=APP_VERSION,
            fill=FG,
            font=(self.mono, 9, "bold"),
        )

    def _make_stat_card(
        self,
        parent: tk.Frame,
        col: int,
        label: str,
        value: str,
        sub: str,
        value_color: str,
        return_labels: bool = False,
    ):
        padx = (0, 6) if col == 0 else ((6, 0) if col == 2 else (6, 6))
        card = tk.Frame(parent, bg=CARD, highlightbackground=BORDER, highlightthickness=1)
        card.grid(row=0, column=col, sticky="nsew", padx=padx)
        inner = tk.Frame(card, bg=CARD)
        inner.pack(fill="both", expand=True, padx=14, pady=10)
        tk.Label(inner, text=label, font=(self.font, 8), fg=MUTED, bg=CARD).pack(anchor="w")
        vl = tk.Label(inner, text=value, font=(self.font, 14, "bold"), fg=value_color, bg=CARD)
        vl.pack(anchor="w", pady=(1, 0))
        sl = tk.Label(inner, text=sub, font=(self.font, 8), fg=DIM, bg=CARD)
        sl.pack(anchor="w")
        if return_labels:
            return vl, sl
        return None

    def _redraw_progress(self) -> None:
        c = self.prog_canvas
        c.delete("all")
        w = max(1, c.winfo_width())
        fill_w = int(w * max(0.0, min(1.0, self._progress)))
        if fill_w > 0:
            color = GREEN if self._progress >= 1.0 else RED
            c.create_rectangle(0, 0, fill_w, 6, fill=color, outline="")

    def set_progress(self, ratio: float, label: str) -> None:
        def _upd() -> None:
            self._progress = max(0.0, min(1.0, ratio))
            self.step_lbl.configure(text=label, fg=GREEN if self._progress >= 1.0 else FG)
            self.pct_lbl.configure(
                text=f"{int(self._progress * 100)}%",
                fg=GREEN if self._progress >= 1.0 else FG,
            )
            self._redraw_progress()

        self.root.after(0, _upd)

    def refresh_status_badge(self) -> None:
        raw = self.dir_var.get().strip()
        if not raw or not (Path(raw) / "F1_25.exe").is_file():
            self.path_hint_lbl.configure(text="F1_25.exe 확인 필요", fg=AMBER)
            self.state_val_lbl.configure(text="경로 대기", fg=AMBER)
            self.state_sub_lbl.configure(text="폴더를 지정하세요")
            return

        game_dir = Path(raw)
        backup_dir = game_dir / "_KoreanPatchBackup"
        loc = get_registry_locale()
        has_bak = (backup_dir / "game.dat.bak").is_file() and (
            backup_dir / "fonts_japanese.erp.bak"
        ).is_file()
        self.path_hint_lbl.configure(text="F1_25.exe 감지됨", fg=GREEN)
        if has_bak and loc.lower() == "ja_jp":
            self.state_val_lbl.configure(text="설치됨", fg=GREEN)
            self.state_sub_lbl.configure(text=f"Locale: {loc}")
        else:
            self.state_val_lbl.configure(text="미설치", fg=MUTED)
            self.state_sub_lbl.configure(text=f"Locale: {loc or '없음'}")

    def log(self, msg: str, tag: str | None = None) -> None:
        if tag is None:
            if msg.startswith("[오류]"):
                tag = "err"
            elif msg.startswith("[주의]"):
                tag = "warn"
            elif msg.startswith("==="):
                tag = "head"
            elif msg.startswith("      ->") or msg.startswith(" -"):
                tag = "dim"
            elif "완료" in msg:
                tag = "ok"
            else:
                tag = "info"

        def _append() -> None:
            self.log_box.configure(state="normal")
            self.log_box.insert("end", msg + "\n", tag)
            self.log_box.see("end")
            self.log_box.configure(state="disabled")

        self.root.after(0, _append)

    def clear_log(self) -> None:
        self.log_box.configure(state="normal")
        self.log_box.delete("1.0", "end")
        self.log_box.configure(state="disabled")

    def set_busy(self, busy: bool) -> None:
        self._busy = busy
        state = "disabled" if busy else "normal"

        def _apply() -> None:
            self.install_btn.configure(state=state)
            self.restore_btn.configure(state=state)
            self.status_btn.configure(state=state)
            self.browse_btn.configure(state=state)
            self.dir_entry.configure(state=state)

        self.root.after(0, _apply)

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
        if self._busy:
            return
        self.set_busy(True)

        def _wrap() -> None:
            try:
                fn()
            except Exception as e:
                self.log(f"[오류] {e}", "err")
                self.set_progress(0.0, "오류 발생")
                self.root.after(0, lambda err=str(e): messagebox.showerror("오류", err))
            finally:
                self.set_busy(False)
                self.root.after(0, self.refresh_status_badge)

        threading.Thread(target=_wrap, daemon=True).start()

    def do_status(self) -> None:
        game_dir = self.get_valid_dir()
        backup_dir = game_dir / "_KoreanPatchBackup"
        loc = get_registry_locale()
        self.log("----- 현재 상태 -----", "head")
        self.log(f"설치 폴더        : {game_dir}")
        self.log(f"레지스트리 Locale : {loc or '(없음)'}")
        self.log(f"game.dat 백업    : {'있음' if (backup_dir / 'game.dat.bak').is_file() else '없음'}")
        self.log(
            f"일본어 폰트 백업  : {'있음' if (backup_dir / 'fonts_japanese.erp.bak').is_file() else '없음'}"
        )
        self.log(
            f"EFIGS 폰트 백업   : {'있음' if (backup_dir / 'fonts_efigs_r_p.erp.bak').is_file() else '없음'}"
        )
        self.log("--------------------", "head")

    def do_install(self) -> None:
        game_dir = self.get_valid_dir()
        backup_dir = game_dir / "_KoreanPatchBackup"
        ui_dir = game_dir / "2025_asset_groups" / "ui_package"
        jp_erp = ui_dir / "fonts_japanese.erp"
        jp_bak = backup_dir / "fonts_japanese.erp.bak"
        ef_erp = ui_dir / "fonts_efigs_r_p.erp"
        ef_bak = backup_dir / "fonts_efigs_r_p.erp.bak"
        locale_bak = backup_dir / "locale.txt"
        trans_json = resource_path(r"data\translations_ko.json")

        if not trans_json.is_file():
            raise FileNotFoundError(f"번역 데이터를 찾을 수 없습니다: {trans_json}")
        if not jp_erp.is_file() or not ef_erp.is_file():
            raise FileNotFoundError(f"원본 폰트 파일을 찾을 수 없습니다: {ui_dir}")

        self.log(f"\n=== F1 25 한글패치 {APP_VERSION} 설치 시작 ===", "head")
        self.set_progress(0.08, "원본 파일 백업 중...")
        backup_dir.mkdir(parents=True, exist_ok=True)
        for src, dst in ((jp_erp, jp_bak), (ef_erp, ef_bak)):
            if not dst.is_file():
                shutil.copy2(src, dst)
                self.log(f"[백업] {src.name} 백업 완료", "ok")
        if not locale_bak.is_file():
            cur_loc = get_registry_locale() or "en_GB"
            locale_bak.write_text(cur_loc, encoding="utf-8")
            self.log(f"[백업] 기존 Locale({cur_loc}) 백업 완료", "ok")

        self.set_progress(0.22, "[1/4] game.dat 인플레이스 한글 패치 중...")
        self.log("[1/4] game.dat 인플레이스 한글 패치 중 (무축약 100% jap + eng 폴백)...")
        stats_dat = patch_game_dat(game_dir, trans_json, log=self.log)
        self.log(
            f"      -> jap {stats_dat['jap_bytes']:,}/{stats_dat['jap_slot']:,} B | "
            f"eng {stats_dat['eng_bytes']:,}/{stats_dat['eng_slot']:,} B",
            "dim",
        )

        ko_font = pick_korean_font(None, bold=True)
        self.set_progress(0.55, f"[2/4] fonts_japanese.erp 생성 중 ({ko_font.name})...")
        self.log(f"[2/4] fonts_japanese.erp 한글 내장 TTF + SDF 생성 중 ({ko_font.name})...")
        s_jp = build_font_erp(jp_bak, jp_erp, ko_font, trans_json)
        self.log(f"      -> 한글 {s_jp['hangul_glyphs']:,}글리프 / {s_jp['total_pages']}페이지", "dim")

        self.set_progress(0.80, "[3/4] fonts_efigs_r_p.erp 생성 중...")
        self.log("[3/4] fonts_efigs_r_p.erp 한글 내장 TTF + SDF 생성 중...")
        s_ef = build_efigs_erp(ef_bak, ef_erp, trans_json)
        self.log(f"      -> Regular {s_ef['reg_glyphs']:,} / Bold {s_ef['bold_glyphs']:,}글리프", "dim")

        self.set_progress(0.95, "[4/4] 레지스트리 Locale 전환 중...")
        set_registry_locale("ja_JP")
        self.log("[4/4] 레지스트리 Locale -> ja_JP 전환 완료!", "ok")
        self.set_progress(1.0, "설치 완료!")
        self.log(f"=== F1 25 한글패치 {APP_VERSION} 설치 완료! 게임을 실행하세요. ===\n", "ok")
        self.root.after(
            0,
            lambda: messagebox.showinfo(
                "설치 완료",
                f"F1 25 한글패치 {APP_VERSION} 설치가 완료되었습니다!\n"
                "Pretendard 폰트와 100% 한글 번역이 적용되었습니다.\n\n"
                "(온라인 멀티플레이 전에는 [원본 복구]를 권장합니다.)",
            ),
        )

    def do_restore(self) -> None:
        game_dir = self.get_valid_dir()
        backup_dir = game_dir / "_KoreanPatchBackup"
        ui_dir = game_dir / "2025_asset_groups" / "ui_package"
        locale_bak = backup_dir / "locale.txt"

        self.log("\n=== 원본 복구 시작 ===", "head")
        self.set_progress(0.25, "원본 파일 복원 중...")
        for bak_name, dst in (
            ("game.dat.bak", game_dir / "game.dat"),
            ("fonts_japanese.erp.bak", ui_dir / "fonts_japanese.erp"),
            ("fonts_efigs_r_p.erp.bak", ui_dir / "fonts_efigs_r_p.erp"),
        ):
            bp = backup_dir / bak_name
            if bp.is_file():
                shutil.copy2(bp, dst)
                self.log(f" - {dst.name} 복원 완료", "ok")
        orig_loc = locale_bak.read_text(encoding="utf-8").strip() if locale_bak.is_file() else "en_GB"
        set_registry_locale(orig_loc)
        self.log(f" - 레지스트리 Locale -> {orig_loc} 복원 완료", "ok")
        self.set_progress(1.0, "원본 복구 완료!")
        self.log("=== 원본 복구가 완료되었습니다! ===\n", "ok")
        self.root.after(
            0, lambda: messagebox.showinfo("복구 완료", f"원본 상태({orig_loc})로 복구되었습니다.")
        )


def main() -> None:
    enable_dpi_awareness()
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
