"""トレイの名前の位置。"""
import json
import os

import pytest

KEYS = ["tl", "tc", "tr", "bl", "bc", "br"]


def span(x, anchor, w):
    """名前が横に占める範囲。"""
    left = {"w": x, "e": x - w, "center": x - w / 2}[anchor]
    return left, left + w


@pytest.mark.parametrize("pos", KEYS)
@pytest.mark.parametrize("width", [100, 124, 320, 901])
@pytest.mark.parametrize("cpos", [10, 24])
def test_name_stays_inside_and_clear_of_buttons(app, pos, width, cpos):
    height, l, t, r, b, header = 200, 14, 14, 14, 14, 20
    x, y, anchor, maxw = app.name_layout(pos, width, height, l, t, r, b, header, cpos)
    left, right = span(x, anchor, maxw)
    assert l <= left <= right <= width - r
    if pos[0] == "t":
        assert t <= y < t + header
        assert left >= cpos + 8 and right <= width - cpos - 8      # ボタンは中心から±8
    else:
        assert height - b - header <= y < height - b


def test_top_left_is_where_it_was(app):
    x, y, anchor, _ = app.name_layout("tl", 300, 200, 14, 14, 14, 14, 20, 10)
    assert (x, y, anchor) == (22, 24, "w")


@pytest.mark.parametrize("bad", [None, "", "xx", "TL", 3, ["tl"]])
def test_bad_value_becomes_top_left(app, bad):
    assert app.name_layout(bad, 300, 200, 14, 14, 14, 14, 20, 10) == \
        app.name_layout("tl", 300, 200, 14, 14, 14, 14, 20, 10)
    os.makedirs(app.DATA_DIR, exist_ok=True)
    with open(app.CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump({"containers": [{"name_pos": bad}]}, f)
    assert app.load_config()["containers"][0]["name_pos"] == "tl"


@pytest.mark.parametrize("pos", KEYS)
def test_position_is_saved(app, pos):
    d = app.new_container(0)
    d["name_pos"] = pos
    app.save_config({"cell": 96, "containers": [d]})
    assert app.load_config()["containers"][0]["name_pos"] == pos


@pytest.mark.parametrize("name,maxw,expected", [("abc", 3, "abc"), ("abcdef", 4, "abc…"), ("abc", 0, "…")])
def test_long_name_is_cut(app, name, maxw, expected):
    assert app.fit_text(name, maxw, len) == expected
