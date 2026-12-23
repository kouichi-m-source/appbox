import glob
import json
import os

import pytest


@pytest.fixture(autouse=True)
def clean(app):
    for f in glob.glob(os.path.join(app.DATA_DIR, "config*")):
        os.remove(f)


def put(app, text):
    os.makedirs(app.DATA_DIR, exist_ok=True)
    with open(app.CONFIG_PATH, "w", encoding="utf-8") as f:
        f.write(text)


def backups(app):
    return glob.glob(os.path.join(app.DATA_DIR, "config.broken-*.json"))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_first_run(app):
    cfg = app.load_config()
    assert cfg["first_run"] and "load_error" not in cfg


def test_round_trip(app):
    d = app.new_container(0)
    d.update(name="仕事", items=["C:\\a.txt"])
    app.save_config({"cell": 100, "launch": "single", "containers": [d], "first_run": True})
    cfg = app.load_config()
    assert (cfg["cell"], cfg["launch"]) == (100, "single")
    assert cfg["containers"][0]["name"] == "仕事"
    assert cfg["containers"][0]["items"] == ["C:\\a.txt"]
    assert "first_run" not in json.loads(read(app.CONFIG_PATH))


def test_relocate_declined_is_remembered(app):
    app.save_config({"cell": 96, "containers": [], "relocate": "declined"})
    assert app.load_config()["relocate"] == "declined"


@pytest.mark.parametrize("text", ['{"containers": [', "[1,2]", '{"containers": 5}', ""])
def test_broken_file_is_backed_up(app, text):
    put(app, text)
    cfg = app.load_config()
    app.save_config(cfg)
    assert read(cfg["load_error"]["backup"]) == text
    assert "load_error" not in json.loads(read(app.CONFIG_PATH))


def test_only_bad_boxes_are_skipped(app):
    text = json.dumps({"containers": [{"name": "a"}, "bad", {"name": "b", "items": None}, {"name": "c"}]})
    put(app, text)
    cfg = app.load_config()
    assert [d["name"] for d in cfg["containers"]] == ["a", "c"]
    assert cfg["load_error"]["skipped"] == 2
    assert len(backups(app)) == 1 and read(backups(app)[0]) == text


def test_unreadable_file_has_no_backup(app):
    os.makedirs(app.CONFIG_PATH)
    try:
        assert app.load_config()["load_error"]["backup"] is None
    finally:
        os.rmdir(app.CONFIG_PATH)
