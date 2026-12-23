# -*- coding: utf-8 -*-
"""
AppBox ランチャー
-----------------
デスクトップに置く「アプリの入れ物」。閉じた状態でも中のアプリが見え、
クリックするとデスクトップのように全アプリが並んで開く。

・閉じた状態のサイズ: 1×1 / 2×1(横長) / 1×2(縦長) / 2×2 など自由
・並べ方: 整列 / 重ね並べ / 放り込み(設定画面で切り替え)
・スキン: シンプル / ライン / 木箱 / 缶箱 / 氷・ガラス / 布袋(閉じた状態も開いた状態も同じ見た目)
・容器は何個でも作れる。右クリックで設定・追加・削除

必要なもの: Python 3.9 以上 + Pillow (pip install pillow)
あると便利: tkinterdnd2 (pip install tkinterdnd2) → ファイルのドラッグ&ドロップで追加できる

設定の保存先: %APPDATA%\\AppBox\\config.json (エラーは同じ場所の error.log)
"""
import os
import sys
import json
import math
import random
import time
import zlib
import colorsys
import subprocess
import traceback
import ctypes
import uuid
import shutil

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from tkinter import font as tkfont

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageTk

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    HAS_DND = True
except Exception:
    TkinterDnD = None
    DND_FILES = None
    HAS_DND = False

IS_WIN = sys.platform == "win32"
APP_NAME = "AppBox"
APP_VERSION = "1.1.2"

if os.environ.get("APPBOX_DATA"):          # 環境変数で保存先を指定できる(README参照)
    DATA_DIR = os.path.abspath(os.environ["APPBOX_DATA"])
elif IS_WIN:
    DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), APP_NAME)
else:
    DATA_DIR = os.path.join(os.path.expanduser("~"), ".appbox")
CONFIG_PATH = os.path.join(DATA_DIR, "config.json")
LOG_PATH = os.path.join(DATA_DIR, "error.log")

_RS = getattr(Image, "Resampling", Image)
LANCZOS = _RS.LANCZOS
BICUBIC = _RS.BICUBIC

KEY_RGB = (1, 2, 3)                 # 角の透明化に使う色
KEY_HEX = "#010203"
MIN_S = 14                          # 閉じた状態で描くアイコンの最小サイズ(px)
MAX_CELLS = 12                      # 容器の幅・高さの上限(マス)

STYLES = [
    ("grid", "整列", "小さなアイコンを格子状に並べる"),
    ("fan", "重ね並べ", "半分ずつ重ねて並べる"),
    ("pile", "放り込み", "向きを散らして重ねる"),
]
STYLE_KEYS = [k for k, _, _ in STYLES]

THEMES = {
    "夜の海": dict(plate="#1f2a3a", edge="#3b4d66", accent="#6f9bd1", text="#e8eef7"),
    "霧の朝": dict(plate="#e4e8ee", edge="#bcc4d1", accent="#6f86ad", text="#26303f"),
    "若葉": dict(plate="#2c4636", edge="#496b56", accent="#93cfa2", text="#eaf5ec"),
    "夕焼け": dict(plate="#4a2f3b", edge="#7b4c5c", accent="#f2a37c", text="#fbece6"),
    "墨": dict(plate="#1d1d20", edge="#3d3d42", accent="#b0b0ba", text="#ececf0"),
    "砂浜": dict(plate="#eee2ca", edge="#d2bf98", accent="#c28a47", text="#3b3326"),
}
DEFAULT_THEME = "夜の海"


# ---------------------------------------------------------------- ログ
def log_exc(prefix=""):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), prefix, traceback.format_exc()))
    except Exception:
        pass


def log_info(msg):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("[%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg))
    except Exception:
        pass


def _excepthook(et, ev, tb):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write("[%s]\n%s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                    "".join(traceback.format_exception(et, ev, tb))))
    except Exception:
        pass


sys.excepthook = _excepthook


# ---------------------------------------------------------------- 色の補助
def hex_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(c1, c2, t):
    return tuple(int(round(a + (b - a) * t)) for a, b in zip(c1, c2))


def shade(c, f):
    if f >= 1:
        return mix(c, (255, 255, 255), min(1.0, f - 1))
    return mix(c, (0, 0, 0), 1 - f)


def to_hex(c):
    return "#%02x%02x%02x" % tuple(c)


# ---------------------------------------------------------------- フォント
_FONT_CANDIDATES = [
    "YuGothM.ttc", "meiryo.ttc", "msgothic.ttc", "YuGothR.ttc",
    "NotoSansCJK-Regular.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "DejaVuSans.ttf",
]
_FONT_CACHE = {}


def get_font(size):
    size = max(6, int(size))
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    f = None
    for name in _FONT_CANDIDATES:
        try:
            f = ImageFont.truetype(name, size)
            break
        except Exception:
            continue
    if f is None:
        f = ImageFont.load_default()
    _FONT_CACHE[size] = f
    return f


# ---------------------------------------------------------------- アイコン取得
def display_name(path):
    base = os.path.basename(path.rstrip("\\/")) or path
    stem, ext = os.path.splitext(base)
    return stem if stem else base


def placeholder_icon(name, size=128):
    h = zlib.crc32(name.encode("utf-8"))
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0, 0.45, 0.80)
    col = (int(r * 255), int(g * 255), int(b * 255), 255)
    ss = 4
    big = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    m = int(size * 0.08) * ss
    d.rounded_rectangle((m, m, size * ss - m, size * ss - m), radius=int(size * 0.22) * ss, fill=col)
    img = big.resize((size, size), LANCZOS)
    d = ImageDraw.Draw(img)
    ch = (name[:1] or "?").upper()
    f = get_font(int(size * 0.5))
    try:
        bb = d.textbbox((0, 0), ch, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((size - tw) / 2 - bb[0], (size - th) / 2 - bb[1]), ch, font=f, fill=(255, 255, 255, 235))
    except Exception:
        pass
    return img


if IS_WIN:
    from ctypes import wintypes

    _shell32 = ctypes.windll.shell32
    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32
    _kernel32 = ctypes.windll.kernel32

    class _SHFILEINFOW(ctypes.Structure):
        _fields_ = [("hIcon", wintypes.HANDLE), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                    ("szDisplayName", wintypes.WCHAR * 260), ("szTypeName", wintypes.WCHAR * 80)]

    class _GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    class _ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                    ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]

    class _BITMAP(ctypes.Structure):
        _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                    ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD),
                    ("bmBitsPixel", wintypes.WORD), ("bmBits", wintypes.LPVOID)]

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    _IID_IImageList = _GUID(0x46EB5926, 0x582E, 0x4017,
                            (ctypes.c_ubyte * 8)(0x9F, 0xDF, 0xE8, 0x99, 0x8D, 0xAA, 0x09, 0x50))

    _shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_SHFILEINFOW),
                                        wintypes.UINT, wintypes.UINT]
    _shell32.SHGetFileInfoW.restype = ctypes.c_size_t
    _shell32.SHGetImageList.argtypes = [ctypes.c_int, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    _shell32.SHGetImageList.restype = ctypes.c_long
    _user32.DestroyIcon.argtypes = [wintypes.HICON]
    _user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(_ICONINFO)]
    _user32.GetDC.argtypes = [wintypes.HWND]
    _user32.GetDC.restype = wintypes.HDC
    _user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    _gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                 ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    _gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    _kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE

    def _bitmap_bits(hdc, hbm, w, h):
        bih = _BITMAPINFOHEADER()
        bih.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bih.biWidth = w
        bih.biHeight = -h  # 上から下
        bih.biPlanes = 1
        bih.biBitCount = 32
        bih.biCompression = 0
        buf = ctypes.create_string_buffer(w * h * 4)
        _gdi32.GetDIBits(hdc, hbm, 0, h, buf, ctypes.byref(bih), 0)
        return buf.raw

    def _hicon_to_image(hicon):
        ii = _ICONINFO()
        if not _user32.GetIconInfo(hicon, ctypes.byref(ii)):
            return None
        hdc = None
        try:
            if not ii.hbmColor:
                return None
            bm = _BITMAP()
            _gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(bm), ctypes.byref(bm))
            w, h = int(bm.bmWidth), int(bm.bmHeight)
            if w <= 0 or h <= 0:
                return None
            hdc = _user32.GetDC(None)
            raw = _bitmap_bits(hdc, ii.hbmColor, w, h)
            img = Image.frombuffer("RGBA", (w, h), raw, "raw", "BGRA", 0, 1).copy()
            if img.getchannel("A").getextrema() == (0, 0):
                # 古い形式のアイコン: アルファがないのでマスクから作る
                if ii.hbmMask:
                    mraw = _bitmap_bits(hdc, ii.hbmMask, w, h)
                    mimg = Image.frombuffer("RGBA", (w, h), mraw, "raw", "BGRA", 0, 1)
                    alpha = mimg.getchannel("B").point(lambda v: 255 if v < 128 else 0)
                else:
                    alpha = Image.new("L", (w, h), 255)
                img.putalpha(alpha)
            return img
        finally:
            if hdc:
                _user32.ReleaseDC(None, hdc)
            if ii.hbmColor:
                _gdi32.DeleteObject(ii.hbmColor)
            if ii.hbmMask:
                _gdi32.DeleteObject(ii.hbmMask)

    def _imagelist_icon(shil, index):
        ppv = ctypes.c_void_p()
        hr = _shell32.SHGetImageList(shil, ctypes.byref(_IID_IImageList), ctypes.byref(ppv))
        if hr != 0 or not ppv.value:
            return None
        vtbl = ctypes.cast(ppv, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        get_icon = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint,
                                      ctypes.POINTER(wintypes.HICON))(vtbl[10])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
        hicon = wintypes.HICON()
        try:
            get_icon(ppv, index, 1, ctypes.byref(hicon))  # ILD_TRANSPARENT
        except OSError:
            hicon = None
        finally:
            release(ppv)
        return hicon if hicon else None

    def win_icon_image(path):
        sfi = _SHFILEINFOW()
        ok = _shell32.SHGetFileInfoW(path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), 0x4000)  # SYSICONINDEX
        if not ok:
            return None
        idx = sfi.iIcon
        for shil in (4, 2):  # 4=JUMBO(256px) 2=EXTRALARGE(48px)
            hicon = _imagelist_icon(shil, idx)
            if not hicon:
                continue
            try:
                img = _hicon_to_image(hicon)
            finally:
                _user32.DestroyIcon(hicon)
            if img is None:
                continue
            if shil == 4:
                bb = img.getchannel("A").getbbox()
                # 古いアイコンは256pxの中に小さく入るだけなので、48pxの方を使う
                if bb is None or (bb[2] - bb[0]) < img.width * 0.6:
                    continue
            return img.resize((128, 128), LANCZOS)
        return None


_ICON_CACHE = {}


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")


def image_thumb(path, size=128):
    try:
        if os.path.getsize(path) > 40 * 1024 * 1024:
            return None
        im = Image.open(path)
        im.seek(0)
        im = ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((size - 14, size - 14), LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        fw, fh = im.size[0] + 6, im.size[1] + 6
        fx, fy = (size - fw) // 2, (size - fh) // 2
        sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rectangle((fx + 1, fy + 3, fx + fw + 1, fy + fh + 3), fill=(0, 0, 0, 90))
        out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(2)))
        ImageDraw.Draw(out).rectangle((fx, fy, fx + fw - 1, fy + fh - 1), fill=(255, 255, 255, 255))
        out.alpha_composite(im, (fx + 3, fy + 3))
        return out
    except Exception:
        return None


def get_icon(path):
    """128pxのRGBAアイコンを返す。取得できなければ頭文字入りの代替アイコン。"""
    key = os.path.normcase(path)
    if path.lower().endswith(IMAGE_EXTS) and os.path.isfile(path):
        try:
            key += "|%d" % os.path.getmtime(path)
        except OSError:
            pass
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    img = None
    if path.lower().endswith(IMAGE_EXTS) and os.path.isfile(path):
        img = image_thumb(path)
        if img is not None:
            _ICON_CACHE[key] = img
            return img
    if IS_WIN:
        try:
            img = win_icon_image(path)
        except Exception:
            log_exc("icon: " + path)
            img = None
    if img is None:
        img = placeholder_icon(display_name(path))
    _ICON_CACHE[key] = img
    return img


# ---------------------------------------------------------------- 配置(レイアウト)
def desktop_cell_px():
    """デスクトップの大きいアイコン表示の間隔(px)を読む。取れなければNone。"""
    if not IS_WIN:
        return None
    try:
        from ctypes import wintypes
        u = ctypes.windll.user32
        find = u.FindWindowW
        find.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        find.restype = ctypes.c_void_p
        finde = u.FindWindowExW
        finde.argtypes = [ctypes.c_void_p, ctypes.c_void_p, wintypes.LPCWSTR, wintypes.LPCWSTR]
        finde.restype = ctypes.c_void_p
        send = u.SendMessageW
        send.argtypes = [ctypes.c_void_p, wintypes.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
        send.restype = ctypes.c_ssize_t
        dv = finde(find("Progman", None), None, "SHELLDLL_DefView", None)
        if not dv:
            w = None
            while True:
                w = finde(None, w, "WorkerW", None)
                if not w:
                    break
                dv = finde(w, None, "SHELLDLL_DefView", None)
                if dv:
                    break
        lv = finde(dv, None, "SysListView32", None) if dv else None
        if not lv:
            return None
        r = send(lv, 0x1033, 0, 0)          # LVM_GETITEMSPACING(大きいアイコン)
        cx, cy = r & 0xFFFF, (r >> 16) & 0xFFFF
        if cx <= 0 or cy <= 0:
            return None
        return max(56, min(200, max(cx, cy)))
    except Exception:
        log_exc("desktop_cell_px")
        return None


def system_double_click():
    """Windowsの「ダブルクリックで開く」設定ならTrue(シングルクリック設定ならFalse)。"""
    if not IS_WIN:
        return True
    try:
        buf = ctypes.create_string_buffer(16)
        ctypes.windll.shell32.SHGetSettings(buf, 0x80)      # SSF_DOUBLECLICKINWEBVIEW
        return bool(buf.raw[0] & 0x20)
    except Exception:
        log_exc("system_double_click")
        return True


def virtual_screen():
    """全モニタを合わせた範囲 (x, y, 幅, 高さ)。取れなければNone。"""
    if IS_WIN:
        try:
            g = ctypes.windll.user32.GetSystemMetrics
            w, h = g(78), g(79)
            if w > 0 and h > 0:
                return g(76), g(77), w, h
        except Exception:
            log_exc("virtual_screen")
    return None


AUTOSTART_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def autostart_command():
    """起動時の登録コマンド。ファイルがあるときだけ起動する(アプリを消した後に、エラーを出さず何もしないため)。"""
    if getattr(sys, "frozen", False):
        return 'cmd /c if exist "%s" start "" "%s"' % (sys.executable, sys.executable)
    exe = sys.executable
    if exe.lower().endswith("python.exe"):
        pw = exe[:-10] + "pythonw.exe"
        if os.path.exists(pw):
            exe = pw
    sc = os.path.abspath(__file__)
    return 'cmd /c if exist "%s" if exist "%s" start "" "%s" "%s"' % (exe, sc, exe, sc)


def autostart_refresh():
    """登録済みなら、いまの書式・場所に直す(古い書式からの更新、アプリを移動した後の追従)。"""
    if not IS_WIN or not autostart_get():
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
            if winreg.QueryValueEx(k, APP_NAME)[0] != autostart_command():
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, autostart_command())
    except Exception:
        log_exc("autostart_refresh")


def autostart_get():
    if not IS_WIN:
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
        return True
    except OSError:
        return False
    except Exception:
        log_exc("autostart_get")
        return False


def autostart_set(on):
    if not IS_WIN:
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(k, APP_NAME)
                except FileNotFoundError:
                    pass
    except Exception:
        log_exc("autostart_set")


def ask_exe_mode(root, n):
    """.exeを入れるときの選択。'lnk'(ショートカット作成) / 'move'(本体を移動) / None(キャンセル)。"""
    res = {"v": None}
    w = tk.Toplevel(root)
    w.title(APP_NAME)
    w.resizable(False, False)
    try:
        w.attributes("-topmost", True)
    except tk.TclError:
        pass
    ttk.Label(w, justify="left", padding=14, text=(
        "アプリ本体(.exe)が%d個あります。\n\n"
        "ショートカット作成: ショートカットだけを箱に入れます(おすすめ。アプリは壊れません)\n"
        "本体を移動: .exe本体のファイルを、箱の専用フォルダへ移します" % n)).pack()
    bf = ttk.Frame(w, padding=(14, 0, 14, 14))
    bf.pack()

    def done(v):
        res["v"] = v
        w.destroy()
    ttk.Button(bf, text="ショートカット作成", command=lambda: done("lnk")).pack(side="left", padx=4)
    ttk.Button(bf, text="本体を移動", command=lambda: done("move")).pack(side="left", padx=4)
    ttk.Button(bf, text="キャンセル", command=lambda: done(None)).pack(side="left", padx=4)
    w.protocol("WM_DELETE_WINDOW", lambda: done(None))
    w.update_idletasks()
    sw, sh = w.winfo_screenwidth(), w.winfo_screenheight()
    w.geometry("+%d+%d" % ((sw - w.winfo_reqwidth()) // 2, (sh - w.winfo_reqheight()) // 3))
    try:
        w.grab_set()
    except tk.TclError:
        pass
    w.wait_window(w)
    return res["v"]


def app_icon_image(size=256):
    S = 4
    N = 512 * S
    k = N / 512.0
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    P = lambda pts: [(x * k, y * k) for x, y in pts]
    T, R, B, L = (256, 120), (448, 215), (256, 310), (64, 215)
    D = 160
    Rb, Bb, Lb = (R[0], R[1] + D), (B[0], B[1] + D), (L[0], L[1] + D)
    # 外側の影
    sh = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(P([L, B, R, Rb, Bb, Lb]), fill=(0, 0, 0, 90))
    sh = sh.filter(ImageFilter.GaussianBlur(10 * k)).transform((N, N), Image.AFFINE, (1, 0, 0, 0, 1, -14 * k))
    im.alpha_composite(sh)
    d = ImageDraw.Draw(im)
    # 内側(奥の壁と底)
    d.polygon(P([L, T, R, B]), fill=(92, 58, 34, 255))
    d.polygon(P([L, T, (256, 215), (64, 330 - 115 + 0)]), fill=(92, 58, 34, 0))
    # 奥の壁の陰影
    d.polygon(P([L, T, (256, 215)]), fill=(104, 67, 40, 255))
    d.polygon(P([T, R, (256, 215)]), fill=(80, 49, 28, 255))
    d.line(P([L, T, R]), fill=(120, 76, 42, 255), width=int(6 * k), joint="curve")
    # 中のアプリ(タイル)
    def tile(x0, y0, x1, y1, col):
        t = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        td = ImageDraw.Draw(t)
        td.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=22 * k, fill=col + (255,))
        lt = tuple(int(c + (255 - c) * 0.28) for c in col) + (255,)
        td.rounded_rectangle([x0 * k, y0 * k, x1 * k, (y0 + (y1 - y0) * 0.5) * k], radius=22 * k, fill=lt)
        td.rectangle([x0 * k, (y0 + (y1 - y0) * 0.35) * k, x1 * k, (y0 + (y1 - y0) * 0.5) * k], fill=lt)
        td.rounded_rectangle([x0 * k, (y0 + (y1 - y0) * 0.5) * k, x1 * k, y1 * k], radius=22 * k, fill=col + (255,))
        td.rectangle([x0 * k, (y0 + (y1 - y0) * 0.5) * k, x1 * k, (y0 + (y1 - y0) * 0.65) * k], fill=col + (255,))
        td.rounded_rectangle([x0 * k, y0 * k, x1 * k, y1 * k], radius=22 * k, outline=tuple(int(c * 0.7) for c in col) + (255,), width=int(3 * k))
        im.alpha_composite(t)
    tile(104, 92, 206, 196, (120, 160, 238))
    tile(300, 98, 402, 202, (120, 200, 150))
    tile(200, 52, 306, 160, (244, 186, 80))
    d = ImageDraw.Draw(im)
    # 手前の面
    d.polygon(P([L, B, Bb, Lb]), fill=(196, 138, 80, 255))
    d.polygon(P([B, R, Rb, Bb]), fill=(160, 106, 58, 255))
    # 木目の線
    for i in (1, 2):
        y = D * i / 3.0
        d.line(P([(L[0], L[1] + y), (B[0], B[1] + y)]), fill=(168, 112, 62, 255), width=int(3 * k))
        d.line(P([(B[0], B[1] + y), (R[0], R[1] + y)]), fill=(130, 84, 44, 255), width=int(3 * k))
    # 縁(手前のふち)
    d.line(P([L, B, R]), fill=(236, 186, 124, 255), width=int(9 * k), joint="curve")
    d.line(P([B, Bb]), fill=(118, 76, 40, 255), width=int(4 * k))
    d.line(P([L, Lb, Bb, Rb, R]), fill=(104, 66, 34, 255), width=int(5 * k), joint="curve")
    return im.resize((size, size), Image.LANCZOS)


def btn_image(kind, fg, bg, size=14):
    """隅の小さな丸ボタン(閉じる / 設定)。拡大して描いてから縮めるので、中心がずれない。"""
    S = 8
    N = size * S
    im = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    c = N / 2.0
    d.ellipse((S * 0.6, S * 0.6, N - S * 0.6, N - S * 0.6), fill=bg + (255,), outline=fg + (255,), width=int(S * 0.9))
    if kind == "x":
        L = N * 0.18
        w = int(S * 1.5)
        d.line((c - L, c - L, c + L, c + L), fill=fg + (255,), width=w)
        d.line((c - L, c + L, c + L, c - L), fill=fg + (255,), width=w)
    else:
        for k in range(8):
            a = k * math.pi / 4
            d.line((c + N * 0.24 * math.cos(a), c + N * 0.24 * math.sin(a),
                    c + N * 0.35 * math.cos(a), c + N * 0.35 * math.sin(a)), fill=fg + (255,), width=int(S * 1.5))
        r = N * 0.16
        d.ellipse((c - r, c - r, c + r, c + r), outline=fg + (255,), width=int(S * 1.4))
    return im.resize((size, size), LANCZOS)


def parse_lnk_listing(text):
    """'ショートカットのパス<TAB>指す先' の行を {指す先(正規化): [ショートカット]} にする。"""
    out = {}
    for line in text.splitlines():
        if "\t" not in line:
            continue
        lnk, target = line.split("\t", 1)
        lnk, target = lnk.strip(), target.strip()
        if lnk and target:
            out.setdefault(_norm(target), []).append(lnk)
    return out


def desktop_shortcut_targets():
    """ユーザーのデスクトップにあるショートカット(.lnk)の「指す先」の一覧。"""
    if not IS_WIN:
        return {}
    try:
        script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                  "$sh=New-Object -ComObject WScript.Shell;"
                  "Get-ChildItem -LiteralPath $env:AB_DIR -Filter *.lnk -ErrorAction SilentlyContinue | "
                  "ForEach-Object { $_.FullName + \"`t\" + $sh.CreateShortcut($_.FullName).TargetPath }")
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                           env=dict(os.environ, AB_DIR=desktop_dir()), creationflags=0x08000000,
                           capture_output=True, timeout=30)
        return parse_lnk_listing(r.stdout.decode("utf-8", "replace"))
    except Exception:
        log_exc("desktop_shortcut_targets")
        return {}


def catcher_shape(cw, w, h, R):
    """透明な受け皿の形を、角の丸い長方形にする(角の外側は色抜きでクリックが素通りする)。"""
    cv = getattr(cw, "_cv", None)
    if cv is None:
        cv = tk.Canvas(cw, bg=KEY_HEX, highlightthickness=0, bd=0, cursor="hand2")
        cv.pack(fill="both", expand=True)
        cw._cv = cv
    cv.delete("all")
    pts = _rr_path(0, 0, max(2, w - 1), max(2, h - 1), R, 3)
    cv.create_polygon(pts, fill="#808080", outline="#808080")
    return cv


class RoundButton(tk.Canvas):
    """角の丸い、少し大きめのボタン(上が明るい光沢つき)。"""
    def __init__(self, parent, text, command, width=320, height=38, base=(96, 140, 214), family=None):
        super().__init__(parent, width=width, height=height, highlightthickness=0, bd=0, cursor="hand2")
        self._cmd, self._bw, self._bh = command, width, height
        self._imgs = {}
        for st, k in (("n", 1.0), ("h", 1.12), ("p", 0.86)):
            c = tuple(min(255, int(v * k)) for v in base)
            self._imgs[st] = ImageTk.PhotoImage(self._render(c))
        try:
            bg = ttk.Style().lookup("TFrame", "background") or "#f0f0f0"
            self.configure(bg=bg)
        except tk.TclError:
            pass
        self._img = self.create_image(0, 0, anchor="nw", image=self._imgs["n"])
        self.create_text(width // 2, height // 2, text=text, fill="white", font=(family or "TkDefaultFont", 10, "bold"))
        self.bind("<Enter>", lambda _e: self.itemconfigure(self._img, image=self._imgs["h"]))
        self.bind("<Leave>", lambda _e: self.itemconfigure(self._img, image=self._imgs["n"]))
        self.bind("<ButtonPress-1>", lambda _e: self.itemconfigure(self._img, image=self._imgs["p"]))
        self.bind("<ButtonRelease-1>", self._up)

    def _render(self, c):
        S = 3
        W, H = self._bw * S, self._bh * S
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        g = Image.new("RGBA", (W, H))
        gd = ImageDraw.Draw(g)
        for y in range(H):
            t = y / float(H - 1)
            f = 1.18 - 0.36 * t
            gd.line([(0, y), (W, y)], fill=tuple(min(255, int(v * f)) for v in c) + (255,))
        m = Image.new("L", (W, H), 0)
        ImageDraw.Draw(m).rounded_rectangle((S, S, W - S - 1, H - S - 1), radius=int(H * 0.46), fill=255)
        im.paste(g, (0, 0), m)
        hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(hl).rounded_rectangle((S * 4, S * 2, W - S * 4, int(H * 0.46)), radius=int(H * 0.3), fill=(255, 255, 255, 46))
        im.alpha_composite(hl)
        ImageDraw.Draw(im).rounded_rectangle((S, S, W - S - 1, H - S - 1), radius=int(H * 0.46),
                                             outline=tuple(int(v * 0.7) for v in c) + (255,), width=S)
        return im.resize((self._bw, self._bh), LANCZOS)

    def _up(self, e):
        self.itemconfigure(self._img, image=self._imgs["n"])
        if 0 <= e.x < self._bw and 0 <= e.y < self._bh:
            self._cmd()


class _Ev:
    """受け皿ウィンドウのイベントを、キャンバス上の座標に直したもの。"""
    def __init__(self, e, ox, oy):
        self.x, self.y = e.x + ox, e.y + oy
        self.x_root, self.y_root = e.x_root, e.y_root


def layout_grid(n, iw, ih):
    """整列: 全部が入る最大のアイコンサイズを探す。戻り値は([(index, cx, cy, s, rot)], 隠れる数)"""
    s, gap, cols, rows = MIN_S, 2, 1, 1
    for s in range(max(MIN_S, int(min(iw, ih))), MIN_S - 1, -1):
        gap = max(2, int(round(s * 0.10)))
        cols = max(1, (iw + gap) // (s + gap))
        rows = max(1, (ih + gap) // (s + gap))
        if cols * rows >= n:
            break
    cap = cols * rows
    m = min(n, cap)
    cu = max(1, min(cols, m))
    ru = int(math.ceil(m / cu))
    bw = cu * s + (cu - 1) * gap
    bh = ru * s + (ru - 1) * gap
    x0 = (iw - bw) / 2.0
    y0 = (ih - bh) / 2.0
    out = []
    for k in range(m):
        r, c = divmod(k, cu)
        out.append((k, x0 + c * (s + gap) + s / 2.0, y0 + r * (s + gap) + s / 2.0, s, 0.0))
    return out, n - m


def layout_fan(n, iw, ih):
    """重ね並べ: 横は半分ずつ重ね、足りなければ縦も重ねて、できるだけ大きく・多く見せる。"""
    found = None
    for s in range(max(MIN_S, int(min(iw, ih))), MIN_S - 1, -1):
        sx = max(1, int(s * 0.5))
        for ovy in (1.0, 0.8, 0.65):
            sy = max(1, int(s * ovy))
            cols = (iw - s) // sx + 1 if iw >= s else 1
            rows = (ih - s) // sy + 1 if ih >= s else 1
            found = (s, sx, sy, cols, rows)
            if cols * rows >= n:
                break
        else:
            continue
        break
    s, sx, sy, cols, rows = found
    cap = cols * rows
    m = min(n, cap)
    cu = max(1, min(cols, m))
    ru = int(math.ceil(m / cu))
    bw = (cu - 1) * sx + s
    bh = (ru - 1) * sy + s
    x0 = (iw - bw) / 2.0
    y0 = (ih - bh) / 2.0
    out = []
    for k in range(m):
        r, c = divmod(k, cu)
        out.append((k, x0 + c * sx + s / 2.0, y0 + r * sy + s / 2.0, s, 0.0))
    return out, n - m


def layout_pile(n, iw, ih, rng):
    """放り込み: 格子の上にばらして置く。位置・向き・重なり順は乱数(seed固定で毎回同じ)。"""
    s, sp, cols, rows = MIN_S, MIN_S * 0.58, 1, 1
    for s in range(max(MIN_S, int(min(iw, ih))), MIN_S - 1, -1):
        sp = s * 0.58
        cols = int((iw - s) // sp) + 1 if iw >= s else 1
        rows = int((ih - s) // sp) + 1 if ih >= s else 1
        if cols * rows >= n:
            break
    if n <= 3:
        s = max(MIN_S, int(s * 0.85))
        sp = s * 0.58
    slots = [(i, j) for j in range(rows) for i in range(cols)]
    rng.shuffle(slots)
    m = min(n, len(slots))
    bw = (cols - 1) * sp + s
    bh = (rows - 1) * sp + s
    x0 = (iw - bw) / 2.0 + s / 2.0
    y0 = (ih - bh) / 2.0 + s / 2.0
    out = []
    for k in range(m):
        i, j = slots[k]
        cx = x0 + i * sp + rng.uniform(-0.2, 0.2) * sp
        cy = y0 + j * sp + rng.uniform(-0.2, 0.2) * sp
        cx = min(max(cx, s * 0.5), iw - s * 0.5)
        cy = min(max(cy, s * 0.5), ih - s * 0.5)
        out.append((k, cx, cy, s, rng.uniform(-35, 35)))
    rng.shuffle(out)  # 重なり順
    return out, n - m


# ---------------------------------------------------------------- 描画
def _blit(layer, im, x, y):
    x0, y0 = max(0, x), max(0, y)
    x1, y1 = min(layer.width, x + im.width), min(layer.height, y + im.height)
    if x1 <= x0 or y1 <= y0:
        return
    crop = im.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    region = layer.crop((x0, y0, x1, y1))
    layer.paste(Image.alpha_composite(region, crop), (x0, y0))


def _shadow_of(icon):
    s = icon.width
    blur = max(1, int(s * 0.05))
    a = icon.getchannel("A").point(lambda v: int(v * 0.45))
    sh = Image.new("RGBA", icon.size, (0, 0, 0, 0))
    sh.putalpha(a)
    pad = blur * 3
    canvas = Image.new("RGBA", (icon.width + pad * 2, icon.height + pad * 2), (0, 0, 0, 0))
    canvas.paste(sh, (pad, pad))
    return canvas.filter(ImageFilter.GaussianBlur(blur)), pad


def _plate(W, H, fill_rgb):
    top = shade(fill_rgb, 1.10)
    bot = shade(fill_rgb, 0.92)
    img = Image.new("RGBA", (W, H))
    d = ImageDraw.Draw(img)
    for y in range(H):
        c = mix(top, bot, y / max(1, H - 1))
        d.line([(0, y), (W, y)], fill=c + (255,))
    return img


def _round_mask(W, H, radius):
    W, H = max(2, W), max(2, H)
    ss = 4
    m = Image.new("L", (W * ss, H * ss), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, W * ss - 1, H * ss - 1), radius=radius * ss, fill=255)
    m = m.resize((W, H), LANCZOS)
    return m.point(lambda v: 255 if v >= 128 else 0)


def _erode(mask, k):
    """マスクを縮める。画像の端に接している辺も縮むよう、外側に余白を足してから処理する。"""
    p = k // 2 + 1
    W, H = mask.size
    big = Image.new("L", (W + 2 * p, H + 2 * p), 0)
    big.paste(mask, (p, p))
    return big.filter(ImageFilter.MinFilter(k)).crop((p, p, p + W, p + H))


def _ring(mask, k):
    """マスクの外周だけ(縁取り用)。kは3で1px、5で2px、7で3px。"""
    return Image.composite(Image.new("L", mask.size, 0), mask, _erode(mask, k))


def _rnoise(w, h, seed):
    r = random.Random(seed)
    n = w * h
    try:
        data = r.randbytes(n)
    except AttributeError:
        data = bytes(r.randrange(256) for _ in range(n))
    return Image.frombytes("L", (w, h), data)


def _streaks(W, H, sx, sy, seed):
    n = _rnoise(max(2, W // sx), max(2, H // sy), seed)
    return n.resize((W, H), BICUBIC)


def _tex(W, H, dark, light, seed, horizontal=True, coarse=40, fine=10):
    """木目や金属の筋模様。seed固定なので毎回同じ模様になる。"""
    W, H = max(2, W), max(2, H)
    if horizontal:
        a, b = _streaks(W, H, coarse, 1, seed), _streaks(W, H, fine, 1, seed + 1)
    else:
        a, b = _streaks(W, H, 1, coarse, seed), _streaks(W, H, 1, fine, seed + 1)
    g = ImageOps.autocontrast(Image.blend(a, b, 0.4), cutoff=1)
    return ImageOps.colorize(g, black=tuple(dark), white=tuple(light)).convert("RGBA")


def _cloth(W, H, base, seed):
    W, H = max(2, W), max(2, H)
    a, b = _streaks(W, H, 3, 1, seed), _streaks(W, H, 1, 3, seed + 1)
    g = ImageOps.autocontrast(Image.blend(a, b, 0.5), cutoff=2)
    img = ImageOps.colorize(g, black=shade(base, 0.86), white=shade(base, 1.10)).convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for x in range(0, W, 3):
        d.line([(x, 0), (x, H)], fill=(0, 0, 0, 18))
    for y in range(0, H, 3):
        d.line([(0, y), (W, y)], fill=(255, 255, 255, 12))
    return Image.alpha_composite(img, ov)


def _grad_v(W, H):
    return Image.linear_gradient("L").resize((max(2, W), max(2, H)), BICUBIC)


def _grad_diag(W, H):
    gv = _grad_v(W, H)
    gh = Image.linear_gradient("L").rotate(90, expand=True).resize((max(2, W), max(2, H)), BICUBIC)
    return ImageChops.add(gv, gh, scale=2)


def _solid(W, H, rgb, a=255):
    return Image.new("RGBA", (W, H), tuple(rgb) + (a,))


# ---- 枠と背景(スキン) --------------------------------------------------
SKIN_LIST = [
    ("simple", "シンプル", "無地の板に角丸"),
    ("line", "ライン", "線で囲むだけ"),
    ("wood", "木箱", "木目の板と釘"),
    ("tin", "缶箱", "ブリキの缶"),
    ("ice", "クリスタル", "氷・琥珀・翡翠の角ばった結晶"),
    ("bag", "布袋", "波打つ口の巾着袋"),
    ("chest", "宝箱", "蓋が少し開いた金属・木の箱"),
    ("carton", "段ボール箱", "蓋を0〜4枚閉じた段ボール"),
    ("pbag", "紙袋", "口が波状に切れた紙袋"),
]
OPEN_ON = [("hover", "マウスオーバー", "乗せるだけで開く"), ("click", "ワンクリック", "1回クリックで開く"),
           ("dclick", "ダブルクリック", "素早く2回クリックで開く")]
OPEN_KEYS = [k for k, _, _ in OPEN_ON]
PL_MODES = [("square", "正方形"), ("rows", "縦だけ固定"), ("cols", "横だけ固定")]
PL_KEYS = [k for k, _ in PL_MODES]
CLOSE_ON = [("button", "×ボタン・右クリックメニューからだけ"), ("outside", "外をクリックしたとき"),
            ("leave", "マウスが外れたとき")]      # 旧設定(読み込みの引き継ぎ用)
CLOSE_KEYS = [k for k, _ in CLOSE_ON]
CLOSE_OPTS = [("close_leave", "トレイ外にマウスが移動した時"), ("close_outside", "トレイ外をクリックしたとき"),
              ("close_blank", "トレイ内の空白をクリックしたとき")]
HOVER_DELAY = 220   # ms。通りすがりで開かないための待ち時間
SKIN_KEYS = [k for k, _, _ in SKIN_LIST]
SKIN_LABEL = {k: l for k, l, _ in SKIN_LIST}
SKIN_BY_LABEL = {l: k for k, l, _ in SKIN_LIST}

VARIANTS = {
    "simple": {k: dict(v, tshadow=v["plate"]) for k, v in THEMES.items()},
    "line": {k: dict(v, tshadow=v["plate"]) for k, v in THEMES.items()},
    "wood": {
        "白木": dict(rim=("#caa66f", "#ead6aa"), floor=("#a98652", "#cfae78"),
                    text="#3a2a14", tshadow="#f1e3c2", accent="#8a5a1e"),
        "あめ色": dict(rim=("#8e5726", "#c98a45"), floor=("#4d2e12", "#7a4a22"),
                     text="#fff1dc", tshadow="#2e1a0a", accent="#ffc47a"),
        "黒檀": dict(rim=("#241a16", "#4a3a32"), floor=("#120c0a", "#2a201c"),
                    text="#f1e6dc", tshadow="#000000", accent="#d8a86a"),
    },
    "tin": {
        "銀": dict(base="#b8bec8", text="#f4f6f8", tshadow="#10141a", accent="#ffffff"),
        "金": dict(base="#cfa94f", text="#fff6dc", tshadow="#1c1406", accent="#fff0b0"),
        "青缶": dict(base="#4673ad", text="#f2f7ff", tshadow="#0a1424", accent="#bcd8ff"),
        "赤缶": dict(base="#b8473d", text="#fff2ef", tshadow="#240a08", accent="#ffc9c0"),
    },
    "ice": {
        "氷": dict(light="#e3f6ff", deep="#6fb0dc", tint="#9fd4f2", fog="#f2fbff",
                  text="#12334d", tshadow="#e9f8ff", accent="#2a7fb8"),
        "琥珀": dict(light="#ffe3a0", deep="#c97d12", tint="#e8a62e", fog="#fff4d6",
                   text="#3d2406", tshadow="#ffeec2", accent="#a65f00"),
        "翡翠": dict(light="#c9f2dc", deep="#3fa57a", tint="#52bb8b", fog="#e4fbef",
                   text="#0d3a28", tshadow="#dcf7e9", accent="#1f7a55"),
    },
    "chest": {
        "赤金": dict(p0="#d83e36", p1="#961620", b0="#f4c650", b1="#e0ac32", bd="#a0701a", inner="#381014",
                   side="#78121a", wood=False, text="#fff3dc", tshadow="#240808", accent="#f4c650"),
        "白銀": dict(p0="#f0f3f8", p1="#9ea6b6", b0="#a8b0be", b1="#6a7282", bd="#424856", inner="#282c38",
                   side="#828a9a", wood=False, text="#f4f6fa", tshadow="#10141c", accent="#d8e0f0"),
        "黒灰": dict(p0="#64666f", p1="#24262e", b0="#babec8", b1="#7a7e8a", bd="#424652", inner="#121218",
                   side="#2c2e36", wood=False, text="#eef0f4", tshadow="#000000", accent="#c0c6d2"),
        "木(茶)": dict(p0="#b07846", p1="#704626", b0="#b0b0b8", b1="#70707c", bd="#464654", inner="#2c1a0e",
                     side="#623e22", wood=True, text="#fbf0e0", tshadow="#1c1008", accent="#e8c488"),
    },
    "carton": {"ふつう": dict(text="#fff4e2", tshadow="#2a1a08", accent="#ffd890")},
    "pbag": {"ふつう": dict(text="#fff4e2", tshadow="#2a1a08", accent="#ffd890"),
             "白": dict(pk="#ece9e0", pk_l="#faf8f2", pk_d="#8a8478", in0="#cfcabd", in1="#e6e2d6", fr0="#f6f3ea",
                       fr1="#dcd7ca", text="#3a342a", tshadow="#fffaf0", accent="#b8a888"),
             "濃い茶": dict(pk="#6e4a2c", pk_l="#8c6240", pk_d="#33200f", in0="#472c18", in1="#5e3e24", fr0="#7e5634",
                         fr1="#684526", text="#fff0dc", tshadow="#180c04", accent="#e0b070")},
    "bag": {
        "生成り紺": dict(cloth="#d6bf94", rope="#36426c", lining="#2e385c", text="#fbf5e6", tshadow="#0a1020",
                      accent="#f0d9a0"),
        "生成り": dict(cloth="#d8c8a2", rope="#8a6a3c", text="#fbf5e6", tshadow="#1b1410", accent="#f0d9a0"),
        "藍": dict(cloth="#2e4a7a", rope="#e8dcc0", text="#f3ecd8", tshadow="#0a1020", accent="#b9cdf0"),
        "えんじ": dict(cloth="#8a2f3a", rope="#e8dcc0", text="#fbeee6", tshadow="#240a0e", accent="#f3b8b0"),
        "若草": dict(cloth="#6f9a52", rope="#efe6c8", text="#f7fbe9", tshadow="#142208", accent="#e3f2b8"),
    },
}


def variant_names(skin):
    return list(VARIANTS.get(skin, VARIANTS["simple"]).keys())


def get_variant(skin, name):
    vs = VARIANTS.get(skin, VARIANTS["simple"])
    return vs.get(name) or next(iter(vs.values()))


def _bag_geom(ref):
    rh = max(5, min(14, int(ref * 0.08)))
    m = max(6, min(16, int(ref * 0.09)))
    rt = max(3, min(6, int(ref * 0.055)))
    rope_cy = rh + max(5, int(ref * 0.09))
    return dict(rh=rh, m=m, rt=rt, rope_cy=rope_cy, in_top=rope_cy + rt // 2 + 3,
                R=max(10, min(44, int(ref * 0.26))))


def skin_insets(skin, ref, extra=0):
    """中身を置く範囲の余白(左, 上, 右, 下)。refは閉じた状態なら短辺、一覧なら1マスの大きさ。"""
    if skin in USER_SKINS:
        a = USER_SKINS[skin]["panel_inset"]
        return tuple(int(ref * x) + extra for x in a)
    if skin in ("simple", "line"):
        p = max(4, int(ref * 0.05)) + extra
        return p, p, p, p
    if skin == "wood":
        p = max(6, int(ref * 0.085)) + 2 + extra
        return p, p, p, p
    if skin == "tin":
        p = max(5, int(ref * 0.075)) + 2 + extra
        return p, p, p, p
    if skin == "ice":
        p = max(10, int(ref * 0.16)) + extra
        return p, p, p, p
    if skin == "chest":
        p = max(8, int(ref * 0.10)) + extra
        return p, p, p, p
    if skin == "carton":
        p = _carton_p(ref) - 10 + extra
        return p, p, p, p
    if skin == "pbag":
        p = max(8, int(ref * 0.14)) + extra
        return p, max(6, int(ref * 0.08)) + extra, p, p
    m, gb, wall, rt = _bag_dims(ref)
    q = m + gb + 3 + extra
    return q, q, q, m + wall + gb + 3 + extra


def _skin_simple(W, H, ref, v, seed, fill, kind):
    plate = hex_rgb(v["plate"])
    return dict(mask=_round_mask(W, H, max(10, int(ref * 0.2))), back=_plate(W, H, plate),
                fx=None, front=None, clip=None, ring=hex_rgb(v["edge"]), ring_k=3,
                accent=hex_rgb(v["accent"]), badge=(hex_rgb(v["accent"]), plate))


def _skin_line(W, H, ref, v, seed, fill, kind):
    plate = hex_rgb(v["plate"])
    back = _plate(W, H, plate) if fill else Image.new("RGBA", (W, H), (0, 0, 0, 0))
    acc = hex_rgb(v["accent"])
    return dict(mask=_round_mask(W, H, max(10, int(ref * 0.2))), back=back, fx=None, front=None,
                clip=None, ring=acc, ring_k=5, accent=acc, badge=(acc, plate))


def _skin_wood(W, H, ref, v, seed, fill, kind):
    t = max(6, int(ref * 0.085))
    r = max(3, int(ref * 0.04))
    rd, rl = hex_rgb(v["rim"][0]), hex_rgb(v["rim"][1])
    fd, fl = hex_rgb(v["floor"][0]), hex_rgb(v["floor"][1])
    mask = _round_mask(W, H, r)
    back = _solid(W, H, rd)
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    d.polygon([(0, 0), (W, 0), (W - t, t), (t, t)], fill=255)
    d.polygon([(0, H), (W, H), (W - t, H - t), (t, H - t)], fill=255)
    back.paste(_tex(W, H, rd, rl, seed, True), (0, 0), m)
    m = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(m)
    d.polygon([(0, 0), (t, t), (t, H - t), (0, H)], fill=255)
    d.polygon([(W, 0), (W - t, t), (W - t, H - t), (W, H)], fill=255)
    back.paste(_tex(W, H, rd, rl, seed + 5, False), (0, 0), m)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    seam = shade(rd, 0.55) + (255,)
    for (x0, y0, x1, y1) in ((0, 0, t, t), (W - 1, 0, W - 1 - t, t), (0, H - 1, t, H - 1 - t),
                             (W - 1, H - 1, W - 1 - t, H - 1 - t)):
        d.line([(x0, y0), (x1, y1)], fill=seam, width=1)
    d.line([(0, 0), (W, 0)], fill=(255, 255, 255, 80))
    d.line([(0, 0), (0, H)], fill=(255, 255, 255, 60))
    d.line([(0, H - 1), (W, H - 1)], fill=(0, 0, 0, 90))
    d.line([(W - 1, 0), (W - 1, H)], fill=(0, 0, 0, 80))
    back = Image.alpha_composite(back, ov)
    fw, fh = W - 2 * t, H - 2 * t
    clip = Image.new("L", (W, H), 0)
    if fw >= 4 and fh >= 4:
        fimg = _tex(fw, fh, fd, fl, seed + 9, True)
        fov = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        fd_ = ImageDraw.Draw(fov)
        rng = random.Random(seed + 3)
        step = max(14, int(ref * 0.40))
        yy = 0
        while yy < fh:
            a = rng.randint(-16, 16)
            fd_.rectangle((0, yy, fw, min(fh, yy + step)), fill=(255, 255, 255, a) if a > 0 else (0, 0, 0, -a))
            yy += step
        y = step
        while y < fh:
            fd_.line([(0, y), (fw, y)], fill=shade(fd, 0.45) + (255,), width=1)
            fd_.line([(0, y + 1), (fw, y + 1)], fill=(255, 255, 255, 40), width=1)
            y += step
        back.paste(Image.alpha_composite(fimg, fov), (t, t))
        ImageDraw.Draw(clip).rectangle((t, t, W - t - 1, H - t - 1), fill=255)
    front = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(front, "RGBA")
    if fw >= 4 and fh >= 4:
        sh_n = max(4, int(t * 0.8))
        for i in range(sh_n):
            a = int(140 * (1 - i / sh_n) ** 2)
            d.line([(t, t + i), (W - t - 1, t + i)], fill=(0, 0, 0, a))
            d.line([(t + i, t), (t + i, H - t - 1)], fill=(0, 0, 0, int(a * 0.8)))
        for i in range(2):
            d.line([(t, H - t - 1 - i), (W - t - 1, H - t - 1 - i)], fill=(255, 255, 255, 30 - i * 12))
        d.rectangle((t - 1, t - 1, W - t, H - t), outline=shade(rd, 0.35) + (255,))
    nr = max(2, int(t * 0.16))
    for (cx, cy) in ((t / 2, t / 2), (W - t / 2, t / 2), (t / 2, H - t / 2), (W - t / 2, H - t / 2)):
        d.ellipse((cx - nr, cy - nr, cx + nr, cy + nr), fill=(70, 62, 58, 255), outline=(30, 26, 24, 255))
        d.point((cx - nr // 2, cy - nr // 2), fill=(210, 210, 210, 255))
    acc = hex_rgb(v["accent"])
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, shade(fd, 0.4)))


def _skin_tin(W, H, ref, v, seed, fill, kind):
    t = max(5, int(ref * 0.075))
    r = max(6, int(ref * 0.085))
    base = hex_rgb(v["base"])
    mask = _round_mask(W, H, r)
    metal = _tex(W, H, shade(base, 0.80), shade(base, 1.18), seed, True, coarse=70, fine=5)
    g = _grad_v(W, H)
    hi = _solid(W, H, (255, 255, 255), 0)
    hi.putalpha(g.point(lambda x: int((255 - x) * 0.30)))
    lo = _solid(W, H, (0, 0, 0), 0)
    lo.putalpha(g.point(lambda x: int(x * 0.28)))
    back = Image.alpha_composite(Image.alpha_composite(metal, hi), lo)
    fw, fh = W - 2 * t, H - 2 * t
    fr = max(3, r - t + 2)
    clip = Image.new("L", (W, H), 0)
    floormask = Image.new("L", (W, H), 0)
    if fw >= 6 and fh >= 6:
        floor = _tex(fw, fh, shade(base, 0.28), shade(base, 0.50), seed + 3, True, coarse=90, fine=7)
        fm = _round_mask(fw, fh, fr)
        back.paste(floor, (t, t), fm)
        floormask.paste(fm, (t, t))
        if fw > 10 and fh > 10:
            clip.paste(_round_mask(fw - 4, fh - 4, max(2, fr - 2)), (t + 2, t + 2))
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    b0 = max(2, int(t * 0.4))
    d.rounded_rectangle((b0, b0, W - 1 - b0, H - 1 - b0), radius=max(2, r - b0), outline=(255, 255, 255, 140))
    d.rounded_rectangle((b0 + 1, b0 + 1, W - 2 - b0, H - 2 - b0), radius=max(2, r - b0 - 1), outline=(0, 0, 0, 110))
    back = Image.alpha_composite(back, ov)
    core = Image.new("L", (W, H), 0)
    ImageDraw.Draw(core).rounded_rectangle((t + 4, t + 4, W - t - 5, H - t - 5), radius=fr, fill=255)
    core = core.filter(ImageFilter.GaussianBlur(max(2, t * 0.45)))
    sh = ImageChops.multiply(ImageChops.invert(core).point(lambda x: int(x * 0.55)), floormask)
    front = _solid(W, H, (0, 0, 0), 255)
    front.putalpha(sh)
    d = ImageDraw.Draw(front, "RGBA")
    d.line([(r, 2), (W - r, 2)], fill=(255, 255, 255, 120))
    d.line([(r, H - 3), (W - r, H - 3)], fill=(0, 0, 0, 90))
    acc = hex_rgb(v["accent"])
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, shade(base, 0.3)))


# ---- クリスタル(氷・琥珀・翡翠)と布袋(斜め上)用の幾何の補助 ---------------------
def _crystal_shape(W, H, ref):
    """縁の形(時計回り・画面座標)。八角形ではなく、角ごとに大きさの違う9角形。"""
    w, h, r = W - 1, H - 1, ref
    return [(0.24 * r, 0), (w - 0.08 * r, 0), (w, 0.12 * r), (w, h - 0.22 * r), (w - 0.08 * r, h - 0.08 * r),
            (w - 0.26 * r, h), (0.10 * r, h), (0, h - 0.12 * r), (0, 0.26 * r)]


def _inset_poly(pts, b):
    n = len(pts)
    lines = []
    for i in range(n):
        p, q = pts[i], pts[(i + 1) % n]
        dx, dy = q[0] - p[0], q[1] - p[1]
        L = math.hypot(dx, dy) or 1
        nx, ny = -dy / L, dx / L
        lines.append(((p[0] + nx * b, p[1] + ny * b), (dx, dy)))
    out = []
    for i in range(n):
        (p1, d1), (p2, d2) = lines[i - 1], lines[i]
        det = d1[0] * (-d2[1]) - d1[1] * (-d2[0])
        if abs(det) < 1e-6:
            out.append(p2)
            continue
        t = ((p2[0] - p1[0]) * (-d2[1]) - (p2[1] - p1[1]) * (-d2[0])) / det
        out.append((p1[0] + t * d1[0], p1[1] + t * d1[1]))
    return out


def _inside_poly(poly, x, y):
    s = 0
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        cr = (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0])
        if cr != 0:
            if s == 0:
                s = 1 if cr > 0 else -1
            elif (cr > 0) != (s > 0):
                return False
    return True


def _fit_rect(poly, margin=2):
    """多角形に収まる、面積が最大の長方形(x0, y0, x1, y1)。"""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    BW, BH = (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2
    best = (0, BW * 0.5, BH * 0.5)
    f = 1.0
    while f > 0.25:
        hw = BW * f
        lo, hi = 0.0, 1.0
        for _ in range(12):
            mid = (lo + hi) / 2
            hh = BH * mid
            if all(_inside_poly(poly, cx + sx * (hw - margin), cy + sy * (hh - margin))
                   for sx in (-1, 1) for sy in (-1, 1)):
                lo = mid
            else:
                hi = mid
        area = hw * BH * lo
        if area > best[0]:
            best = (area, hw, BH * lo)
        f -= 0.02
    _, hw, hh = best
    return int(cx - hw) + 1, int(cy - hh) + 1, int(cx + hw) - 1, int(cy + hh) - 1


def _poly_mask(W, H, pts):
    ss = 4
    m = Image.new("L", (W * ss, H * ss), 0)
    ImageDraw.Draw(m).polygon([(x * ss, y * ss) for x, y in pts], fill=255)
    return m.resize((W, H), LANCZOS).point(lambda v: 255 if v >= 128 else 0)


def _star(d, cx, cy, r, col):
    k = 0.16
    d.polygon([(cx, cy - r), (cx + r * k, cy - r * k), (cx + r, cy), (cx + r * k, cy + r * k), (cx, cy + r),
               (cx - r * k, cy + r * k), (cx - r, cy), (cx - r * k, cy - r * k)], fill=col)


def _tri_overlay(W, H, inner, fog, deep, seed):
    """内側の頂点を2点につないだ、大きな三角面(明るい面・暗い面)。"""
    n = len(inner)
    cx = sum(p[0] for p in inner) / n
    cy = sum(p[1] for p in inner) / n
    r_ = min(W, H)
    P1 = (cx - 0.18 * r_, cy - 0.16 * r_)
    P2 = (cx + 0.18 * r_, cy + 0.16 * r_)
    s = min(range(n), key=lambda i: inner[i][0] - inner[i][1])
    e = max(range(n), key=lambda i: inner[i][0] - inner[i][1])
    A = [s]
    while A[-1] != e:
        A.append((A[-1] + 1) % n)
    B = [e]
    while B[-1] != s:
        B.append((B[-1] + 1) % n)
    tris = [(P1, inner[A[k]], inner[A[k + 1]]) for k in range(len(A) - 1)]
    tris += [(P2, inner[B[k]], inner[B[k + 1]]) for k in range(len(B) - 1)]
    tris += [(P1, inner[e], P2), (P1, P2, inner[s])]
    rng = random.Random(seed + 7)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for t_ in tris:
        gx, gy = sum(p[0] for p in t_) / 3, sum(p[1] for p in t_) / 3
        br = math.cos(math.atan2(gy - cy, gx - cx) + 3 * math.pi / 4) + rng.uniform(-0.28, 0.28)
        col = fog + (int(40 + min(1, br) * 135),) if br >= 0 else deep + (int(min(1, -br) * 150),)
        d.polygon(list(t_), fill=col)
    for t_ in tris:
        d.line(list(t_) + [t_[0]], fill=(255, 255, 255, 135))
    return ov


def _skin_ice(W, H, ref, v, seed, fill, kind):
    """氷・琥珀・翡翠: 大きな面で割れた多角形のクリスタル。縁の斜面にアイコンが少しかぶる。"""
    light, deep, fog = hex_rgb(v["light"]), hex_rgb(v["deep"]), hex_rgb(v["fog"])
    b = max(6, int(ref * 0.095))
    outer = _crystal_shape(W, H, ref)
    inner = _inset_poly(outer, b)
    n = len(outer)
    mask = _poly_mask(W, H, outer)
    body = Image.composite(_solid(W, H, deep), _solid(W, H, light), _grad_diag(W, H))
    # 縁の斜面: 各辺の向きと光(左上)の関係で明暗を決める
    facets = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fd = ImageDraw.Draw(facets)
    lines = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lines)
    Lv = (-math.sqrt(0.5), -math.sqrt(0.5))
    for i in range(n):
        j = (i + 1) % n
        dx, dy = outer[j][0] - outer[i][0], outer[j][1] - outer[i][1]
        L = math.hypot(dx, dy) or 1
        br = (dy / L) * Lv[0] + (-dx / L) * Lv[1]
        col = fog + (int(70 + br * 150),) if br > 0 else deep + (int(90 + -br * 60),)
        fd.polygon([outer[i], outer[j], inner[j], inner[i]], fill=col)
        bright = br > 0.2
        ld.line([outer[i], outer[j]], fill=(255, 255, 255, 240) if bright else deep + (190,), width=1)
        ld.line([inner[i], inner[j]], fill=(255, 255, 255, 170) if bright else deep + (150,), width=1)
        ld.line([outer[i], inner[i]], fill=(255, 255, 255, 110), width=1)
    sheen = _tri_overlay(W, H, inner, fog, deep, seed)
    sheen.putalpha(ImageChops.multiply(sheen.getchannel("A"), mask))
    glint = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glint)
    a = min(range(n), key=lambda i: outer[i][0] + outer[i][1])
    z = max(range(n), key=lambda i: outer[i][0] + outer[i][1])
    cx0, cy0 = W / 2.0, H / 2.0

    def toward(p, f):
        return p[0] + (cx0 - p[0]) * f, p[1] + (cy0 - p[1]) * f
    _star(gd, *toward(outer[a], 0.18), max(6, ref * 0.13), (255, 255, 255, 245))
    _star(gd, *toward(outer[z], 0.18), max(4, ref * 0.07), (255, 255, 255, 190))
    back = Image.alpha_composite(Image.alpha_composite(body, facets), sheen)
    f2 = facets.copy()   # アイコンの上にも斜面を薄く重ねる(ガラス越しに見える感じ)
    f2.putalpha(f2.getchannel("A").point(lambda x: int(x * 0.35)))
    front = Image.alpha_composite(Image.alpha_composite(f2, lines), glint)
    box, clip = None, None
    if kind == "closed":
        icpoly = _inset_poly(outer, b * 0.25)
        box = _fit_rect(icpoly, 5)
        clip = _poly_mask(W, H, icpoly)
        # アイコンの上に、ガラスのような淡い幕と、白いハイライトの面を重ねる(面は全体の1割ほど、透けるので中身は隠れない)
        bx0, by0, bx1, by1 = box
        bw, bh = bx1 - bx0, by1 - by0
        veil = Image.new("RGBA", (W, H), (255, 255, 255, 0))
        vd = ImageDraw.Draw(veil)
        vd.polygon(icpoly, fill=fog + (46,))
        vg = Image.linear_gradient("L").resize((W, H), BICUBIC).point(lambda x: int(60 * (1 - x / 255.0)))
        veil.putalpha(ImageChops.add(veil.getchannel("A"), ImageChops.multiply(vg, clip)))
        veil = veil.filter(ImageFilter.GaussianBlur(max(1, ref * 0.012)))
        hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        hd = ImageDraw.Draw(hl)
        P = [(.06, .08), (.62, .04), (.36, .46), (.06, .52)]
        hd.polygon([(bx0 + x * bw, by0 + y * bh) for x, y in P], fill=(255, 255, 255, 92))
        P2 = [(.68, .03), (.82, .02), (.58, .33), (.46, .35)]
        hd.polygon([(bx0 + x * bw, by0 + y * bh) for x, y in P2], fill=(255, 255, 255, 56))
        hl.putalpha(ImageChops.multiply(hl.getchannel("A"), clip))
        front = Image.alpha_composite(Image.alpha_composite(front, veil), hl)
    acc = hex_rgb(v["accent"])
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, hex_rgb(v["fog"])), box=box)


# ---- 布袋(斜め上から。ひもは布に通した破線) ------------------------------------
_BAG_SS = 3


def _bag_dims(ref):
    m = max(2, int(ref * 0.03))
    gb = max(8, int(ref * 0.10))      # 口まわりの布の帯の太さ
    wall = max(8, int(ref * 0.12))    # 手前に見える袋の側面
    rt = max(2, int(ref * 0.032))     # ひもの太さ
    return m, gb, wall, rt


def _rr_path(x0, y0, x1, y1, r, step):
    pts = []
    r = min(r, (x1 - x0) / 2, (y1 - y0) / 2)

    def line(ax, ay, bx, by):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(n):
            pts.append((ax + (bx - ax) * i / n, ay + (by - ay) * i / n))

    def arc(cx, cy, a0, a1):
        n = max(3, int(abs(a1 - a0) * r / step))
        for i in range(n):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    line(x0 + r, y0, x1 - r, y0)
    arc(x1 - r, y0 + r, -math.pi / 2, 0)
    line(x1, y0 + r, x1, y1 - r)
    arc(x1 - r, y1 - r, 0, math.pi / 2)
    line(x1 - r, y1, x0 + r, y1)
    arc(x0 + r, y1 - r, math.pi / 2, math.pi)
    line(x0, y1 - r, x0, y0 + r)
    arc(x0 + r, y0 + r, math.pi, 1.5 * math.pi)
    return pts


def _rr_mask(Wd, Hd, box, r):
    m = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(m).rounded_rectangle(tuple(int(v) for v in box), radius=int(r), fill=255)
    return m


def _premul_down(im, size):
    return im.convert("RGBa").resize(size, LANCZOS).convert("RGBA")


# ---- 追加スキン(宝箱・段ボール箱・紙袋)と、口のひだを作り直した布袋 ----------------------
_K = 3   # 作画の拡大率(縮小して滑らかにする)
KR, KR_D, KR_L = (204, 158, 102), (160, 116, 66), (224, 186, 134)      # 段ボール
PK, PK_D, PK_L = (206, 160, 104), (150, 108, 62), (228, 192, 142)      # 紙袋


def _l3(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vgrad(w, h, c0, c1):
    g = Image.linear_gradient("L").resize((max(2, w), max(2, h)), BICUBIC)
    return Image.composite(_solid(max(2, w), max(2, h), c1), _solid(max(2, w), max(2, h), c0), g)


def _thr(mask):
    return mask.point(lambda x: 255 if x >= 128 else 0)


def _union_mask(*layers):
    out = None
    for ly in layers:
        if ly is None:
            continue
        a = _thr(ly.getchannel("A"))
        out = a if out is None else ImageChops.lighter(out, a)
    return out


class _Cv:
    """拡大して描くための小さな道具。座標は縮小後のピクセル単位で渡す。"""

    def __init__(self, W, H):
        self.W, self.H, self.k = W, H, _K
        self.im = Image.new("RGBA", (W * _K, H * _K), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def _p(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def _draw(self, fn, *cols):
        """半透明の色は、下の絵とまぜて描く(ImageDrawは上書きしてしまうため)。"""
        if any(c is not None and len(c) == 4 and c[3] < 255 for c in cols):
            lay = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
            fn(ImageDraw.Draw(lay))
            self.im.alpha_composite(lay)
        else:
            fn(self.d)

    def poly(self, pts, fill, outline=None, width=1):
        P = self._p(pts)

        def go(dr):
            dr.polygon(P, fill=fill)
            if outline:
                dr.line(P + [P[0]], fill=outline, width=max(1, int(width * self.k)), joint="curve")
        self._draw(go, fill, outline)

    def line(self, pts, fill, width=1):
        P = self._p(pts)
        self._draw(lambda dr: dr.line(P, fill=fill, width=max(1, int(width * self.k)), joint="curve"), fill)

    def rect(self, box, fill=None, outline=None, width=1):
        bx = [v * self.k for v in box]
        self._draw(lambda dr: dr.rectangle(bx, fill=fill, outline=outline, width=max(1, int(width * self.k))), fill, outline)

    def rrect(self, box, r, fill=None, outline=None, width=1):
        bx = [v * self.k for v in box]
        self._draw(lambda dr: dr.rounded_rectangle(bx, radius=r * self.k, fill=fill, outline=outline,
                                                   width=max(1, int(width * self.k))), fill, outline)

    def ellipse(self, box, fill=None, outline=None, width=1):
        bx = [v * self.k for v in box]
        self._draw(lambda dr: dr.ellipse(bx, fill=fill, outline=outline, width=max(1, int(width * self.k))), fill, outline)

    def mask_poly(self, pts):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).polygon(self._p(pts), fill=255)
        return m

    def mask_rrect(self, box, r):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([v * self.k for v in box], radius=r * self.k, fill=255)
        return m

    def mask_rect(self, box):
        m = Image.new("L", self.im.size, 0)
        ImageDraw.Draw(m).rectangle([v * self.k for v in box], fill=255)
        return m

    def gmask(self, mask, c0, c1, box):
        """maskの形に、boxの高さで上から下へ c0→c1 の濃淡を塗る。"""
        k = self.k
        x0, y0, x1, y1 = [int(v * k) for v in box]
        lay = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        lay.paste(_vgrad(x1 - x0, y1 - y0, c0, c1), (x0, y0))
        lay.putalpha(ImageChops.multiply(lay.getchannel("A"), mask))
        self.im.alpha_composite(lay)

    def gpoly(self, pts, c0, c1):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        self.gmask(self.mask_poly(pts), c0, c1, (min(xs), min(ys), max(xs), max(ys) + 1))

    def tint(self, mask, rgba):
        lay = Image.new("RGBA", self.im.size, tuple(rgba[:3]) + (0,))
        lay.putalpha(mask.point(lambda x: int(x * rgba[3] / 255.0)))
        self.im.alpha_composite(lay)

    def shadow(self, pts, alpha, blur):
        lay = Image.new("RGBA", self.im.size, (0, 0, 0, 0))
        ImageDraw.Draw(lay).polygon(self._p(pts), fill=(0, 0, 0, alpha))
        self.im.alpha_composite(lay.filter(ImageFilter.GaussianBlur(blur * self.k)))

    def done(self):
        return _premul_down(self.im, (self.W, self.H))


def _skin_dict(back, front, clip, box, acc, badge_bg, nobadge=False):
    return dict(mask=_union_mask(back, front), back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3,
                accent=acc, badge=(acc, badge_bg), box=box, nobadge=nobadge)


# ---------------- 宝箱 ----------------
def _chest_colors(v):
    T = {n: hex_rgb(v[n]) for n in ("p0", "p1", "b0", "b1", "bd", "inner", "side")}
    T["wood"] = bool(v.get("wood"))
    return T


def _skin_chest(W, H, ref, v, seed, fill, kind, opt=None):
    T = _chest_colors(v)
    acc = hex_rgb(v["accent"])
    if kind == "panel":
        B = _Cv(W, H)
        mg, t = 3, max(5, int(ref * 0.10))
        rad = 8
        B.gmask(B.mask_rrect((mg, mg, W - mg, H - mg), rad), T["p0"], T["p1"], (mg, mg, W - mg, H - mg))
        ib = (mg + t, mg + t, W - mg - t, H - mg - t)
        B.gmask(B.mask_rrect(ib, 4), _l3(T["inner"], (255, 255, 255), 0.08), _l3(T["inner"], (255, 255, 255), 0.22), ib)
        B.rrect(ib, 4, outline=_l3(T["inner"], (0, 0, 0), 0.5) + (255,), width=2)
        if T["wood"]:
            for kk in (1, 2):
                yy = ib[1] + (ib[3] - ib[1]) * kk / 3.0
                B.line([(ib[0], yy), (ib[2], yy)], _l3(T["inner"], (0, 0, 0), 0.4) + (160,), 1)
        hw = max(8, int(t * 1.1))
        for fx in (0.0, 0.31, 0.69, 1.0):
            x = mg + (W - 2 * mg) * fx
            x0 = min(max(x - hw / 2.0, mg), W - mg - hw)
            for y0 in (mg, H - mg - t):
                B.rect((x0, y0, x0 + hw, y0 + t), T["b1"] + (255,), T["bd"] + (255,), 1)
                B.ellipse((x0 + hw / 2.0 - 1.5, y0 + t / 2.0 - 1.5, x0 + hw / 2.0 + 1.5, y0 + t / 2.0 + 1.5),
                          _l3(T["bd"], (255, 255, 255), 0.3) + (255,))
        for fy in (0.0, 1.0):
            y = mg + (H - 2 * mg) * fy
            y0 = min(max(y - hw / 2.0, mg), H - mg - hw)
            for x0 in (mg, W - mg - t):
                B.rect((x0, y0, x0 + t, y0 + hw), T["b1"] + (255,), T["bd"] + (255,), 1)
        back = B.done()
        d = _skin_dict(back, None, None, None, acc, T["inner"])
        d["mask"] = _thr(back.getchannel("A"))
        return d
    # 閉じた状態: 蓋は奥の辺で箱につながり、手前だけが少し持ち上がる。横から少し見た立体
    mg = 5
    dx, dy = int(W * 0.12), int(H * 0.05)
    fx0, fx1 = mg, W - mg - dx
    fy1 = H - mg
    fy0 = mg + dy // 2 + 1
    fh = fy1 - fy0
    hl = int(fh * 0.34)
    g = max(10, int(fh * 0.14))
    yp = fy0
    yl = yp + hl
    ys = yl + g
    B, F = _Cv(W, H), _Cv(W, H)
    # 隙間の奥(前面と側面)
    B.rect((fx0 + 2, yl - 2, fx1 - 2, ys + 2), T["inner"] + (255,))
    B.poly([(fx1, yl), (fx1 + dx, yl - dy), (fx1 + dx, ys - dy), (fx1, ys)], _l3(T["inner"], (0, 0, 0), 0.4) + (255,))
    clip = _thr(B.mask_rect((fx0 + 2, yl, fx1 - 2, ys)).resize((W, H), LANCZOS))
    F.rect((fx0 + 2, yl, fx1 - 2, yl + 3), (0, 0, 0, 120))
    # 胴: 側面 → 前面
    F.gpoly([(fx1, ys), (fx1 + dx, ys - dy), (fx1 + dx, fy1 - dy), (fx1, fy1)],
            _l3(T["side"], (255, 255, 255), 0.1), _l3(T["side"], (0, 0, 0), 0.25))
    bodyf = F.mask_rrect((fx0, ys, fx1, fy1), 5)
    F.gmask(bodyf, T["p0"], T["p1"], (fx0, ys, fx1, fy1))
    bands = [(0.0, 0.07), (0.27, 0.34), (0.66, 0.73), (0.93, 1.0)]
    if T["wood"]:
        for kk in (1, 2, 3):
            yy = ys + (fy1 - ys) * kk / 4.0
            F.line([(fx0, yy), (fx1, yy)], _l3(T["p1"], (0, 0, 0), 0.45) + (200,), 1)
            F.line([(fx1, yy), (fx1 + dx, yy - dy)], _l3(T["side"], (0, 0, 0), 0.45) + (200,), 1)
        rnd = random.Random(3)
        for _ in range(26):
            xx, yy = rnd.uniform(fx0, fx1), rnd.uniform(ys, max(ys + 1, fy1 - 6))
            F.line([(xx, yy), (xx + rnd.uniform(8, 26), yy + rnd.uniform(-0.6, 0.6))],
                   _l3(T["p1"], (0, 0, 0), 0.35) + (90,), 1)

    def panel_col(u):
        vv = math.sin(math.pi * u) ** 0.7
        return _l3(T["p1"], T["p0"], min(1, 0.15 + 0.85 * vv))

    def band_col(u):
        sn = math.sin(math.pi * u)
        return _l3(T["b1"], T["b0"], min(1, 0.2 + 0.9 * sn)) if u < 0.55 else _l3(T["bd"], T["b1"], 0.6)

    def ybase(u):
        return yl + g * u - u * dy

    N = 40
    for kk in range(N, -1, -1):          # 蓋の面(奥→手前)
        u = kk / float(N)
        yc = ybase(u) - hl * math.sin(math.pi * u)
        yb_ = min(ybase(u), yl)
        if yc >= yb_:
            continue
        F.poly([(fx0 + u * dx, yc), (fx1 + u * dx, yc), (fx1 + u * dx, yb_), (fx0 + u * dx, yb_)],
               panel_col(u) + (255,))

    def Y(u):
        return min(yl, ybase(u) - hl * math.sin(math.pi * u))
    for a, b in bands:                    # 金具のリボン(蓋の頂上までの手前側だけが見える)
        xa, xb = fx0 + (fx1 - fx0) * a, fx0 + (fx1 - fx0) * b
        M = 24
        for kk in range(M, 0, -1):
            u0, u1 = (kk - 1) / float(N), kk / float(N)
            F.poly([(xa + u0 * dx, Y(u0)), (xb + u0 * dx, Y(u0)), (xb + u1 * dx, Y(u1)), (xa + u1 * dx, Y(u1))],
                   band_col((u0 + u1) / 2) + (255,))
    pts = [(fx1 + u * dx, ybase(u) - hl * math.sin(math.pi * u)) for u in [kk / 40.0 for kk in range(41)]]
    F.poly(pts + [(fx1 + dx, ys - dy), (fx1, yl)], T["side"] + (255,))     # 蓋の右側面(半円)
    F.line(pts, T["b1"] + (255,), 3.0)
    F.line([(fx1, yl), (fx1 + dx, ys - dy)], T["bd"] + (255,), 2)
    for a, b in bands:                    # 胴の帯
        x0, x1 = fx0 + (fx1 - fx0) * a, fx0 + (fx1 - fx0) * b
        F.gmask(ImageChops.multiply(F.mask_rect((x0, ys, x1, fy1)), bodyf), T["b0"], T["b1"], (x0, ys, x1, fy1))
    F.rect((fx0, yl - 3, fx1, yl), T["bd"] + (255,))
    F.rect((fx0, ys, fx1, ys + 3), T["b1"] + (255,))
    for yy in (ys, fy1):
        F.line([(fx1, yy), (fx1 + dx, yy - dy)], T["bd"] + (255,), 2)
    F.line([(fx1 + dx, ys - dy), (fx1 + dx, fy1 - dy)], T["b1"] + (255,), 3)
    for a, b in bands:                    # 鋲
        xc = fx0 + (fx1 - fx0) * (a + b) / 2
        for yy in (ys + 8, fy1 - 8, yp + hl * 0.5):
            F.ellipse((xc - 1.6, yy - 1.6, xc + 1.6, yy + 1.6), _l3(T["bd"], (255, 255, 255), 0.3) + (255,))
    cx = (fx0 + fx1) / 2.0
    ly = ys + 5
    F.rrect((cx - 7, ly, cx + 7, ly + 17), 3, fill=(236, 236, 230, 255), outline=(130, 130, 140, 255))
    F.ellipse((cx - 2.5, ly + 4, cx + 2.5, ly + 9), (60, 40, 30, 255))
    F.poly([(cx - 1.5, ly + 8), (cx + 1.5, ly + 8), (cx + 2.5, ly + 14), (cx - 2.5, ly + 14)], (60, 40, 30, 255))
    F.rrect((fx0, ys, fx1, fy1), 5, outline=T["bd"] + (255,), width=1)
    if not T["wood"]:                     # 金属のつや
        w = fx1 - fx0
        for poly_, al in (([(fx0 + w * .10, fy1), (fx0 + w * .24, fy1), (fx0 + w * .52, ys), (fx0 + w * .38, ys)], 38),
                          ([(fx0 + w * .28, fy1), (fx0 + w * .32, fy1), (fx0 + w * .60, ys), (fx0 + w * .56, ys)], 19)):
            F.tint(ImageChops.multiply(F.mask_poly(poly_), bodyf), (255, 255, 255, al))
    back, front = B.done(), F.done()
    box = (fx0 + 4, yp + 4, fx1 - 4, fy1 - 4)
    return _skin_dict(back, front, clip, box, acc, T["inner"])


# ---------------- 段ボール箱 ----------------
# 閉じた状態で開いている右・下の蓋の角度: (外側の辺の両端が、箱に接する辺からずれる量。出幅を1とした割合。+は下/右)
CARTON_RB = {"R": (1.5, 0.9, 1.6), "B": (1.5, 0.9, 1.6)}
KR_OL = (96, 58, 28)      # 段ボールの輪郭線(参考画像の濃い茶)


def _carton_p(ref):
    return max(10, int(ref * 0.22)) + 10


def _carton_walls(B, ox0, oy0, ox1, oy1, wl, oblique=False):
    """開口の内側: 壁(台形)と底。上の壁がいちばん暗く、手前の壁がいちばん明るい。
    oblique=True は少し斜めから見た形: 奥の2枚(上・左)の内側だけが見え、手前の2枚(右・下)は底の一部を隠す。"""
    if oblique:
        fl = (ox0 + wl, oy0 + wl, ox1, oy1)
        polys = {"T": [(ox0, oy0), (ox1, oy0), (ox1, fl[1]), (fl[0], fl[1])],
                 "L": [(ox0, oy0), (fl[0], fl[1]), (fl[0], oy1), (ox0, oy1)]}
    else:
        fl = (ox0 + wl, oy0 + wl, ox1 - wl, oy1 - wl)
        polys = {"T": [(ox0, oy0), (ox1, oy0), (fl[2], fl[1]), (fl[0], fl[1])],
                 "L": [(ox0, oy0), (fl[0], fl[1]), (fl[0], fl[3]), (ox0, oy1)],
                 "R": [(ox1, oy0), (ox1, oy1), (fl[2], fl[3]), (fl[2], fl[1])],
                 "B": [(ox0, oy1), (fl[0], fl[3]), (fl[2], fl[3]), (ox1, oy1)]}
    cols = {"T": (150, 104, 58), "L": (166, 118, 68), "R": (160, 112, 64), "B": (190, 142, 88)}
    for k_, pl in polys.items():
        B.poly(pl, cols[k_] + (255,), KR_OL + (255,), 1)
    # 底: 日陰の濃さの一色。参考画像のように中央で上下に分かれ、継ぎ目の真ん中に小さな留め具がある
    FLOOR = (146, 102, 58, 255)
    h_ = fl[3] - fl[1]
    g_ = max(1.5, min(h_ * 0.03, 5.0))
    ym = (fl[1] + fl[3]) / 2.0
    B.rect(fl, (120, 84, 48, 255), KR_OL + (255,), 1)
    B.rect((fl[0], fl[1], fl[2], ym - g_), FLOOR, KR_OL + (255,), 1)
    B.rect((fl[0], ym + g_, fl[2], fl[3]), FLOOR, KR_OL + (255,), 1)
    cx_, tw_ = (fl[0] + fl[2]) / 2.0, max(5.0, (fl[2] - fl[0]) * 0.10)
    B.rect((cx_ - tw_ / 2, ym - g_, cx_ + tw_ / 2, ym + g_), FLOOR, KR_OL + (255,), 1)
    return fl


def _skin_carton(W, H, ref, v, seed, fill, kind, opt=None):
    acc = hex_rgb(v["accent"])
    if kind == "panel":
        # 参考: 4枚の蓋が外へ倒れ、内側の壁が台形に見える。蓋は先端がやや広がる
        B = _Cv(W, H)
        p = _carton_p(ref)
        mg, lip = max(5, int(p * 0.58)), max(4, int(p * 0.42))
        X0, Y0, X1, Y1 = mg, mg, W - mg, H - mg
        fa = max(2.0, mg * 0.50)             # 外側の辺は、箱に接する辺より短い(先が細い台形)
        # 光は左上から。上・左の蓋は明るく、右・下の蓋は直接は当たらず暗い
        flaps = [("L", [(X0, Y0), (X0, Y1), (2, Y1 - fa), (2, Y0 + fa)], (238, 198, 140)),
                 ("R", [(X1, Y0), (X1, Y1), (W - 2, Y1 - fa), (W - 2, Y0 + fa)], (178, 130, 80)),
                 ("T", [(X0, Y0), (X1, Y0), (X1 - fa, 2), (X0 + fa, 2)], (246, 208, 152)),
                 ("B", [(X0, Y1), (X1, Y1), (X1 - fa, H - 2), (X0 + fa, H - 2)], (166, 120, 72))]
        for nm, pl, col in flaps:
            B.poly(pl, col + (255,), KR_OL + (255,), 1)
            (xa, ya), (xb, yb) = pl[3], pl[2]
            if nm in ("R", "B"):
                continue
            if nm in ("T", "B"):
                B.line([(xa + 2, ya + (2 if nm == "T" else -2)), (xb - 2, yb + (2 if nm == "T" else -2))], (255, 236, 196, 150), 1)
            else:
                B.line([(xa + (2 if nm == "L" else -2), ya + 2), (xb + (2 if nm == "L" else -2), yb - 2)], (255, 236, 196, 150), 1)
        _carton_walls(B, X0, Y0, X1, Y1, lip)
        back = B.done()
        d = _skin_dict(back, None, None, None, acc, (128, 90, 50))
        d["mask"] = _thr(back.getchannel("A"))
        return d
    n = 2
    if opt:
        n = max(0, min(4, int(opt.get("carton_flaps", 2))))
    dx, dy, mg = int(W * 0.09), int(H * 0.09), 7
    ex_r, ex_b = CARTON_RB["R"][2], CARTON_RB["B"][2]      # 開いた蓋の出幅(面の奥行きを1とした割合)
    X0, Y0 = mg, mg                                        # 上・左の開いた蓋の出幅は同じ(細い)
    X1, Y1 = W - mg - int(dx * max(1.0, ex_r)), H - mg - int(dy * max(1.0, ex_b))
    wall = 0                              # 閉じた状態では、箱の縁(開口の枠)は描かない
    ox0, oy0, ox1, oy1 = X0 + wall, Y0 + wall, X1 - wall, Y1 - wall
    horiz = (ox1 - ox0) >= (oy1 - oy0)
    Sd = min(ox1 - ox0, oy1 - oy0)
    fd = Sd / 2.0 + 6
    order = ["L", "T", "R", "B"]
    closed = order[:n]
    if n == 3:
        closed = ["L", "T", "R"]
    B, F = _Cv(W, H), _Cv(W, H)
    # 右と下の壁(斜めから見えている外側の面)
    B.poly([(X1, Y0), (X1 + dx, Y0 + dy), (X1 + dx, Y1 + dy), (X1, Y1)], (140, 98, 56, 255), KR_OL + (255,), 1)
    B.poly([(X0, Y1), (X1, Y1), (X1 + dx, Y1 + dy), (X0 + dx, Y1 + dy)], (132, 92, 52, 255), KR_OL + (255,), 1)
    # 開いている蓋は、外側の辺が箱に接する辺より短い台形。光は左上から: 上・左は明るく、右・下は暗い
    ofa = max(5, int(mg * 1.1))
    wl_ = X0 - 1                         # 左の蓋の出幅
    k2_, sh_ = dx * 0.30, dx * 0.40
    outer = {"T": ([(X0, Y0), (X1, Y0), (X1 - ofa, 1), (X0 + ofa, 1)], (246, 208, 152)),
             # 左右の蓋は、指示画像の角度に合わせる: 外へ向かって下がり、上の辺はやや急、下の辺はやや緩い
             "L": ([(X0, Y0), (X0, Y1), (1, min(H - 1, Y1 + wl_ * 0.86)), (1, Y0 + wl_ * 1.1)], (238, 198, 140)),
             "R": ([(X1, Y0), (X1, Y1), (X1 + dx * ex_r, min(H - 1, Y1 + dx * CARTON_RB["R"][1])),
                    (X1 + dx * ex_r, max(1, Y0 + dx * CARTON_RB["R"][0]))], (190, 142, 88)),
             "B": ([(X0, Y1), (X1, Y1), (min(W - 1, X1 + dy * CARTON_RB["B"][1]), Y1 + dy * ex_b),
                    (max(1, X0 + dy * CARTON_RB["B"][0]), Y1 + dy * ex_b)], (176, 130, 80))}
    for s_ in order:
        if s_ not in closed:
            B.poly(outer[s_][0], outer[s_][1] + (255,), KR_OL + (255,), 1)
    B.rrect((X0, Y0, X1, Y1), 2, fill=KR + (255,), outline=KR_OL + (255,), width=1)
    wl = max(5, int(Sd * 0.13))
    fl = _carton_walls(B, ox0, oy0, ox1, oy1, wl, oblique=True)
    clip = _thr(B.mask_rect((ox0, oy0, ox1, oy1)).resize((W, H), LANCZOS))
    F.rect((ox0, oy0, ox1, oy0 + 3), (0, 0, 0, 70))
    F.rect((ox0, oy0, ox0 + 3, oy1), (0, 0, 0, 50))
    half = n in (1, 2, 3)                 # 1〜3枚のとき、左右の蓋は半分の大きさ(内側が見える)
    fw = fd * 0.85 if half else fd
    boxes = {"L": (X0, Y0, X0 + fw, Y1), "R": (X1 - fw, Y0, X1, Y1), "T": (X0, Y0, X1, Y0 + fd), "B": (X0, Y1 - fd, X1, Y1)}
    minor = ("L", "R") if horiz else ("T", "B")

    def flap(nm):
        x0, y0, x1, y1 = boxes[nm]
        # 影は、左上からの光で上・左の蓋の内側(右・下)にだけ落とす。右と下の側面には落とさない
        if nm == "T":
            F.shadow([(x0 + 3, y1), (x1 - 4, y1), (x1 - 4, y1 + 3), (x0 + 3, y1 + 3)], 80, 2)
        elif nm == "L":
            F.shadow([(x1, y0 + 3), (x1 + 3, y0 + 3), (x1 + 3, y1 - 4), (x1, y1 - 4)], 80, 2)
        col = (196, 152, 98) if nm in minor else (214, 170, 114)
        F.rect((x0, y0, x1, y1), col + (255,), KR_OL + (255,), 1)
        if nm == "T" and (x1 - x0) > 60 and (y1 - y0) > 22:      # 送り状のシール
            sx, sy = x0 + (x1 - x0) * 0.12, y0 + (y1 - y0) * 0.22
            sw, sh = min(34, (x1 - x0) * 0.2), min(16, (y1 - y0) * 0.38)
            F.rrect((sx, sy, sx + sw, sy + sh), 2, fill=(250, 248, 240, 255), outline=KR_OL + (255,), width=1)
            for kk in (0.3, 0.62):
                F.line([(sx + 3, sy + sh * kk), (sx + sw - 3, sy + sh * kk)], (90, 70, 50, 255), 1)
    for nm in closed:
        if nm in minor:
            flap(nm)
    for nm in closed:
        if nm not in minor:
            flap(nm)
    if n == 4:
        if horiz:
            F.rect((X0 - 2, (Y0 + Y1) / 2 - 4, X1 + 2, (Y0 + Y1) / 2 + 4), (236, 214, 150, 235), (190, 160, 90, 255), 1)
        else:
            F.rect(((X0 + X1) / 2 - 4, Y0 - 2, (X0 + X1) / 2 + 4, Y1 + 2), (236, 214, 150, 235), (190, 160, 90, 255), 1)
    F.rrect((X0, Y0, X1, Y1), 2, outline=KR_OL + (255,), width=1)
    back, front = B.done(), F.done()
    # アイコンは底(奥の壁の分だけ右下へずれる)に並ぶので、右と下は手前の壁に少し隠れる
    return _skin_dict(back, front, clip, (fl[0] + 2, fl[1] + 2, fl[2] + wl * 0.8, fl[3] + wl * 0.8), acc, (128, 90, 50))


# ---------------- 紙袋 ----------------
def _pb_wave(xa, xb, y, amp, ph=0.0):
    per = max(5, int((xb - xa) / 14.0))
    n = per * 4
    return [(xa + (xb - xa) * i / n, y + amp * math.sin(2 * math.pi * per * i / n + ph)) for i in range(n + 1)]


def _pb_cols(v):
    d = dict(pk=PK, pk_l=PK_L, pk_d=PK_D, in0=(146, 104, 60), in1=(178, 134, 84), fr0=(232, 196, 146), fr1=(204, 158, 102))
    for k_ in list(d):
        try:
            if v and v.get(k_):
                d[k_] = hex_rgb(v[k_])
        except Exception:
            pass
    return d


def _pbag_mouth_layers(W, H, x0, x1, yt, yf, yb, dep, amp, crease, c=None):
    c = c or _pb_cols(None)
    PK, PK_D, PK_L = c["pk"], c["pk_d"], c["pk_l"]
    B, F = _Cv(W, H), _Cv(W, H)
    wtop = _pb_wave(x0, x1, yt + amp, amp)
    ym = (yt + yf) / 2.0
    B.gpoly(wtop + [(x1, yb), (x0, yb)], PK_L, PK)                      # 外形(縁そのものが波状に切れている)
    TL, TR = (x0, yt + amp), (x1, yt + amp)
    BL, BR = (x0 + 0.8, yf), (x1 - 0.8, yf)
    AL, AR = (x0 + dep, ym), (x1 - dep, ym)
    hexa = wtop + [AR, BR, BL, AL]
    mouth = B.mask_poly(hexa)
    B.gmask(mouth, c["in0"], c["in1"], (x0, yt, x1, yf))
    for sgn, TC, A, Bp in ((1, TL, AL, BL), (-1, TR, AR, BR)):         # 側面のマチ(くの字)
        B.poly([TC, A, Bp, (TC[0], Bp[1])], PK_D + (110,))
        B.poly([A, Bp, (Bp[0] + sgn * dep * 0.28, Bp[1])], PK_D + (150,))
        B.line([TC, A, Bp], PK_D + (255,), 2)
        B.line([A, (Bp[0] + sgn * dep * 0.28, Bp[1])], PK_D + (255,), 1)
    wf = _pb_wave(x0, x1, yf, amp, math.pi)
    F.gpoly(wf + [(x1, yb), (x0, yb)], c["fr0"], c["fr1"])   # 手前の壁
    edge = _l3(PK_D, (255, 240, 210), 0.25) + (200,)
    F.line(wf, edge, 1)
    F.line(wtop, edge, 1)
    for xx in (x0, x1):
        F.line([(xx, yt + amp), (xx, yb)], PK_D + (255,), 2)
    F.line([(x0, yb), (x1, yb)], PK_D + (255,), 2)
    if crease:
        F.line([(x0, yb - 10), (x1, yb - 10)], PK_D + (110,), 1)
    return B, F, mouth


def _skin_pbag(W, H, ref, v, seed, fill, kind, opt=None):
    acc = hex_rgb(v["accent"])
    c = _pb_cols(v)
    PK, PK_D, PK_L = c["pk"], c["pk_d"], c["pk_l"]
    amp = max(1.6, min(3.0, ref * 0.012))
    if kind == "panel":
        x0, x1 = ref * 0.05, W - ref * 0.05
        yt, yb = ref * 0.03, H - ref * 0.04
        yf = yb - ref * 0.12
        B, F, mouth = _pbag_mouth_layers(W, H, x0, x1, yt, yf, yb, ref * 0.09, amp, False, c)
        back, front = B.done(), F.done()
        d = _skin_dict(back, front, None, None, acc, c['in1'])
        d["mask"] = _thr(ImageChops.lighter(back.getchannel("A"), front.getchannel("A")))
        return d
    visible = True
    if opt is not None:
        visible = bool(opt.get("pbag_visible", True))
    if visible:
        x0, x1 = W * 0.10, W * 0.90
        yt, yb = H * 0.05, H - 5
        yf = yt + (yb - yt) * 0.51
        B, F, mouth = _pbag_mouth_layers(W, H, x0, x1, yt, yf, yb, W * 0.085, amp, True, c)
        back, front = B.done(), F.done()
        clip = _thr(mouth.resize((W, H), LANCZOS))
        # アイコンは袋の下まで続く大きな範囲に並べ、口(clip)からは一部だけが見える
        return _skin_dict(back, front, clip, (x0 + W * 0.08, yt + 4, x1 - W * 0.08, yb - 10), acc, c['in1'])
    # 口を折り返して閉じた、中の見えない袋
    B, F = _Cv(W, H), _Cv(W, H)
    x0, x1 = W * 0.12, W * 0.88
    yb, yt = H - 5, H * 0.24
    B.gpoly([(x0 + 3, yt), (x1 - 3, yt), (x1 + 2, yb), (x0 - 2, yb)], PK_L, PK)
    B.poly([(x1 - 3, yt), (x1 + 2, yb), (x1 - W * 0.12, yb - 4), (x1 - W * 0.10, yt + 6)], PK_D + (90,))
    B.line([(x0 + W * 0.10, yt + 6), (x0 + W * 0.12, yb - 4)], PK_D + (110,), 1)
    B.line([(x0 - 1, yb - 10), (x1 + 1, yb - 10)], PK_D + (120,), 1)
    f1 = [(x0 + 3, yt + 4), (x1 - 3, yt + 4), (x1 - 1, H * 0.10), (x0 + 1, H * 0.10)]
    B.gpoly(f1, c["fr0"], c["fr1"])
    B.line([(x0 + 3, yt + 4), (x1 - 3, yt + 4)], PK_D + (255,), 2)
    B.line([(x0 + 2, H * 0.17), (x1 - 2, H * 0.17)], PK_D + (150,), 1)
    B.line([(x0 + 1, H * 0.10), (x1 - 1, H * 0.10)], PK_D + (255,), 1)
    B.line([(x0 + 3, yt + 4), (x0 + 1, H * 0.10)], PK_D + (255,), 1)
    B.line([(x1 - 3, yt + 4), (x1 - 1, H * 0.10)], PK_D + (255,), 1)
    B.line([(x0, yt), (x0 - 2, yb)], PK_D + (255,), 1)
    B.line([(x1, yt), (x1 + 2, yb)], PK_D + (255,), 1)
    B.line([(x0 - 2, yb), (x1 + 2, yb)], PK_D + (255,), 1)
    back = B.done()
    none = Image.new("L", (W, H), 0)
    return _skin_dict(back, None, none, (x0 + 4, H * 0.30, x1 - 4, yb - 6), acc, c['in1'], nobadge=True)


# ---------------- 布袋(巾着。口の周りが波打つフリルで、ひもは布に通した破線) ----------------
def _rr_pn(x0, y0, x1, y1, r, step=1.5):
    """角丸四角の外周の点と外向きの法線: [(x, y, nx, ny), ...]"""
    r = max(1.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    pts = []

    def arc(cx, cy, a0, a1):
        n = max(4, int(r * abs(a1 - a0) / step))
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), math.cos(a), math.sin(a)))

    def line(ax, ay, bx, by, nx, ny):
        n = max(1, int(math.hypot(bx - ax, by - ay) / step))
        for i in range(1, n):
            t = i / float(n)
            pts.append((ax + (bx - ax) * t, ay + (by - ay) * t, nx, ny))
    arc(x1 - r, y0 + r, -math.pi / 2, 0)
    line(x1, y0 + r, x1, y1 - r, 1, 0)
    arc(x1 - r, y1 - r, 0, math.pi / 2)
    line(x1 - r, y1, x0 + r, y1, 0, 1)
    arc(x0 + r, y1 - r, math.pi / 2, math.pi)
    line(x0, y1 - r, x0, y0 + r, -1, 0)
    arc(x0 + r, y0 + r, math.pi, 1.5 * math.pi)
    line(x0 + r, y0, x1 - r, y0, 0, -1)
    return pts


def _skin_bag(W, H, ref, v, seed, fill, kind, opt=None):
    k = _K
    cloth, cord = hex_rgb(v["cloth"]), hex_rgb(v["rope"])
    lining = hex_rgb(v["lining"]) if v.get("lining") else shade(cloth, 0.30)
    m, gb, wall, rt = _bag_dims(ref)
    Wd, Hd = W * k, H * k
    sil = Image.new("L", (Wd, Hd), 0)
    rad = int(min(min(Wd, Hd) * 0.40, ref * k * 0.55))
    ImageDraw.Draw(sil).rounded_rectangle((0, 0, Wd - 1, Hd - 1), radius=rad, fill=255)
    RO = (m, m, W - m, H - m - wall)
    ro = min(min(RO[2] - RO[0], RO[3] - RO[1]) * 0.46, ref * 0.5)
    # 本体(布の織り目+丸みの陰影+ひだ)
    canvas = _cloth(W, H, cloth, seed).resize((Wd, Hd), BICUBIC)
    gsh = Image.linear_gradient("L").resize((Wd, Hd), BICUBIC).point(lambda x: int(max(0, x - 110) * 0.8))
    sh = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 255))
    sh.putalpha(gsh)
    canvas = Image.alpha_composite(canvas, sh)
    ov = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    for i in range(1, 12):
        fx = RO[0] + (RO[2] - RO[0]) * i / 12.0
        xb = fx + (fx - W / 2.0) * 0.10
        od.line([(fx * k, (RO[3] - 4) * k), (xb * k, (H - 1) * k)], fill=shade(cloth, 0.62) + (110,), width=int(1.6 * k))
        od.line([((fx + 2) * k, (RO[3] - 4) * k), ((xb + 2) * k, (H - 1) * k)], fill=shade(cloth, 1.25) + (90,), width=k)
    canvas = Image.alpha_composite(canvas, ov)
    # フリル(口のまわりの波打つ布)
    base = _rr_pn(*RO, ro)
    Lb = len(base)
    lob = max(10, int(Lb / (gb * 1.55)))
    outer = [(x + nx * gb * 0.16 * math.sin(2 * math.pi * lob * i / Lb), y + ny * gb * 0.16 * math.sin(2 * math.pi * lob * i / Lb))
             for i, (x, y, nx, ny) in enumerate(base)]
    opoly = [(x * k, y * k) for x, y in outer]
    op = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(op).polygon(opoly, fill=255)
    shd = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    ImageDraw.Draw(shd).polygon([(x, y + 2.2 * k) for x, y in opoly], fill=shade(cloth, 0.35) + (120,))
    canvas = Image.alpha_composite(canvas, shd.filter(ImageFilter.GaussianBlur(2 * k)))
    band_tex = _cloth(W, H, shade(cloth, 1.12), seed + 2).resize((Wd, Hd), BICUBIC)
    canvas.paste(band_tex, (0, 0), op)
    gl = Image.linear_gradient("L").resize((Wd, Hd), BICUBIC)
    hl_ = Image.new("RGBA", (Wd, Hd), (255, 250, 235, 255))
    hl_.putalpha(ImageChops.multiply(gl.point(lambda x: int(max(0, 150 - x) * 0.45)), op))
    canvas = Image.alpha_composite(canvas, hl_)
    ov = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    ip = _rr_pn(RO[0] + gb, RO[1] + gb, RO[2] - gb, RO[3] - gb, max(3, ro - gb))
    nn = min(len(ip), Lb)
    for i in range(0, nn, 7):                  # 口へ向かうひだ
        xa, ya = ip[int(i * len(ip) / nn)][:2]
        xb_, yb_ = outer[i]
        dark = (i // 7) % 2
        od.line([(xa * k, ya * k), (xb_ * k, yb_ * k)],
                fill=(shade(cloth, 0.62) + (80,)) if dark else (shade(cloth, 1.3) + (110,)), width=k)
    od.line(opoly + [opoly[0]], fill=shade(cloth, 0.45) + (255,), width=int(1.2 * k))
    canvas = Image.alpha_composite(canvas, ov)
    # 開口(濃い裏地)
    omask = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(omask).polygon([(x * k, y * k) for x, y, _, _ in ip], fill=255)
    lin = _cloth(W, H, lining, seed + 4).resize((Wd, Hd), BICUBIC)
    canvas.paste(lin, (0, 0), omask)
    vg = Image.linear_gradient("L").resize((Wd, Hd), BICUBIC).point(lambda x: int(max(0, 120 - x * 0.9)))
    vl = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 255))
    vl.putalpha(ImageChops.multiply(vg, omask))
    canvas = Image.alpha_composite(canvas, vl)
    edge = ImageChops.invert(omask.filter(ImageFilter.GaussianBlur(3 * k))).point(lambda x: int(x * 0.5))
    el = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 255))
    el.putalpha(ImageChops.multiply(edge, omask))
    canvas = Image.alpha_composite(canvas, el)
    ImageDraw.Draw(canvas).line([(x * k, y * k) for x, y, _, _ in ip + [ip[0]]], fill=shade(cloth, 0.5) + (255,), width=k)
    ol = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(ol).rounded_rectangle((0, 0, Wd - 1, Hd - 1), radius=rad, outline=255, width=int(2.0 * k))
    dark_edge = Image.new("RGBA", (Wd, Hd), shade(cloth, 0.45) + (140,))
    canvas.paste(dark_edge, (0, 0), ol)
    canvas.putalpha(sil)
    back = _premul_down(canvas, (W, H))
    clip = _erode(_thr(omask.resize((W, H), LANCZOS)), 5)
    # 前面: ひも(口を一周する破線)と、結び目・2本の房
    F = _Cv(W, H)
    cp = _rr_pn(RO[0] + gb * 0.55, RO[1] + gb * 0.55, RO[2] - gb * 0.55, RO[3] - gb * 0.55, max(3, ro - gb * 0.55), step=1.2)
    w0 = max(2.4, rt * 1.05)
    per, vis = w0 * 9.0, w0 * 6.0
    runs, cur, cum = [], [], 0.0
    for i in range(len(cp)):
        if i:
            cum += math.hypot(cp[i][0] - cp[i - 1][0], cp[i][1] - cp[i - 1][1])
        if (cum % per) < vis:
            cur.append(i)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    for run in runs:
        pts = [(cp[i][0], cp[i][1]) for i in run]
        if len(pts) < 2:
            continue
        F.line([(x, y + 1.4) for x, y in pts], (0, 0, 0, 80), w0 + 1.6)
        F.line(pts, cord + (255,), w0)
        F.line([(x - 0.5, y - 0.7) for x, y in pts], _l3(cord, (255, 255, 255), 0.3) + (150,), 1)
    kx, ky = RO[0] + (RO[2] - RO[0]) * 0.70, RO[3] - gb * 0.45
    for ex, ey, cx_ in ((-0.07, 0.115, -0.02), (0.05, 0.13, 0.04)):
        pts = []
        for kk in range(21):
            t = kk / 20.0
            pts.append((kx + ref * (cx_ * t + ex * t * t), ky + ref * ey * t * (0.7 + 0.3 * t)))
        F.line(pts, (0, 0, 0, 70), w0 + 1.4)
        F.line(pts, cord + (255,), w0)
        px, py = pts[-1]
        for kk in range(-3, 4):
            F.line([(px, py), (px + kk * 1.4, py + 7)], cord + (255,), 1.6)
        F.ellipse((px - 2.6, py - 2.6, px + 2.6, py + 2.6), _l3(cord, (255, 255, 255), 0.1) + (255,),
                  _l3(cord, (0, 0, 0), 0.4) + (255,), 1)
    F.ellipse((kx - w0 * 1.2, ky - w0, kx + w0 * 1.2, ky + w0), _l3(cord, (255, 255, 255), 0.05) + (255,),
              _l3(cord, (0, 0, 0), 0.45) + (255,), 1)
    front = F.done()
    mask = _thr(sil.resize((W, H), LANCZOS))
    acc = hex_rgb(v["accent"])
    ipx = [q[0] for q in ip]
    box = (min(ipx) + 4, RO[1] + gb + 4, max(ipx) - 4, H - m - 8)      # 口から本体の下まで広い範囲に並べ、口からは一部だけが見える
    return dict(mask=mask, back=back, fx=None, front=front, clip=clip, ring=None, ring_k=3, accent=acc,
                badge=(acc, shade(cloth, 0.4)), box=box)


_SKIN_BUILDERS = {"simple": _skin_simple, "line": _skin_line, "wood": _skin_wood,
                  "tin": _skin_tin, "ice": _skin_ice, "bag": _skin_bag,
                  "chest": _skin_chest, "carton": _skin_carton, "pbag": _skin_pbag}
_OPT_SKINS = ("carton", "pbag")      # 閉じた状態に、スキン別の設定(蓋の枚数・口の見え方)が効く
_SKIN_CACHE = {}

# ---- 利用者が追加する画像スキン(skinsフォルダの中の画像だけを読む。コードは実行しない) ----
SKINS_DIR = os.path.join(DATA_DIR, "skins")
USER_SKINS = {}          # キー("user:フォルダ名") -> 設定
_USER_IMG_MAX_BYTES = 12 * 1024 * 1024
_USER_IMG_MAX_PX = 4096


def _user_img(folder, name, mode="RGBA"):
    """スキンのフォルダ内の決まった名前のPNGだけを読む。無い・大きすぎる・外を指すときはNone。"""
    path = os.path.join(folder, name)
    try:
        real = os.path.realpath(path)
        if not real.startswith(os.path.realpath(folder) + os.sep) or not os.path.isfile(real):
            return None
        if os.path.getsize(real) > _USER_IMG_MAX_BYTES:
            log_info("スキン画像が大きすぎます(12MBまで): %s" % name)
            return None
        im = Image.open(real)
        if im.width > _USER_IMG_MAX_PX or im.height > _USER_IMG_MAX_PX:
            log_info("スキン画像の大きさは4096px以内にしてください: %s" % name)
            return None
        im.load()
        return im.convert(mode)
    except Exception:
        log_exc("user skin image " + name)
        return None


def _frac4(v, default):
    try:
        a = [float(x) for x in v]
        if len(a) == 4:
            return [max(0.0, min(1.0, x)) for x in a]
    except Exception:
        pass
    return list(default)


def _fit(im, size):
    return im.convert("RGBa").resize(size, LANCZOS).convert("RGBA") if im.size != tuple(size) else im


def _skin_user(W, H, ref, v, seed, fill, kind, opt=None):
    folder, meta = v["_dir"], v["_meta"]
    acc = hex_rgb(v["accent"])
    need = "panel_back.png" if kind == "panel" else "closed_back.png"
    if _user_img(folder, need) is None:      # 読めない画像のときは、灰色の板で代用
        plain = Image.new("RGBA", (W, H), (120, 120, 120, 255))
        return _skin_dict(plain, None, None, (W * 0.1, H * 0.1, W * 0.9, H * 0.9), acc, (40, 40, 40))
    tex = TEXTURES.get(((opt or {}).get("opts") or {}).get("質感"))
    _warn_size(folder, need, _user_img(folder, need), "panel" if kind == "panel" else "closed")
    if kind == "panel":
        back = _fit(_user_img(folder, "panel_back.png"), (W, H))
        back = _texture_apply(back, folder, "panel_material_mask.png", tex, W, H, 720)
        pf = _user_img(folder, "panel_front.png")
        front = _fit(pf, (W, H)) if pf is not None else None
        d = _skin_dict(back, front, None, None, acc, (40, 40, 40))
        return d
    back = _fit(_user_img(folder, "closed_back.png"), (W, H))
    back = _texture_apply(back, folder, "closed_material_mask.png", tex, W, H, 600)
    cf = _user_img(folder, "closed_front.png")
    front = _fit(cf, (W, H)) if cf is not None else None
    cc = _user_img(folder, "closed_clip.png", "L")
    clip = _thr(cc.resize((W, H), LANCZOS)) if cc is not None else None
    bx = meta["closed_box"]
    box = (bx[0] * W, bx[1] * H, bx[2] * W, bx[3] * H)
    return _skin_dict(back, front, clip, box, acc, (40, 40, 40))


TEXTURES_DIR = os.path.join(DATA_DIR, "textures")
TEXTURES = {}            # 質感の名前 -> dict(dir, tile, mode)
MATERIAL_SKINS = {}      # 質感マスクを持つスキンのキー
ADDON_CHOICES = {}       # (スキンのキー, グループ名, 選択肢名) -> dict(dir, files, mode)
OPTION_GROUPS = {        # スキンのキー -> [[グループ名, [選択肢...], 既定], ...]
    "line": [["内側", ["塗らない", "薄く塗る"], "塗らない"]],
    "wood": [["蓋", ["なし", "ガラス"], "なし"]],
    "tin": [["蓋", ["なし", "ガラス"], "なし"]],
    "carton": [["閉じ方", ["0枚", "1枚", "2枚", "3枚", "4枚"], "2枚"]],
    "pbag": [["口", ["見える", "見えない"], "見える"]],
}
IMG_SIZES = {"closed": (600, 400), "panel": (720, 480), "tile": (256, 256)}
_SIZE_WARNED = set()


def _safe_name(n):
    return isinstance(n, str) and n and "/" not in n and "\\" not in n and ".." not in n and len(n) <= 80


def _warn_size(folder, name, im, kind):
    exp = IMG_SIZES.get(kind)
    key = (folder, name)
    if exp and im.size != exp and key not in _SIZE_WARNED:
        _SIZE_WARNED.add(key)
        log_info("画像の大きさが決まりと違います(拡大縮小して使います): %s は %dx%d、決まりは %dx%d" % (
            name, im.width, im.height, exp[0], exp[1]))


def option_groups(skin):
    """そのスキンのオプション: [(グループ名, [選択肢], 既定), ...]。質感は、質感マスクを持つスキンに出る。"""
    out = [(g, list(ch), df) for g, ch, df in OPTION_GROUPS.get(skin, [])]
    if skin in MATERIAL_SKINS and TEXTURES:
        out.append(("質感", ["なし"] + sorted(TEXTURES), "なし"))
    return out


def opts_from_legacy(c):
    return {"内側": "薄く塗る" if c.get("fill") else "塗らない", "蓋": "ガラス" if c.get("glass") else "なし",
            "閉じ方": "%d枚" % _clamp(c.get("carton_flaps", 2), 0, 4, 2),
            "口": "見える" if c.get("pbag_visible", True) else "見えない"}


def normalize_opts(d):
    """名前で選ぶオプションを整え、内部で使う古い形の値(fill・glass など)にも写す。"""
    raw = d.get("opts") if isinstance(d.get("opts"), dict) else {}
    o = {str(k)[:20]: str(v)[:20] for k, v in raw.items()}
    for g, ch, df in option_groups(d.get("skin")):
        if o.get(g) not in ch:
            o[g] = df
    d["opts"] = o
    d["fill"] = o.get("内側") == "薄く塗る"
    d["glass"] = o.get("蓋") == "ガラス"
    if o.get("閉じ方", "")[:1] in ("0", "1", "2", "3", "4"):
        d["carton_flaps"] = int(o["閉じ方"][0])
    d["pbag_visible"] = o.get("口") != "見えない"
    return d


def _tuplify(v):
    return tuple(v) if isinstance(v, list) else v


def _add_options(key, opts_json, folder):
    if not isinstance(opts_json, dict):
        return
    for group, choices in opts_json.items():
        if not isinstance(choices, dict) or not _safe_name(group) or len(group) > 20:
            continue
        lst = OPTION_GROUPS.setdefault(key, [])
        grp = next((g for g in lst if g[0] == group), None)
        if grp is None:
            grp = [group, ["なし"], "なし"]
            lst.append(grp)
        for choice, spec in choices.items():
            if not isinstance(spec, dict) or not _safe_name(choice) or len(choice) > 20:
                continue
            files = {k: spec[k] for k in ("closed_back", "closed_front", "closed_clip", "panel_back", "panel_front")
                     if _safe_name(spec.get(k))}
            if choice not in grp[1]:
                grp[1].append(choice)
            ADDON_CHOICES[(key, group, choice)] = dict(dir=folder, files=files,
                                                       mode="replace" if spec.get("mode") == "replace" else "overlay")


def _apply_addons(skin, sk, kind, W, H, opts):
    """選ばれたオプションの選択肢が、追加フォルダの画像を持っていれば、スキンの絵に重ねる(または差し替える)。"""
    o = (opts or {}).get("opts") or {}
    names = ("closed_back", "closed_front", "closed_clip") if kind == "closed" else ("panel_back", "panel_front")
    touched = replaced = False
    for group, _ch, _df in OPTION_GROUPS.get(skin, []):
        spec = ADDON_CHOICES.get((skin, group, o.get(group)))
        if not spec:
            continue
        for nm in names:
            fn = spec["files"].get(nm)
            if not fn:
                continue
            is_clip = nm.endswith("clip")
            im = _user_img(spec["dir"], fn, "L" if is_clip else "RGBA")
            if im is None:
                continue
            _warn_size(spec["dir"], fn, im, kind)
            if is_clip:
                sk["clip"] = _thr(im.resize((W, H), LANCZOS))
                continue
            im = _fit(im, (W, H))
            layer = "back" if nm.endswith("back") else "front"
            if spec["mode"] == "replace" or sk.get(layer) is None:
                sk[layer] = im
                replaced = replaced or spec["mode"] == "replace"
            else:
                sk[layer] = Image.alpha_composite(sk[layer], im)
            touched = True
    if touched:
        u = _union_mask(sk.get("back"), sk.get("front"))
        sk["mask"] = u if replaced else ImageChops.lighter(sk["mask"], u)
    return sk


def _texture_apply(img, folder, maskname, tex, W, H, base_w):
    """質感マスクの白い所に、質感の画像を塗る。shade: スキンの明暗を残す / replace: そのまま塗る。"""
    if not tex:
        return img
    mk = _user_img(folder, maskname, "L")
    tile = _user_img(tex["dir"], tex["tile"])
    if mk is None or tile is None:
        return img
    _warn_size(tex["dir"], tex["tile"], tile, "tile")
    mk = mk.resize((W, H), LANCZOS)
    tw = max(8, int(tile.width * W / float(base_w)))
    tile = tile.resize((tw, max(8, int(tile.height * W / float(base_w)))), LANCZOS)
    canvas = Image.new("RGBA", (W, H))
    for yy in range(0, H, tile.height):
        for xx in range(0, W, tile.width):
            canvas.paste(tile, (xx, yy))
    if tex["mode"] == "shade":
        from PIL import ImageStat
        lum = img.convert("L")
        mean = max(20.0, ImageStat.Stat(lum, mk).mean[0])
        f = lum.point(lambda v: min(255, int(v / mean * 128)))
        rgb = ImageChops.multiply(canvas.convert("RGB"), Image.merge("RGB", (f, f, f)))
        rgb = ImageChops.add(rgb, rgb)
        canvas = rgb.convert("RGBA")
    canvas.putalpha(img.getchannel("A"))
    return Image.composite(canvas, img, mk)


def load_user_skins():
    """skinsフォルダ(新しいスキン・既存スキンへの追加)とtexturesフォルダ(質感)を調べる。起動時に1回。"""
    try:
        names = sorted(os.listdir(SKINS_DIR))
    except OSError:
        names = []
    pending = []
    for nm in names:
        folder = os.path.join(SKINS_DIR, nm)
        try:
            if not os.path.isdir(folder) or os.path.islink(folder):
                continue
            with open(os.path.join(folder, "skin.json"), "r", encoding="utf-8") as f:
                j = json.load(f)
            if j.get("extends"):          # 既存スキンへの追加(色・オプション)は、あとでまとめて
                pending.append((nm, folder, j))
                continue
            if not (os.path.isfile(os.path.join(folder, "closed_back.png"))
                    and os.path.isfile(os.path.join(folder, "panel_back.png"))):
                log_info("スキン %s は closed_back.png と panel_back.png が必要です" % nm)
                continue
            key = "user:" + nm
            label = str(j.get("name") or nm)[:20]
            if label in SKIN_BY_LABEL:
                label = "%s(追加)" % label
            col = {}
            for ck, dflt in (("text", "#ffffff"), ("tshadow", "#000000"), ("accent", "#ffd890")):
                try:
                    hex_rgb(str(j.get(ck, dflt)))
                    col[ck] = str(j.get(ck, dflt))
                except Exception:
                    col[ck] = dflt
            meta = dict(closed_box=_frac4(j.get("closed_box"), (0.1, 0.1, 0.9, 0.9)),
                        panel_inset=_frac4(j.get("panel_inset"), (0.15, 0.15, 0.15, 0.15)))
            USER_SKINS[key] = meta
            SKIN_LIST.append((key, label, "追加したスキン"))
            SKIN_KEYS.append(key)
            SKIN_LABEL[key] = label
            SKIN_BY_LABEL[label] = key
            VARIANTS[key] = {"標準": dict(col, _dir=folder, _meta=meta)}
            _SKIN_BUILDERS[key] = _skin_user
            if (os.path.isfile(os.path.join(folder, "closed_material_mask.png"))
                    or os.path.isfile(os.path.join(folder, "panel_material_mask.png"))):
                MATERIAL_SKINS[key] = True
            _add_options(key, j.get("options"), folder)
        except Exception:
            log_exc("load_user_skins " + nm)
    for nm, folder, j in pending:          # 既存スキン(組み込み・追加済み)への追加
        try:
            tk_ = str(j.get("extends"))
            if tk_ not in SKIN_KEYS:
                log_info("追加フォルダ %s: 追加先のスキン「%s」がありません" % (nm, tk_))
                continue
            base = dict(next(iter(VARIANTS[tk_].values())))
            for vname, spec in (j.get("variants") or {}).items():
                if isinstance(spec, dict) and _safe_name(vname) and len(vname) <= 20:
                    nv = dict(base)
                    nv.update({k: _tuplify(v) for k, v in spec.items()})
                    try:                                   # 色として読めるか、描く前に確かめる
                        for kk in ("text", "tshadow", "accent"):
                            hex_rgb(str(nv[kk]))
                        VARIANTS[tk_][vname] = nv
                    except Exception:
                        log_info("追加フォルダ %s: 色味「%s」の色が読めません" % (nm, vname))
            _add_options(tk_, j.get("options"), folder)
        except Exception:
            log_exc("load addon " + nm)
    try:
        tnames = sorted(os.listdir(TEXTURES_DIR))
    except OSError:
        tnames = []
    for nm in tnames:
        folder = os.path.join(TEXTURES_DIR, nm)
        try:
            if not os.path.isdir(folder) or os.path.islink(folder):
                continue
            with open(os.path.join(folder, "texture.json"), "r", encoding="utf-8") as f:
                j = json.load(f)
            tile = j.get("tile", "tile.png")
            label = str(j.get("name") or nm)[:20]
            if _safe_name(tile) and os.path.isfile(os.path.join(folder, tile)) and label != "なし":
                TEXTURES[label] = dict(dir=folder, tile=tile, mode="replace" if j.get("mode") == "replace" else "shade")
        except Exception:
            log_exc("load texture " + nm)


load_user_skins()


def build_skin(skin, variant, W, H, ref, seed, fill, kind, opt=None):
    o = opt or {}
    okey = (tuple(sorted((o.get("opts") or {}).items())), int(o.get("carton_flaps", 2)), bool(o.get("pbag_visible", True)))
    key = (skin, variant, W, H, ref, seed, bool(fill), kind, okey)
    sk = _SKIN_CACHE.get(key)
    if sk is None:
        if len(_SKIN_CACHE) > 24:
            _SKIN_CACHE.clear()
        bld = _SKIN_BUILDERS.get(skin, _skin_simple)
        if skin in ("chest", "carton", "pbag", "bag") or skin in USER_SKINS:
            sk = bld(W, H, ref, get_variant(skin, variant), seed, fill, kind, opt)
        else:
            sk = bld(W, H, ref, get_variant(skin, variant), seed, fill, kind)
        sk = _apply_addons(skin, sk, kind, W, H, opt)
        _SKIN_CACHE[key] = sk
    return sk


def _compose(layer, sk, hover):
    """RGBA画像を、角を透明化用のKEY色で囲んだRGB画像にする。"""
    W, H = layer.size
    a = layer.getchannel("A").point(lambda x: 255 if x >= 128 else 0)
    out = Image.new("RGB", (W, H), KEY_RGB)
    out.paste(layer.convert("RGB"), (0, 0), ImageChops.multiply(sk["mask"], a))
    if hover or sk["ring"] is not None:
        col = sk["accent"] if hover else sk["ring"]
        out.paste(Image.new("RGB", (W, H), col), (0, 0), _ring(sk["mask"], sk["ring_k"] + (2 if hover else 0)))
    return out


def _glass_overlay(W, H, box, ref):
    """木箱・缶箱のガラス蓋。中身(アイコン)の上に、反射と薄い曇りを重ねる。クリックには影響しない。"""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    if w < 8 or h < 8:
        return None
    ss = 2
    Wd, Hd = W * ss, H * ss
    X0, Y0, X1, Y1 = x0 * ss, y0 * ss, x1 * ss, y1 * ss
    ov = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    ImageDraw.Draw(ov).rectangle((X0, Y0, X1, Y1), fill=(255, 255, 255, 20))
    g = Image.linear_gradient("L").resize((X1 - X0, Y1 - Y0), BICUBIC).point(lambda v: int(max(0, 70 * (1 - v / 115.0))))
    top = Image.new("RGBA", (X1 - X0, Y1 - Y0), (255, 255, 255, 255))
    top.putalpha(g)
    ov.alpha_composite(top, (X0, Y0))
    bands = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    bd = ImageDraw.Draw(bands)
    bd.polygon([(X0 + .10 * (X1 - X0), Y1), (X0 + .30 * (X1 - X0), Y1), (X0 + .64 * (X1 - X0), Y0),
                (X0 + .44 * (X1 - X0), Y0)], fill=(255, 255, 255, 46))
    bd.polygon([(X0 + .35 * (X1 - X0), Y1), (X0 + .41 * (X1 - X0), Y1), (X0 + .75 * (X1 - X0), Y0),
                (X0 + .69 * (X1 - X0), Y0)], fill=(255, 255, 255, 30))
    ov = Image.alpha_composite(ov, bands)
    ld = ImageDraw.Draw(ov)
    lw = max(1, ss)
    ld.line([(X0, Y0), (X1, Y0)], fill=(255, 255, 255, 130), width=lw * 2)
    ld.line([(X0, Y0), (X0, Y1)], fill=(255, 255, 255, 90), width=lw * 2)
    ld.line([(X0, Y1), (X1, Y1)], fill=(0, 0, 0, 70), width=lw * 2)
    ld.line([(X1, Y0), (X1, Y1)], fill=(0, 0, 0, 50), width=lw * 2)
    mask = Image.new("L", (Wd, Hd), 0)
    ImageDraw.Draw(mask).rounded_rectangle((X0, Y0, X1, Y1), radius=int(max(2, ref * 0.03) * ss), fill=255)
    ov.putalpha(ImageChops.multiply(ov.getchannel("A"), mask))
    return _premul_down(ov, (W, H))


def render_closed(paths, W, H, style, skin, variant, seed, fill=False, icon_fn=get_icon, glass=False, opts=None):
    """閉じた状態の画像を作る。(通常, ホバー)のRGB画像を返す。蓋はなく、中身は見えたまま。"""
    ref = min(W, H)
    sk = build_skin(skin, variant, W, H, ref, seed, fill, "closed", opts)
    l, t, r, b = skin_insets(skin, ref)
    if sk.get("box"):
        l, t = int(sk["box"][0]), int(sk["box"][1])
        r, b = W - int(sk["box"][2]), H - int(sk["box"][3])
    iw, ih = max(MIN_S, W - l - r), max(MIN_S, H - t - b)
    layer = sk["back"].copy()
    content = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    n = len(paths)
    hidden = 0
    if n == 0:
        d = ImageDraw.Draw(content)
        cx, cy, L = l + iw // 2, t + ih // 2, max(4, int(min(iw, ih) * 0.22))
        col = sk["accent"] + (255,)
        d.line([(cx - L, cy), (cx + L, cy)], fill=col, width=3)
        d.line([(cx, cy - L), (cx, cy + L)], fill=col, width=3)
    else:
        if style == "fan":
            places, hidden = layout_fan(n, iw, ih)
        elif style == "pile":
            places, hidden = layout_pile(n, iw, ih, random.Random(seed))
        else:
            places, hidden = layout_grid(n, iw, ih)
        shadow = style in ("fan", "pile")
        for (k, cx, cy, s, rot) in places:
            ic = icon_fn(paths[k]).resize((s, s), LANCZOS)
            if rot:
                ic = ic.rotate(rot, resample=BICUBIC, expand=True)
            px = int(round(l + cx - ic.width / 2.0))
            py = int(round(t + cy - ic.height / 2.0))
            if shadow:
                sh, sp_ = _shadow_of(ic)
                _blit(content, sh, px - sp_, py - sp_ + max(1, int(s * 0.04)))
            _blit(content, ic, px, py)
    if sk["clip"] is not None:
        content.putalpha(ImageChops.multiply(content.getchannel("A"), sk["clip"]))
    layer = Image.alpha_composite(layer, content)
    if sk["fx"] is not None:
        layer = Image.alpha_composite(layer, sk["fx"])
    if sk["front"] is not None:
        layer = Image.alpha_composite(layer, sk["front"])
    if glass and skin in ("wood", "tin"):
        gl = _glass_overlay(W, H, (l, t, W - r, H - b), ref)
        if gl is not None:
            layer = Image.alpha_composite(layer, gl)
    if hidden > 0 and not sk.get("nobadge"):
        d = ImageDraw.Draw(layer)
        f = get_font(11)
        txt = "+%d" % hidden
        bb = d.textbbox((0, 0), txt, font=f)
        tw, thh = bb[2] - bb[0], bb[3] - bb[1]
        bw_, bh_ = tw + 10, thh + 8
        x1, y1 = W - r - 1, H - b - 1
        d.rounded_rectangle((x1 - bw_, y1 - bh_, x1, y1), radius=bh_ // 2, fill=sk["badge"][0] + (255,))
        d.text((x1 - bw_ + 5 - bb[0], y1 - bh_ + 4 - bb[1]), txt, font=f, fill=sk["badge"][1] + (255,))
    return _compose(layer, sk, False), _compose(layer, sk, True)


def render_panel_bg(skin, variant, W, H, ref, seed, fill, opts=None):
    """開いた一覧の背景(枠つき)。ラインは、内側を塗る設定のときだけ塗る(塗らなくても下の受け皿でクリックできる)。"""
    sk = build_skin(skin, variant, W, H, ref, seed, fill, "panel", opts)
    layer = sk["back"].copy()
    if sk["front"] is not None:
        layer = Image.alpha_composite(layer, sk["front"])
    return _compose(layer, sk, False)


def plus_tile_image(size, accent, fill):
    ss = 4
    big = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    m = int(size * 0.1) * ss
    d.rounded_rectangle((m, m, size * ss - m, size * ss - m), radius=int(size * 0.2) * ss,
                        outline=accent + (255,), width=2 * ss)
    c = size * ss // 2
    L = int(size * 0.2) * ss
    d.line([(c - L, c), (c + L, c)], fill=accent + (255,), width=3 * ss)
    d.line([(c, c - L), (c, c + L)], fill=accent + (255,), width=3 * ss)
    return big.resize((size, size), LANCZOS)


# ---------------------------------------------------------------- 設定の読み書き
def new_container(index=0):
    return {
        "id": uuid.uuid4().hex[:8],
        "name": "容器%d" % (index + 1),
        "x": 120 + 44 * index,
        "y": 120 + 44 * index,
        "w": 1, "h": 1,
        "style": "grid",
        "skin": "simple",
        "theme": DEFAULT_THEME,
        "fill": False,
        "topmost": False,
        "open_on": "click",
        "show_name": False,
        "close_leave": False, "close_outside": False, "close_blank": True,
        "glass": False,
        "carton_flaps": 2, "pbag_visible": True, "opts": {},
        "pl_mode": "square", "pl_n": 3,
        "anchor_c": 0, "anchor_o": 0,
        "seed": random.randrange(1, 10 ** 6),
        "items": [],
    }


def _clamp(v, lo, hi, default):
    try:
        v = int(v)
    except Exception:
        return default
    return max(lo, min(hi, v))


BROKEN_PREFIX = "config.broken-"


def backup_broken_config():
    """読み込めない設定を、上書きされる前に別名でコピーする。コピー先を返す(失敗したらNone)。"""
    base = os.path.join(DATA_DIR, BROKEN_PREFIX + time.strftime("%Y%m%d-%H%M%S"))
    path, n = base + ".json", 1
    while os.path.exists(path):
        n += 1
        path = "%s-%d.json" % (base, n)
    try:
        shutil.copy2(CONFIG_PATH, path)
    except OSError:
        log_exc("backup_broken_config")
        return None
    return path


def _container_from(i, c):
    """保存されていた1箱分を読み込む。内容がおかしければ例外を出す。"""
    d = new_container(i)
    d["id"] = str(c.get("id", d["id"]))
    d["name"] = str(c.get("name", d["name"]))[:40]
    d["x"] = _clamp(c.get("x", d["x"]), -4000, 8000, d["x"])
    d["y"] = _clamp(c.get("y", d["y"]), -4000, 8000, d["y"])
    d["w"] = _clamp(c.get("w", 1), 1, MAX_CELLS, 1)
    d["h"] = _clamp(c.get("h", 1), 1, MAX_CELLS, 1)
    d["style"] = c.get("style") if c.get("style") in STYLE_KEYS else "grid"
    d["skin"] = c.get("skin") if c.get("skin") in SKIN_KEYS else "simple"
    names = variant_names(d["skin"])
    d["theme"] = c.get("theme") if c.get("theme") in names else names[0]
    d["fill"] = bool(c.get("fill", False))
    d["topmost"] = bool(c.get("topmost", False))
    d["open_on"] = c.get("open_on") if c.get("open_on") in OPEN_KEYS else "click"
    d["show_name"] = bool(c.get("show_name", False))
    old = c.get("close_on")      # 旧: 1つだけ選ぶ形式からの引き継ぎ
    d["close_leave"] = bool(c.get("close_leave", old == "leave"))
    d["close_outside"] = bool(c.get("close_outside", old == "outside"))
    d["close_blank"] = bool(c.get("close_blank", False))
    d["glass"] = bool(c.get("glass", False))
    d["carton_flaps"] = _clamp(c.get("carton_flaps", 2), 0, 4, 2)
    d["pbag_visible"] = bool(c.get("pbag_visible", True))
    d["opts"] = c["opts"] if isinstance(c.get("opts"), dict) else opts_from_legacy(c)
    normalize_opts(d)
    d["pl_mode"] = c.get("pl_mode") if c.get("pl_mode") in PL_KEYS else "square"
    d["pl_n"] = _clamp(c.get("pl_n", 3), 1, 20, 3)
    d["anchor_c"] = _clamp(c.get("anchor_c", 0), 0, 8, 0)
    d["anchor_o"] = _clamp(c.get("anchor_o", 0), 0, 8, 0)
    d["seed"] = _clamp(c.get("seed", d["seed"]), 1, 10 ** 9, d["seed"])
    items = c.get("items", [])
    if not isinstance(items, list):
        raise ValueError("items がリストではありません")
    d["items"] = [p for p in items if isinstance(p, str)]
    return d


def load_config():
    """設定を読み込む。読めなかった部分があれば、cfg["load_error"] に入れる。
    backup が None のときは控えを残せていないので、そのまま保存してはいけない。"""
    cfg = {"cell": 96, "launch": "auto", "containers": []}
    skipped = 0
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict) or not isinstance(raw.get("containers", []), list):
            raise ValueError("設定の形式が違います")
        cfg["cell"] = _clamp(raw.get("cell", 96), 56, 200, 96)
        cfg["launch"] = raw.get("launch") if raw.get("launch") in ("auto", "single", "double") else "auto"
        if raw.get("relocate") == "declined":    # 「移さない」を選んだ記録
            cfg["relocate"] = "declined"
        for i, c in enumerate(raw.get("containers", [])):
            try:
                cfg["containers"].append(_container_from(i, c))
            except Exception:
                skipped += 1
                log_exc("load_config: %d番目の箱" % (i + 1))
    except FileNotFoundError:
        cfg["first_run"] = True
        return cfg
    except OSError:                     # ファイルを開けない(中身が壊れているとは限らない)
        log_exc("load_config")
        cfg["load_error"] = {"backup": None, "skipped": 0}
        return cfg
    except Exception:
        log_exc("load_config")
        cfg["load_error"] = {"backup": backup_broken_config(), "skipped": 0}
        return cfg
    if skipped:
        cfg["load_error"] = {"backup": backup_broken_config(), "skipped": skipped}
    return cfg


def save_config(cfg):
    try:
        os.makedirs(DATA_DIR, exist_ok=True)
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in cfg.items() if k not in ("first_run", "load_error")}, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CONFIG_PATH)
    except Exception:
        log_exc("save_config")


# ---------------------------------------------------------------- 起動など
def launch(path, parent=None):
    try:
        if not os.path.exists(path):
            raise FileNotFoundError(path)
        if IS_WIN:
            os.startfile(path)
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:
        log_exc("launch: " + path)
        messagebox.showwarning(APP_NAME, "開けませんでした。\n%s\n\n%s" % (path, e), parent=parent)


BOXES_ROOT = os.path.join(DATA_DIR, "boxes")


def desktop_dir():
    if IS_WIN:
        try:
            buf = ctypes.create_unicode_buffer(260)
            ctypes.windll.shell32.SHGetFolderPathW(None, 0x10, None, 0, buf)   # CSIDL_DESKTOPDIRECTORY
            if buf.value:
                return buf.value
        except Exception:
            log_exc("desktop_dir")
    return os.path.join(os.path.expanduser("~"), "Desktop")


def box_dir(box_id):
    return os.path.join(BOXES_ROOT, box_id)


def _norm(p):
    return os.path.normcase(os.path.abspath(p))


def is_under(path, root):
    a, b = _norm(path), _norm(root)
    return a == b or a.startswith(b.rstrip("\\/") + os.sep)


def must_not_move(path):
    """移動すると壊れる/危ない場所(システム・インストール先・ユーザーフォルダ自体など)。"""
    ap = os.path.abspath(path)
    if os.path.dirname(ap) == ap:
        return True
    roots = []
    for k in ("WINDIR", "SystemRoot", "ProgramFiles", "ProgramFiles(x86)", "ProgramW6432", "ProgramData"):
        if os.environ.get(k):
            roots.append(os.environ[k])
    exact = [desktop_dir(), os.path.expanduser("~"), DATA_DIR, BOXES_ROOT]
    for k in ("USERPROFILE", "APPDATA", "LOCALAPPDATA", "PUBLIC"):
        if os.environ.get(k):
            exact.append(os.environ[k])
    if any(is_under(ap, r) for r in roots):
        return True
    if any(_norm(ap) == _norm(e) for e in exact):
        return True
    return False


def unique_dest(dirpath, name):
    base, ext = os.path.splitext(name)
    cand = os.path.join(dirpath, name)
    n = 2
    while os.path.lexists(cand):
        cand = os.path.join(dirpath, "%s (%d)%s" % (base, n, ext))
        n += 1
    return cand


def move_into(src, dst_dir):
    """src を dst_dir へ移動(コピーではない)。新しいパスを返す。"""
    if is_under(dst_dir, src):
        raise OSError("自分自身の中には移動できません: %s" % src)
    os.makedirs(dst_dir, exist_ok=True)
    dest = unique_dest(dst_dir, os.path.basename(src.rstrip("\\/")))
    shutil.move(src, dest)
    return dest


def make_shortcut(target, dst_dir):
    """Windowsのショートカット(.lnk)を作る。失敗したらNone。値は環境変数で渡す(文字列に埋め込まない)。"""
    if not IS_WIN:
        return None
    try:
        os.makedirs(dst_dir, exist_ok=True)
        lnk = unique_dest(dst_dir, display_name(target) + ".lnk")
        env = dict(os.environ, AB_L=lnk, AB_T=target,
                   AB_W=target if os.path.isdir(target) else os.path.dirname(target))
        script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:AB_L);"
                  "$s.TargetPath=$env:AB_T;$s.WorkingDirectory=$env:AB_W;$s.Save()")
        subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env=env,
                       creationflags=0x08000000, timeout=30, check=False)
        return lnk if os.path.exists(lnk) else None
    except Exception:
        log_exc("make_shortcut")
        return None


# ---- 専用の置き場所へ自分を移す(exe版・Windows)
def install_dir():
    return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), APP_NAME)


def install_exe_path():
    return os.path.join(install_dir(), "AppBox.exe")


def start_menu_dir():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                        "Microsoft", "Windows", "Start Menu", "Programs")


def is_installed_here(exe=None):
    return is_under(exe or sys.executable, install_dir())


def relocation_applies(exe=None, frozen=None, win=None, declined=False):
    """専用の置き場所へ移す提案をするか。exe版のWindowsで、まだ置き場所にいないときだけ。"""
    win = IS_WIN if win is None else win
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    return bool(win and frozen and not declined and not is_installed_here(exe))


def cmd_arg(name, argv=None):
    """--name の次の引数(無ければNone)。"""
    argv = sys.argv if argv is None else argv
    if name in argv:
        i = argv.index(name)
        return argv[i + 1] if i + 1 < len(argv) else ""
    return None


def cleanup_old_exe(old, tries=30, wait=1.0):
    """移す前のexeと、それを指すデスクトップのショートカットを消す。元のプロセスが終わるまで待つ。"""
    if not old or not os.path.isfile(old):
        return False
    try:
        lnks = desktop_shortcut_targets().get(_norm(old), []) if IS_WIN else []
    except Exception:
        lnks = []
    for _ in range(tries):
        try:
            os.remove(old)
            break
        except FileNotFoundError:
            break
        except OSError:
            time.sleep(wait)
    else:
        log_info("移す前のexeを消せませんでした: %s" % old)
        return False
    for l in lnks:
        try:
            os.remove(l)
        except OSError:
            pass
    log_info("移す前のexeを消しました: %s (ショートカット %d 件)" % (old, len(lnks)))
    return True


def reveal(path):
    try:
        if IS_WIN:
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        else:
            subprocess.Popen(["xdg-open", os.path.dirname(path)])
    except Exception:
        log_exc("reveal")


# ---------------------------------------------------------------- ヘルプ(設定画面から開く)
# AIにスキンを作らせるための指示書(docs/skin_rules.md と同じ内容。設定画面のヘルプから保存できる)
AI_SKIN_MD = r'''# AppBox スキン作成の指示書(AI向け)

このファイルは、AppBox(Windows用の「箱」ランチャー)に追加するスキンのフォルダセットを、AIに作らせるための指示書です。**テーマ(例:「夜の駄菓子屋」「和紙の文箱」)と一緒に、このファイルをそのままAIに渡してください。**

---

## あなた(AI)への依頼

ユーザーは、このファイルとテーマを渡しています。次の順で、スキンのフォルダセットを完成させてください。

1. テーマから、スキンの見た目を決める(色・素材・形)。細かい確認は省き、ふさわしい案で進める。ユーザーが「色味だけ」「オプションだけ」「質感だけ」と書いたときは、下の②③④のうち、その1つだけを作る。何も書いていないときは、**①新しいスキン**を作る。
2. 画像は、コードで描いて作る(PythonのPillowが使える環境なら、それで描く)。外から画像を拾ってこない。各画像は、下の表のとおり**決まった名前・決まった大きさのPNG**にする。
3. `skin.json` などの json を、下の書き方どおりに書く。
4. 「9. 出す前の確認」を、実際にコードで実行して確かめる。
5. フォルダセットを、**zipファイル1つ**にまとめて渡す(zipが作れない環境なら、フォルダの中身をファイルごとに渡し、フォルダ構成を文章で示す)。zipを開くと、`<フォルダ名>\` の中に各ファイルがある形にする。
6. 最後に、次を短く書く。作ったスキンの名前、入れたファイルの一覧、気をつけてほしい点があればその点。

守ること:

- 作るのは**画像とjsonだけ**。`.py` `.exe` `.bat` などの実行できるファイルは入れない。
- フォルダ名は、半角の英数字と `_` `-` だけ(例: `night_dagashi`)。日本語や空白は避ける。
- 既存のスキンやフォルダの名前とぶつからないよう、フォルダ名はテーマに合う具体的なものにする(`skin1` や `test` は避ける)。
- 実在のキャラクター・ロゴ・商標を絵にしない。

---

## 1. AppBoxとは

デスクトップに置く「箱」の中に、アプリやファイルのアイコンをしまっておくソフトです。箱には、**閉じた状態**と**開いた状態**があります。

- 閉じた状態: 箱の絵の中に、アイコンが少しだけ見える。
- 開いた状態: 箱がトレイのように広がり、アイコンがマス目に並ぶ。

スキンは、この2つの状態の「箱の絵」です。

### 閉じた状態の重なり(奥から手前)

1. `closed_back.png` … いちばん奥の絵(箱の本体・内側)
2. アイコン … `closed_clip.png` の白い範囲にだけ見える。`closed_box` の範囲に並ぶ
3. `closed_front.png` … アイコンより手前の絵(箱の縁・手前の板・テープなど)

「アイコンが箱の中にしまわれて、縁の奥から顔をのぞかせている」ように見えるよう、`closed_back` は箱の内側、`closed_front` は手前の縁にします。手前の縁がいらない箱なら、`closed_front.png` は省けます。

### 開いた状態の重なり

1. `panel_back.png` … トレイの背景(枠・底)
2. アイコン(マス目)
3. `panel_front.png` … 手前の絵(省略可)

アイコンが並ぶ場所は `panel_inset`(枠の内側の余白)で決まります。枠の絵は、その内側が空いているようにします。

---

## 2. 作れるもの(4種類)

| 種類 | 何を作る | 置くフォルダ |
|---|---|---|
| ① 新しいスキン | 閉・開の絵と `skin.json` | `skins\<フォルダ名>\` |
| ② 既存スキンの色味 | `skin.json` だけ(画像なし) | `skins\<フォルダ名>\` |
| ③ 既存スキンのオプションの選択肢 | `skin.json` と画像 | `skins\<フォルダ名>\` |
| ④ 質感 | `texture.json` と模様の画像 | `textures\<フォルダ名>\` |

フォルダセットを作るときは、①②③は `skins\` の下、④は `textures\` の下に置く形にしてください(zipの中は、フォルダ名から始めてかまいません。どちらの下に置くかを、最後の説明に書く)。

---

## 3. 画像のサイズとファイル名

すべてPNG(透明あり)。1枚12MB・4096px以内。**サイズが決まりと違うと拡大縮小されて歪むので、必ず次のサイズで作ります。**

| ファイル名 | 役割 | サイズ |
|---|---|---|
| `closed_back.png` | 閉じた状態の、アイコンより奥の絵(①は必須) | 600×400 |
| `closed_front.png` | 閉じた状態の、アイコンより手前の絵(省略可) | 600×400 |
| `closed_clip.png` | 閉じた状態で、アイコンが見える範囲。**白=見える、黒=隠す**(白黒のみ。省略可) | 600×400 |
| `panel_back.png` | 開いた状態の背景(①は必須) | 720×480 |
| `panel_front.png` | 開いた状態の手前の絵(省略可) | 720×480 |
| `closed_material_mask.png` | 閉じた状態で、質感を塗る場所(白=塗る。省略可) | 600×400 |
| `panel_material_mask.png` | 開いた状態で、質感を塗る場所(白=塗る。省略可) | 720×480 |
| `tile.png`(④。名前は `texture.json` で変えられる) | 質感の模様。**上下左右がつながる**こと | 256×256 |

画像づくりの注意:

- 箱の**外形は、`closed_back` と `closed_front` の透明でない部分から自動で決まります**。箱の外側は完全な透明にします。半透明の縁は、透明か不透明かに二分されて切られるので、縁のぼかしや外側の影(ドロップシャドウ)は描かない。
- 四隅に余白(10〜20px)を残し、絵が画像の端で切れないようにする。
- `closed_clip.png` は、アイコンを見せたい窓の形を白で塗り、ほかは黒にします。箱の口や、手前の板の上端の線に沿わせると、「しまってある」ように見えます。
- 箱は、設定によって縦横の比率が変わり、画像はその大きさへ引き伸ばして使われます。細い線や小さな文字に頼らず、多少伸び縮みしても崩れない絵にする。

---

## 4. ① 新しいスキン

`skins\<フォルダ名>\` に、`skin.json`(必須)、`closed_back.png`(必須)、`panel_back.png`(必須)、ほかの画像(任意)を置きます。

```json
{
  "name": "夜の駄菓子屋",
  "text": "#fff2d6",
  "tshadow": "#2a1408",
  "accent": "#ffb84a",
  "closed_box": [0.10, 0.15, 0.90, 0.85],
  "panel_inset": [0.20, 0.22, 0.15, 0.15],
  "options": {
    "テープ": { "あり": { "closed_front": "tape.png" } }
  }
}
```

| キー | 意味 |
|---|---|
| `name` | 表示名(20文字まで。無ければフォルダ名) |
| `text` `tshadow` | 開いた状態のアイコンの名前の、文字の色と縁取りの色。**背景(`panel_back`)の上で読める色**にする |
| `accent` | ホバー時の輪や、隠れた件数「+N」の色。箱の絵の上で目立つ色 |
| `closed_box` | 閉じた状態でアイコンを並べる範囲 [左,上,右,下]。画像全体を1とした位置。`closed_clip` の白い範囲と、だいたい重ねる |
| `panel_inset` | 開いた状態で、枠の内側の余白 [左,上,右,下]。**アイコンの1マスの大きさを1とした割合**。枠が太いほど大きくする |
| `options` | このスキン専用のオプション(「6. オプションの書き方」。省略可) |

- 色は `"#rrggbb"` の形。
- `closed_box` は、箱の口にあたる位置にします。アイコンは、この範囲に並んだうえで、`closed_clip` の白い部分にだけ見えます。

---

## 5. ② 既存スキンの色味

`skins\<フォルダ名>\skin.json` だけを置きます。画像は要りません。

```json
{
  "extends": "wood",
  "variants": {
    "桜": {
      "rim": ["#d98aa0", "#f4c6d2"],
      "floor": ["#a8566e", "#c97a92"],
      "text": "#fff0f4", "tshadow": "#3a1020", "accent": "#ffc0d0"
    }
  }
}
```

`extends` に、追加先の内部名を書きます。書かなかった色は、そのスキンの最初の色味から引き継ぎます。`text` `tshadow` `accent` は必ず読める色にしてください(読めない色味は追加されません)。

組み込みスキンの内部名と、色のキー:

| 内部名 | スキン | 色のキー |
|---|---|---|
| `simple` `line` | シンプル・ライン | `plate` `edge` `accent` `text` `tshadow` |
| `wood` | 木箱 | `rim`(2色) `floor`(2色) `text` `tshadow` `accent` |
| `tin` | 缶 | `base` `text` `tshadow` `accent` |
| `ice` | 氷 | `light` `deep` `tint` `fog` `text` `tshadow` `accent` |
| `bag` | 布袋 | `cloth` `rope` `lining` `text` `tshadow` `accent` |
| `chest` | 宝箱 | `p0` `p1` `b0` `b1` `bd` `inner` `side` `wood`(true/false) `text` `tshadow` `accent` |
| `carton` | 段ボール箱 | `text` `tshadow` `accent` |
| `pbag` | 紙袋 | `pk` `pk_l` `pk_d`(紙の色・明・暗) `in0` `in1`(内側) `fr0` `fr1`(手前の壁) `text` `tshadow` `accent` |
| `user:<フォルダ名>` | 追加した新スキン | `text` `tshadow` `accent` |

2色のキー(`rim` `floor`)は、`["#上の色", "#下の色"]` の形です。

---

## 6. ③ オプションの書き方(①③共通)

オプションは、設定画面に「名前で選ぶプルダウン」として出ます。グループ(プルダウン)の中に、選択肢を並べます。

```json
{
  "extends": "wood",
  "options": {
    "蓋": {
      "すりガラス": {
        "closed_front": "frost_closed.png",
        "panel_front":  "frost_panel.png"
      }
    }
  }
}
```

- グループ名が、すでにあるものなら、そのプルダウンに選択肢が加わります。無ければ、新しいプルダウンができ、最初の選択肢は自動で「なし」になります。
- 1つの選択肢に書ける画像は、`closed_back` `closed_front` `closed_clip` `panel_back` `panel_front` です。サイズは「3. 画像のサイズ」と同じ。画像のファイル名は自由に決めてかまいません(フォルダ内のPNGの名前を書く)。
- `"mode"`: 省略すると `"overlay"`(スキンの絵の上に重ねる)。`"replace"` にすると、その層をスキンの絵と差し替えます。蓋の形ごと変えたいときに使います。
- `closed_clip` は、重ねではなく、いつでも差し替えです。
- 重ねる絵は、透明な背景に、足したい部分(すりガラスの板、テープなど)だけを描きます。

組み込みスキンの、すでにあるプルダウン:

| スキン | グループ | 選択肢 |
|---|---|---|
| `line` | 内側 | 塗らない / 薄く塗る |
| `wood` `tin` | 蓋 | なし / ガラス |
| `carton` | 閉じ方 | 0枚 / 1枚 / 2枚 / 3枚 / 4枚 |
| `pbag` | 口 | 見える / 見えない |

---

## 7. ④ 質感

`textures\<フォルダ名>\` に、`texture.json` と模様の画像を置きます。

```json
{ "name": "麻布", "tile": "tile.png", "mode": "shade" }
```

- `tile`: 模様の画像。省略すると `tile.png`。256×256で、つなぎ目が見えないように作ります(上下左右をつなげても境目が出ない)。
- `mode`: `"shade"`(省略時)は、スキンの明暗(影・陰影)を残して模様を載せます。`"replace"` は、模様をそのまま塗ります。
- 質感は、**質感マスクを持つスキン**(①で `closed_material_mask.png` か `panel_material_mask.png` を置いたスキン)だけに出ます。組み込みスキンには出ません。質感を使えるスキンを一緒に作るときは、①にマスクを入れます。
- 「なし」という名前は使えません。

---

## 8. 名前のつき方

| 名前 | 決まり方 |
|---|---|
| スキンの表示名 | `skin.json` の `"name"`。無ければフォルダ名。20文字まで |
| スキンの内部名 | `user:` + フォルダ名。②③の `extends` に書くときに使う |
| 色味の名前 | ②の `"variants"` のキー |
| オプションのグループ名・選択肢名 | ③の `"options"` のキー。各20文字まで。`/` `\` `..` は使えない |
| 質感の名前 | `texture.json` の `"name"`。無ければフォルダ名 |

---

## 9. 出す前の確認(コードで実行すること)

次を、実際に確かめてから渡してください。

- [ ] 画像はすべてPNGで、ファイル名とサイズが「3. 画像のサイズ」と一致している(下のコードで検査する)
- [ ] `closed_back.png` と `closed_front.png` の外側が透明で、四隅に余白がある
- [ ] `closed_clip.png` は白黒だけで、白い範囲が箱の口に沿っている
- [ ] `closed_box` が `closed_clip` の白い範囲とほぼ重なっている
- [ ] `text` `tshadow` が `panel_back` の上で読める
- [ ] jsonが正しい形式で、書いた画像のファイル名がフォルダ内に実在する
- [ ] フォルダ内に、PNGとjson以外のファイルが無い
- [ ] フォルダ名が半角英数と `_` `-` だけ

検査のコード例:

```python
import json, os, sys
from PIL import Image

SIZES = {"closed_back.png": (600, 400), "closed_front.png": (600, 400), "closed_clip.png": (600, 400),
         "panel_back.png": (720, 480), "panel_front.png": (720, 480),
         "closed_material_mask.png": (600, 400), "panel_material_mask.png": (720, 480)}

def check(folder):
    for f in sorted(os.listdir(folder)):
        p = os.path.join(folder, f)
        if f.endswith(".json"):
            json.load(open(p, encoding="utf-8"))
        elif f.endswith(".png"):
            im = Image.open(p)
            want = SIZES.get(f)
            ok = (want is None) or im.size == want
            print(("OK " if ok else "NG ") + f, im.size)
        else:
            print("NG 入れてはいけないファイル:", f)

check(sys.argv[1])
```

---

## 10. 守ること(AppBoxの安全のための決まり)

- AppBoxが読み込むのは、上の表の名前のPNGと、`skin.json` `texture.json` だけです。コードは実行されません。
- フォルダの外のファイルや、`..` を含む名前は読みません。
- 読み込みに失敗したものや、サイズの違いの警告は、`error.log` に記録されます。
- 追加したあとは、AppBoxを起動し直すと反映されます。
'''


def _help_files():
    exe = sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__)
    return ("【このアプリのファイル構成】\n\n"
            "■ アプリ本体\n"
            "  いま動いているファイル: %s\n"
            "  exe版は、初回に「専用の置き場所へ移しますか」で「はい」を選ぶと\n"
            "  %s\n"
            "  へ移ります。\n\n"
            "■ データの保存場所(すべてこの中)\n"
            "  %s\n"
            "    config.json … 箱の設定(中のアプリの場所を含むので、公開しないでください)\n"
            "    config.broken-日時.json … 設定を読み込めなかったときの控え(同じく公開しないでください)\n"
            "    error.log   … エラーや起動の記録\n"
            "    boxes\\<箱のid>\\ … 箱に入れたファイルの実体(右クリック「専用フォルダを開く」で開けます)\n"
            "    skins\\<スキン名>\\ … 自作スキンの画像(あるときだけ)\n\n"
            "■ Windowsに登録されるもの\n"
            "  ・自動起動(オンのとき): レジストリ HKEY_CURRENT_USER\\%s の「%s」\n"
            "  ・スタートメニューのショートカット(exe版で置き場所へ移したとき)\n"
            "    %s\n\n"
            "■ 保存場所を変えたいとき\n"
            "  環境変数 APPBOX_DATA にフォルダを指定して起動します。") % (
        exe, install_dir(), DATA_DIR, AUTOSTART_KEY, APP_NAME, os.path.join(start_menu_dir(), "AppBox.lnk"))


def _help_uninstall():
    return ("【アンインストールのしかた】\n\n"
            "AppBoxにはインストーラーがありません。次の順で片付けます。\n\n"
            "1. 箱を右クリックしたメニュー、またはトレイのメニューの「アプリを片付ける…」を押す。\n"
            "   内容が表示され、確認してから次を行います。\n"
            "     ・すべての箱の中身をデスクトップへ戻す(1つでも戻せなければ中止)\n"
            "     ・箱を削除する\n"
            "     ・Windowsの自動起動の登録を解除する\n"
            "     ・config.json(控えの config.broken-*.json も含む)と error.log を削除する\n"
            "     ・AppBoxを終了する\n\n"
            "2. 本体の削除\n"
            "   ・専用の置き場所へ移した exe 版: 終了後に本体と、スタートメニューのショートカットも自動で削除されます。\n"
            "   ・それ以外(exeを好きな場所に置いている・.pywで動かしている): 終了後に、そのファイルを自分で削除してください。\n\n"
            "3. 残るもの\n"
            "   ・自作スキンの画像(%s)は消しません。不要なら、フォルダごと自分で削除してください。\n"
            "   ・デスクトップへ戻したファイルは、そのまま残ります。\n\n"
            "注意\n"
            "  ・本体のファイルを先に消しても、動いているAppBoxは止まりません(トレイの「終了」で止めます)。\n"
            "  ・自動起動をオンにしたまま本体を消しても、起動時のコマンドは「ファイルがあれば起動」の形なので、エラーにはなりません。\n"
            "    登録そのものは、先に「アプリを片付ける…」を実行すると消えます。") % SKINS_DIR


def _help_skin():
    return ("【スキン追加のルール】\n\n"
            "■ 作ったスキンのフォルダを置く場所\n"
            "  新しいスキン・色味・オプション … %s\n"
            "  質感 … %s\n"
            "  この中に、スキンごとのフォルダ(例: night_dagashi\\)をそのまま入れます。置いたあとは、AppBoxを起動し直します。\n"
            "  ※ 場所は、いま使っているパソコンのユーザーに合わせて自動で決まります。\n"
            "  ※ 下の「フォルダを開く」ボタンで、スキンの置き場を開けます。\n\n"
            "■ AIにスキンを作らせるとき\n"
            "  1. 下の「AI用の指示書(MD)を保存…」で、指示書を保存する\n"
            "  2. 指示書のファイルと、作りたいテーマ(例: 夜の駄菓子屋)を、AIに渡す\n"
            "  3. AIが作ったzipを展開し、中のフォルダを上の置き場に入れる\n"
            "  (指示書には、置き場の場所は書かれていません)\n\n"
            "■ ルールのあらまし\n"
            "画像と json だけで、スキンを足せます。コードは使わず、実行もしません。\n\n"
            "■ 追加できるもの\n"
            "  1. 新しいスキン … %s\\<フォルダ名>\\\n"
            "  2. 既存スキンの色味 … 同じ場所に skin.json だけ(\"extends\": \"wood\" のように追加先を書く)\n"
            "  3. 既存スキンのオプションの選択肢(すりガラス・半開きなど) … 同じ場所に skin.json と画像\n"
            "  4. 質感 … %s\\<フォルダ名>\\ に texture.json と模様の画像\n\n"
            "■ ファイル名とサイズ(PNG。1枚12MB・4096px以内)\n"
            "  closed_back.png / closed_front.png / closed_clip.png … 閉じた状態(600×400)\n"
            "  panel_back.png / panel_front.png … 開いた状態(720×480)\n"
            "  closed_material_mask.png(600×400) / panel_material_mask.png(720×480) … 質感を塗る場所(白=塗る)\n"
            "  質感の模様 tile.png … 256×256、つなぎ目なし\n"
            "  サイズが違うと、警告を error.log に残して、拡大縮小して使います。\n\n"
            "■ 名前のつき方\n"
            "  ・スキンの表示名 … skin.json の \"name\"(無ければフォルダ名)\n"
            "  ・色味・オプションのグループ名・選択肢名 … json のキー(各20文字まで)\n"
            "  ・質感の名前 … texture.json の \"name\"\n\n"
            "■ オプション(設定画面のプルダウン)の足し方\n"
            "  \"options\": { \"蓋\": { \"すりガラス\": { \"closed_front\": \"frost.png\" } } }\n"
            "  ・既存のグループ名(蓋・閉じ方・口・内側)なら、そのプルダウンに選択肢が増える\n"
            "  ・\"mode\": \"replace\" で、スキンの絵を差し替える(省略時は上に重ねる)\n\n"
            "■ 守ること\n"
            "  ・読むのは決まった名前のPNGと json だけ。フォルダの外は読みません。\n"
            "  ・他人から受け取ったフォルダも、画像と json だけか確認してから置いてください。\n"
            "  ・色キー、skin.json の全項目、質感の書き方は、リポジトリの docs\\skin_rules.md にあります。\n"
            "  ・見本: skins_sample\\sample_note、textures_sample\\sample_linen") % (SKINS_DIR, TEXTURES_DIR, SKINS_DIR, TEXTURES_DIR)


def show_help(parent, start=0, restart=None):
    """読むだけのヘルプ。1つのウィンドウに、3つの項目をタブで並べる。"""
    tabs = [("ファイル構成", _help_files(), DATA_DIR), ("アンインストールのしかた", _help_uninstall(), None),
            ("スキン追加のルール", _help_skin(), SKINS_DIR)]
    win = tk.Toplevel(parent)
    win.title("ヘルプ")
    win.geometry("680x520")
    bf = ttk.Frame(win, padding=(10, 6))
    bf.pack(side="bottom", fill="x")
    nb = ttk.Notebook(win)
    nb.pack(fill="both", expand=True, padx=10, pady=(10, 0))
    folders = []

    def opn():
        fld = folders[nb.index("current")]
        if not fld:
            return
        try:
            os.makedirs(fld, exist_ok=True)
        except OSError:
            pass
        launch(fld, parent=win)
    def save_md():
        path = filedialog.asksaveasfilename(
            parent=win, title="AI用の指示書(MD)を保存", defaultextension=".md", initialfile="AppBox_skin_rules_for_AI.md",
            filetypes=[("Markdown", "*.md"), ("すべて", "*.*")])
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8", newline="\n") as f:
                f.write(AI_SKIN_MD)
        except OSError as e:
            messagebox.showerror("保存できませんでした", str(e), parent=win)
            return
        messagebox.showinfo("保存しました", "%s\n\nこのファイルと作りたいテーマを、AIに渡してください。" % path, parent=win)
    def do_restart():
        if restart is None:
            return
        if messagebox.askyesno("アプリ再起動", "AppBoxを再起動します。追加したスキンが反映されます。\nよろしいですか?", parent=win):
            restart()
    btn_rs = ttk.Button(bf, text="アプリ再起動", command=do_restart)
    btn = ttk.Button(bf, text="フォルダを開く", command=opn)
    btn_md = ttk.Button(bf, text="AI用の指示書(MD)を保存…", command=save_md)
    ttk.Button(bf, text="閉じる", command=win.destroy).pack(side="right")
    for title, text, fld in tabs:
        fr = ttk.Frame(nb)
        sb = ttk.Scrollbar(fr)
        sb.pack(side="right", fill="y")
        t = tk.Text(fr, wrap="word", yscrollcommand=sb.set, padx=8, pady=6, relief="flat", bg="#fbfbfb",
                    font=(("Yu Gothic UI" if IS_WIN else "TkDefaultFont"), 10))
        t.pack(side="left", fill="both", expand=True)
        sb.config(command=t.yview)
        t.insert("1.0", text)
        t.config(state="disabled")
        nb.add(fr, text=title)
        folders.append(fld)

    def on_tab(_e=None):
        i = nb.index("current")
        if folders[i]:
            btn.pack(side="left")
        else:
            btn.pack_forget()
        btn_md.pack_forget()
        btn_rs.pack_forget()
        if i == 2:
            btn_md.pack(side="left", padx=(6, 0))
            if restart is not None:
                btn_rs.pack(side="left", padx=(6, 0))
    nb.bind("<<NotebookTabChanged>>", on_tab)
    nb.select(start)
    on_tab()
    win.bind("<Escape>", lambda _e: win.destroy())
    win.focus_set()
    return win


# ---------------------------------------------------------------- 容器
class Box:
    def __init__(self, app, data):
        self.app = app
        self.d = data
        self.win = tk.Toplevel(app.root)
        self.win.overrideredirect(True)
        self.win.configure(bg=KEY_HEX)
        try:
            self.win.attributes("-transparentcolor", KEY_HEX)
        except tk.TclError:
            pass
        self.canvas = tk.Canvas(self.win, bg=KEY_HEX, highlightthickness=0, bd=0, cursor="hand2")
        self.canvas.pack(fill="both", expand=True)
        self.item = self.canvas.create_image(0, 0, anchor="nw")
        self.ph_n = self.ph_h = None
        self.panel = None
        if self.sync_folder():
            self.app.save()
        self.panel_closed_at = 0.0
        self._menu_open = False
        self._had_focus = False
        self._drag0 = None
        self._moved = False
        self.settings = None
        self._tile_imgs = []
        self._hover_job = None
        self._out_since = None
        self._box_rect = (0, 0, 0, 0)
        self._entered = False
        self._opened_at = 0.0
        self._dragging = False
        self._catcher = None

        c = self.canvas
        self._pc = None
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<Double-ButtonPress-1>", self._dpress)
        c.bind("<B1-Motion>", self._motion)
        c.bind("<ButtonRelease-1>", self._release)
        c.bind("<Button-3>", self._menu)
        c.bind("<Enter>", self._enter)
        c.bind("<Leave>", self._leave)
        self._dnd_register(c)
        self._rescue_offscreen()
        self.refresh()

    # --- 画面内への補正(画面外に出てしまうと操作できなくなるため)
    def _screen_box(self):
        vs = virtual_screen()
        if vs:
            return vs
        return 0, 0, self.win.winfo_screenwidth(), self.win.winfo_screenheight()

    def _clamp_xy(self, x, y, w, h):
        vx, vy, vw, vh = self._screen_box()
        return max(vx, min(x, vx + vw - w)), max(vy, min(y, vy + vh - h))

    def _rescue_offscreen(self):
        W, H = self.size()
        x, y = self._clamp_xy(self.d["x"], self.d["y"], W, H)
        if (x, y) != (self.d["x"], self.d["y"]):
            self.d["x"], self.d["y"] = x, y
            self.app.save()

    # --- ライン用: 見えない受け皿(内側が透明でもクリック・ホバーに反応させる)
    def _sync_catcher(self):
        want = self.d["skin"] == "line" and not self.d.get("fill") and self.panel is None
        if not want:
            if self._catcher is not None:
                if self.panel is None and not (self.d["skin"] == "line" and not self.d.get("fill")):
                    try:
                        self._catcher.destroy()
                    except tk.TclError:
                        pass
                    self._catcher = None
                else:
                    try:
                        self._catcher.withdraw()
                    except tk.TclError:
                        pass
            return
        if self._catcher is None:
            cw = tk.Toplevel(self.app.root)
            cw.overrideredirect(True)
            cw.configure(bg=KEY_HEX, cursor="hand2")
            try:
                cw.attributes("-transparentcolor", KEY_HEX)
                cw.attributes("-alpha", 0.01)
            except tk.TclError:
                pass
            for seq, fn in (("<ButtonPress-1>", self._press), ("<Double-ButtonPress-1>", self._dpress),
                            ("<B1-Motion>", self._motion), ("<ButtonRelease-1>", self._release),
                            ("<Button-3>", self._menu), ("<Enter>", self._enter), ("<Leave>", self._leave)):
                cw.bind(seq, fn)
            catcher_shape(cw, 10, 10, 4)
            self._dnd_register(cw)
            self._dnd_register(cw._cv)
            self._catcher = cw
        try:
            self._catcher.deiconify()
        except tk.TclError:
            pass
        self._place_catcher()
        try:
            self.win.lift()
        except tk.TclError:
            pass

    def _place_catcher(self):
        cw = self._catcher
        if cw is None:
            return
        try:
            W, H = self.size()
            ins = 0   # 縁の内側すべてを受け皿にする(角の丸みの外側だけ少し余る)
            cw.geometry("%dx%d+%d+%d" % (max(1, W - 2 * ins), max(1, H - 2 * ins),
                                         self.win.winfo_x() + ins, self.win.winfo_y() + ins))
            catcher_shape(cw, W, H, max(10, int(min(W, H) * 0.2)))
            cw.attributes("-topmost", bool(self.d.get("topmost")))
        except tk.TclError:
            pass

    # --- 大きさ・描画
    def size(self):
        cell = self.app.cfg["cell"]
        return self.d["w"] * cell, self.d["h"] * cell

    def refresh(self):
        W, H = self.size()
        n, h = render_closed(self.d["items"], W, H, self.d["style"], self.d["skin"], self.d["theme"],
                             self.d["seed"], bool(self.d.get("fill")),
                             glass=bool(self.d.get("glass")), opts=self.d)
        self.ph_n = ImageTk.PhotoImage(n)
        self.ph_h = ImageTk.PhotoImage(h)
        self.canvas.config(width=W, height=H)
        self.canvas.itemconfig(self.item, image=self.ph_n)
        self.win.geometry("%dx%d+%d+%d" % (W, H, self.d["x"], self.d["y"]))
        try:
            self.win.attributes("-topmost", bool(self.d.get("topmost")))
        except tk.TclError:
            pass
        self.win.update_idletasks()
        self._sync_catcher()

    # --- ドラッグ移動 / クリック
    def _mode(self):
        return self.d.get("open_on", "click")

    def _toggle_panel(self):
        if self.panel:
            self.close_panel()
        else:
            self.open_panel()

    def _enter(self, _e):
        self.canvas.itemconfig(self.item, image=self.ph_h)
        if self._mode() == "hover" and not self.panel and not self._drag0:
            self._cancel_hover()
            self._hover_job = self.win.after(HOVER_DELAY, self._hover_open)

    def _leave(self, _e):
        self.canvas.itemconfig(self.item, image=self.ph_n)
        self._cancel_hover()

    def _cancel_hover(self):
        if self._hover_job:
            try:
                self.win.after_cancel(self._hover_job)
            except tk.TclError:
                pass
            self._hover_job = None

    def _hover_open(self):
        self._hover_job = None
        if self._mode() != "hover" or self._drag0 or self._menu_open:
            return
        self.open_panel()

    def _press(self, e):
        self._cancel_hover()
        self._drag0 = (e.x_root, e.y_root, self.win.winfo_x(), self.win.winfo_y())
        self._moved = False

    def _dpress(self, e):
        """2回目の押下(ダブルクリック)。ダブルクリックの設定ならここで開閉する。"""
        self._press(e)
        if self._mode() == "dclick":
            self._toggle_panel()
            self._drag0 = None

    def _motion(self, e):
        if not self._drag0:
            return
        x0, y0, wx, wy = self._drag0
        dx, dy = e.x_root - x0, e.y_root - y0
        if not self._moved and abs(dx) + abs(dy) < 6:
            return
        if not self._moved:
            self.close_panel()
        self._moved = True
        self.win.geometry("+%d+%d" % (wx + dx, wy + dy))
        self._place_catcher()

    def _release(self, e):
        if self._drag0 is None:
            return
        if self._moved:
            W, H = self.size()
            x, y = self._clamp_xy(self.win.winfo_x(), self.win.winfo_y(), W, H)
            self.d["x"], self.d["y"] = x, y
            self.win.geometry("+%d+%d" % (x, y))
            self._place_catcher()
            self.app.save()
        elif self._mode() == "click":
            self._toggle_panel()
        self._drag0 = None

    # --- 右クリックメニュー
    def _menu(self, e):
        m = tk.Menu(self.panel or self.win, tearoff=0)
        if self.d["style"] == "pile":
            m.add_command(label="配置を振り直す", command=self.reshuffle)
        m.add_command(label="設定…", command=self.open_settings)
        m.add_separator()
        m.add_command(label="ファイルを追加…", command=self.add_dialog)
        m.add_command(label="新しい容器を作る", command=self.app.new_box)
        m.add_command(label="この容器を削除", command=lambda: self.app.remove_box(self))
        m.add_command(label="アイコンを読み込み直す", command=self.reload_icons)
        m.add_separator()
        m.add_command(label="専用フォルダを開く", command=self.open_folder)
        m.add_command(label="アプリを片付ける…", command=self.app.tidy_up)
        m.add_command(label="閉じる" if self.panel else "開く", command=self._toggle_panel)
        m.add_command(label="AppBoxを終了", command=self.app.quit)
        m.add_separator()
        m.add_command(label="AppBox v%s / ドロップ受け入れ: %s" % (APP_VERSION, "有効" if HAS_DND else "無効(pip install tkinterdnd2)"),
                      state="disabled")
        self._popup(m, e.x_root, e.y_root)

    def _popup(self, menu, x, y):
        self._menu_open = True
        try:
            menu.tk_popup(x, y)
        finally:
            menu.grab_release()
            self.win.after(200, lambda: setattr(self, "_menu_open", False))

    # --- アプリの出し入れ
    # --- 専用フォルダ(中身は実ファイル。出し入れは「移動」)
    @property
    def folder(self):
        return box_dir(self.d["id"])

    def owns(self, path):
        return is_under(path, self.folder)

    def sync_folder(self):
        """専用フォルダの中身と items を合わせる(外で消された物は外し、手で置かれた物は足す)。"""
        items = self.d["items"]
        changed = False
        keep = [p for p in items if not (self.owns(p) and not os.path.lexists(p))]
        if len(keep) != len(items):
            self.d["items"] = items = keep
            changed = True
        try:
            have = {_norm(p) for p in items}
            for name in sorted(os.listdir(self.folder), key=str.lower):
                if name.startswith(".") or name.lower() in ("desktop.ini", "thumbs.db"):
                    continue
                full = os.path.join(self.folder, name)
                if _norm(full) not in have:
                    items.append(full)
                    changed = True
        except FileNotFoundError:
            pass
        except OSError:
            log_exc("sync_folder")
        return changed

    def open_folder(self):
        try:
            os.makedirs(self.folder, exist_ok=True)
            launch(self.folder, self.win)
        except OSError:
            log_exc("open_folder")

    def import_paths(self, paths):
        """ドラッグ&ドロップや「追加」で来たものを、専用フォルダへ移動して入れる。"""
        have = {_norm(p) for p in self.d["items"]}
        todo, seen = [], set()
        for p in self._resolve_to_shortcuts([os.path.normpath(x) for x in paths]):
            p = os.path.normpath(p)
            if not os.path.lexists(p) or _norm(p) in have or _norm(p) in seen:
                continue
            seen.add(_norm(p))
            todo.append(p)
        if not todo:
            return 0
        parent = self.panel or self.win
        exes = [p for p in todo if os.path.isfile(p) and p.lower().endswith(".exe")]
        exe_shortcut = True
        if exes and IS_WIN:
            ans = ask_exe_mode(self.app.root, len(exes))
            if ans is None:
                return 0
            exe_shortcut = (ans == "lnk")
        new, fails, notes = [], [], 0
        try:
            self.win.configure(cursor="watch")
            self.win.update_idletasks()
        except tk.TclError:
            pass
        for p in todo:
            try:
                use_lnk = (p in exes and exe_shortcut and IS_WIN) or (must_not_move(p) and IS_WIN)
                if use_lnk:
                    if must_not_move(p) and p not in exes:
                        notes += 1
                    q = make_shortcut(p, self.folder)
                    if not q:
                        raise OSError("ショートカットを作れませんでした")
                elif must_not_move(p):
                    raise OSError("移動できない場所です")
                else:
                    q = move_into(p, self.folder)
                new.append(q)
            except Exception as e:
                log_exc("import: " + p)
                fails.append((p, e))
        try:
            self.win.configure(cursor="")
        except tk.TclError:
            pass
        self.d["items"].extend(new)
        if new:
            self.changed()
        if notes:
            messagebox.showinfo(APP_NAME, "システムやインストール先にあるものは、移動せずショートカットにしました(%d個)。" % notes,
                                parent=parent)
        if fails:
            messagebox.showwarning(APP_NAME, "入れられなかったもの:\n" + "\n".join(
                "%s\n  (%s)" % (os.path.basename(p), e) for p, e in fails[:5]), parent=parent)
        return len(new)

    def add_paths(self, paths):
        return self.import_paths(paths)

    def add_dialog(self, folder=False):
        if folder:
            p = filedialog.askdirectory(title="箱に入れるフォルダを選ぶ", parent=self.win)
            paths = [p] if p else []
        else:
            paths = filedialog.askopenfilenames(
                title="箱に入れるファイルを選ぶ", parent=self.win,
                filetypes=[("すべてのファイル", "*.*"),
                           ("アプリ・ショートカット", "*.exe *.lnk *.url *.bat *.cmd *.pyw *.py")])
        if paths:
            self.import_paths(list(paths))

    def _dnd_accept(self, e):
        """ドラッグが上に来たとき、受け付ける(赤い×にしない)。コピー扱いで受ける。"""
        acts = tuple(getattr(e, "actions", None) or ())
        return "copy" if (not acts or "copy" in acts) else getattr(e, "action", "copy")

    def _dnd_register(self, w):
        if not HAS_DND:
            return
        try:
            w.drop_target_register(DND_FILES)
            w.dnd_bind("<<DropEnter>>", self._dnd_accept)
            w.dnd_bind("<<DropPosition>>", self._dnd_accept)
            w.dnd_bind("<<Drop>>", self._on_drop)
        except Exception:
            log_exc("dnd register")

    def _on_drop(self, e):
        try:
            paths = list(self.win.tk.splitlist(e.data))
            log_info("drop: %r" % (paths,))
            # ドロップ処理の中でダイアログを出さない(落とした側のアプリを待たせない)
            self.app.root.after(60, lambda: self.import_paths(paths))
        except Exception:
            log_exc("drop")
        return "copy"

    def _resolve_to_shortcuts(self, paths):
        """デスクトップのショートカットをドロップすると、指す先(本体)のパスで届くことがある。
        その指す先に対応するデスクトップのショートカットがあれば、そのショートカット自体を対象にする。"""
        if not IS_WIN:
            return paths
        d = desktop_dir()
        need = [p for p in paths if not p.lower().endswith(".lnk") and not is_under(p, d)
                and not is_under(p, BOXES_ROOT)]
        if not need:
            return paths
        mapping = desktop_shortcut_targets()
        out = []
        for p in paths:
            cands = mapping.get(_norm(p)) if p in need else None
            if cands:
                q = sorted(cands, key=str.lower)[0]
                log_info("drop: %s -> ショートカット %s" % (p, q))
                out.append(q)
            else:
                out.append(p)
        return out

    def remove_index(self, i):
        """容器から外す。専用フォルダの中身はデスクトップへ出す。"""
        items = self.d["items"]
        if not (0 <= i < len(items)):
            return
        path = items[i]
        if self.owns(path):
            try:
                move_into(path, desktop_dir())
            except Exception as e:
                log_exc("take out: " + path)
                messagebox.showwarning(APP_NAME, "デスクトップへ出せませんでした。\n%s\n\n%s" % (path, e),
                                       parent=self.panel or self.win)
                return
        del items[i]
        self.changed()

    def release_all(self):
        """容器の削除前: 中身をすべてデスクトップへ出す。出せなかった物の一覧を返す。"""
        fails = []
        for path in list(self.d["items"]):
            if self.owns(path):
                try:
                    if os.path.lexists(path):
                        move_into(path, desktop_dir())
                except Exception as e:
                    log_exc("release: " + path)
                    fails.append((path, e))
                    continue
            self.d["items"].remove(path)
        if not fails:
            try:
                for name in os.listdir(self.folder):      # 同期されていない物が残っていたら出す
                    full = os.path.join(self.folder, name)
                    if name.lower() not in ("desktop.ini", "thumbs.db"):
                        move_into(full, desktop_dir())
                os.rmdir(self.folder)
            except FileNotFoundError:
                pass
            except Exception as e:
                log_exc("release rest")
                fails.append((self.folder, e))
        return fails

    def move_index(self, i, delta):
        items = self.d["items"]
        j = i + delta
        if 0 <= i < len(items) and 0 <= j < len(items):
            items[i], items[j] = items[j], items[i]
            self.changed()
            return j
        return i

    def reshuffle(self):
        self.d["seed"] = random.randrange(1, 10 ** 6)
        self.refresh()
        self.app.save()

    def reload_icons(self):
        _ICON_CACHE.clear()
        self.app.refresh_all()

    def changed(self):
        self.app.save()
        self.refresh()
        if self.settings and self.settings.winfo_exists():
            self.settings.reload_list()
        if self.panel:
            self.close_panel(reshow=False)
            self.open_panel(force=True)

    def reorder(self, i, j):
        items = self.d["items"]
        if 0 <= i < len(items) and 0 <= j < len(items) and i != j:
            items.insert(j, items.pop(i))
            self.changed()

    def open_settings(self):
        if self.settings and self.settings.winfo_exists():
            self.settings.lift()
            self.settings.focus_force()
            return
        self.settings = SettingsDialog(self)

    # --- 開いた状態(全アプリが並ぶ。閉じた状態と同じ枠と背景)
    def open_panel(self, force=False):
        if self.panel:
            return
        if not force and time.time() - self.panel_closed_at < 0.35:
            return
        if self.sync_folder():
            self.app.save()
        skin, variant = self.d["skin"], self.d["theme"]
        v = get_variant(skin, variant)
        cell = self.app.cfg["cell"]
        items = self.d["items"]
        n = len(items)
        sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
        l, t, r, b = skin_insets(skin, cell, extra=10)
        header = 20 if self.d.get("show_name") else 0
        ins_r = r
        max_rows = max(1, (sh - 120 - (t + b + header)) // cell)
        max_cols = max(1, (sw - 80 - l - r) // cell)
        cols, rows = self._cells_for(n, max_cols, max_rows)
        PW = cols * cell + l + r
        PH = rows * cell + header + t + b
        bg = render_panel_bg(skin, variant, PW, PH, cell, self.d["seed"], bool(self.d.get("fill")), self.d)

        bw_, bh_ = self.size()
        self._box_rect = (self.d["x"], self.d["y"], bw_, bh_)
        p = tk.Toplevel(self.app.root)
        p.overrideredirect(True)
        p.configure(bg=KEY_HEX)
        try:
            p.attributes("-transparentcolor", KEY_HEX)
        except tk.TclError:
            pass
        try:
            p.attributes("-topmost", bool(self.d.get("topmost")))   # 「常に手前に表示」のときだけ最前面
        except tk.TclError:
            pass
        cv = tk.Canvas(p, width=PW, height=PH, bg=KEY_HEX, highlightthickness=0, bd=0, cursor="hand2")
        cv.pack()
        imgs = []
        ph_bg = ImageTk.PhotoImage(bg)
        imgs.append(ph_bg)
        cv.create_image(0, 0, anchor="nw", image=ph_bg)

        accent = hex_rgb(v["accent"])
        hs = cell - 6
        hl_im = Image.new("RGBA", (hs, hs), (0, 0, 0, 0))
        ImageDraw.Draw(hl_im).rounded_rectangle((0, 0, hs - 1, hs - 1), radius=10, fill=accent + (70,),
                                                outline=accent + (170,))
        ph_hl = ImageTk.PhotoImage(hl_im)
        imgs.append(ph_hl)
        hl = cv.create_image(0, 0, anchor="nw", image=ph_hl, state="hidden")

        fam = self.app.ui_family
        txt, shd = v["text"], v["tshadow"]

        def put_text(x, y, text, anchor, font):
            kw = dict(anchor=anchor, font=font)
            for dx, dy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
                cv.create_text(x + dx, y + dy, text=text, fill=shd, **kw)
            cv.create_text(x, y, text=text, fill=txt, **kw)

        lab_font = tkfont.Font(root=self.win, family=fam, size=9)

        def fit(name):  # 1行に収める(はみ出しは…)
            maxw = cell - 8
            if lab_font.measure(name) <= maxw:
                return name
            while name and lab_font.measure(name + "…") > maxw:
                name = name[:-1]
            return name + "…"

        # 隅のボタン(左上=設定、右上=閉じる)。枠の角の丸みに合わせて、できるだけ隅に寄せる
        R = {"simple": max(10, int(cell * 0.2)), "line": max(10, int(cell * 0.2)), "wood": 3,
             "tin": max(6, int(cell * 0.085)), "ice": 8,
             "bag": int(min(min(PW, PH) * 0.40, cell * 0.55))}.get(skin, 10)
        cpos = int(max(10, R - (R - 8) * 0.7071))
        top0 = t + header
        if header:
            put_text(max(l + 4, cpos + 12), t + header // 2, self.d["name"], "w", (fam, 9, "bold"))
        isz = int(cell * 0.5)
        tile_ph = {}
        for i in range(n):
            x0 = l + (i % cols) * cell
            y0 = top0 + (i // cols) * cell
            im = get_icon(items[i]).resize((isz, isz), LANCZOS)
            ph = ImageTk.PhotoImage(im)
            imgs.append(ph)
            tile_ph[i] = ph
            iy = y0 + int(cell * 0.10)
            cv.create_image(x0 + cell // 2, iy, anchor="n", image=ph)
            put_text(x0 + cell // 2, iy + isz + 4, fit(display_name(items[i])), "n", (fam, 9))
        if n == 0:
            put_text(l + cell // 2, top0 + cell // 2, "ここへドロップ", "center", (fam, 9))
        ccx, ccy = PW - cpos, cpos          # 閉じる
        gcx, gcy = cpos, cpos               # 設定
        for kind, bx_, by_ in (("x", ccx, ccy), ("gear", gcx, gcy)):
            bi = ImageTk.PhotoImage(btn_image(kind, hex_rgb(txt), hex_rgb(shd)))
            imgs.append(bi)
            cv.create_image(bx_, by_, image=bi)
        self._tile_imgs = imgs

        st = {"hov": None, "p": None, "ghost": None, "gwin": None}

        def outside_panel(e):
            return not (p.winfo_rootx() <= e.x_root < p.winfo_rootx() + p.winfo_width()
                        and p.winfo_rooty() <= e.y_root < p.winfo_rooty() + p.winfo_height())

        def kill_gwin():
            if st["gwin"] is not None:
                try:
                    st["gwin"].destroy()
                except tk.TclError:
                    pass
                st["gwin"] = None

        gap = max(6, int(cell * 0.10))     # 各マスの縁は「背景」として扱う(クリックで閉じる等のため)

        def tile_at(e, full=False):
            cx, cy = e.x - l, e.y - top0
            if cx < 0 or cy < 0:
                return None
            c, rr = int(cx // cell), int(cy // cell)
            if c >= cols or rr >= rows:
                return None
            if not full:
                ox, oy = cx - c * cell, cy - rr * cell
                if not (gap <= ox < cell - gap and gap <= oy < cell - gap):
                    return None
            i = rr * cols + c
            return i if i < n else None

        def in_close(e):
            return abs(e.x - ccx) <= 8 and abs(e.y - ccy) <= 8

        def in_gear(e):
            return abs(e.x - gcx) <= 8 and abs(e.y - gcy) <= 8

        def put_hl(i):
            cv.coords(hl, l + (i % cols) * cell + 3, top0 + (i // cols) * cell + 3)
            cv.itemconfigure(hl, state="normal")

        def on_motion(e):
            i = None if (in_close(e) or in_gear(e)) else tile_at(e)
            if i == st["hov"]:
                return
            st["hov"] = i
            if i is None:
                cv.itemconfigure(hl, state="hidden")
            else:
                put_hl(i)

        def on_leave(_e):
            st["hov"] = None
            cv.itemconfigure(hl, state="hidden")

        def raise_panel():
            try:
                if self._pc is not None:
                    self._pc.lift()
                p.lift()
            except tk.TclError:
                pass

        def on_press(e):
            raise_panel()
            if in_close(e):
                st["p"] = {"k": "close"}
                return
            if in_gear(e):
                st["p"] = {"k": "gear"}
                return
            i = tile_at(e)
            if i is None:
                gx, gy = e.x - l, e.y - top0
                blank = 0 <= gx < cols * cell and 0 <= gy < rows * cell      # 縁でもアプリでもない内側
                if header and l <= e.x < PW - ins_r and t <= e.y < top0:
                    blank = True            # 「箱の名前を上端に表示する」ときの名前の帯も、左から右まで空白として扱う
                st["p"] = {"k": "edge", "x": e.x_root, "y": e.y_root, "px": p.winfo_x(), "py": p.winfo_y(),
                           "moved": False, "blank": blank}
            else:
                st["p"] = {"k": "tile", "i": i, "x": e.x, "y": e.y, "moved": False}

        def on_dpress(e):
            on_press(e)
            q = st["p"]
            if q and q["k"] == "tile" and self._launch_double():
                st["p"] = None
                self._launch(items[q["i"]])

        def on_drag(e):
            q = st["p"]
            if not q:
                return
            if q["k"] == "edge":
                dx, dy = e.x_root - q["x"], e.y_root - q["y"]
                if not q["moved"] and abs(dx) + abs(dy) < 6:
                    return
                q["moved"] = True
                self._dragging = True
                nx, ny = self._clamp_xy(q["px"] + dx, q["py"] + dy, p.winfo_width(), p.winfo_height())
                p.geometry("+%d+%d" % (nx, ny))
                place_pc(nx, ny)
            elif q["k"] == "tile":
                if not q["moved"] and abs(e.x - q["x"]) + abs(e.y - q["y"]) < 6:
                    return
                if not q["moved"]:
                    q["moved"] = True
                    self._dragging = True
                    st["ghost"] = cv.create_image(e.x, e.y, image=tile_ph[q["i"]])
                if outside_panel(e):
                    cv.itemconfigure(hl, state="hidden")
                    cv.itemconfigure(st["ghost"], state="hidden")
                    if st["gwin"] is None:
                        g = tk.Toplevel(p)
                        g.overrideredirect(True)
                        try:
                            g.attributes("-topmost", True)
                        except tk.TclError:
                            pass
                        lb = tk.Label(g, image=tile_ph[q["i"]], bd=0)
                        lb.image = tile_ph[q["i"]]
                        lb.pack()
                        st["gwin"] = g
                    st["gwin"].geometry("+%d+%d" % (e.x_root - isz // 2, e.y_root - isz // 2))
                    return
                kill_gwin()
                cv.itemconfigure(st["ghost"], state="normal")
                cv.coords(st["ghost"], e.x, e.y)
                j = tile_at(e, True)
                if j is None:
                    cv.itemconfigure(hl, state="hidden")
                else:
                    put_hl(j)

        def on_release(e):
            q, st["p"] = st["p"], None
            self._dragging = False
            if not q:
                return
            if q["k"] == "close":
                if in_close(e):
                    self.close_panel()
            elif q["k"] == "gear":
                if in_gear(e):
                    self.open_settings()
            elif q["k"] == "edge":
                if not q["moved"] and q.get("blank") and self.d.get("close_blank"):
                    self.close_panel()
                    return
                if q["moved"]:
                    # トレイを動かしたら、合わせ点が重なる位置へ箱も動かす
                    _cx, _cy = anchor_offset(self.d.get("anchor_c", 0), self._box_rect[2], self._box_rect[3])
                    _ox, _oy = anchor_offset(self.d.get("anchor_o", 0), PW, PH)
                    self.d["x"], self.d["y"] = p.winfo_x() + _ox - _cx, p.winfo_y() + _oy - _cy
                    try:
                        self.win.geometry("+%d+%d" % (self.d["x"], self.d["y"]))
                    except tk.TclError:
                        pass
                    self._box_rect = (self.d["x"], self.d["y"], self._box_rect[2], self._box_rect[3])
                    self.app.save()
            elif q["k"] == "tile":
                if q["moved"]:
                    kill_gwin()
                    if st["ghost"] is not None:
                        cv.delete(st["ghost"])
                        st["ghost"] = None
                    cv.itemconfigure(hl, state="hidden")
                    if outside_panel(e):
                        # パネルの外で離した: 別の容器の上ならそこへ、それ以外はデスクトップへ(移動)
                        target = self.app.box_at(e.x_root, e.y_root, exclude=self)
                        if target is not None:
                            self.app.transfer(self, q["i"], target)
                        else:
                            self.remove_index(q["i"])
                        return
                    j = tile_at(e, True)
                    if j is not None and j != q["i"]:
                        self.reorder(q["i"], j)
                elif not self._launch_double() and tile_at(e) == q["i"]:
                    self._launch(items[q["i"]])

        def on_rclick(e):
            i = None if (in_close(e) or in_gear(e)) else tile_at(e)
            if i is not None:
                self._tile_menu(e, i)
            else:
                self._menu(e)

        cv.bind("<Motion>", on_motion)
        cv.bind("<Leave>", on_leave)
        cv.bind("<ButtonPress-1>", on_press)
        cv.bind("<Double-ButtonPress-1>", on_dpress)
        cv.bind("<B1-Motion>", on_drag)
        cv.bind("<ButtonRelease-1>", on_release)
        cv.bind("<Button-3>", on_rclick)
        self._dnd_register(cv)

        vx, vy, vw, vh = self._screen_box()
        # 閉じた箱の合わせ点(anchor_c)が、開いたトレイの合わせ点(anchor_o)に重なる位置。画面外に出るときだけずらす
        _bx, _by, _bw, _bh = self._box_rect
        _cx, _cy = anchor_offset(self.d.get("anchor_c", 0), _bw, _bh)
        _ox, _oy = anchor_offset(self.d.get("anchor_o", 0), PW, PH)
        x = max(vx + 8, min(_bx + _cx - _ox, vx + vw - PW - 8))
        y = max(vy + 8, min(_by + _cy - _oy, vy + vh - PH - 56))
        p.geometry("+%d+%d" % (x, y))
        p.bind("<Escape>", lambda _e: self.close_panel())
        self.panel = p
        # ラインで内側を塗らないときは、見えない受け皿を下に敷いて、内側もクリック・ドラッグ・ドロップに反応させる
        ins = 0   # 縁の内側すべてを受け皿にする

        def place_pc(px_, py_):
            if self._pc is not None:
                try:
                    self._pc.geometry("%dx%d+%d+%d" % (max(1, PW - 2 * ins), max(1, PH - 2 * ins),
                                                       px_ + ins, py_ + ins))
                except tk.TclError:
                    pass
        if skin == "line" and not self.d.get("fill"):
            pc = tk.Toplevel(self.app.root)
            pc.overrideredirect(True)
            pc.configure(bg=KEY_HEX, cursor="hand2")
            try:
                pc.attributes("-transparentcolor", KEY_HEX)
                pc.attributes("-alpha", 0.01)
                pc.attributes("-topmost", bool(self.d.get("topmost")))
            except tk.TclError:
                pass
            for seq, fn in (("<ButtonPress-1>", on_press), ("<Double-ButtonPress-1>", on_dpress),
                            ("<B1-Motion>", on_drag), ("<ButtonRelease-1>", on_release),
                            ("<Button-3>", on_rclick), ("<Motion>", on_motion)):
                pc.bind(seq, lambda e, fn=fn: fn(_Ev(e, ins, ins)))
            pc.bind("<Leave>", on_leave)
            catcher_shape(pc, PW, PH, R)
            self._dnd_register(pc)
            self._dnd_register(pc._cv)
            self._pc = pc
            place_pc(x, y)
            p.lift()
        self._out_since = None
        self._entered = False
        self._opened_at = time.time()
        self._had_focus = False
        try:
            self.win.withdraw()        # 開いている間は閉じた状態の箱を隠す(はみ出し防止)
            if self._catcher is not None:
                self._catcher.withdraw()
            p.focus_force()
            cv.focus_set()
        except tk.TclError:
            pass
        self.win.after(250, self._poll)

    def _poll(self):
        p = self.panel
        if not p:
            return
        try:
            outside = False
            busy = self._menu_open or self._dragging
            if self.d.get("close_outside") and not busy:
                if IS_WIN:
                    down = (_user32.GetAsyncKeyState(0x01) & 0x8000) or (_user32.GetAsyncKeyState(0x02) & 0x8000)
                    if down:
                        px, py = p.winfo_pointerxy()
                        x0, y0 = p.winfo_rootx(), p.winfo_rooty()
                        if not (x0 <= px < x0 + p.winfo_width() and y0 <= py < y0 + p.winfo_height()):
                            outside = True
                f = p.focus_displayof()
                inside = f is not None and f.winfo_toplevel() is p
                if inside:
                    self._had_focus = True
                elif self._had_focus and f is None:
                    outside = True
            if self.d.get("close_leave") and not busy:
                px, py = p.winfo_pointerxy()
                in_p = (p.winfo_rootx() <= px < p.winfo_rootx() + p.winfo_width()
                        and p.winfo_rooty() <= py < p.winfo_rooty() + p.winfo_height())
                bx, by, bw, bh = self._box_rect
                in_b = bx <= px < bx + bw and by <= py < by + bh
                if in_p:
                    self._entered = True
                grace = (not self._entered) and in_b and time.time() - self._opened_at < 1.5
                if in_p or grace:
                    self._out_since = None
                else:
                    if self._out_since is None:
                        self._out_since = time.time()
                    elif time.time() - self._out_since > 0.35:
                        outside = True
            if outside:
                self.close_panel()
                return
            self.win.after(40, self._poll)
        except tk.TclError:
            self.panel = None

    def close_panel(self, reshow=True):
        if self._pc is not None:
            try:
                self._pc.destroy()
            except tk.TclError:
                pass
            self._pc = None
        if self.panel:
            try:
                self.panel.destroy()
            except tk.TclError:
                pass
            self.panel = None
            self.panel_closed_at = time.time()
            self._tile_imgs = []
            self._dragging = False
            if reshow:
                try:
                    bw, bh = self._box_rect[2], self._box_rect[3]
                    x, y = self._clamp_xy(self.d["x"], self.d["y"], bw, bh)   # 画面外に出ないように
                    if (x, y) != (self.d["x"], self.d["y"]):
                        self.d["x"], self.d["y"] = x, y
                        self.app.save()
                    self.win.geometry("+%d+%d" % (x, y))
                    self.win.deiconify()
                    self.win.attributes("-topmost", bool(self.d.get("topmost")))
                    self._sync_catcher()
                except tk.TclError:
                    pass

    def _launch_double(self):
        mode = self.app.cfg.get("launch", "auto")
        return system_double_click() if mode == "auto" else mode == "double"

    def _cells_for(self, n, max_cols, max_rows):
        """開いたときの列数・行数。"""
        d = self.d
        n = max(1, n)
        mode = d.get("pl_mode", "square")
        if mode == "rows":
            cols = int(math.ceil(n / float(max(1, d.get("pl_n", 3)))))
        elif mode == "cols":
            cols = max(1, d.get("pl_n", 3))
        else:
            cols = int(math.ceil(math.sqrt(n)))
        cols = max(1, min(cols, n, max_cols))
        rows = int(math.ceil(n / float(cols)))
        if rows > max_rows:
            cols = max(1, min(max_cols, int(math.ceil(n / float(max_rows)))))
            rows = int(math.ceil(n / float(cols)))
        return cols, rows

    def _launch(self, path):
        self.close_panel()
        launch(path, self.win)

    def _plus(self):
        self.close_panel()
        self.add_dialog()

    def _tile_menu(self, e, i):
        path = self.d["items"][i]
        m = tk.Menu(self.panel, tearoff=0)
        m.add_command(label="起動", command=lambda: self._launch(path))
        m.add_command(label="前へ", command=lambda: self.move_index(i, -1))
        m.add_command(label="後ろへ", command=lambda: self.move_index(i, +1))
        m.add_command(label="保存場所を開く", command=lambda: reveal(path))
        m.add_separator()
        m.add_command(label="デスクトップへ出す" if self.owns(path) else "この容器から外す",
                      command=lambda: self.remove_index(i))
        self._popup(m, e.x_root, e.y_root)

    def destroy(self):
        self.close_panel()
        if self._catcher is not None:
            try:
                self._catcher.destroy()
            except tk.TclError:
                pass
        if self.settings and self.settings.winfo_exists():
            self.settings.destroy()
        self.win.destroy()


def anchor_offset(a, w, h):
    """9つの合わせ点(0=左上, 1=上中央, 2=右上, 3=左中央, 4=中央, 5=右中央, 6=左下, 7=下中央, 8=右下)の、四角の中での位置。"""
    a = a if isinstance(a, int) and 0 <= a <= 8 else 0
    return (a % 3) * w / 2.0, (a // 3) * h / 2.0


class AnchorPicker(tk.Canvas):
    """正方形に並べた9つの点から、合わせ点を1つ選ぶ部品。"""
    SZ = 66

    def __init__(self, parent, var):
        super().__init__(parent, width=self.SZ, height=self.SZ, bg="#ffffff", highlightthickness=1,
                         highlightbackground="#8a8a8a", cursor="hand2")
        self.var = var
        self.bind("<Button-1>", self._click)
        var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _pos(self, i):
        m = 12
        return m + (i % 3) * (self.SZ - 2 * m) / 2.0, m + (i // 3) * (self.SZ - 2 * m) / 2.0

    def _draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        try:
            cur = int(self.var.get())
        except (tk.TclError, ValueError):
            cur = 0
        for i in range(9):
            x, y = self._pos(i)
            if i == cur:
                self.create_oval(x - 7, y - 7, x + 7, y + 7, fill="#2f6fd0", outline="#1b4a96", width=2)
            else:
                self.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#b9b9b9", outline="")

    def _click(self, e):
        best = min(range(9), key=lambda i: (self._pos(i)[0] - e.x) ** 2 + (self._pos(i)[1] - e.y) ** 2)
        self.var.set(best)


# ---------------------------------------------------------------- 設定画面
class SettingsDialog(tk.Toplevel):
    PRESETS = [("1×1", 1, 1), ("2×1 横長", 2, 1), ("3×1 横長", 3, 1),
               ("1×2 縦長", 1, 2), ("2×2", 2, 2), ("3×2 横長", 3, 2),
               ("1×3 縦長", 1, 3), ("2×3 縦長", 2, 3), ("3×3", 3, 3)]

    def __init__(self, box):
        super().__init__(box.app.root)
        self.box = box
        d = box.d
        self.title("%s の設定" % d["name"])
        self.resizable(False, False)
        self._busy = True

        self.v_name = tk.StringVar(value=d["name"])
        self.v_style = tk.StringVar(value=d["style"])
        self.v_w = tk.IntVar(value=d["w"])
        self.v_h = tk.IntVar(value=d["h"])
        self.v_skin = tk.StringVar(value=SKIN_LABEL.get(d["skin"], "シンプル"))
        self.v_theme = tk.StringVar(value=d["theme"])
        self.v_top = tk.BooleanVar(value=bool(d.get("topmost")))
        self.v_open = tk.StringVar(value=d.get("open_on", "click"))
        self.v_showname = tk.BooleanVar(value=bool(d.get("show_name")))
        self.v_cleave = tk.BooleanVar(value=bool(d.get("close_leave")))
        self.v_coutside = tk.BooleanVar(value=bool(d.get("close_outside")))
        self.v_cblank = tk.BooleanVar(value=bool(d.get("close_blank")))
        self.v_size = tk.StringVar(value="")
        self.v_opts = {}
        self._opt_skin = None
        self.v_auto = tk.BooleanVar(value=autostart_get())
        self.v_plmode = tk.StringVar(value=d.get("pl_mode", "square"))
        self.v_pln = tk.IntVar(value=d.get("pl_n", 3))
        self.v_launch = tk.StringVar(value=box.app.cfg.get("launch", "auto"))
        self.v_cell = tk.IntVar(value=box.app.cfg["cell"])
        self.v_ac = tk.IntVar(value=d.get("anchor_c", 0))
        self.v_ao = tk.IntVar(value=d.get("anchor_o", 0))

        top = ttk.Frame(self, padding=(10, 10, 10, 0))
        top.grid(row=0, column=0, columnspan=2, sticky="we")
        ttk.Label(top, text="名前").pack(side="left")
        ttk.Entry(top, textvariable=self.v_name, width=22).pack(side="left", padx=(6, 12))
        ttk.Checkbutton(top, text="箱の名前を上端に表示する", variable=self.v_showname).pack(side="left")
        left = ttk.Frame(self, padding=10)
        left.grid(row=1, column=0, sticky="n")
        right = ttk.Frame(self, padding=(0, 10, 10, 10))
        right.grid(row=1, column=1, sticky="n")

        r = 0
        RoundButton(left, "放り込みの配置をふり直す", box.reshuffle, width=330, height=38,
                    family=box.app.ui_family).grid(row=r, column=0, columnspan=3, pady=(0, 8))
        r += 1
        fs = ttk.LabelFrame(left, text="並べ方", padding=6)
        fs.grid(row=r, column=0, columnspan=3, sticky="we", pady=(0, 6))
        for key, label, hint in STYLES:
            ttk.Radiobutton(fs, text="%s(%s)" % (label, hint), value=key, variable=self.v_style).pack(anchor="w")
        r += 1
        fk = ttk.LabelFrame(left, text="スキン", padding=6)
        fk.grid(row=r, column=0, columnspan=3, sticky="we", pady=2)
        ttk.Label(fk, text="見た目").grid(row=0, column=0, sticky="w")
        ttk.Combobox(fk, textvariable=self.v_skin, values=[l for _, l, _ in SKIN_LIST], state="readonly",
                     width=12).grid(row=0, column=1, sticky="w", padx=4, pady=1)
        ttk.Label(fk, text="色味").grid(row=1, column=0, sticky="w")
        self.cb_theme = ttk.Combobox(fk, textvariable=self.v_theme, values=variant_names(d["skin"]),
                                     state="readonly", width=12)
        self.cb_theme.grid(row=1, column=1, sticky="w", padx=4, pady=1)
        # スキン特有のオプションの行。無いスキンでも同じ高さを空けておく
        self.opt_row = ttk.Frame(fk, height=28)
        self.opt_row.grid(row=2, column=0, columnspan=2, sticky="we", pady=(4, 0))
        self.opt_row.pack_propagate(False)
        r += 1
        fo = ttk.LabelFrame(left, text="開く合図", padding=6)
        fo.grid(row=r, column=0, columnspan=3, sticky="we", pady=6)
        for key, label, hint in OPEN_ON:
            ttk.Radiobutton(fo, text="%s(%s)" % (label, hint), value=key, variable=self.v_open).pack(anchor="w")
        r += 1
        fa = ttk.LabelFrame(left, text="開きかた(閉じた箱の点を、開いたトレイの点に合わせる)", padding=(6, 2, 6, 4))
        fa.grid(row=r, column=0, columnspan=3, sticky="we", pady=(6, 0))
        ttk.Label(fa, text="閉じ").grid(row=0, column=0)
        ttk.Label(fa, text="開").grid(row=0, column=2)
        AnchorPicker(fa, self.v_ac).grid(row=1, column=0, padx=(24, 0))
        ttk.Label(fa, text="  →  ").grid(row=1, column=1)
        AnchorPicker(fa, self.v_ao).grid(row=1, column=2)
        ttk.Label(fa, text="画面外に出るときだけ\n自動でずれます", foreground="#666").grid(
            row=1, column=3, padx=8, sticky="s")
        r += 1
        fl = ttk.LabelFrame(left, text="入っているアプリ(ドラッグで順番を入れ替え)", padding=6)
        fl.grid(row=r, column=0, columnspan=3, sticky="we", pady=(8, 0))
        lf = ttk.Frame(fl)
        lf.pack()
        self.lb = tk.Listbox(lf, width=44, height=5, selectmode="extended", activestyle="none")
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.lb.yview)
        self.lb.config(yscrollcommand=sb.set)
        self.lb.pack(side="left")
        sb.pack(side="left", fill="y")
        self.lb.bind("<ButtonPress-1>", self._lb_press, add="+")
        self.lb.bind("<B1-Motion>", self._lb_drag)
        bf = ttk.Frame(fl)
        bf.pack(fill="x", pady=(6, 0))
        ttk.Button(bf, text="追加…", width=8, command=box.add_dialog).pack(side="left", padx=1)
        ttk.Button(bf, text="フォルダ…", width=8, command=lambda: box.add_dialog(folder=True)).pack(side="left", padx=1)
        ttk.Button(bf, text="外す", width=6, command=self._remove).pack(side="left", padx=1)
        ttk.Button(bf, text="↑", width=3, command=lambda: self._move(-1)).pack(side="left", padx=1)
        ttk.Button(bf, text="↓", width=3, command=lambda: self._move(+1)).pack(side="left", padx=1)

        # ---- 右: 閉じた状態のサイズ → 開いた状態 → 閉じる操作
        fz = ttk.LabelFrame(right, text="閉じた状態のサイズ(マス数)", padding=6)
        fz.pack(fill="x")
        pf = ttk.Frame(fz)
        pf.pack(fill="x")
        for i, (label, w, h) in enumerate(self.PRESETS):
            self._tbtn(pf, label, "%dx%d" % (w, h), self.v_size, lambda w=w, h=h: self._preset(w, h), 9).grid(
                row=i // 3, column=i % 3, padx=1, pady=1, sticky="we")
        sf = ttk.Frame(fz)
        sf.pack(fill="x", pady=(6, 0))
        ttk.Label(sf, text="幅").pack(side="left")
        ttk.Spinbox(sf, from_=1, to=MAX_CELLS, width=4, textvariable=self.v_w).pack(side="left", padx=(2, 10))
        ttk.Label(sf, text="高さ").pack(side="left")
        ttk.Spinbox(sf, from_=1, to=MAX_CELLS, width=4, textvariable=self.v_h).pack(side="left", padx=2)
        ttk.Label(sf, text="(最大%d)" % MAX_CELLS, foreground="#666").pack(side="left", padx=6)

        fo2 = ttk.LabelFrame(right, text="開いた状態", padding=6)
        fo2.pack(fill="x", pady=(8, 0))
        ttk.Label(fo2, text="マス数の決め方").pack(anchor="w")
        pm = ttk.Frame(fo2)
        pm.pack(fill="x", pady=2)
        for k, (val, lab) in enumerate(PL_MODES):
            self._tbtn(pm, lab, val, self.v_plmode, None, 10).grid(row=0, column=k, padx=1, sticky="we")
        pn = ttk.Frame(fo2)
        pn.pack(fill="x", pady=(2, 0))
        self.sp_pln = ttk.Spinbox(pn, from_=1, to=20, width=4, textvariable=self.v_pln)
        self.sp_pln.pack(side="left")
        self.lb_pln = ttk.Label(pn, text="")
        self.lb_pln.pack(side="left", padx=6)
        ttk.Label(fo2, text="アプリの起動(開いた状態・全容器共通)").pack(anchor="w", pady=(8, 0))
        for val, lab in (("auto", "PCの設定に合わせる"), ("single", "シングルクリック"), ("double", "ダブルクリック")):
            ttk.Radiobutton(fo2, text=lab, value=val, variable=self.v_launch).pack(anchor="w")

        fc = ttk.LabelFrame(right, text="閉じる操作(複数選べます)", padding=6)
        fc.pack(fill="x", pady=(8, 0))
        fixed = tk.BooleanVar(value=True)
        ttk.Checkbutton(fc, text="×ボタン・右クリックメニューから(固定)", variable=fixed, state="disabled").pack(anchor="w")
        for var, (_k, lab) in zip((self.v_cleave, self.v_coutside, self.v_cblank), CLOSE_OPTS):
            ttk.Checkbutton(fc, text=lab, variable=var).pack(anchor="w")
        fc2 = ttk.Frame(right)
        fc2.pack(fill="x", pady=(8, 0))
        ttk.Label(fc2, text="1マスの大きさ(px・全容器共通)").pack(side="left")
        ttk.Spinbox(fc2, from_=56, to=200, increment=8, width=5, textvariable=self.v_cell).pack(side="left", padx=6)
        ttk.Button(right, text="デスクトップのアイコン間隔に合わせる", command=self._fit_desktop).pack(
            fill="x", pady=(4, 0))
        ttk.Checkbutton(right, text="常に手前に表示", variable=self.v_top).pack(anchor="w", pady=(10, 0))
        if IS_WIN:
            ttk.Checkbutton(right, text="Windowsの起動時に自動で起動する(全体の設定)", variable=self.v_auto).pack(
                anchor="w", pady=(4, 0))
        ttk.Button(right, text="ヘルプ(ファイル構成・アンインストール・スキン追加)", command=lambda: show_help(self, restart=box.app.restart)).pack(
            fill="x", pady=(10, 0))
        ttk.Label(right, text="変更は「設定反映」を押すと反映されます", foreground="#666").pack(anchor="w", pady=(8, 0))
        bb = ttk.Frame(right)
        bb.pack(anchor="e", pady=(6, 0))
        self.btn_apply = ttk.Button(bb, text="設定反映", command=self._apply, state="disabled")
        self.btn_apply.pack(side="left", padx=(0, 6))
        ttk.Button(bb, text="閉じる", command=self.destroy).pack(side="left")

        self.v_skin.trace_add("write", self._on_skin)
        for v in (self.v_name, self.v_style, self.v_w, self.v_h, self.v_theme, self.v_top, self.v_cell, self.v_open,
                  self.v_showname, self.v_plmode, self.v_pln, self.v_launch,
                  self.v_cleave, self.v_coutside, self.v_cblank, self.v_auto, self.v_ac, self.v_ao):
            v.trace_add("write", self._changed)
        self.reload_list()
        self._sync_options(d["skin"])
        self._sync_size()
        self._sync_pl()
        self._busy = False
        self.bind("<Escape>", lambda _e: self.destroy())
        self._place_beside_box()

    def _place_beside_box(self):
        """容器に重ならないよう、右隣(入らなければ左隣、それも無理なら左上)に出す。"""
        try:
            self.update_idletasks()
            dw, dh = self.winfo_reqwidth(), self.winfo_reqheight()
            sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
            bx, by = self.box.d["x"], self.box.d["y"]
            bw, _ = self.box.size()
            x = bx + bw + 24
            if x + dw > sw - 8:
                x = bx - dw - 24
            if x < 8:
                x = 40
            y = max(8, min(by, sh - dh - 64))
            self.geometry("+%d+%d" % (x, y))
        except tk.TclError:
            pass

    @staticmethod
    def _tbtn(parent, text, value, var, cmd, width):
        """選んだものだけ、くぼんで色が付くボタン。"""
        return tk.Radiobutton(parent, text=text, value=value, variable=var, indicatoron=False, width=width,
                              selectcolor="#b9d2f3", relief="raised", offrelief="raised", overrelief="raised",
                              bd=2, padx=2, pady=3, command=cmd)

    def _sync_options(self, skin):
        """スキンのオプションを、名前で選ぶプルダウンとして並べる(スキンが変わったときに作り直す)。"""
        self._opt_skin = skin
        for w in self.opt_row.winfo_children():
            w.destroy()
        self.v_opts = {}
        cur = self.box.d.get("opts", {})
        groups = option_groups(skin)
        for g, ch, df in groups:
            var = tk.StringVar(value=cur.get(g) if cur.get(g) in ch else df)
            self.v_opts[g] = var
            row = ttk.Frame(self.opt_row)
            row.pack(fill="x", pady=1)
            ttk.Label(row, text=g, width=8).pack(side="left")
            ttk.Combobox(row, textvariable=var, values=ch, state="readonly", width=16).pack(side="left")
            var.trace_add("write", self._changed)
        self.opt_row.configure(height=max(28, 28 * len(groups)))

    def _sync_size(self):
        try:
            key = "%dx%d" % (int(self.v_w.get()), int(self.v_h.get()))
        except (tk.TclError, ValueError):
            return
        self.v_size.set(key if key in ["%dx%d" % (w, h) for _l, w, h in self.PRESETS] else "")

    def _sync_pl(self):
        mode = self.v_plmode.get()
        self.sp_pln.configure(state="disabled" if mode == "square" else "normal")
        self.lb_pln.configure(text={"rows": "マス(縦=行数)を固定", "cols": "マス(横=列数)を固定"}.get(mode, "(縦横が近くなるよう自動)"))

    def _preset(self, w, h):
        self.v_w.set(w)
        self.v_h.set(h)

    def _on_skin(self, *_):
        if self._busy:
            return
        skin = SKIN_BY_LABEL.get(self.v_skin.get(), "simple")
        names = variant_names(skin)
        self.cb_theme.configure(values=names)
        if skin != self._opt_skin:
            self._sync_options(skin)
        if self.v_theme.get() not in names:
            self.v_theme.set(names[0])  # ここで _changed も呼ばれる
        else:
            self._changed()

    def _view_sig(self, cell):
        """見た目に関わる設定の一覧。これが変わらない変更(名前だけ書き換えたとき)は、箱やトレイを作り直さない。"""
        d = self.box.d
        keys = ("style", "w", "h", "skin", "theme", "opts", "fill", "glass", "carton_flaps", "pbag_visible", "topmost",
                "open_on", "show_name", "pl_mode", "pl_n", "close_leave", "close_outside", "close_blank",
                "anchor_c", "anchor_o")
        sig = [repr(d.get(k)) for k in keys] + [cell]
        if d.get("show_name"):
            sig.append(d.get("name"))        # 名前をトレイに表示するときだけ、名前も見た目に関わる
        return tuple(sig)

    def _changed(self, *_):
        """項目を変えただけでは反映しない。「設定反映」を押したときに、_apply で反映する。"""
        if self._busy:
            return
        self._sync_size()
        self._sync_pl()
        try:
            self.btn_apply.configure(state="normal")
        except tk.TclError:
            pass

    def _apply(self):
        if self._busy:
            return
        d = self.box.d
        before = self._view_sig(self.box.app.cfg["cell"])
        try:
            w, h, cell = int(self.v_w.get()), int(self.v_h.get()), int(self.v_cell.get())
            int(self.v_pln.get())
        except (tk.TclError, ValueError):
            messagebox.showinfo(APP_NAME, "マス数や大きさの欄には、数字を入れてください。", parent=self)
            return
        d["name"] = self.v_name.get().strip()[:40] or d["name"]
        d["style"] = self.v_style.get() if self.v_style.get() in STYLE_KEYS else "grid"
        d["w"], d["h"] = max(1, min(MAX_CELLS, w)), max(1, min(MAX_CELLS, h))
        d["skin"] = SKIN_BY_LABEL.get(self.v_skin.get(), "simple")
        names = variant_names(d["skin"])
        d["theme"] = self.v_theme.get() if self.v_theme.get() in names else names[0]
        o = dict(d.get("opts", {}))
        for g, var in self.v_opts.items():
            o[g] = var.get()
        d["opts"] = o
        normalize_opts(d)
        d["close_leave"] = bool(self.v_cleave.get())
        d["close_outside"] = bool(self.v_coutside.get())
        d["close_blank"] = bool(self.v_cblank.get())
        d["anchor_c"] = _clamp(self.v_ac.get(), 0, 8, 0)
        d["anchor_o"] = _clamp(self.v_ao.get(), 0, 8, 0)
        self._sync_size()
        self._sync_pl()
        if IS_WIN and bool(self.v_auto.get()) != autostart_get():
            autostart_set(bool(self.v_auto.get()))
        d["topmost"] = bool(self.v_top.get())
        d["open_on"] = self.v_open.get() if self.v_open.get() in OPEN_KEYS else "click"
        d["show_name"] = bool(self.v_showname.get())
        d["pl_mode"] = self.v_plmode.get() if self.v_plmode.get() in PL_KEYS else "square"
        try:
            d["pl_n"] = max(1, min(20, int(self.v_pln.get())))
        except (tk.TclError, ValueError):
            pass
        self.box.app.cfg["launch"] = self.v_launch.get() if self.v_launch.get() in ("auto", "single", "double") else "auto"
        cell = max(56, min(200, cell))
        self.title("%s の設定" % d["name"])
        self.btn_apply.configure(state="disabled")
        if self._view_sig(cell) == before and cell == self.box.app.cfg["cell"]:
            # 名前だけの変更など。見た目は変わらないので、保存だけにする
            self.box.app.save()
            return
        fw = self.focus_get()
        if cell != self.box.app.cfg["cell"]:
            self.box.app.cfg["cell"] = cell
            self.box.app.refresh_all()
        else:
            self.box.refresh()
        self.box.app.save()
        if self.box.panel:                 # 開いたまま、変更を反映する
            self.box.close_panel(reshow=False)
            self.box.open_panel(force=True)
            if fw is not None:             # トレイを開き直すと、入力の位置がトレイへ移るので、元の欄に戻す
                def back(w=fw):
                    try:
                        if w.winfo_exists():
                            w.focus_force()
                    except tk.TclError:
                        pass
                self.after(30, back)

    def _fit_desktop(self):
        px = desktop_cell_px()
        if px is None:
            messagebox.showinfo(APP_NAME, "デスクトップのアイコン間隔を読み取れませんでした。\n手動で数値を入れてください。", parent=self)
            return
        self.v_cell.set(px)

    def _lb_press(self, e):
        self._drag_i = self.lb.nearest(e.y)

    def _lb_drag(self, e):
        i = getattr(self, "_drag_i", None)
        if i is None:
            return "break"
        j = self.lb.nearest(e.y)
        if j != i and 0 <= j < len(self.box.d["items"]):
            self.box.reorder(i, j)
            self.lb.selection_clear(0, "end")
            self.lb.selection_set(j)
            self._drag_i = j
        return "break"

    def reload_list(self):
        self.lb.delete(0, "end")
        for p in self.box.d["items"]:
            self.lb.insert("end", "%s   —   %s" % (display_name(p), p))

    def _remove(self):
        for i in sorted(self.lb.curselection(), reverse=True):
            self.box.remove_index(i)

    def _move(self, delta):
        sel = list(self.lb.curselection())
        if len(sel) != 1:
            return
        j = self.box.move_index(sel[0], delta)
        self.lb.selection_clear(0, "end")
        self.lb.selection_set(j)


# ---------------------------------------------------------------- アプリ本体
class App:
    def __init__(self):
        self.root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
        log_info("起動 v%s / python %s / tkinterdnd2 %s / tkdnd %s" % (
            APP_VERSION, sys.version.split()[0], "あり" if HAS_DND else "なし",
            getattr(self.root, "TkdndVersion", None)))
        self.root.withdraw()
        self.root.title(APP_NAME)
        self.root.report_callback_exception = self._cb_exc
        fams = set(tkfont.families(self.root))
        self.ui_family = next((f for f in ("Yu Gothic UI", "Meiryo UI", "Segoe UI") if f in fams), "TkDefaultFont")
        self.cfg = load_config()
        err = self.cfg.get("load_error")
        if err and not err["backup"]:
            # 控えを残せないまま進むと元の設定を上書きするため、何も保存せずに終了する
            messagebox.showerror(APP_NAME, "設定ファイルを読み込めないため、終了します。\n"
                                 "設定ファイルは変更していません。\n\n%s\n\n"
                                 "ほかのアプリが開いていないか確認して、起動し直してください。" % CONFIG_PATH)
            self.root.destroy()
            sys.exit(1)
        if self.cfg.get("first_run"):
            # 初回起動の既定値: 1マスの大きさはデスクトップのアイコン間隔に合わせ、Windows起動時の自動起動をオンにする
            px = desktop_cell_px()
            if px:
                self.cfg["cell"] = _clamp(px, 56, 200, 96)
            if IS_WIN:
                autostart_set(True)
        self.boxes = []
        self.tray = None
        self._empty = None
        for d in self.cfg["containers"]:
            self.boxes.append(Box(self, d))
        if not self.boxes and self.cfg.get("first_run"):
            self.new_box()          # 初回起動だけ1つ用意する。以後は0個のままにする
        autostart_refresh()
        self.start_tray()
        self._update_empty()
        if err:
            self.root.after(300, lambda: self.notify_load_error(err))
        if relocation_applies(declined=self.cfg.get("relocate") == "declined") and "--relocated" not in sys.argv and "--restart" not in sys.argv:
            self.root.after(900, self.offer_relocation)

    def notify_load_error(self, err):
        what = ("読み込めない箱が %d 個あったので、飛ばしました。" % err["skipped"] if err["skipped"]
                else "設定ファイルが壊れていて、読み込めませんでした。")
        messagebox.showwarning(APP_NAME, "%s\n\n元の設定は、次の名前で残しています。\n%s\n\n"
                               "箱に入れたファイルは、次のフォルダに残っています。\n%s" % (what, err["backup"], BOXES_ROOT))

    def _cb_exc(self, et, ev, tb):
        _excepthook(et, ev, tb)

    def save(self):
        if getattr(self, "_tidied", False):
            return
        save_config(self.cfg)

    def offer_relocation(self):
        """exeを専用の置き場所へ移すかを確認し、移すなら、コピーして起動し直す。"""
        dst = install_exe_path()
        ok = messagebox.askyesno(APP_NAME, (
            "AppBoxを専用の置き場所へ移しますか?\n\n"
            "移し先: %s\n\n"
            "・exeをコピーして、そこから起動し直します\n"
            "・いまのexe(%s)と、それを指すデスクトップのショートカットは、移したあとで削除します\n"
            "    (同じフォルダにあるほかのファイルは消しません)\n"
            "・自動起動をオンにしている場合は、移し先へ向け直します\n"
            "・スタートメニューにAppBoxを追加します\n\n"
            "「いいえ」を選ぶと、今後は聞きません。") % (dst, sys.executable))
        if not ok:
            self.cfg["relocate"] = "declined"
            self.save()
            return
        try:
            os.makedirs(install_dir(), exist_ok=True)
            shutil.copy2(sys.executable, dst)
        except Exception as e:
            log_exc("relocate copy")
            messagebox.showwarning(APP_NAME, "移せませんでした。このまま使います。\n%s" % e)
            return
        try:
            old_lnk = os.path.join(start_menu_dir(), "AppBox.lnk")
            if os.path.exists(old_lnk):
                os.remove(old_lnk)
            make_shortcut(dst, start_menu_dir())
        except Exception:
            log_exc("relocate startmenu")
        try:
            self.save()
            # 作業フォルダを移し先にする(指定しないと、元のexeのフォルダを掴んだままになり、削除できない)
            subprocess.Popen([dst, "--relocated", "--cleanup", sys.executable], close_fds=True, cwd=os.path.dirname(dst),
                             creationflags=0x00000008 | 0x00000200)     # DETACHED_PROCESS | NEW_PROCESS_GROUP
        except Exception as e:
            log_exc("relocate launch")
            messagebox.showwarning(APP_NAME, "移し先から起動できませんでした。\n%s" % e)
            return
        self.quit()

    def tidy_up(self):
        """アプリを片付ける: 内容を説明して確認してから、自動起動の解除・中身の返却・設定の削除をして終了する。"""
        n_items = sum(len(b.d["items"]) for b in self.boxes)
        win = tk.Toplevel(self.root)
        win.title("アプリを片付ける")
        win.resizable(False, False)
        win.attributes("-topmost", True)
        text = ("AppBoxを使い終えるための片付けです。次のことを、上から順に行います。\n\n"
                "1. すべての容器の中身(いま %d 個)を、デスクトップへ戻す\n"
                "    同じ名前があれば「(2)」のような番号を付けます。1つでも戻せなければ、ここで中止します。\n"
                "2. 容器(%d 個)をすべて削除する\n"
                "3. Windowsの自動起動の登録を解除する\n"
                "4. 設定ファイルとログを削除する\n"
                "    保存先: %s\n"
                "5. AppBoxを終了する\n"
                "    (自作スキンの画像フォルダがあれば、消さずに残します)\n\n"
                "%s\n"
                "この操作は元に戻せません(箱の見た目などの設定が消えます)。") % (
            n_items, len(self.boxes), DATA_DIR,
            ("終了後に、このAppBox本体(%s)と、スタートメニューのショートカットも削除します。" % install_dir())
            if (IS_WIN and getattr(sys, "frozen", False) and is_installed_here())
            else "AppBox本体のファイル(.exe や .pyw)は消しません。終了後に、ご自身で削除してください。")
        ttk.Label(win, text=text, justify="left", padding=(18, 14, 18, 8)).pack()
        bf = ttk.Frame(win, padding=(18, 0, 18, 14))
        bf.pack(anchor="e")
        res = {"go": False}

        def go():
            res["go"] = True
            win.destroy()
        ttk.Button(bf, text="キャンセル", command=win.destroy).pack(side="right", padx=4)
        ttk.Button(bf, text="片付けを実行", command=go).pack(side="right", padx=4)
        win.bind("<Escape>", lambda _e: win.destroy())
        win.grab_set()
        self.root.wait_window(win)
        if not res["go"]:
            return
        fails = []
        for b in list(self.boxes):
            fails += b.release_all()
            b.changed()
        if fails:
            messagebox.showwarning(APP_NAME, "デスクトップへ戻せないものがあるため、片付けを中止しました。\n\n" + "\n".join(
                "%s\n  (%s)" % (os.path.basename(pth), e) for pth, e in fails[:5]))
            return
        for b in list(self.boxes):
            try:
                b.destroy()
            except Exception:
                log_exc("tidy destroy")
        self.boxes.clear()
        self.cfg["containers"] = []
        self._tidied = True
        if IS_WIN:
            try:
                autostart_set(False)
            except Exception:
                log_exc("tidy autostart")
        left = []
        try:
            if os.path.isdir(BOXES_ROOT):
                for name in os.listdir(BOXES_ROOT):
                    try:
                        os.rmdir(os.path.join(BOXES_ROOT, name))
                    except OSError:
                        left.append(os.path.join(BOXES_ROOT, name))
                try:
                    os.rmdir(BOXES_ROOT)
                except OSError:
                    pass
            files = [CONFIG_PATH, CONFIG_PATH + ".tmp", LOG_PATH]
            if os.path.isdir(DATA_DIR):
                files += [os.path.join(DATA_DIR, n) for n in os.listdir(DATA_DIR)
                          if n.startswith(BROKEN_PREFIX) and n.endswith(".json")]
            for f in files:
                try:
                    os.remove(f)
                except FileNotFoundError:
                    pass
            try:
                os.rmdir(DATA_DIR)
            except OSError:
                pass
        except Exception:
            log_exc("tidy files")
        gone_self = False
        if IS_WIN and getattr(sys, "frozen", False) and is_installed_here():
            try:
                lnk = os.path.join(start_menu_dir(), "AppBox.lnk")
                if os.path.exists(lnk):
                    os.remove(lnk)
                subprocess.Popen(["cmd", "/c", "ping -n 4 127.0.0.1 >nul & del /f /q \"%s\" & rmdir \"%s\"" % (
                    sys.executable, install_dir())], creationflags=0x08000000 | 0x00000008, close_fds=True)
                gone_self = True
            except Exception:
                log_exc("tidy self")
        msg = "片付けが終わりました。AppBoxを終了します。" + (
            "\nAppBox本体も、終了後に削除されます。" if gone_self else "\nAppBox本体のファイルは、ご自身で削除してください。")
        if left:
            msg += "\n\n中身が残っていたため消さなかった場所:\n" + "\n".join(left[:5])
        messagebox.showinfo(APP_NAME, msg)
        self.quit()

    def new_box(self):
        d = new_container(len(self.boxes))
        self.cfg["containers"].append(d)
        b = Box(self, d)
        self.boxes.append(b)
        self.save()
        self._update_empty()
        b.open_settings()

    def remove_box(self, box):
        try:
            self._remove_box(box)
        except Exception as e:
            log_exc("remove_box")
            messagebox.showerror(APP_NAME, "容器を削除できませんでした。\n%s" % e)

    def _remove_box(self, box):
        if not messagebox.askyesno(APP_NAME, "「%s」を削除しますか?\n中に入れたものは、すべてデスクトップへ戻します。" % box.d["name"],
                                   parent=box.panel or box.win):
            return
        fails = box.release_all()
        if fails:
            box.changed()
            messagebox.showwarning(APP_NAME, "デスクトップへ戻せないものがあるため、削除を中止しました。\n\n" + "\n".join(
                "%s\n  (%s)" % (os.path.basename(p), e) for p, e in fails[:5]), parent=box.panel or box.win)
            return
        self.cfg["containers"].remove(box.d)
        self.boxes.remove(box)
        box.destroy()
        self.save()
        self._update_empty()

    def box_at(self, x, y, exclude=None):
        """画面上の座標にある(見えている)容器。開いている容器はその一覧、閉じていれば箱本体。"""
        for b in self.boxes:
            if b is exclude:
                continue
            try:
                w = b.panel if b.panel else b.win
                if not w.winfo_viewable():
                    continue
                if (w.winfo_rootx() <= x < w.winfo_rootx() + w.winfo_width()
                        and w.winfo_rooty() <= y < w.winfo_rooty() + w.winfo_height()):
                    return b
            except tk.TclError:
                continue
        return None

    def transfer(self, src, i, dst):
        """容器から容器へ(移動)。専用フォルダの中身は実ファイルも移す。"""
        path = src.d["items"][i]
        newp = path
        if src.owns(path):
            try:
                newp = move_into(path, dst.folder)
            except Exception as e:
                log_exc("transfer: " + path)
                messagebox.showwarning(APP_NAME, "移せませんでした。\n%s\n\n%s" % (path, e), parent=src.win)
                return
        del src.d["items"][i]
        if _norm(newp) not in {_norm(x) for x in dst.d["items"]}:
            dst.d["items"].append(newp)
        src.changed()
        dst.changed()

    # --- 容器が0個のとき・トレイ
    def start_tray(self):
        try:
            import pystray
        except Exception:
            return
        try:
            im = app_icon_image(64)
            menu = pystray.Menu(
                pystray.MenuItem("新しい容器を作る", lambda *a: self.root.after(0, self.new_box)),
                pystray.MenuItem("アプリを片付ける…", lambda *a: self.root.after(0, self.tidy_up)),
                pystray.MenuItem("終了", lambda *a: self.root.after(0, self.quit)))
            self.tray = pystray.Icon(APP_NAME, im, APP_NAME, menu)
            self.tray.run_detached()
        except Exception:
            log_exc("tray")
            self.tray = None

    def _update_empty(self):
        """容器が0個で、トレイも無いときだけ、操作用の小さなウィンドウを出す。"""
        need = (not self.boxes) and self.tray is None
        if need and self._empty is None:
            w = tk.Toplevel(self.root)
            w.title(APP_NAME)
            w.resizable(False, False)
            ttk.Label(w, text="容器がありません", padding=(24, 16, 24, 6)).pack()
            bf = ttk.Frame(w, padding=(12, 0, 12, 14))
            bf.pack()
            ttk.Button(bf, text="新しい容器を作る", command=self.new_box).pack(side="left", padx=4)
            ttk.Button(bf, text="アプリを片付ける…", command=self.tidy_up).pack(side="left", padx=4)
            ttk.Button(bf, text="終了", command=self.quit).pack(side="left", padx=4)
            w.protocol("WM_DELETE_WINDOW", self.quit)
            self._empty = w
        elif not need and self._empty is not None:
            try:
                self._empty.destroy()
            except tk.TclError:
                pass
            self._empty = None

    def refresh_all(self):
        for b in self.boxes:
            b.refresh()

    def restart(self):
        """AppBoxを起動し直す(追加したスキンの読み込みなど)。新しいプロセスは、このプロセスの終了を待ってから動く。"""
        try:
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--restart"]
            else:
                exe = sys.executable
                if IS_WIN and exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
                    exe = exe[:-10] + "pythonw.exe"
                cmd = [exe, os.path.abspath(__file__), "--restart"]
            kw = {"creationflags": 0x08000000 | 0x00000008} if IS_WIN else {}
            subprocess.Popen(cmd, close_fds=True, cwd=DATA_DIR if os.path.isdir(DATA_DIR) else None, **kw)
        except Exception as e:
            log_exc("restart")
            messagebox.showwarning(APP_NAME, "再起動できませんでした。\n%s\nいちど終了して、起動し直してください。" % e)
            return
        self.quit()

    def quit(self):
        self.save()
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


def _single_instance(wait=0.0):
    """二重起動の防止。wait秒までは、前のプロセスの終了を待つ(置き場所への移動直後に使う)。"""
    if not IS_WIN:
        return True
    t0 = time.time()
    try:
        while True:
            h = _kernel32.CreateMutexW(None, False, "AppBoxLauncher_SingleInstance")
            if ctypes.GetLastError() != 183:  # ERROR_ALREADY_EXISTS
                _single_instance.handle = h
                return True
            try:
                _kernel32.CloseHandle(h)
            except Exception:
                pass
            if time.time() - t0 >= wait:
                return False
            time.sleep(0.3)
    except Exception:
        pass
    return True


def _leave_start_folder():
    """起動したフォルダ(解凍したフォルダなど)を、作業フォルダとして掴んだままにしない。掴んでいると、そのフォルダを消せない。"""
    for d in (DATA_DIR, os.path.expanduser("~")):
        try:
            os.makedirs(d, exist_ok=True)
            os.chdir(d)
            return
        except OSError:
            continue


def main():
    _leave_start_folder()
    if not _single_instance(wait=15.0 if ("--relocated" in sys.argv or "--restart" in sys.argv) else 0.0):
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showinfo(APP_NAME, "AppBoxはすでに起動しています。\n箱が見えないときは、タスクトレイのAppBoxのアイコンから操作できます。")
            r.destroy()
        except Exception:
            pass
        return
    try:
        app = App()
        old = cmd_arg("--cleanup")
        if old:
            import threading
            threading.Thread(target=cleanup_old_exe, args=(old,), daemon=True).start()
        app.run()
    except Exception:
        log_exc("main")
        raise


if __name__ == "__main__":
    main()
