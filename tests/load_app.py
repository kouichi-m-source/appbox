"""AppCabinet を、テストから使える形で読み込む。
分割後は 本体フォルダの各ファイルの名前をひとまとめにして返す。
分割前のフォルダ(PRで描画を比べる相手)は、起動の .pyw  をそのまま返す。"""
import glob
import importlib
import importlib.util
import os
import pkgutil
import sys
import types
from importlib.machinery import SourceFileLoader


def load_app(root):
    sys.path.insert(0, root)
    loader = SourceFileLoader("appcabinet_entry", glob.glob(os.path.join(root, "*_launcher.pyw"))[0])
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    inits = glob.glob(os.path.join(root, "*", "__init__.py"))
    if not inits:
        return module
    package = os.path.dirname(inits[0])
    names = dict(vars(module))
    for info in pkgutil.walk_packages([package], os.path.basename(package) + "."):
        names.update(vars(importlib.import_module(info.name)))
    return types.SimpleNamespace(**names)
