"""アイコンとサムネイルの取得。"""
import os
import zlib
import colorsys
import ctypes

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from .common import IS_WIN, LANCZOS, get_font, log_exc, log_exc_once


# ---------------------------------------------------------------- アイコン取得
def display_name(path):
    base = os.path.basename(path.rstrip("\\/")) or path
    stem, ext = os.path.splitext(base)
    return stem if stem else base


def placeholder_icon(name, size=128):
    h = zlib.crc32(name.encode("utf-8"))
    r, g, b = colorsys.hsv_to_rgb((h % 360) / 360.0, 0.45, 0.80)
    col = (int(r * 255), int(g * 255), int(b * 255), 255)
    ss = 4
    big = Image.new("RGBA", (size * ss, size * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    m = int(size * 0.08) * ss
    d.rounded_rectangle((m, m, size * ss - m, size * ss - m), radius=int(size * 0.22) * ss, fill=col)
    img = big.resize((size, size), LANCZOS)
    d = ImageDraw.Draw(img)
    ch = (name[:1] or "?").upper()
    f = get_font(int(size * 0.5))
    try:
        bb = d.textbbox((0, 0), ch, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        d.text(((size - tw) / 2 - bb[0], (size - th) / 2 - bb[1]), ch, font=f, fill=(255, 255, 255, 235))
    except Exception:
        log_exc_once("placeholder_icon text")
    return img


if IS_WIN:
    from ctypes import wintypes

    _shell32 = ctypes.windll.shell32
    _user32 = ctypes.windll.user32
    _gdi32 = ctypes.windll.gdi32
    _kernel32 = ctypes.windll.kernel32

    class _SHFILEINFOW(ctypes.Structure):
        _fields_ = [("hIcon", wintypes.HANDLE), ("iIcon", ctypes.c_int), ("dwAttributes", wintypes.DWORD),
                    ("szDisplayName", wintypes.WCHAR * 260), ("szTypeName", wintypes.WCHAR * 80)]

    class _GUID(ctypes.Structure):
        _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort),
                    ("Data4", ctypes.c_ubyte * 8)]

    class _ICONINFO(ctypes.Structure):
        _fields_ = [("fIcon", wintypes.BOOL), ("xHotspot", wintypes.DWORD), ("yHotspot", wintypes.DWORD),
                    ("hbmMask", wintypes.HBITMAP), ("hbmColor", wintypes.HBITMAP)]

    class _BITMAP(ctypes.Structure):
        _fields_ = [("bmType", wintypes.LONG), ("bmWidth", wintypes.LONG), ("bmHeight", wintypes.LONG),
                    ("bmWidthBytes", wintypes.LONG), ("bmPlanes", wintypes.WORD),
                    ("bmBitsPixel", wintypes.WORD), ("bmBits", wintypes.LPVOID)]

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                    ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                    ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                    ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

    _IID_IImageList = _GUID(0x46EB5926, 0x582E, 0x4017,
                            (ctypes.c_ubyte * 8)(0x9F, 0xDF, 0xE8, 0x99, 0x8D, 0xAA, 0x09, 0x50))

    _shell32.SHGetFileInfoW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(_SHFILEINFOW),
                                        wintypes.UINT, wintypes.UINT]
    _shell32.SHGetFileInfoW.restype = ctypes.c_size_t
    _shell32.SHGetImageList.argtypes = [ctypes.c_int, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p)]
    _shell32.SHGetImageList.restype = ctypes.c_long
    _user32.DestroyIcon.argtypes = [wintypes.HICON]
    _user32.GetIconInfo.argtypes = [wintypes.HICON, ctypes.POINTER(_ICONINFO)]
    _user32.GetDC.argtypes = [wintypes.HWND]
    _user32.GetDC.restype = wintypes.HDC
    _user32.ReleaseDC.argtypes = [wintypes.HWND, wintypes.HDC]
    _user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    _user32.GetAsyncKeyState.restype = ctypes.c_short
    _gdi32.GetObjectW.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p]
    _gdi32.GetDIBits.argtypes = [wintypes.HDC, wintypes.HBITMAP, wintypes.UINT, wintypes.UINT,
                                 ctypes.c_void_p, ctypes.c_void_p, wintypes.UINT]
    _gdi32.DeleteObject.argtypes = [wintypes.HANDLE]
    _kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateMutexW.restype = wintypes.HANDLE

    def _bitmap_bits(hdc, hbm, w, h):
        bih = _BITMAPINFOHEADER()
        bih.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bih.biWidth = w
        bih.biHeight = -h  # 上から下
        bih.biPlanes = 1
        bih.biBitCount = 32
        bih.biCompression = 0
        buf = ctypes.create_string_buffer(w * h * 4)
        _gdi32.GetDIBits(hdc, hbm, 0, h, buf, ctypes.byref(bih), 0)
        return buf.raw

    def _hicon_to_image(hicon):
        ii = _ICONINFO()
        if not _user32.GetIconInfo(hicon, ctypes.byref(ii)):
            return None
        hdc = None
        try:
            if not ii.hbmColor:
                return None
            bm = _BITMAP()
            _gdi32.GetObjectW(ii.hbmColor, ctypes.sizeof(bm), ctypes.byref(bm))
            w, h = int(bm.bmWidth), int(bm.bmHeight)
            if w <= 0 or h <= 0:
                return None
            hdc = _user32.GetDC(None)
            raw = _bitmap_bits(hdc, ii.hbmColor, w, h)
            img = Image.frombuffer("RGBA", (w, h), raw, "raw", "BGRA", 0, 1).copy()
            if img.getchannel("A").getextrema() == (0, 0):
                # 古い形式のアイコン: アルファがないのでマスクから作る
                if ii.hbmMask:
                    mraw = _bitmap_bits(hdc, ii.hbmMask, w, h)
                    mimg = Image.frombuffer("RGBA", (w, h), mraw, "raw", "BGRA", 0, 1)
                    alpha = mimg.getchannel("B").point(lambda v: 255 if v < 128 else 0)
                else:
                    alpha = Image.new("L", (w, h), 255)
                img.putalpha(alpha)
            return img
        finally:
            if hdc:
                _user32.ReleaseDC(None, hdc)
            if ii.hbmColor:
                _gdi32.DeleteObject(ii.hbmColor)
            if ii.hbmMask:
                _gdi32.DeleteObject(ii.hbmMask)

    def _imagelist_icon(shil, index):
        ppv = ctypes.c_void_p()
        hr = _shell32.SHGetImageList(shil, ctypes.byref(_IID_IImageList), ctypes.byref(ppv))
        if hr != 0 or not ppv.value:
            return None
        vtbl = ctypes.cast(ppv, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        get_icon = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, ctypes.c_int, ctypes.c_uint,
                                      ctypes.POINTER(wintypes.HICON))(vtbl[10])
        release = ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtbl[2])
        hicon = wintypes.HICON()
        try:
            get_icon(ppv, index, 1, ctypes.byref(hicon))  # ILD_TRANSPARENT
        except OSError:
            hicon = None
        finally:
            release(ppv)
        return hicon if hicon else None

    def win_icon_image(path):
        sfi = _SHFILEINFOW()
        ok = _shell32.SHGetFileInfoW(path, 0, ctypes.byref(sfi), ctypes.sizeof(sfi), 0x4000)  # SYSICONINDEX
        if not ok:
            return None
        idx = sfi.iIcon
        for shil in (4, 2):  # 4=JUMBO(256px) 2=EXTRALARGE(48px)
            hicon = _imagelist_icon(shil, idx)
            if not hicon:
                continue
            try:
                img = _hicon_to_image(hicon)
            finally:
                _user32.DestroyIcon(hicon)
            if img is None:
                continue
            if shil == 4:
                bb = img.getchannel("A").getbbox()
                # 古いアイコンは256pxの中に小さく入るだけなので、48pxの方を使う
                if bb is None or (bb[2] - bb[0]) < img.width * 0.6:
                    continue
            return img.resize((128, 128), LANCZOS)
        return None
else:
    _user32 = _kernel32 = None     # Windows以外では使わない

_ICON_CACHE = {}


IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")


def image_thumb(path, size=128):
    try:
        if os.path.getsize(path) > 40 * 1024 * 1024:
            return None
        im = Image.open(path)
        im.seek(0)
        im = ImageOps.exif_transpose(im).convert("RGBA")
        im.thumbnail((size - 14, size - 14), LANCZOS)
        out = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        fw, fh = im.size[0] + 6, im.size[1] + 6
        fx, fy = (size - fw) // 2, (size - fh) // 2
        sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rectangle((fx + 1, fy + 3, fx + fw + 1, fy + fh + 3), fill=(0, 0, 0, 90))
        out = Image.alpha_composite(out, sh.filter(ImageFilter.GaussianBlur(2)))
        ImageDraw.Draw(out).rectangle((fx, fy, fx + fw - 1, fy + fh - 1), fill=(255, 255, 255, 255))
        out.alpha_composite(im, (fx + 3, fy + 3))
        return out
    except Exception:
        log_exc("thumbnail: " + path)
        return None


def get_icon(path):
    """128pxのRGBAアイコンを返す。取得できなければ頭文字入りの代替アイコン。"""
    key = os.path.normcase(path)
    if path.lower().endswith(IMAGE_EXTS) and os.path.isfile(path):
        try:
            key += "|%d" % os.path.getmtime(path)
        except OSError:
            pass
    if key in _ICON_CACHE:
        return _ICON_CACHE[key]
    img = None
    if path.lower().endswith(IMAGE_EXTS) and os.path.isfile(path):
        img = image_thumb(path)
        if img is not None:
            _ICON_CACHE[key] = img
            return img
    if IS_WIN:
        try:
            img = win_icon_image(path)
        except Exception:
            log_exc("icon: " + path)
            img = None
    if img is None:
        img = placeholder_icon(display_name(path))
    _ICON_CACHE[key] = img
    return img
