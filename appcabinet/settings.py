"""設定画面。"""
import tkinter as tk
from tkinter import ttk, messagebox

from .common import APP_NAME, IS_WIN, MAX_CELLS, NAME_POS_KEYS, STYLES, STYLE_KEYS, _clamp
from .icons import display_name
from .system import autostart_get, autostart_set, desktop_cell_px
from .widgets import RoundButton
from .skins.defs import (
    CLOSE_OPTS, OPEN_KEYS, OPEN_ON, PL_KEYS, PL_MODES, SKIN_BY_LABEL, SKIN_LABEL, SKIN_LIST,
    normalize_opts, option_groups, variant_names,
)
from .help import show_help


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


class NamePosPicker(tk.Canvas):
    """2段3列の点から、名前の位置(上下×左・中央・右)を1つ選ぶ部品。"""
    W, H = 66, 40

    def __init__(self, parent, var):
        super().__init__(parent, width=self.W, height=self.H, bg="#ffffff", highlightthickness=1,
                         highlightbackground="#8a8a8a", cursor="hand2")
        self.var = var
        self.bind("<Button-1>", self._click)
        var.trace_add("write", lambda *_: self._draw())
        self._draw()

    def _pos(self, i):
        m = 12
        return m + (i % 3) * (self.W - 2 * m) / 2.0, m + (i // 3) * (self.H - 2 * m)

    def _draw(self):
        try:
            self.delete("all")
        except tk.TclError:
            return
        for i, key in enumerate(NAME_POS_KEYS):
            x, y = self._pos(i)
            if key == self.var.get():
                self.create_oval(x - 7, y - 7, x + 7, y + 7, fill="#2f6fd0", outline="#1b4a96", width=2)
            else:
                self.create_oval(x - 3, y - 3, x + 3, y + 3, fill="#b9b9b9", outline="")

    def _click(self, e):
        best = min(range(len(NAME_POS_KEYS)),
                   key=lambda i: (self._pos(i)[0] - e.x) ** 2 + (self._pos(i)[1] - e.y) ** 2)
        self.var.set(NAME_POS_KEYS[best])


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
        self.v_namepos = tk.StringVar(value=d.get("name_pos", "tl"))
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
        ttk.Checkbutton(top, text="箱の名前を表示する", variable=self.v_showname).pack(side="left")
        NamePosPicker(top, self.v_namepos).pack(side="left", padx=(8, 0))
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
                  self.v_showname, self.v_namepos, self.v_plmode, self.v_pln, self.v_launch,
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
            sig += [d.get("name"), d.get("name_pos")]    # 名前を表示するときだけ、名前と位置も見た目に関わる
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
        d["name_pos"] = self.v_namepos.get() if self.v_namepos.get() in NAME_POS_KEYS else "tl"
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
