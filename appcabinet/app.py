"""アプリ本体。"""
import os
import sys
import subprocess
import shutil
import tkinter as tk
from tkinter import ttk, messagebox, font as tkfont

from . import migrate
from .common import (
    APP_NAME, APP_VERSION, CONFIG_PATH, DATA_DIR, DND_ERROR, HAS_DND, IS_WIN, LOG_PATH, TkinterDnD, _clamp,
    _excepthook, entry_path, log_exc, log_info,
)
from .system import (
    BOXES_ROOT, _norm, autostart_refresh, autostart_set, desktop_cell_px, install_dir,
    install_exe_path, is_installed_here, make_shortcut, move_into, relocation_applies,
    remove_old_install, start_menu_dir, takeover_autostart,
)
from .widgets import app_icon_image
from .config import BROKEN_PREFIX, load_config, new_container, save_config
from .box import Box


# ---------------------------------------------------------------- アプリ本体
class App:
    def __init__(self):
        self.root = TkinterDnD.Tk() if HAS_DND else tk.Tk()
        log_info("起動 v%s / python %s / tkinterdnd2 %s / tkdnd %s" % (
            APP_VERSION, sys.version.split()[0], "あり" if HAS_DND else "なし",
            getattr(self.root, "TkdndVersion", None)))
        if DND_ERROR:
            log_info("tkinterdnd2 を読み込めません\n" + DND_ERROR)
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
        for note in migrate.notes:
            log_info(note)
        takeover_autostart()
        autostart_refresh()
        if getattr(sys, "frozen", False) and is_installed_here():
            remove_old_install()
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
            "AppCabinetを専用の置き場所へ移しますか?\n\n"
            "移し先: %s\n\n"
            "・exeをコピーして、そこから起動し直します\n"
            "・いまのexe(%s)と、それを指すデスクトップのショートカットは、移したあとで削除します\n"
            "    (同じフォルダにあるほかのファイルは消しません)\n"
            "・自動起動をオンにしている場合は、移し先へ向け直します\n"
            "・スタートメニューにAppCabinetを追加します\n\n"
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
            old_lnk = os.path.join(start_menu_dir(), "AppCabinet.lnk")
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
        text = ("AppCabinetを使い終えるための片付けです。次のことを、上から順に行います。\n\n"
                "1. すべての容器の中身(いま %d 個)を、デスクトップへ戻す\n"
                "    同じ名前があれば「(2)」のような番号を付けます。1つでも戻せなければ、ここで中止します。\n"
                "2. 容器(%d 個)をすべて削除する\n"
                "3. Windowsの自動起動の登録を解除する\n"
                "4. 設定ファイルとログを削除する\n"
                "    保存先: %s\n"
                "5. AppCabinetを終了する\n"
                "    (自作スキンの画像フォルダがあれば、消さずに残します)\n\n"
                "%s\n"
                "この操作は元に戻せません(箱の見た目などの設定が消えます)。") % (
            n_items, len(self.boxes), DATA_DIR,
            ("終了後に、このAppCabinet本体(%s)と、スタートメニューのショートカットも削除します。" % install_dir())
            if (IS_WIN and getattr(sys, "frozen", False) and is_installed_here())
            else "AppCabinet本体のファイル(.exe や .pyw)は消しません。終了後に、ご自身で削除してください。")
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
                lnk = os.path.join(start_menu_dir(), "AppCabinet.lnk")
                if os.path.exists(lnk):
                    os.remove(lnk)
                subprocess.Popen(["cmd", "/c", "ping -n 4 127.0.0.1 >nul & del /f /q \"%s\" & rmdir \"%s\"" % (
                    sys.executable, install_dir())], creationflags=0x08000000 | 0x00000008, close_fds=True)
                gone_self = True
            except Exception:
                log_exc("tidy self")
        msg = "片付けが終わりました。AppCabinetを終了します。" + (
            "\nAppCabinet本体も、終了後に削除されます。" if gone_self else "\nAppCabinet本体のファイルは、ご自身で削除してください。")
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
            log_exc("tray import")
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
        """AppCabinetを起動し直す(追加したスキンの読み込みなど)。新しいプロセスは、このプロセスの終了を待ってから動く。"""
        try:
            if getattr(sys, "frozen", False):
                cmd = [sys.executable, "--restart"]
            else:
                exe = sys.executable
                if IS_WIN and exe.lower().endswith("python.exe") and os.path.exists(exe[:-10] + "pythonw.exe"):
                    exe = exe[:-10] + "pythonw.exe"
                cmd = [exe, entry_path(), "--restart"]
            kw = {"creationflags": 0x08000000 | 0x00000008} if IS_WIN else {}
            if getattr(sys, "frozen", False):
                # 指定しないと、新しいexeが、終了時に消えるこちらの展開先(_MEI…)を使い回して落ちる
                kw["env"] = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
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
                log_exc("tray stop")
        self.root.destroy()

    def run(self):
        self.root.mainloop()
