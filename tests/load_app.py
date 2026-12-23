"""app_box_launcher.pyw を、テストから使えるモジュールとして読み込む。
ファイルを分割したら、ここだけを直せばテストが動くようにする。"""
import importlib.util
import os
import sys
from importlib.machinery import SourceFileLoader


def load_app(root):
    sys.path.insert(0, root)
    loader = SourceFileLoader("appbox_entry", os.path.join(root, "app_box_launcher.pyw"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module
