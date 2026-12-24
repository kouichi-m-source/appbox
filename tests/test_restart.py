import subprocess
import sys
import types


def test_exe_restart_unpacks_again(app, monkeypatch):
    calls, quits = [], []
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **kw: calls.append((cmd, kw)))
    app.App.restart(types.SimpleNamespace(quit=lambda: quits.append(True)))
    cmd, kw = calls[0]
    assert cmd == [sys.executable, "--restart"]
    assert kw["env"]["PYINSTALLER_RESET_ENVIRONMENT"] == "1"
    assert quits
