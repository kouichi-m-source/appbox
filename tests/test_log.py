import os


def read_log(app):
    with open(app.LOG_PATH, encoding="utf-8") as f:
        return f.read()


def test_mask_user(app, monkeypatch):
    home = "C:\\Users\\taro"
    monkeypatch.setattr(os.path, "expanduser", lambda p: home)
    assert app.mask_user(home + "\\a.txt") == "~\\a.txt"
    assert app.mask_user(repr(home + "\\a.txt")) == "'~\\\\a.txt'"
    assert app.mask_user("c:/users/TARO/a.txt") == "~/a.txt"
    assert app.mask_user(home) == "~"
    assert app.mask_user("C:\\Users\\TARO~1\\AppData\\x") == "~\\AppData\\x"
    assert "hanako" not in app.mask_user("D:\\Users\\hanako\\b")


def test_log_is_masked(app):
    home = os.path.expanduser("~")
    try:
        open(os.path.join(home, "no-such-dir", "x"))
    except OSError:
        app.log_exc("open: " + os.path.join(home, "secret.txt"))
    text = read_log(app)
    assert "secret.txt" in text
    assert home not in text


def test_log_once(app):
    for _ in range(3):
        try:
            raise ValueError("x")
        except ValueError:
            app.log_exc_once("once-only-test")
    assert read_log(app).count("once-only-test") == 1
