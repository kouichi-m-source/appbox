import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(__file__))
# 読み込む前に保存先を差し替えて、実際の設定に触れないようにする
os.environ["APPCABINET_DATA"] = tempfile.mkdtemp(prefix="appcabinet-test-")

from load_app import load_app  # noqa: E402

_APP = load_app(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture
def app():
    return _APP
