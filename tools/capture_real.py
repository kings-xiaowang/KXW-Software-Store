"""在真实桌面截取应用窗口（站点素材用）。

用 PrintWindow(PW_RENDERFULLCONTENT) 抓窗口自身内容，窗口被遮挡也能拿到。
用法：python tools/capture_real.py
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys
import time
from pathlib import Path

os.environ.pop("QT_QPA_PLATFORM", None)
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "img"
OUT.mkdir(parents=True, exist_ok=True)

from PySide6.QtGui import QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

user32 = ctypes.windll.user32
gdi32 = ctypes.windll.gdi32

gdi32.CreateCompatibleDC.restype = ctypes.c_void_p
gdi32.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
gdi32.CreateCompatibleBitmap.restype = ctypes.c_void_p
gdi32.CreateCompatibleBitmap.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
gdi32.SelectObject.restype = ctypes.c_void_p
gdi32.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
gdi32.DeleteDC.argtypes = [ctypes.c_void_p]
user32.GetWindowDC.restype = ctypes.c_void_p
user32.GetWindowDC.argtypes = [ctypes.c_void_p]
user32.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
user32.PrintWindow.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint]
SW_RESTORE = 9
HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
SWP_NOMOVE, SWP_NOSIZE, SWP_SHOWWINDOW = 0x0002, 0x0001, 0x0040
VK_CONTROL, VK_F, VK_RETURN = 0x11, 0x46, 0x0D
KEYEVENTF_KEYUP = 0x0002


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


gdi32.GetDIBits.restype = ctypes.c_int
gdi32.GetDIBits.argtypes = [
    ctypes.c_void_p,      # HDC
    ctypes.c_void_p,      # HBITMAP
    ctypes.c_uint,        # start scan line
    ctypes.c_uint,        # lines
    ctypes.c_void_p,      # buffer
    ctypes.POINTER(BITMAPINFOHEADER),
    ctypes.c_uint,        # usage
]


def find_window(title_part: str) -> int:
    found: list[int] = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    def callback(hwnd, _lparam):
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if buffer.value.startswith("KXW SOFTWARE STORE ·") and user32.IsWindowVisible(hwnd):
                found.append(hwnd)
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else 0


def bring_front(hwnd: int) -> None:
    user32.ShowWindow(hwnd, SW_RESTORE)
    user32.SetWindowPos(hwnd, HWND_TOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_SHOWWINDOW)
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.9)


def release(hwnd: int) -> None:
    user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE)


def capture(hwnd: int) -> QImage:
    rect = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    width = rect.right - rect.left
    height = rect.bottom - rect.top

    hdc = user32.GetWindowDC(hwnd)
    memdc = gdi32.CreateCompatibleDC(hdc)
    bitmap = gdi32.CreateCompatibleBitmap(hdc, width, height)
    old = gdi32.SelectObject(memdc, bitmap)
    user32.PrintWindow(hwnd, memdc, 2)

    header = BITMAPINFOHEADER()
    header.biSize = ctypes.sizeof(BITMAPINFOHEADER)
    header.biWidth = width
    header.biHeight = -height
    header.biPlanes = 1
    header.biBitCount = 32
    header.biCompression = 0

    stride = width * 4
    buffer = ctypes.create_string_buffer(stride * height)
    gdi32.GetDIBits(
        memdc, bitmap, 0, height,
        ctypes.cast(buffer, ctypes.c_void_p),
        ctypes.byref(header), 0,
    )

    image = QImage(buffer.raw, width, height, stride, QImage.Format_ARGB32).copy()

    gdi32.SelectObject(memdc, old)
    gdi32.DeleteObject(bitmap)
    gdi32.DeleteDC(memdc)
    user32.ReleaseDC(hwnd, hdc)
    return image


def tap(vk: int) -> None:
    user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.02)
    user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.04)


def type_text(text: str) -> None:
    for ch in text:
        code = user32.VkKeyScanW(ord(ch))
        vk, shift = code & 0xFF, (code >> 8) & 0xFF
        if shift & 1:
            user32.keybd_event(0x10, 0, 0, 0)
        user32.keybd_event(vk, 0, 0, 0)
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        if shift & 1:
            user32.keybd_event(0x10, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


def main() -> None:
    app = QApplication([])
    env = dict(os.environ)
    proc = subprocess.Popen([sys.executable, str(ROOT / "main.py")], cwd=str(ROOT), env=env)
    try:
        hwnd = 0
        for _ in range(50):
            time.sleep(0.4)
            hwnd = find_window("KXW SOFTWARE STORE")
            if hwnd:
                break
        if not hwnd:
            print("未找到应用窗口")
            return
        time.sleep(3.2)
        bring_front(hwnd)
        time.sleep(0.6)
        image = capture(hwnd)
        image.save(str(OUT / "app-home.png"))
        print(OUT / "app-home.png", image.width(), image.height())

        user32.keybd_event(VK_CONTROL, 0, 0, 0)
        tap(VK_F)
        user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.5)
        type_text("vscode")
        tap(VK_RETURN)
        time.sleep(7.0)
        image = capture(hwnd)
        image.save(str(OUT / "app-search.png"))
        print(OUT / "app-search.png", image.width(), image.height())
        release(hwnd)
    finally:
        proc.terminate()
        time.sleep(0.6)
        if proc.poll() is None:
            proc.kill()
    del app


if __name__ == "__main__":
    main()
