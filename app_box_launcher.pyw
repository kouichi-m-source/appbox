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

本体は appbox/ フォルダにある(このファイルは起動の入口)。
設定の保存先: %APPDATA%\\AppBox\\config.json (エラーは同じ場所の error.log)
"""
import os
import sys
import time
import ctypes
import tkinter as tk
from tkinter import messagebox

from appbox.common import APP_NAME, DATA_DIR, IS_WIN, log_exc
from appbox.icons import _kernel32
from appbox.system import cleanup_old_exe, cmd_arg
from appbox.app import App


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
