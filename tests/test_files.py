import os

import pytest


def test_unique_dest_numbers_same_name(app, tmp_path):
    (tmp_path / "a.txt").write_text("1")
    (tmp_path / "a (2).txt").write_text("2")
    assert app.unique_dest(str(tmp_path), "a.txt") == str(tmp_path / "a (3).txt")


def test_move_into_moves_without_overwriting(app, tmp_path):
    src, dst = tmp_path / "a.txt", tmp_path / "box"
    dst.mkdir()
    (dst / "a.txt").write_text("old")
    src.write_text("new")
    moved = app.move_into(str(src), str(dst))
    assert not src.exists()
    assert os.path.basename(moved) == "a (2).txt"
    assert (dst / "a.txt").read_text() == "old"


def test_move_into_itself_is_refused(app, tmp_path):
    with pytest.raises(OSError):
        app.move_into(str(tmp_path), str(tmp_path / "inner"))
    assert not (tmp_path / "inner").exists()


def test_is_under_does_not_match_name_prefix(app, tmp_path):
    assert app.is_under(str(tmp_path / "a" / "b"), str(tmp_path / "a"))
    assert not app.is_under(str(tmp_path / "ab"), str(tmp_path / "a"))


def test_must_not_move(app, tmp_path):
    assert app.must_not_move(os.path.abspath(os.sep))
    assert app.must_not_move(os.path.expanduser("~"))
    assert app.must_not_move(app.DATA_DIR)
    assert not app.must_not_move(str(tmp_path / "ordinary.txt"))
