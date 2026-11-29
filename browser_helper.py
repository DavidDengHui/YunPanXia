# -*- coding: utf-8 -*-
"""内置浏览器宿主（QtWebEngine）。以子进程方式运行，并开启 CDP 调试端口，
主程序沿用原有的 CDP 逻辑读取 Cookie（含 HttpOnly）与 localStorage。

用法： browser_helper.py <调试端口> <配置目录>
"""
import os
import sys

PORT = sys.argv[1] if len(sys.argv) > 1 else "9333"
PROFILE = sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.getcwd(), "web-profile")

os.environ["QTWEBENGINE_REMOTE_DEBUGGING"] = str(PORT)
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS", "--disable-gpu")
os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")

from PySide6.QtCore import QUrl  # noqa: E402
from PySide6.QtWebEngineCore import QWebEngineProfile  # noqa: E402
from PySide6.QtWebEngineWidgets import QWebEngineView  # noqa: E402
from PySide6.QtWidgets import QApplication, QMainWindow  # noqa: E402

TITLE = "云盘侠 — 登录"


def main():
    os.makedirs(PROFILE, exist_ok=True)
    app = QApplication(sys.argv[:1])

    # 用默认 Profile，并在建页面前设好持久化目录，登录态才能留存
    prof = QWebEngineProfile.defaultProfile()
    prof.setPersistentStoragePath(PROFILE)
    prof.setCachePath(os.path.join(PROFILE, "cache"))
    prof.setPersistentCookiesPolicy(
        QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)

    win = QMainWindow()
    win.setWindowTitle(TITLE)
    win.resize(1000, 720)
    view = QWebEngineView(win)
    win.setCentralWidget(view)
    view.load(QUrl("about:blank"))
    win.show()

    print("READY", flush=True)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
