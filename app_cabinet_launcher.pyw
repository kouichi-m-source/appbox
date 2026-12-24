# -*- coding: utf-8 -*-
"""
AppCabinet ランチャー
-----------------
デスクトップに置く「アプリの入れ物」。閉じた状態でも中のアプリが見え、
クリックするとデスクトップのように全アプリが並んで開く。

・閉じた状態のサイズ: 1×1 / 2×1(横長) / 1×2(縦長) / 2×2 など自由
・並べ方: 整列 / 重ね並べ / 放り込み(設定画面で切り替え)
・スキン: シンプル / ライン / 木箱 / 缶箱 / 氷・ガラス / 布袋(閉じた状態も開いた状態も同じ見た目)
・容器は何個でも作れる。右クリックで設定・追加・削除

必要なもの: Python 3.9 以上 + Pillow (pip install pillow)
あると便利: tkinterdnd2 (pip install tkinterdnd2) → ファイルのドラッグ&ドロップで追加できる

本体は appcabinet/ フォルダにある(このファイルは起動の入口)。
設定の保存先: %APPDATA%\\AppCabinet\\config.json (エラーは同じ場所の error.log)
"""
import os
import sys
import time
import ctypes
import tkinter as tk
from tkinter import messagebox

from appcabinet import migrate

# 保存データを移すのは、二重起動でないと分かってから。ほかの部分は読み込むと保存先が決まるので、main の中で読み込む
MUTEXES = ("AppCabinetLauncher_SingleInstance", migrate.OLD_MUTEX)    # 改名前の版とも同時に動かさない


def _single_instance(wait=0.0):
    """二重起動の防止。wait秒までは、前のプロセスの終了を待つ(置き場所への移動直後に使う)。"""
    if sys.platform != "win32":
        return True
    t0 = time.time()
    try:
        from ctypes import wintypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
        k32.CreateMutexW.restype = wintypes.HANDLE
        k32.CloseHandle.argtypes = [wintypes.HANDLE]
        while True:
            held, running = [], False
            for name in MUTEXES:
                held.append(k32.CreateMutexW(None, False, name))
                running = running or ctypes.get_last_error() == 183  # ERROR_ALREADY_EXISTS
            if not running:
                _single_instance.handles = held
                return True
            for h in held:
                k32.CloseHandle(h)
            if time.time() - t0 >= wait:
                return False
            time.sleep(0.3)
    except Exception:
        pass
    return True


def _leave_start_folder(*dirs):
    """起動したフォルダ(解凍したフォルダなど)を、作業フォルダとして掴んだままにしない。掴んでいると、そのフォルダを消せない。"""
    for d in dirs:
        try:
            os.makedirs(d, exist_ok=True)
            os.chdir(d)
            return
        except OSError:
            continue


def main():
    _leave_start_folder(os.path.expanduser("~"))     # 旧保存先を掴んでいると、移せない
    if not _single_instance(wait=15.0 if ("--relocated" in sys.argv or "--restart" in sys.argv) else 0.0):
        try:
            r = tk.Tk()
            r.withdraw()
            messagebox.showinfo("AppCabinet", "AppCabinet(または改名前の版)はすでに起動しています。\n"
                                "箱が見えないときは、タスクトレイのアイコンから操作できます。")
            r.destroy()
        except Exception:
            pass
        return
    try:
        from appcabinet.common import DATA_DIR
        from appcabinet.system import cleanup_old_exe, cmd_arg
        from appcabinet.app import App
        _leave_start_folder(DATA_DIR, os.path.expanduser("~"))
        app = App()
        old = cmd_arg("--cleanup")
        if old:
            import threading
            threading.Thread(target=cleanup_old_exe, args=(old,), daemon=True).start()
        app.run()
    except Exception:
        from appcabinet.common import log_exc
        log_exc("main")
        raise


if __name__ == "__main__":
    main()
