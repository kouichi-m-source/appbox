"""スキン(容器の見た目)。"""
from . import render, user

# 追加スキン・質感は、起動時に1回だけ読み込む
user.load_user_skins()
