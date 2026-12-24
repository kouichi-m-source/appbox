"""AppBox を、テストから使える形で読み込む。
分割後は appbox/ の各ファイルの名前をひとまとめにして返す。
分割前のフォルダ(PRで描画を比べる相手)は、app_box_launcher.pyw をそのまま返す。"""
import importlib
import importlib.util
import os
import pkgutil
import sys
import types
from importlib.machinery import SourceFileLoader


def load_app(root):
    sys.path.insert(0, root)
    loader = SourceFileLoader("appbox_entry", os.path.join(root, "app_box_launcher.pyw"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    package = os.path.join(root, "appbox")
    if not os.path.isdir(package):
        return module
    names = dict(vars(module))
    for info in pkgutil.walk_packages([package], "appbox."):
        names.update(vars(importlib.import_module(info.name)))
    return types.SimpleNamespace(**names)
