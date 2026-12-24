"""画面の情報、自動起動、ファイルの移動、専用の置き場所への移動。"""
import os
import sys
import time
import subprocess
import ctypes
import shutil
from tkinter import messagebox

from . import migrate
from .common import APP_NAME, DATA_DIR, IS_WIN, entry_path, log_exc, log_info
from .icons import display_name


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
    sc = entry_path()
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


def takeover_autostart():
    """改名前の名前で自動起動を登録していたら、新しい名前へ登録し直す。"""
    if not IS_WIN:
        return
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, AUTOSTART_KEY, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
            try:
                winreg.QueryValueEx(k, migrate.OLD_NAME)
            except FileNotFoundError:
                return
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, autostart_command())
            winreg.DeleteValue(k, migrate.OLD_NAME)
    except Exception:
        log_exc("takeover_autostart")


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
    return os.path.join(install_dir(), "AppCabinet.exe")


def start_menu_dir():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                        "Microsoft", "Windows", "Start Menu", "Programs")


def remove_old_install():
    """新しい置き場所から動いているときに、改名前の置き場所のexeとショートカットを片付ける。"""
    old_dir = os.path.join(os.path.dirname(install_dir()), migrate.OLD_NAME)
    old_exe = os.path.join(old_dir, migrate.OLD_EXE)
    try:
        if os.path.isfile(old_exe):
            os.remove(old_exe)
        if os.path.isdir(old_dir) and not os.listdir(old_dir):
            os.rmdir(old_dir)
        old_lnk = os.path.join(start_menu_dir(), migrate.OLD_LNK)
        if os.path.isfile(old_lnk):
            os.remove(old_lnk)
            if not os.path.isfile(os.path.join(start_menu_dir(), APP_NAME + ".lnk")):
                make_shortcut(install_exe_path(), start_menu_dir())
    except OSError:
        log_exc("remove_old_install")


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
        log_exc("cleanup_old_exe shortcuts")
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
