"""利用者が追加する画像スキン。"""
import os
import json

from PIL import Image, ImageChops

from ..common import DATA_DIR, LANCZOS, hex_rgb, log_exc, log_info
from .defs import (
    ADDON_CHOICES, MATERIAL_SKINS, OPTION_GROUPS, SKIN_BY_LABEL, SKIN_KEYS, SKIN_LABEL, SKIN_LIST,
    TEXTURES, USER_SKINS, VARIANTS, _SKIN_BUILDERS,
)
from .paint import _skin_dict, _thr, _union_mask


# ---- 利用者が追加する画像スキン(skinsフォルダの中の画像だけを読む。コードは実行しない) ----
BUNDLED_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bundled")


SKINS_DIR = os.path.join(DATA_DIR, "skins")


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
    # 本体に同梱した追加(利用者のフォルダに同じ名前の選択肢があれば、利用者の画像が優先される)
    for nm in sorted(os.listdir(BUNDLED_DIR)) if os.path.isdir(BUNDLED_DIR) else []:
        folder = os.path.join(BUNDLED_DIR, nm)
        try:
            with open(os.path.join(folder, "skin.json"), "r", encoding="utf-8") as f:
                pending.append((nm, folder, json.load(f)))
        except Exception:
            log_exc("load bundled " + nm)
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
                    log_info("スキン %s の色 %s が読めません(標準の色を使います)" % (nm, ck))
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
