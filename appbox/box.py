"""容器(箱)。"""
import os
import math
import random
import time
import tkinter as tk
from tkinter import filedialog, messagebox, font as tkfont

from PIL import Image, ImageDraw, ImageTk

from .common import (
    APP_NAME, APP_VERSION, DND_FILES, HAS_DND, IS_WIN, KEY_HEX, LANCZOS, hex_rgb, log_exc, log_info,
)
from .icons import _ICON_CACHE, _user32, display_name, get_icon
from .system import (
    BOXES_ROOT, _norm, box_dir, desktop_dir, desktop_shortcut_targets, is_under, launch,
    make_shortcut, move_into, must_not_move, reveal, system_double_click, virtual_screen,
)
from .widgets import _Ev, ask_exe_mode, btn_image, catcher_shape
from .skins.defs import HOVER_DELAY, get_variant
from .skins.basic import skin_insets
from .skins.render import render_closed, render_panel_bg
from .settings import SettingsDialog, anchor_offset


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
            catcher_shape(cw, W, H, max(10, int(min(W, H) * 0.2)), self.d.get("opts", {}).get("形"))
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
            log_info("drop: %d件" % len(paths))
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
        replaced = 0
        for p in paths:
            cands = mapping.get(_norm(p)) if p in need else None
            if cands:
                q = sorted(cands, key=str.lower)[0]
                replaced += 1
                out.append(q)
            else:
                out.append(p)
        if replaced:
            log_info("drop: ショートカットに置き換え %d件" % replaced)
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
