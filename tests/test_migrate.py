"""改名前の保存データの引き継ぎ。"""
import json
import os

import pytest


@pytest.fixture
def dirs(tmp_path, app):
    old, new = tmp_path / "old", tmp_path / "new"
    (old / "boxes" / "abc").mkdir(parents=True)
    (old / "boxes" / "abc" / "a.txt").write_text("x")
    items = [str(old / "boxes" / "abc" / "a.txt"), str(tmp_path / "old-other" / "b.txt")]
    (old / "config.json").write_text(json.dumps({"containers": [{"items": items}]}), encoding="utf-8")
    return str(old), str(new), items


def items_of(folder):
    with open(os.path.join(folder, "config.json"), encoding="utf-8") as f:
        return json.load(f)["containers"][0]["items"]


def test_data_is_moved_and_paths_rewritten(app, dirs):
    old, new, items = dirs
    assert app.move_data(old, new) == new
    assert not os.path.exists(old)
    assert items_of(new) == [os.path.join(new, "boxes", "abc", "a.txt"), items[1]]
    assert os.path.isfile(items_of(new)[0])
    assert app.move_data(old, new) == new       # 2回目は何も変えない


def test_empty_new_folder_is_replaced(app, dirs):
    old, new, _ = dirs
    os.mkdir(new)
    assert app.move_data(old, new) == new and os.path.isfile(os.path.join(new, "config.json"))


def test_used_new_folder_wins(app, dirs):
    old, new, items = dirs
    os.mkdir(new)
    with open(os.path.join(new, "config.json"), "w") as f:
        f.write("{}")
    assert app.move_data(old, new) == new
    assert items_of(old) == items


def test_old_folder_is_used_when_it_cannot_move(app, dirs, monkeypatch):
    old, new, items = dirs

    def fail(*_a):
        raise PermissionError("in use")

    monkeypatch.setattr(os, "rename", fail)
    assert app.move_data(old, new) == old
    assert items_of(old) == items


def test_broken_config_moves_back(app, dirs):
    old, new, _ = dirs
    with open(os.path.join(old, "config.json"), "w") as f:
        f.write("{")
    assert app.move_data(old, new) == old
    assert os.path.isdir(old) and not os.path.exists(new)


def test_interrupted_rewrite_is_finished_later(app, dirs):
    old, new, _ = dirs
    os.rename(old, new)
    assert app.move_data(old, new) == new
    assert items_of(new)[0] == os.path.join(new, "boxes", "abc", "a.txt")
