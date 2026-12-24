"""設定の読み書き。"""
import os
import json
import random
import time
import uuid
import shutil

from .common import CONFIG_PATH, DATA_DIR, DEFAULT_THEME, MAX_CELLS, NAME_POS_KEYS, STYLE_KEYS, _clamp, log_exc
from .skins.defs import (
    OPEN_KEYS, PL_KEYS, SKIN_KEYS, normalize_opts, opts_from_legacy, variant_names,
)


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
        "show_name": False, "name_pos": "tl",
        "close_leave": False, "close_outside": False, "close_blank": True,
        "glass": False,
        "carton_flaps": 2, "pbag_visible": True, "opts": {},
        "pl_mode": "square", "pl_n": 3,
        "anchor_c": 0, "anchor_o": 0,
        "seed": random.randrange(1, 10 ** 6),
        "items": [],
    }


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
    d["name_pos"] = c.get("name_pos") if c.get("name_pos") in NAME_POS_KEYS else "tl"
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
