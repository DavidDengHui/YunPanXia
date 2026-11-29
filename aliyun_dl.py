# -*- coding: utf-8 -*-
"""云盘侠 —— 粘贴链接自动列出并全选 → 一键下载（按需自动登录）。
支持阿里/夸克/蓝奏/123/天翼/115 网盘，按链接域名自动分流。
下载时会在对应网盘建临时文件夹存放转存文件，下载完成后自动删除清理。
"""
import base64
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

if "--browser-helper" in sys.argv:
    sys.argv.remove("--browser-helper")
    import browser_helper
    raise SystemExit(browser_helper.main())

import aliyun_core as ac
import quark_core as qc
import lanzou_core as lc
import pan123_core as pc
import cloud189_core as tc
import u115_core as uc
import git_core as gc
import onedrive_core as od
import baidu_core as bc
import uc_core as ucx
import xunlei_core as xc
import mcloud_core as mc
import wopan_core as wc
from cdp_browser import CdpBrowser

APP_DIR = (os.path.dirname(os.path.abspath(sys.argv[0]))
           if getattr(sys, "frozen", False)
           else os.path.dirname(os.path.abspath(__file__)))
# 用户数据放 %APPDATA%\YunPanXia：装到 Program Files 也能写，卸载可选保留
DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"),
                        "YunPanXia")
os.makedirs(DATA_DIR, exist_ok=True)
CONFIG = os.path.join(DATA_DIR, "config.json")
# 旧版配置在安装目录：首次运行自动迁移
_old_cfg = os.path.join(APP_DIR, "config.json")
if not os.path.exists(CONFIG) and os.path.exists(_old_cfg):
    try:
        import shutil
        shutil.copy2(_old_cfg, CONFIG)
    except Exception:
        pass
def _known_downloads():
    """读系统「下载」文件夹真实位置（用户可能移到别的盘）。"""
    if os.name == "nt":
        try:
            import ctypes
            import uuid
            guid = ctypes.create_string_buffer(16)
            ctypes.memmove(guid, uuid.UUID(
                "374DE290-123F-4565-9164-39C4925E467B").bytes_le, 16)
            ptr = ctypes.c_void_p()
            hr = ctypes.windll.shell32.SHGetKnownFolderPath(
                ctypes.byref(guid), 0, None, ctypes.byref(ptr))
            if hr == 0:
                path = ctypes.wstring_at(ptr)
                ctypes.windll.ole32.CoTaskMemFree(ptr)
                if path:
                    return path
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Downloads")


DEFAULT_DIR = _known_downloads()

ALI_LOGIN_URL = "https://www.alipan.com"
QUARK_LOGIN_URL = "https://pan.quark.cn"
CDP_PORT = 9333

APP_NAME = "云盘侠"

# 深色主题配色
BG = "#171a21"       # 主背景
CARD = "#232833"     # 卡片背景
FG = "#e8ecf3"       # 主文字
MUTED = "#8b94a7"    # 次要文字
ACCENT = "#3b82f6"   # 主色（亮蓝）
ACCENT_HI = "#5b9bff"
OK = "#34d399"
BAD = "#f87171"
SEL_BG = "#1e3a5f"   # 列表选中行

# 64px 窗口图标（内嵌，避免外部文件依赖；构建期由 make_icon.py 生成）
ICON_B64 = (
    "iVBORw0KGgoAAAANSUhEUgAAAEAAAABACAYAAACqaXHeAAAACXBIWXMAAA7EAAAOxAGVKw4bAAAIAElEQVR4"
    "nO2aa2wcVxXHf3d3vXViN283TtNCSdWC+qARebppgVZCRrgSNKrcYkfQIpUPCIRaBaltpCIRqgQhqJBA"
    "WKh8QKAobVw3uHkQBFYgwcVW4vChIJPaQYgmjoWxabze18zcw4fZ2Z3ZnV3vemc3cciRxhrP3tfvf8+5"
    "99zZhRv2/22q7JIiqrvP2GZq9bhSaodCrRORVoSlIpIpA85t5l/7gbgfZMqIZD53P3Pd57cnILj6ceqK"
    "xDVcViITAn/SIfqOfXXJMEq5RlKNACKqq9fqIqS+IyIbCgd4NeEzzwvbuWDBy8e/1nhgPiFKCvBkn9wd"
    "VnIArTeJ7wCvPXhxNSTCGVSo+9jXG89XLEBXr9GuQqGDIrJikcKDgFLMaEM/dfz55t+WLUBXr9FOKHQU"
    "kfBihnfuFZhi6Q4/EQoEeLJP7o6ghxb7zHvbFlDMhAlvO/LNxvfcvCEPvYgKKzlw3cELoFlpWdYBRDyT"
    "7hGgq9fqWsQLXnH4XPOb21+d+6K/ACLK3uquU/jMvRK11+0FWQGeetPYulj2+YXC2+OSDe2vJrY4n0Vy"
    "hdROpeoLr4Dblis+vBpWLbXnYnpOuDAlXJwRdODwdnlt6p3AsEcApdSOesFHQtBxT5j2j4VoXeafikx8"
    "IPzmbxZH3zVJmcHBi4BS8pBTJicAap3jbrWEv6tFsfuRCC3NpbPwdcsVz7RFeOz+MN87YTA6qQOBty3U"
    "mr3LVZDWWsO33RHilY6GeeHd1tKs2PeFKDs2hIKBt9eVQgGo8anurhbFc5+OEPFmHmVZQxh2fybKR9eG"
    "goAHkSanvNsDcoVqEPO7H1kYvGMNYXihPUo0XC08njoR3BYQ/PJGxX2titVNCgTuWK0qcvti1nKzouPj"
    "EfpGzKrgtavNrABaew8GC4H/yCrFrk1hHlgfquBNS2X2ufsivHXW8E5UBfACiEuBnAACYZWtUxG8Enjs"
    "3jBf3hxG1Yo8Y7euUNy2MsS/pnVuTFA2PGKzOpaNSlNn61Q88x33hHl6S+3hHdvQonL9Q0XwAIaZaysn"
    "gLVwt396SzhAvPnt2U9G2dXWwNKoqhheBAwzFwMeD9BW5Qverk31m3nHVjUpurY18NMvNbLxQ+GK4LUW"
    "LNca4D4N2ilnXoVS8CuWKB5YX8XeVqXdcrNi3xONbLw944HzwCNC0hDPAupOhEhbYFneCsXgReDetapm"
    "q30l9vxnb2Jpg5oX3tKQMrx1c4lQ5k/csLfEcpKc1U3XAj7cskzxxNZISXgBYinnYa6uxwMALA3xdHkZ"
    "nruhq21td0aKwgPEkpKZWIqEgKuCoWEulWEsAi8CU3PXjgLrVqiiMz+bFEwLF3xu3K6zQK4CYu8Ks0my"
    "K2Y+PMC7l+RacgLfmL+S8IH3D4FCt9fajpu5tKAz+YFbiJmE5i/vuzPrq2cT/7UH5mx18bRwJZHv9nkM"
    "uF+JZf+43d7eMgzLzp5CSoiEIKLsc4NS8Mthk43ro3XPBfLt9HmTRNpOcizt57GF8OCzCObDuxtxtpFY"
    "SphN2QqPvK85+ler4gGLeK9qzLDgtZNpkuky4UsvgnYJv5i373NbidN2zymDeLr8AZsaLPFeZhWRdOSc"
    "QTyZfzgqDu/WO28RtEtUAo/AbErYezztSTFLmaX9r4XY2KRmf38ix+AZdxF4l8vlhUDl8E72NXjB4iu/"
    "SvHH9yxm4qV9uloBBJiaFXp+n6b7J7Gy3d6B910Ei8OLTyNe+Ewx/vFvzZ7+dLayfw4hnHgu+0rOY9u/"
    "G/MZtLj6y2vP3c8C4D0CVAuf717F4J3F1NfqBe/vAfWBB3vR8+WvE7y7+5wAdYJHwHK/kypQoQ7wfh4Q"
    "NPySBkXH/WGWNapcf67P/OzZT0ULBnglLvSfM5hLSnDwroUgLwSCm/nbVyq+8WjUF7SYPfOwf/lz/7QY"
    "vWgGBu/2P+9ZIEC3//tli0NnjIKEp9Lr4J/TwcOXDoHgYv7HA2nWLgux/c6FvTQdPG/yo+PJmsFDwW+E"
    "goMH+zS5tz/F+cu6aPJT7Bq9ZPHt3gQ6HzIAeHcu4MkEg4R3BpgwhD1vJpi8Ur4Ikx9oXjwY977ADBLe"
    "T4BawDvPp2LCy31JYimZN+ZjKeGl1xNMzUqunxrBewSoFbwzgLFJzf4jSQxTsLT/ZZjCK28lGJ+0fPoJ"
    "Dj57rskTYK5W8M6z4XGLn51MFXX9nt+lGB43aw8vxAoEEGSilvCOd709YtA/YhTA//qswdsj6XrAA0wU"
    "CIBwsdbwTpj9/GSK4XErG/dDYyavDSTrBY8IlwoFgNP1gBfs7fGHx5KMT2rGLmt+cDSZfXlZB3iAUw60"
    "OxE6jLCn1vBOe4m0sO9wHIBkOn+ANYW3WTPmDoGzAmP1gJfMoKdjwn9m6w4/hsiIg+05lj30/blO4PVq"
    "4R//RAPdDzbQWOTUlzWZ9wEAiTT84g9Jet9JVwsPIp2jPWsOOW3nf7d9SIShamd+5+bg4AGWRKGz7aYg"
    "4IeAXnfbHgFOf6tJELqB6Wrcvu9M2o7rAODB9oA3BlPVwk8DXaM9azyd+U7Tg/vnHgVOIBIJMuYLB5ut"
    "WMuYBxETaB/tWTOQz+r7847BF5oGEGkXYfo6gJ8uBl9UAIDBF5sHgK0IQ4sYfgjYUgy+pAAA77zUPA60"
    "AZ2IjC0i+DFEOoG20Z41F0oxlv2d7va9s0qETSJ8HngY4VZB1iE0X2X4GDAhdnp7SoTDiIzkL3Y37Ib5"
    "2/8AX5ZHuXj6xPoAAAAASUVORK5CYII="
)


def apply_dark_theme(root):
    """深色扁平 ttk 主题（零依赖，不增加体积）。"""
    root.configure(bg=BG)
    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    font = ("Microsoft YaHei UI", 10)
    style.configure(".", background=BG, foreground=FG, font=font,
                    borderwidth=0, focusthickness=0)
    style.configure("TFrame", background=BG)
    style.configure("Card.TFrame", background=CARD)
    style.configure("TLabel", background=BG, foreground=FG)
    style.configure("Card.TLabel", background=CARD, foreground=FG)
    style.configure("Muted.TLabel", background=BG, foreground=MUTED,
                    font=("Microsoft YaHei UI", 9))
    style.configure("CardMuted.TLabel", background=CARD, foreground=MUTED,
                    font=("Microsoft YaHei UI", 9))
    style.configure("Err.TLabel", background=BG, foreground=BAD,
                    font=("Microsoft YaHei UI", 9))
    style.configure("TButton", background=CARD, foreground=FG,
                    padding=(12, 7), relief="flat")
    style.map("TButton",
              background=[("active", "#2e3542"), ("disabled", "#1d212a")],
              foreground=[("disabled", "#5a6272")])
    style.configure("Accent.TButton", background=ACCENT, foreground="#ffffff",
                    font=("Microsoft YaHei UI", 10, "bold"), padding=(16, 8))
    style.map("Accent.TButton",
              background=[("active", ACCENT_HI), ("disabled", "#27406b")],
              foreground=[("disabled", "#7d8aa5")])
    style.configure("Link.TButton", background=BG, foreground=MUTED,
                    padding=(8, 4), font=("Microsoft YaHei UI", 9))
    style.map("Link.TButton", foreground=[("active", FG)],
              background=[("active", BG)])
    style.configure("TEntry", fieldbackground=CARD, foreground=FG,
                    insertcolor=FG, bordercolor=CARD, lightcolor=CARD,
                    darkcolor=CARD, padding=8)
    style.configure("Treeview", background=CARD, fieldbackground=CARD,
                    foreground=FG, rowheight=34, font=font, borderwidth=0)
    style.configure("Treeview.Heading", background="#1b1f28", foreground=MUTED,
                    font=("Microsoft YaHei UI", 9, "bold"), relief="flat",
                    padding=(6, 8))
    style.map("Treeview.Heading", background=[("active", "#1b1f28")])
    style.map("Treeview", background=[("selected", SEL_BG)],
              foreground=[("selected", FG)])
    style.configure("Vertical.TScrollbar", background=CARD, troughcolor=BG,
                    bordercolor=BG, arrowcolor=MUTED, relief="flat")
    style.map("Vertical.TScrollbar", background=[("active", "#2e3542")])
    style.configure("Horizontal.TProgressbar", background=ACCENT,
                    troughcolor="#1b1f28", bordercolor="#1b1f28",
                    lightcolor=ACCENT, darkcolor=ACCENT)
    return style


def center_on(win, master, w=None, h=None):
    """把窗口放到主窗口的水平垂直中心（不依赖屏幕坐标）。"""
    try:
        win.update_idletasks()
        master.update_idletasks()
        w = w or win.winfo_reqwidth()
        h = h or win.winfo_reqheight()
        rx, ry = master.winfo_rootx(), master.winfo_rooty()
        rw, rh = master.winfo_width(), master.winfo_height()
        x = rx + max(0, (rw - w) // 2)
        y = ry + max(0, (rh - h) // 2)
        win.geometry("%dx%d+%d+%d" % (w, h, x, y))
    except Exception:
        pass


def fmt_speed(bps):
    """字节/秒 → 人类可读网速。"""
    try:
        bps = float(bps)
    except Exception:
        return "-"
    if bps >= 1024 * 1024:
        return "%.2f MB/s" % (bps / 1024 / 1024)
    if bps >= 1024:
        return "%.0f KB/s" % (bps / 1024)
    return "%.0f B/s" % bps


def run_parallel(fn, items, workers=3, cancel=None):
    """并发执行 fn(item)，返回 (ok, fail, errors)。cancel 为 threading.Event。"""
    import concurrent.futures as cf
    ok = fail = 0
    errors = []
    if not items:
        return 0, 0, errors
    workers = max(1, min(workers, len(items)))
    if workers == 1:
        for it in items:
            if cancel is not None and cancel.is_set():
                break
            try:
                fn(it)
                ok += 1
            except Exception as e:
                fail += 1
                errors.append(str(e))
        return ok, fail, errors
    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = {}
        for it in items:
            if cancel is not None and cancel.is_set():
                break
            futs[ex.submit(fn, it)] = it
        for fu in cf.as_completed(futs):
            try:
                fu.result()
                ok += 1
            except Exception as e:
                fail += 1
                errors.append(str(e))
    return ok, fail, errors


def apply_dark_titlebar(win):
    """把系统标题栏/窗口按钮设为深色（Win10 2004+ / Win11 DWM 接口，零依赖）。"""
    if os.name != "nt":
        return
    try:
        import ctypes
        win.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(win.winfo_id()) or win.winfo_id()
        val = ctypes.c_int(1)
        for attr in (20, 19):  # 20=Win10 2004+/Win11；19=旧版 Win10
            hr = ctypes.windll.dwmapi.DwmSetWindowAttribute(
                ctypes.c_void_p(hwnd), attr, ctypes.byref(val), ctypes.sizeof(val))
            if hr == 0:
                break
        # 标题栏底色进一步贴合主背景（Win11 22H2+，属性 35；旧系统忽略）
        caption = ctypes.c_int(0x00211A17)  # COLORREF: #171a21 → BGR
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), 35, ctypes.byref(caption), ctypes.sizeof(caption))
        border = ctypes.c_int(0x00211A17)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), 34, ctypes.byref(border), ctypes.sizeof(border))
    except Exception:
        pass


def browser_command(app_dir):
    """内置浏览器的启动命令；轻量包未包含 Qt 时使用系统浏览器。"""
    if getattr(sys, "frozen", False):
        if any(os.path.isdir(path) for path in (
                os.path.join(app_dir, "_internal", "PySide6"),
                os.path.join(app_dir, "PySide6"))):
            return [sys.executable, "--browser-helper"]
        return None
    return [sys.executable, os.path.join(app_dir, "browser_helper.py")]


def detect_vendor(url):
    u = (url or "").lower()
    if "quark.cn" in u:
        return "quark"
    if "alipan.com" in u or "aliyundrive.com" in u:
        return "aliyun"
    if re.search(r"lanzou[a-z]*\.com", u):
        return "lanzou"
    if re.search(r"123(?:pan|684|865|912|686|864)\.com|123pan\.cn", u):
        return "pan123"
    if "cloud.189.cn" in u or "189.cn/t/" in u:
        return "cloud189"
    if "115.com" in u or "115cdn.com" in u:
        return "u115"
    if "github.com" in u:
        return "github"
    if "gitee.com" in u:
        return "gitee"
    if "1drv.ms" in u or "onedrive.live.com" in u or "sharepoint.com" in u:
        return "onedrive"
    if "pan.baidu.com" in u or "yun.baidu.com" in u:
        return "baidu"
    if "drive.uc.cn" in u or "pan.uc.cn" in u or "fast.uc.cn" in u:
        return "uc"
    if "pan.xunlei.com" in u:
        return "xunlei"
    if "yun.139.com" in u or "caiyun.139.com" in u:
        return "mcloud"
    if "pan.wo.cn" in u:
        return "wopan"
    return ""


VENDOR_NAMES = {
    "aliyun": "阿里云盘", "quark": "夸克网盘", "lanzou": "蓝奏云",
    "pan123": "123云盘", "cloud189": "天翼云盘", "u115": "115网盘",
    "baidu": "百度网盘", "uc": "UC网盘", "xunlei": "迅雷云盘",
    "mcloud": "移动云盘", "wopan": "联通云盘",
    "github": "GitHub", "gitee": "Gitee", "onedrive": "OneDrive",
}


ALL_ERRORS = (ac.AliyunError, qc.QuarkError, lc.LanzouError, pc.Pan123Error,
              tc.Cloud189Error, uc.U115Error, gc.GitError, od.OneDriveError,
              bc.BaiduError, ucx.UcError, xc.XunleiError, mc.McloudError,
              wc.WopanError)


class AuthNeeded(Exception):
    """需要用户登录。"""


class Busy(tk.Toplevel):
    """模态「处理中」浮窗：点击后立刻出现，任务结束自动关闭。"""

    def __init__(self, master, text="处理中…", on_cancel=None):
        super().__init__(master)
        self.withdraw()
        self.overrideredirect(True)
        self.configure(bg=CARD, highlightthickness=1,
                       highlightbackground="#3a4152")
        try:
            self.attributes("-topmost", True)
        except Exception:
            pass
        frame = tk.Frame(self, bg=CARD, padx=20, pady=16)
        frame.pack(fill="both", expand=True)
        self.lbl = tk.Label(frame, text=text, bg=CARD, fg=FG,
                            font=("Microsoft YaHei UI", 10))
        self.lbl.pack(anchor="w")
        self.bar = ttk.Progressbar(frame, mode="indeterminate", length=340)
        self.bar.pack(fill="x", pady=(12, 0))
        self.speed_lbl = tk.Label(frame, text="", bg=CARD, fg=MUTED,
                                  font=("Microsoft YaHei UI", 9))
        self.speed_lbl.pack(anchor="w", pady=(6, 0))
        if on_cancel:
            tk.Button(frame, text="取消", command=on_cancel,
                      width=10, height=1, padx=14, pady=5,
                      bg="#2e3542", fg=FG, activebackground="#3a4152",
                      activeforeground=FG, relief="flat", cursor="hand2",
                      font=("Microsoft YaHei UI", 10)).pack(anchor="e", pady=(8, 0))
        self.bar.start(14)
        self.update_idletasks()
        w = 400
        h = max(self.winfo_reqheight() + 4, 150 if on_cancel else 112)
        center_on(self, master, w, h)
        self.deiconify()
        try:
            self.lift()
            self.grab_set()
        except Exception:
            pass

    def set_speed(self, text):
        try:
            self.speed_lbl.config(text=text)
        except Exception:
            pass

    def set_text(self, text):
        try:
            self.lbl.config(text=text)
            self.update_idletasks()
        except Exception:
            pass

    def close(self):
        try:
            self.bar.stop()
        except Exception:
            pass
        try:
            self.grab_release()
        except Exception:
            pass
        try:
            self.destroy()
        except Exception:
            pass


class App:
    def __init__(self, root):
        self.root = root
        self.cfg = ac.load_config(CONFIG)
        self.browser = CdpBrowser(port=CDP_PORT,
                                  profile_dir=os.path.join(DATA_DIR, "web-profile"),
                                  command=browser_command(APP_DIR),
                                  cwd=APP_DIR,
                                  log=self._log,
                                  win_title=APP_NAME + " — 登录")
        self.files = []
        self.checked = set()
        self.q = queue.Queue()
        self.target_vendor = ""
        self.busy = None
        self.cancel_event = threading.Event()
        self.toasts = []
        self.share_url = ""
        self._aliyun_relogin = False

        root.title(APP_NAME)
        root.geometry("920x640")
        root.minsize(760, 520)
        apply_dark_theme(root)
        apply_dark_titlebar(root)
        try:
            self._icon = tk.PhotoImage(data=base64.b64decode(ICON_B64))
            root.iconphoto(True, self._icon)
        except Exception:
            pass
        self._build_ui()
        self._refresh_status()
        self.root.after(120, self._drain_queue)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ---------- UI ----------
    def _build_ui(self):
        # 顶栏：标题 + 账号状态（按链接自动选择网盘）
        top = ttk.Frame(self.root)
        top.pack(fill="x", padx=16, pady=(14, 4))
        ttk.Label(top, text=APP_NAME,
                  font=("Microsoft YaHei UI", 13, "bold")).pack(side="left")
        self.acct_var = tk.StringVar(value="账号")
        ttk.Button(top, textvariable=self.acct_var, style="Link.TButton",
                   command=self.open_accounts).pack(side="right")

        # 链接输入：粘贴合法分享链接后自动列目录
        row = ttk.Frame(self.root)
        row.pack(fill="x", padx=16, pady=(6, 0))
        self.url_var = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.url_var,
                          font=("Microsoft YaHei UI", 11))
        entry.pack(side="left", fill="x", expand=True, ipady=4)
        ttk.Label(row, text="提取码", style="Muted.TLabel").pack(side="left", padx=(10, 4))
        self.pwd_var = tk.StringVar()
        self.pwd_entry = tk.Entry(row, textvariable=self.pwd_var, width=7,
                                  bg=CARD, fg=FG, insertbackground=FG,
                                  relief="flat", font=("Microsoft YaHei UI", 11),
                                  highlightthickness=1, highlightbackground="#3a4152",
                                  highlightcolor=ACCENT)
        self.pwd_entry.pack(side="left", ipady=5)
        ttk.Button(row, text="列出内容", style="Accent.TButton",
                   command=self.do_load).pack(side="left", padx=(10, 0))
        self.url_var.trace_add("write", self._on_url_change)
        self._pwd_cache = ""
        self.pwd_var.trace_add("write", self._on_pwd_change)
        self.err_var = tk.StringVar()
        self.err_lbl = ttk.Label(self.root, textvariable=self.err_var, style="Err.TLabel")
        self.err_lbl.pack(anchor="w", padx=18)

        # 工具条：选择操作 + 保存目录 + 下载
        bar = ttk.Frame(self.root)
        bar.pack(fill="x", padx=16, pady=(8, 4))
        ttk.Button(bar, text="全选", width=6, command=self.check_all).pack(side="left")
        ttk.Button(bar, text="全不选", width=7, command=self.uncheck_all).pack(side="left", padx=(6, 0))
        ttk.Button(bar, text="反选", width=6, command=self.invert_all).pack(side="left", padx=(6, 0))
        self.download_btn = ttk.Button(bar, text="下载", style="Accent.TButton",
                                       command=self.do_download, state="disabled")
        self.download_btn.pack(side="right")

        dirbar = ttk.Frame(self.root)
        dirbar.pack(fill="x", padx=16, pady=(0, 4))
        ttk.Label(dirbar, text="保存到", style="Muted.TLabel").pack(side="left")
        self.dir_var = tk.StringVar(value=self.cfg.get("download_dir", DEFAULT_DIR))
        ttk.Label(dirbar, textvariable=self.dir_var, style="Muted.TLabel").pack(side="left", padx=(6, 0))
        ttk.Button(dirbar, text="更改", style="Link.TButton",
                   command=self.choose_dir).pack(side="left", padx=(6, 0))
        ttk.Button(dirbar, text="打开目录", style="Link.TButton",
                   command=self.open_dir).pack(side="left")

        # 文件列表（整行点击切换勾选）
        self.tree_wrap = wrap = ttk.Frame(self.root, style="Card.TFrame")
        wrap.pack(fill="both", expand=True, padx=16, pady=(2, 4))
        cols = ("check", "name", "size")
        self.tree = ttk.Treeview(wrap, columns=cols, show="headings", selectmode="none",
                                 height=12)
        self.tree.heading("check", text="选择")
        self.tree.heading("name", text="名称")
        self.tree.heading("size", text="大小")
        self.tree.column("check", width=90, anchor="center", stretch=False)
        self.tree.column("name", anchor="w")
        self.tree.column("size", width=110, anchor="e", stretch=False)
        self.tree.tag_configure("chk", background=SEL_BG, foreground="#cfe3ff")
        self.tree.tag_configure("dir", foreground=MUTED)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Button-1>", self._on_tree_click)

        # 底部状态栏 + 可展开日志
        status = ttk.Frame(self.root)
        status.pack(fill="x", padx=16, pady=(0, 10))
        self.status_var = tk.StringVar(value="粘贴分享链接即可开始")
        ttk.Label(status, textvariable=self.status_var, style="Muted.TLabel").pack(side="left")
        ttk.Button(status, text="详情", style="Link.TButton",
                   command=self.toggle_log).pack(side="right")
        self.logbox = tk.Text(self.root, height=8, bg="#10131a", fg="#aab6c8",
                              font=("Consolas", 9), wrap="word", relief="flat",
                              insertbackground=FG)
        self._log_open = False

    @staticmethod
    def extract_pwd(text):
        """从链接文本提取提取码：?pwd=xxx / 提取码:xxx / 密码：xxx / 访问码 xxx。"""
        m = re.search(r"[?&](?:pwd|password|passcode)=(\w+)", text or "")
        if m:
            return m.group(1)
        m = re.search(r"(?:提取码|密码|访问码|口令)[=:：\s]*(\w{2,12})", text or "")
        return m.group(1) if m else ""

    def _on_url_change(self, *_):
        """粘贴/输入合法分享链接后自动开始列目录（防抖 400ms）。"""
        self.err_var.set("")
        self._pwd_error(False)
        text = self.url_var.get()
        p = self.extract_pwd(text)
        if p and p != self.pwd_var.get():
            self.pwd_var.set(p)
        if getattr(self, "_url_after", None):
            try:
                self.root.after_cancel(self._url_after)
            except Exception:
                pass
        url = text.strip()
        if detect_vendor(url) and url != self.share_url:
            self._url_after = self.root.after(400, self._auto_load)

    def _on_pwd_change(self, *_):
        self._pwd_cache = self.pwd_var.get()
        self._pwd_error(False)

    def _pwd_error(self, on=True):
        """缺提取码时把输入框标红。"""
        try:
            self.pwd_entry.config(
                highlightbackground=BAD if on else "#3a4152",
                highlightcolor=BAD if on else ACCENT,
                bg="#3a2028" if on else CARD)
            if on:
                self.err_var.set("该分享需要提取码，请在右侧输入后重试")
                self.pwd_entry.focus_set()
        except Exception:
            pass

    def _share_pwd(self):
        """统一取提取码：读主线程缓存（后台线程安全），其次链接文本。"""
        return (getattr(self, "_pwd_cache", "") or "").strip() or self.extract_pwd(self.share_url)

    def _auto_load(self):
        self._url_after = None
        url = self.url_var.get().strip()
        if detect_vendor(url) and url != self.share_url and self.busy is None:
            self.do_load()

    def toggle_log(self):
        if self._log_open:
            self.logbox.pack_forget()
            self.tree.configure(height=12)
        else:
            self.tree.configure(height=6)
            self.logbox.pack(fill="x", padx=16, pady=(0, 6),
                             after=self.tree_wrap)
        self._log_open = not self._log_open

    def _update_download_btn(self):
        n = len(self.checked)
        if n:
            self.download_btn.config(text="下载 (%d)" % n, state="normal")
        else:
            self.download_btn.config(text="下载", state="disabled")

    # ---------- 状态 / 日志 ----------
    # 各网盘登录态对应的配置键（账号管理窗与顶栏统计共用）
    ACCOUNTS = [
        ("阿里云盘", "access_token"), ("夸克网盘", "quark_cookie"),
        ("123云盘", "pan123_token"), ("天翼云盘", "cloud189_cookie"),
        ("115网盘", "u115_cookie"), ("百度网盘", "baidu_cookie"),
        ("UC网盘", "uc_cookie"), ("迅雷云盘", "xunlei_auth"),
        ("移动云盘", "mcloud_auth"), ("联通云盘", "wopan_token"),
    ]

    def _refresh_status(self):
        n = sum(1 for _, k in self.ACCOUNTS if self.cfg.get(k))
        self.acct_var.set("账号 (%d/%d)" % (n, len(self.ACCOUNTS)))
        self.dir_var.set(self.cfg.get("download_dir", DEFAULT_DIR))

    def open_accounts(self):
        """账号管理：列出全部网盘登录状态，可退出登录。"""
        dlg = tk.Toplevel(self.root)
        dlg.title(APP_NAME + " — 账号")
        dlg.configure(bg=CARD)
        dlg.resizable(False, False)
        try:
            dlg.transient(self.root)
            if getattr(self, "_icon", None):
                dlg.iconphoto(False, self._icon)
            apply_dark_titlebar(dlg)
        except Exception:
            pass
        tk.Label(dlg, text="登录状态（登录态保存在本机，卸载可选保留）",
                 bg=CARD, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(
            anchor="w", padx=18, pady=(16, 8))
        body = tk.Frame(dlg, bg=CARD)
        body.pack(fill="both", expand=True, padx=18)

        def refresh_rows():
            for c in body.winfo_children():
                c.destroy()
            for label, key in self.ACCOUNTS:
                r = tk.Frame(body, bg=CARD)
                r.pack(fill="x", pady=2)
                logged = bool(self.cfg.get(key))
                tk.Label(r, text=("● " if logged else "○ ") + label, width=14,
                         anchor="w", bg=CARD, fg=OK if logged else MUTED,
                         font=("Microsoft YaHei UI", 10)).pack(side="left")
                tk.Label(r, text="已登录" if logged else "未登录", width=8,
                         anchor="w", bg=CARD, fg=MUTED,
                         font=("Microsoft YaHei UI", 9)).pack(side="left")
                if logged:
                    def out(k=key):
                        self.cfg.pop(k, None)
                        if k == "access_token":
                            for kk in ("refresh_token", "share_token", "share_id",
                                       "nick_name", "user_id", "domain_id"):
                                self.cfg.pop(kk, None)
                        ac.save_config(CONFIG, self.cfg)
                        self._refresh_status()
                        refresh_rows()
                    tk.Button(r, text="退出登录", width=9, command=out,
                              bg="#2e3542", fg=FG, activebackground="#3a4152",
                              activeforeground=FG, relief="flat", cursor="hand2",
                              font=("Microsoft YaHei UI", 9)).pack(side="right")
            tk.Label(body, text="蓝奏云 / OneDrive / GitHub / Gitee 无需登录",
                     bg=CARD, fg=MUTED, font=("Microsoft YaHei UI", 9)).pack(
                anchor="w", pady=(10, 0))

        refresh_rows()
        row = tk.Frame(dlg, bg=CARD)
        row.pack(fill="x", padx=18, pady=(12, 16))
        tk.Button(row, text="关闭", width=10, command=dlg.destroy,
                  bg="#2e3542", fg=FG, activebackground="#3a4152",
                  activeforeground=FG, relief="flat", cursor="hand2",
                  font=("Microsoft YaHei UI", 10)).pack(side="right")
        dlg.update_idletasks()
        center_on(dlg, self.root, 420, dlg.winfo_reqheight())
        try:
            dlg.lift()
            dlg.grab_set()
        except Exception:
            pass

    def _log(self, msg):
        self.q.put(("log", str(msg)))

    # ---------- 加载窗 / 轻提示 ----------
    def _show_busy(self, text):
        """点击后立刻显示（主线程调用）。"""
        if self.busy is not None:
            self.busy.set_text(text)
            return
        self.cancel_event.clear()
        self.busy = Busy(self.root, text, on_cancel=self._do_cancel)
        self.root.update_idletasks()

    def _do_cancel(self):
        """用户点取消：置标志，工作线程在下一个检查点退出。"""
        self.cancel_event.set()
        if self.busy is not None:
            try:
                self.busy.close()
            except Exception:
                pass
            self.busy = None
        self.status_var.set("已取消")
        self._log("已取消当前任务")

    def _cancelled(self):
        return self.cancel_event.is_set()

    def _busy_text(self, text):
        """线程里调用：更新加载窗文字。"""
        self.q.put(("busy_text", str(text)))

    def _busy_speed(self, text):
        """线程里调用：更新网速显示。"""
        self.q.put(("busy_speed", str(text)))

    def _end_busy(self, ok, msg="", popup=False, folder=None):
        """线程里调用：关闭加载窗并可弹结果。"""
        self.q.put(("busy_end", (bool(ok), msg, bool(popup), folder)))

    def _toast(self, text, ms=1600):
        """轻提示统一走底部状态栏，不再弹浮窗。"""
        self.status_var.set(text)

    def _drain_queue(self):
        while True:
            try:
                kind, payload = self.q.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle_event(kind, payload)
            except Exception as e:
                # 单条事件出错不能拖垮整轮：否则 busy_end 丢失→加载窗永远关不掉
                try:
                    self.logbox.insert("end", "✘ 界面处理出错：%s\n" % e)
                    self.logbox.see("end")
                    self.status_var.set("处理出错：%s" % str(e)[:80])
                    if self.busy is not None:
                        self.busy.close()
                        self.busy = None
                except Exception:
                    pass
        self.root.after(120, self._drain_queue)

    def _handle_event(self, kind, payload):
        if kind == "log":
            self.logbox.insert("end", payload + "\n")
            self.logbox.see("end")
            self.status_var.set(payload)
        elif kind == "status":
            self._refresh_status()
        elif kind == "files":
            self._fill_tree(payload)
        elif kind == "busy_text":
            if self.busy is not None:
                self.busy.set_text(payload)
        elif kind == "pwd_error":
            self._pwd_error(True)
        elif kind == "busy_speed":
            if self.busy is not None:
                self.busy.set_speed(payload)
        elif kind == "busy_end":
            folder = None
            if len(payload) == 4:
                ok, msg, popup, folder = payload
            else:
                ok, msg, popup = payload
            if self.busy is not None:
                self.busy.close()
                self.busy = None
            if msg:
                if ok and popup:
                    self._result_dialog(msg, folder, failed=False)
                elif ok:
                    self.status_var.set(msg)
                else:
                    self._result_dialog(msg, None, failed=True)

    # ---------- 登录（自动，无需用户选网盘） ----------
    def _fresh_quark_cookie(self):
        """优先取浏览器里的最新 cookie（含 HttpOnly），失败再用已保存值。"""
        if self.browser.is_alive():
            try:
                ck = self.browser.read_cookies(
                    ["https://pan.quark.cn", "https://drive-pc.quark.cn"])[0]
                if ck:
                    if ck != self.cfg.get("quark_cookie"):
                        self.cfg["quark_cookie"] = ck
                        ac.save_config(CONFIG, self.cfg)
                    return ck
            except Exception:
                pass
        return self.cfg.get("quark_cookie", "")

    def _fresh_aliyun(self):
        """尽量从浏览器刷新阿里凭证。"""
        if self.browser.is_alive():
            try:
                d = self.browser.read_local_storage()
                for k in ("access_token", "refresh_token", "share_token",
                          "save_drive_id", "save_folder_id"):
                    if d.get(k):
                        self.cfg[k] = d[k]
                ac.save_config(CONFIG, self.cfg)
            except Exception:
                pass
        return self.cfg.get("access_token", "")

    def _seed_aliyun(self, url):
        """把已保存的阿里凭证写进内置浏览器的 localStorage，免去重复登录。"""
        tok = {k: self.cfg.get(k, "") for k in
               ("access_token", "refresh_token", "user_id", "domain_id", "nick_name")}
        if not tok.get("access_token"):
            return
        origin = ("https://www.alipan.com/" if "alipan.com" in url
                  else "https://www.aliyundrive.com/")
        items = {"token": json.dumps(tok, ensure_ascii=False, separators=(",", ":"))}
        if self.cfg.get("save_drive_id"):
            items["ADRIVE_SHARE_SAVEPATH"] = json.dumps([{
                "driveId": self.cfg["save_drive_id"],
                "folderId": self.cfg.get("save_folder_id", ""),
            }], ensure_ascii=False, separators=(",", ":"))
        try:
            self.browser.ensure(origin)
            if self.browser.is_alive():
                self.browser.navigate(origin)
                self.browser.set_storage(items)
                self._log("已恢复阿里登录态")
        except Exception as e:
            self._log("导入阿里凭证失败：%s" % e)

    def login_aliyun(self):
        self._busy_text("等待你在登录窗口中完成阿里云盘登录…")
        self.browser.ensure(ALI_LOGIN_URL)
        self.browser.show_window()
        self._log("已打开阿里云盘登录页，请在弹窗里登录（登录成功后自动继续）…")
        for _ in range(160):
            if self._cancelled():
                return False
            time.sleep(1.5)
            d = self.browser.read_local_storage()
            if d.get("access_token"):
                for k in ("access_token", "refresh_token", "user_id", "domain_id",
                          "nick_name", "save_drive_id", "save_folder_id"):
                    if d.get(k):
                        self.cfg[k] = d[k]
                ac.save_config(CONFIG, self.cfg)
                try:
                    self._sync_aliyun_meta(self.cfg["access_token"])
                except Exception:
                    pass
                self.q.put(("status", None))
                self.browser.hide_window()
                self._log("阿里登录成功：" + d.get("nick_name", ""))
                # 换了登录会话，旧的分享凭证会跟 share_id 对不上，必须作废重取
                self.cfg.pop("share_token", None)
                self.cfg.pop("share_id", None)
                ac.save_config(CONFIG, self.cfg)
                self._aliyun_relogin = True
                return True
        self._log("阿里登录超时")
        return False

    def login_quark(self):
        self._busy_text("等待你在登录窗口中完成夸克网盘登录…")
        self.browser.ensure(QUARK_LOGIN_URL)
        self.browser.show_window()
        self._log("已打开夸克网盘登录页，请在弹窗里登录（登录成功后自动继续）…")
        for _ in range(160):
            if self._cancelled():
                return False
            time.sleep(1.5)
            ck = self._fresh_quark_cookie()
            if not ck or "__puus" not in ck:
                continue
            if not qc.check_login(ck):
                continue
            self.cfg["quark_cookie"] = ck
            ac.save_config(CONFIG, self.cfg)
            self.q.put(("status", None))
            self.browser.hide_window()
            self._log("夸克登录成功")
            return True
        self._log("夸克登录超时")
        return False

    def ensure_login(self, vendor):
        """保证当前分享所需网盘有有效授权；没有就自动弹窗登录。"""
        if vendor in ("lanzou", "github", "gitee", "onedrive"):
            return
        if vendor in ("pan123", "cloud189", "u115", "baidu", "uc",
                      "xunlei", "mcloud", "wopan"):
            self.ensure_login_extra(vendor)
            return
        if vendor == "aliyun":
            tok = self._fresh_aliyun()
            if tok:
                try:
                    ac.verify_token(tok)
                    self._sync_aliyun_meta(tok)
                    return
                except Exception as e:
                    self._log("阿里授权已失效（%s），需要重新登录" % str(e)[:60])
                    self.cfg.pop("access_token", None)
                    ac.save_config(CONFIG, self.cfg)
            if not self.login_aliyun():
                raise AuthNeeded("阿里云盘未登录")
            return
        ck = self._fresh_quark_cookie()
        if not ck or not qc.check_login(ck):
            # 已有保存的登录态就先灌进内置浏览器，省掉重新登录
            saved = self.cfg.get("quark_cookie", "")
            if saved and "__puus" in saved:
                try:
                    self.browser.ensure("https://pan.quark.cn/")
                    self.browser.navigate("https://pan.quark.cn/")
                    n = self.browser.set_cookies(saved, "https://drive-pc.quark.cn")
                    self._log("已恢复夸克登录态")
                    ck = self._fresh_quark_cookie()
                except Exception as e:
                    self._log("导入登录态失败：%s" % e)
            if ck and qc.check_login(ck):
                return
            if not self.login_quark():
                raise AuthNeeded("夸克网盘未登录")

    def _fresh_cookie(self, vendor, urls, cfg_key):
        """从内置浏览器读最新 Cookie，失败用已保存值。"""
        if self.browser.is_alive():
            try:
                ck = self.browser.read_cookies(urls)[0]
                if ck:
                    if ck != self.cfg.get(cfg_key):
                        self.cfg[cfg_key] = ck
                        ac.save_config(CONFIG, self.cfg)
                    return ck
            except Exception:
                pass
        return self.cfg.get(cfg_key, "")

    def login_cookie_vendor(self, vendor, login_url, urls, cfg_key, checker, label):
        """通用 Cookie 登录：打开登录页，轮询直到登录成功。"""
        self._busy_text("等待你在登录窗口中完成%s登录…" % label)
        self.browser.ensure(login_url)
        self.browser.show_window()
        self._log("已打开%s登录页，登录后自动继续…" % label)
        for _ in range(160):
            if self._cancelled():
                return False
            time.sleep(1.5)
            ck = self._fresh_cookie(vendor, urls, cfg_key)
            if ck and checker(ck):
                self.cfg[cfg_key] = ck
                ac.save_config(CONFIG, self.cfg)
                self.q.put(("status", None))
                self.browser.hide_window()
                self._log("%s登录成功" % label)
                return True
        self._log("%s登录超时" % label)
        return False

    def ensure_login_extra(self, vendor):
        """天翼/115/123 的登录保障；蓝奏匿名无需登录。"""
        if vendor == "cloud189":
            ck = self._fresh_cookie(vendor, ["https://cloud.189.cn"], "cloud189_cookie")
            if ck and tc.check_login(ck):
                return
            if not self.login_cookie_vendor(
                    vendor, "https://cloud.189.cn", ["https://cloud.189.cn"],
                    "cloud189_cookie", tc.check_login, "天翼云盘"):
                raise AuthNeeded("天翼云盘未登录")
        elif vendor == "u115":
            ck = self._fresh_cookie(vendor, ["https://115.com", "https://115cdn.com"],
                                    "u115_cookie")
            if ck and uc.check_login(ck):
                return
            if not self.login_cookie_vendor(
                    vendor, "https://115.com", ["https://115.com", "https://115cdn.com"],
                    "u115_cookie", uc.check_login, "115网盘"):
                raise AuthNeeded("115网盘未登录")
        elif vendor == "pan123":
            # 匿名可列目录；下载被拦时才需要 token（从浏览器 localStorage 取）
            if self.cfg.get("pan123_token"):
                return
            if self.browser.is_alive():
                try:
                    d = self.browser.read_local_storage()
                    tok = d.get("authorToken") or d.get("token") or ""
                    if tok:
                        self.cfg["pan123_token"] = tok.strip('"')
                        ac.save_config(CONFIG, self.cfg)
                        return
                except Exception:
                    pass
            self._busy_text("等待你在登录窗口中完成123云盘登录…")
            self.browser.ensure("https://www.123pan.com")
            for _ in range(160):
                if self._cancelled():
                    raise AuthNeeded("已取消登录")
                time.sleep(1.5)
                try:
                    d = self.browser.read_local_storage()
                except Exception:
                    d = {}
                tok = d.get("authorToken") or d.get("token") or ""
                if tok:
                    self.cfg["pan123_token"] = tok.strip('"')
                    ac.save_config(CONFIG, self.cfg)
                    self._log("123云盘登录成功")
                    return
            raise AuthNeeded("123云盘未登录")
        elif vendor == "baidu":
            ck = self._fresh_cookie(vendor, ["https://pan.baidu.com"], "baidu_cookie")
            if ck and bc.check_login(ck):
                return
            if not self.login_cookie_vendor(
                    vendor, "https://pan.baidu.com", ["https://pan.baidu.com"],
                    "baidu_cookie", bc.check_login, "百度网盘"):
                raise AuthNeeded("百度网盘未登录")
        elif vendor == "uc":
            ck = self._fresh_cookie(vendor, ["https://drive.uc.cn", "https://pc-api.uc.cn"],
                                    "uc_cookie")
            if ck and ucx.check_login(ck):
                return
            if not self.login_cookie_vendor(
                    vendor, "https://drive.uc.cn",
                    ["https://drive.uc.cn", "https://pc-api.uc.cn"],
                    "uc_cookie", ucx.check_login, "UC网盘"):
                raise AuthNeeded("UC网盘未登录")
        elif vendor == "xunlei":
            auth, cap, dev = self._xunlei_creds()
            if auth and xc.check_login(auth, cap, dev):
                return
            self._busy_text("等待你在登录窗口中完成迅雷云盘登录…")
            self.browser.ensure("https://pan.xunlei.com")
            self.browser.show_window()
            for _ in range(160):
                if self._cancelled():
                    raise AuthNeeded("已取消登录")
                time.sleep(1.5)
                auth, cap, dev = self._xunlei_creds()
                if auth and xc.check_login(auth, cap, dev):
                    self.browser.hide_window()
                    self._log("迅雷云盘登录成功")
                    return
            raise AuthNeeded("迅雷云盘未登录")
        elif vendor == "mcloud":
            if self.cfg.get("mcloud_auth"):
                return
            self._busy_text("等待你在登录窗口中完成移动云盘登录…")
            self.browser.ensure("https://yun.139.com")
            self.browser.show_window()
            for _ in range(160):
                if self._cancelled():
                    raise AuthNeeded("已取消登录")
                time.sleep(1.5)
                try:
                    auth = self.browser.evaluate(
                        "(function(){for(var i=0;i<localStorage.length;i++){"
                        "var k=localStorage.key(i);"
                        "if(/auth|token/i.test(k)){var v=localStorage.getItem(k);"
                        "if(v&&v.length>20)return v;}}return '';})()") or ""
                except Exception:
                    auth = ""
                if auth:
                    self.cfg["mcloud_auth"] = auth.strip('"')
                    ac.save_config(CONFIG, self.cfg)
                    self.browser.hide_window()
                    self._log("移动云盘登录成功")
                    return
            raise AuthNeeded("移动云盘未登录")
        elif vendor == "wopan":
            if self.cfg.get("wopan_token"):
                return
            self._busy_text("等待你在登录窗口中完成联通云盘登录…")
            self.browser.ensure("https://pan.wo.cn")
            self.browser.show_window()
            for _ in range(160):
                if self._cancelled():
                    raise AuthNeeded("已取消登录")
                time.sleep(1.5)
                try:
                    tok = self.browser.evaluate(
                        "(function(){for(var i=0;i<localStorage.length;i++){"
                        "var k=localStorage.key(i);"
                        "if(/access.?token/i.test(k)){var v=localStorage.getItem(k);"
                        "if(v&&v.length>20)return v;}}return '';})()") or ""
                except Exception:
                    tok = ""
                if tok:
                    self.cfg["wopan_token"] = tok.strip('"')
                    ac.save_config(CONFIG, self.cfg)
                    self.browser.hide_window()
                    self._log("联通云盘登录成功")
                    return
            raise AuthNeeded("联通云盘未登录")

    def _xunlei_creds(self):
        """从内置浏览器读迅雷登录令牌（localStorage）与设备号（Cookie）。"""
        auth, cap, dev = (self.cfg.get("xunlei_auth", ""),
                          self.cfg.get("xunlei_captcha", ""),
                          self.cfg.get("xunlei_device", ""))
        if self.browser.is_alive():
            try:
                d = self.browser.evaluate(
                    "(function(){var o={};"
                    "var c=localStorage.getItem('credentials_Xqp0kJBXWhwaTpB6');"
                    "var t=localStorage.getItem('captcha_Xqp0kJBXWhwaTpB6');"
                    "o.cred=c||'';o.cap=t||'';return JSON.stringify(o);})()")
                import json as _j
                dd = _j.loads(d or "{}")
                cred = _j.loads(dd.get("cred") or "{}")
                capt = _j.loads(dd.get("cap") or "{}")
                if cred.get("access_token"):
                    auth = cred["access_token"]
                    self.cfg["xunlei_auth"] = auth
                if capt.get("token"):
                    cap = capt["token"]
                    self.cfg["xunlei_captcha"] = cap
                ck = self.browser.read_cookies(["https://pan.xunlei.com"])[0]
                m = re.search(r"deviceid=div101\.([0-9a-f]{32})", ck)
                if m:
                    dev = m.group(1)
                    self.cfg["xunlei_device"] = dev
                ac.save_config(CONFIG, self.cfg)
            except Exception:
                pass
        return auth, cap, dev

    def _sync_aliyun_meta(self, tok):
        """补齐昵称与可写入盘，供建临时文件夹使用。"""
        try:
            drive, nick = ac.resolve_drive(tok, self.cfg.get("save_drive_id"))
            changed = False
            if drive and drive != self.cfg.get("save_drive_id"):
                self.cfg["save_drive_id"] = drive
                changed = True
            if nick and nick != self.cfg.get("nick_name"):
                self.cfg["nick_name"] = nick
                changed = True
            if changed:
                ac.save_config(CONFIG, self.cfg)
                self.q.put(("status", None))
        except Exception:
            pass

    @staticmethod
    def _is_auth_err(e):
        m = str(e).lower()
        return ("31001" in m or "require login" in m or "accesstoken" in m
                or "access token" in m or "401" in m or "5112" in m
                or "登录" in str(e) or "errno 99" in m
                or "invalidsession" in m or "userlogin" in m)

    @staticmethod
    def _is_pwd_err(e):
        m = str(e).lower()
        return ("提取码" in str(e) or "访问码" in str(e) or "passcode" in m
                or "pass_code" in m or "share_pwd" in m or "密码错误" in str(e)
                or "需要密码" in str(e) or "pwd" in m and ("empty" in m or "need" in m or "error" in m))

    def _drop_credential(self, vendor):
        key = {"aliyun": "access_token", "quark": "quark_cookie",
               "cloud189": "cloud189_cookie", "u115": "u115_cookie",
               "pan123": "pan123_token"}.get(vendor)
        if key:
            self.cfg.pop(key, None)
            ac.save_config(CONFIG, self.cfg)

    # ---------- 列分享 ----------
    def do_load(self):
        url = self.url_var.get().strip()
        vendor = detect_vendor(url)
        self.share_url = url
        if not vendor:
            self.err_var.set("链接无法识别：支持阿里/夸克/蓝奏/123/天翼/115/百度/UC/迅雷/移动/联通/OneDrive/GitHub/Gitee")
            return
        self.err_var.set("")
        self._show_busy("正在读取 %s 分享目录…" % VENDOR_NAMES.get(vendor, vendor))
        self._log("识别到 %s 分享链接" % VENDOR_NAMES.get(vendor, vendor))
        threading.Thread(target=self._load_worker, args=(vendor, url), daemon=True).start()

    def _load_worker(self, vendor, url):
        # 先按匿名/已保存凭证列目录，只有被登录拦截时才自动登录再来一次
        ok, msg, popup = False, "", False
        try:
            for attempt in (0, 1):
                try:
                    if attempt == 1:
                        self._busy_text("需要登录，正在打开登录窗口…")
                        self.ensure_login(vendor)
                    loader = {"aliyun": self._load_aliyun,
                              "quark": self._load_quark,
                              "lanzou": self._load_lanzou,
                              "pan123": self._load_pan123,
                              "cloud189": self._load_cloud189,
                              "u115": self._load_u115,
                              "github": self._load_git,
                              "gitee": self._load_git,
                              "onedrive": self._load_onedrive,
                              "baidu": self._load_baidu,
                              "uc": self._load_uc,
                              "xunlei": self._load_xunlei,
                              "mcloud": self._load_mcloud,
                              "wopan": self._load_wopan}[vendor]
                    cnt = loader(url)
                    ok, msg = True, "已读取 %d 项内容" % int(cnt or 0)
                    break
                except AuthNeeded as e:
                    self._log("未完成登录：" + str(e))
                    msg = "未完成登录：%s" % e
                    break
                except ALL_ERRORS as e:
                    if attempt == 0 and self._is_auth_err(e) and vendor in (
                            "aliyun", "quark", "cloud189", "u115", "pan123"):
                        self._log("需要登录，正在打开登录页…")
                        self._drop_credential(vendor)
                        continue
                    if self._is_pwd_err(e):
                        self.q.put(("pwd_error", None))
                        self._log("需要提取码")
                        msg = ""
                        break
                    self._log("列目录失败：" + str(e))
                    msg = "列目录失败：%s" % e
                    break
                except Exception as e:
                    self._log("出错：" + str(e))
                    msg = "出错：%s" % e
                    break
        finally:
            self._end_busy(ok, msg, popup)

    def _ensure_aliyun_share_token(self, url, sid, force=False):
        """拿到与当前 share_id 匹配的 share_token；force=True 时强制重取。"""
        if not force and self.cfg.get("share_id") == sid and self.cfg.get("share_token"):
            return self.cfg["share_token"]
        if not url:
            return self.cfg.get("share_token", "")
        self._busy_text("正在打开分享页获取分享凭证…")
        self._seed_aliyun(url)
        self.browser.ensure(url)
        self._log("正在打开分享页获取分享凭证…")
        old = self.cfg.get("share_token") if force else None
        self.cfg.pop("share_token", None)
        for _ in range(24):
            if self._cancelled():
                raise ac.AliyunError("已取消")
            time.sleep(1.5)
            d = self.browser.read_local_storage()
            tk_ = d.get("share_token")
            # 强制重取时，localStorage 里残留的旧凭证要跳过，等页面写出新的
            if tk_ and (old is None or tk_ != old):
                self.cfg["share_token"] = tk_
                self.cfg["share_id"] = sid
                ac.save_config(CONFIG, self.cfg)
                self._aliyun_relogin = False
                return self.cfg["share_token"]
        raise ac.AliyunError("AccessTokenMissing: 分享页需要登录后才能打开")

    def _load_aliyun(self, url):
        sid, fid = ac.parse_share_url(url)
        if not sid:
            raise ac.AliyunError("阿里链接无法识别")
        token = self.cfg.get("access_token", "")
        self._ensure_aliyun_share_token(url, sid, force=self._aliyun_relogin)
        self._busy_text("正在读取分享目录…")
        info = ac.share_anonymous(sid)
        infos = info.get("file_infos") or []
        if not fid:
            # 分享根就是一个文件时，不能当文件夹去列子项
            if infos and infos[0].get("type") != "folder":
                one = infos[0]
                items = [{
                    "vendor": "aliyun",
                    "kind": "file",
                    "name": one.get("file_name", ""),
                    "size": one.get("size", 0),
                    "file_id": one.get("file_id", ""),
                }]
                self.cfg["share_id"] = sid
                ac.save_config(CONFIG, self.cfg)
                self.q.put(("files", items))
                self._log("阿里分享「%s」为单文件，共 1 项" % info.get("share_name", ""))
                return 1
            fid = infos[0].get("file_id", "") if infos else ""
        if not fid:
            raise ac.AliyunError("分享内容为空或无法识别")
        raw = ac.walk_share(sid, self.cfg["share_token"], fid)
        items = [{
            "vendor": "aliyun",
            "kind": "folder" if f.get("type") == "folder" else "file",
            "name": f.get("name", ""),
            "size": f.get("size", 0),
            "file_id": f["file_id"],
        } for f in raw]
        self.cfg["share_id"] = sid
        ac.save_config(CONFIG, self.cfg)
        self.q.put(("files", items))
        self._log("阿里分享「%s」共 %d 项" % (info.get("share_name", ""), len(items)))
        return len(items)

    def _load_quark(self, url):
        pwd_id, passcode = qc.parse_share_url(url)
        passcode = self._share_pwd() or passcode
        if not pwd_id:
            raise qc.QuarkError("夸克链接无法识别")
        self._busy_text("正在读取夸克分享目录…")
        cookie = self._fresh_quark_cookie()
        stoken = qc.get_stoken(cookie, pwd_id, passcode)
        raw = qc.walk_share(cookie, pwd_id, stoken)
        items = [{
            "vendor": "quark",
            "kind": "dir" if f.get("dir") else "file",
            "name": f.get("file_name", ""),
            "size": f.get("size", 0),
            "fid": f.get("fid", ""),
            "share_fid_token": f.get("share_fid_token", ""),
        } for f in raw]
        self.cfg["quark_pwd_id"] = pwd_id
        self.cfg["quark_stoken"] = stoken
        ac.save_config(CONFIG, self.cfg)
        self.q.put(("files", items))
        self._log("夸克分享共 %d 项" % len(items))
        return len(items)

    def _load_lanzou(self, url):
        self._busy_text("正在解析蓝奏分享…")
        raw = lc.walk_share(url, pwd=self._share_pwd())
        items = [{"vendor": "lanzou", "kind": "file",
                  "name": f["name"] or "蓝奏文件", "size": f.get("size", 0),
                  "file_id": f["id"], "url": f["url"]} for f in raw]
        self.q.put(("files", items))
        self._log("蓝奏分享共 %d 项" % len(items))
        return len(items)

    def _load_pan123(self, url):
        self._busy_text("正在读取123云盘分享目录…")
        raw = pc.walk_share(url, pwd=self._share_pwd(),
                            token=self.cfg.get("pan123_token", ""))
        items = [{"vendor": "pan123", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f["file_id"],
                  "s3key": f.get("s3key", ""), "etag": f.get("etag", "")}
                 for f in raw]
        self.q.put(("files", items))
        self._log("123云盘分享共 %d 项" % len(items))
        return len(items)

    def _load_cloud189(self, url):
        self._busy_text("正在读取天翼云盘分享目录…")
        ck = self._fresh_cookie("cloud189", ["https://cloud.189.cn"], "cloud189_cookie")
        raw, info = tc.walk_share(url, pwd=self._share_pwd(), cookie=ck)
        self.cfg["cloud189_share_info"] = info
        ac.save_config(CONFIG, self.cfg)
        items = [{"vendor": "cloud189", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f["file_id"]} for f in raw]
        self.q.put(("files", items))
        self._log("天翼云盘分享共 %d 项" % len(items))
        return len(items)

    def _load_u115(self, url):
        self._busy_text("正在读取115分享目录…")
        ck = self._fresh_cookie("u115", ["https://115.com", "https://115cdn.com"],
                                "u115_cookie")
        p = self._share_pwd()
        if p:
            url = re.sub(r"[?&]password=\w+", "", url)
            url += ("&" if "?" in url else "?") + "password=" + p
        raw = uc.walk_share(url, cookie=ck)
        items = [{"vendor": "u115", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f.get("fid") or f.get("cid", ""),
                  "pickcode": f.get("pickcode", "")} for f in raw]
        self.q.put(("files", items))
        self._log("115分享共 %d 项" % len(items))
        return len(items)

    def _load_git(self, url):
        self._busy_text("正在读取仓库信息与 Release…")
        raw = gc.walk_share(url)
        items = [{"vendor": detect_vendor(url), "kind": "file",
                  "name": ("[源码] " if f.get("tag") == "source" else "[Release] ") + f["name"],
                  "size": f.get("size", 0), "file_id": str(i), "url": f["url"]}
                 for i, f in enumerate(raw)]
        self.q.put(("files", items))
        self._log("仓库可下载 %d 项（源码+最新Release附件）" % len(items))
        return len(items)

    def _load_onedrive(self, url):
        self._busy_text("正在解析 OneDrive 分享…")
        raw = od.walk_share(url)
        items = [{"vendor": "onedrive", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": str(i), "url": f.get("url", "")}
                 for i, f in enumerate(raw)]
        self.q.put(("files", items))
        self._log("OneDrive 分享共 %d 项" % len(items))
        return len(items)

    def _load_baidu(self, url):
        self._busy_text("正在读取百度分享目录…")
        ck = self._fresh_cookie("baidu", ["https://pan.baidu.com"], "baidu_cookie")
        raw, info = bc.walk_share(url, pwd=self._share_pwd(), cookie=ck)
        self.cfg["baidu_share_info"] = {k: v for k, v in info.items() if k != "files"}
        ac.save_config(CONFIG, self.cfg)
        items = [{"vendor": "baidu", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f["fs_id"],
                  "path": f.get("path", "")} for f in raw]
        self.q.put(("files", items))
        self._log("百度分享共 %d 项" % len(items))
        return len(items)

    def _load_uc(self, url):
        self._busy_text("正在读取UC分享目录…")
        ck = self._fresh_cookie("uc", ["https://drive.uc.cn", "https://pc-api.uc.cn"],
                                "uc_cookie")
        p = self._share_pwd()
        if p:
            url = re.sub(r"[?&](?:pwd|passcode)=\w+", "", url)
            url += ("&" if "?" in url else "?") + "passcode=" + p
        raw, st = ucx.walk_share(url, cookie=ck)
        self.cfg["uc_stoken"] = st
        ac.save_config(CONFIG, self.cfg)
        items = [{"vendor": "uc", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f["fid"],
                  "token": f.get("token", "")} for f in raw]
        self.q.put(("files", items))
        self._log("UC分享共 %d 项" % len(items))
        return len(items)

    def _load_xunlei(self, url):
        self._busy_text("正在读取迅雷分享目录…")
        # 迅雷接口需要设备号+验证码：打开分享页由前端生成后读取（无需登录）
        cap, dev = "", ""
        try:
            self.browser.ensure(url)
            time.sleep(4)
            dev = self.browser.evaluate('localStorage.getItem("deviceid")') or ""
            capt = json.loads(self.browser.evaluate(
                'localStorage.getItem("captcha_Xqp0kJBXWhwaTpB6")') or "{}")
            cap = capt.get("token", "")
            if dev:
                self.cfg["xunlei_device"] = dev
            if cap:
                self.cfg["xunlei_captcha"] = cap
            ac.save_config(CONFIG, self.cfg)
            self.browser.hide_window()
        except Exception:
            cap = self.cfg.get("xunlei_captcha", "")
            dev = self.cfg.get("xunlei_device", "")
        raw, pct = xc.walk_share(url, pwd=self._share_pwd(), captcha=cap, device=dev)
        self.cfg["xunlei_pct"] = pct
        ac.save_config(CONFIG, self.cfg)
        items = [{"vendor": "xunlei", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f["fid"]} for f in raw]
        self.q.put(("files", items))
        self._log("迅雷分享共 %d 项" % len(items))
        return len(items)

    def _load_mcloud(self, url):
        self._busy_text("正在读取移动云分享目录…")
        auth = self.cfg.get("mcloud_auth", "")
        account = self.cfg.get("mcloud_account", "")
        raw = mc.walk_share(url, pwd=self._share_pwd(), auth=auth, account=account)
        items = [{"vendor": "mcloud", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f["co_id"]} for f in raw]
        self.q.put(("files", items))
        self._log("移动云分享共 %d 项" % len(items))
        return len(items)

    def _load_wopan(self, url):
        self._busy_text("正在读取联通云分享目录…")
        raw = wc.walk_share(url, token=self.cfg.get("wopan_token", ""))
        items = [{"vendor": "wopan", "kind": f["kind"], "name": f["name"],
                  "size": f.get("size", 0), "file_id": f["fid"]} for f in raw]
        self.q.put(("files", items))
        self._log("联通云分享共 %d 项" % len(items))
        return len(items)

    # ---------- 列表 ----------
    def _fill_tree(self, items):
        self.files = items
        self.tree.delete(*self.tree.get_children())
        self.checked.clear()
        for i, f in enumerate(items):
            is_dir = f["kind"] in ("dir", "folder")
            tag = "📁 " if is_dir else ""
            size = "-" if is_dir else self._fmt(f.get("size", 0))
            mark = "—" if is_dir else "☐"
            self.tree.insert("", "end", iid=str(i), values=(mark, tag + f["name"], size),
                             tags=("dir",) if is_dir else ())
        # 傻瓜流程：列出即默认全选所有文件，直接点下载即可
        for i, f in enumerate(items):
            if f["kind"] not in ("dir", "folder"):
                self._toggle(i, True)
        self._update_download_btn()

    @staticmethod
    def _fmt(n):
        """字节数或已带单位的字符串（蓝奏返回 '93.8 M'）都能安全显示。"""
        if n is None or n == "":
            return "-"
        if isinstance(n, str):
            s = n.strip()
            if not s:
                return "-"
            try:
                n = float(s)
            except ValueError:
                return s  # 已是 "93.8 M" 这类可读文本
        try:
            n = float(n)
        except (TypeError, ValueError):
            return "-"
        if n <= 0:
            return "-"
        if n < 1024:
            return "%d B" % n
        if n < 1048576:
            return "%.1f KB" % (n / 1024)
        if n < 1073741824:
            return "%.2f MB" % (n / 1048576)
        return "%.2f GB" % (n / 1073741824)

    def _on_tree_click(self, event):
        """点行内任意位置都能切换，不用去戳那个小方框。"""
        if self.tree.identify_region(event.x, event.y) in ("heading", "separator"):
            return
        row = self.tree.identify_row(event.y)
        if not row:
            return
        self._toggle(int(row))

    def _toggle(self, i, force=None):
        if i < 0 or i >= len(self.files):
            return
        if self.files[i]["kind"] in ("dir", "folder"):
            return
        want = (i not in self.checked) if force is None else force
        if want:
            self.checked.add(i)
            self.tree.set(str(i), "check", "☑")
            self.tree.item(str(i), tags=("chk",))
        else:
            self.checked.discard(i)
            self.tree.set(str(i), "check", "☐")
            self.tree.item(str(i), tags=())
        self._update_download_btn()

    def check_all(self):
        for i, f in enumerate(self.files):
            if f["kind"] not in ("dir", "folder"):
                self._toggle(i, True)

    def uncheck_all(self):
        for i in list(self.checked):
            self._toggle(i, False)
        self.checked.clear()
        self._update_download_btn()

    def invert_all(self):
        for i, f in enumerate(self.files):
            if f["kind"] in ("dir", "folder"):
                continue
            self._toggle(i, i not in self.checked)

    # ---------- 下载 ----------
    def choose_dir(self):
        d = filedialog.askdirectory(initialdir=self.dir_var.get())
        if d:
            self.cfg["download_dir"] = d
            ac.save_config(CONFIG, self.cfg)
            self.dir_var.set(d)

    def open_dir(self):
        d = self.dir_var.get() or self.cfg.get("download_dir", DEFAULT_DIR)
        try:
            if not os.path.isdir(d):
                os.makedirs(d, exist_ok=True)
            os.startfile(d)
        except Exception as e:
            messagebox.showwarning("提示", "打不开这个文件夹：\n%s\n%s" % (d, e))

    def _result_dialog(self, msg, folder=None, failed=False):
        """结果弹窗：成功=确定/打开文件夹；失败=确定/查看详情。居中于主窗。"""
        dlg = tk.Toplevel(self.root)
        dlg.title(APP_NAME)
        dlg.configure(bg=CARD)
        dlg.resizable(False, False)
        try:
            dlg.transient(self.root)
            if getattr(self, "_icon", None):
                dlg.iconphoto(False, self._icon)
            apply_dark_titlebar(dlg)
        except Exception:
            pass
        tk.Label(dlg, text=msg, bg=CARD, fg=FG, justify="left",
                 font=("Microsoft YaHei UI", 10)).pack(anchor="w", padx=22, pady=(20, 10))
        row = tk.Frame(dlg, bg=CARD)
        row.pack(fill="x", padx=18, pady=(4, 16))

        def close():
            try:
                dlg.grab_release()
            except Exception:
                pass
            dlg.destroy()

        if failed:
            def show_detail():
                close()
                if not self._log_open:
                    self.toggle_log()
                self.logbox.see("end")

            tk.Button(row, text="查看详情", width=12, command=show_detail,
                      bg=ACCENT, fg="#ffffff", activebackground=ACCENT_HI,
                      activeforeground="#ffffff", relief="flat", cursor="hand2",
                      font=("Microsoft YaHei UI", 10)).pack(side="right", padx=(8, 0))
        elif folder:
            def open_it():
                close()
                try:
                    if not os.path.isdir(folder):
                        os.makedirs(folder, exist_ok=True)
                    os.startfile(folder)
                except Exception as e:
                    self.status_var.set("打不开文件夹：%s" % e)

            tk.Button(row, text="打开文件夹", width=12, command=open_it,
                      bg=ACCENT, fg="#ffffff", activebackground=ACCENT_HI,
                      activeforeground="#ffffff", relief="flat", cursor="hand2",
                      font=("Microsoft YaHei UI", 10)).pack(side="right", padx=(8, 0))
        tk.Button(row, text="确定", width=10, command=close,
                  bg="#2e3542", fg=FG, activebackground="#3a4152",
                  activeforeground=FG, relief="flat", cursor="hand2",
                  font=("Microsoft YaHei UI", 10)).pack(side="right")

        dlg.update_idletasks()
        center_on(dlg, self.root, max(360, dlg.winfo_reqwidth()), dlg.winfo_reqheight())
        try:
            dlg.lift()
            dlg.grab_set()
            dlg.focus_set()
        except Exception:
            pass
        dlg.bind("<Return>", lambda e: close())
        dlg.bind("<Escape>", lambda e: close())

    def do_download(self):
        if not self.checked:
            self.status_var.set("请先在列表中勾选文件")
            return
        self._show_busy("正在准备下载，检查登录状态…")
        threading.Thread(target=self._download_worker,
                         args=(sorted(self.checked),), daemon=True).start()

    def _download_worker(self, idxs):
        ddir = self.cfg.get("download_dir", DEFAULT_DIR)
        ok = fail = 0
        msg, popup, done = "", False, False
        try:
            os.makedirs(ddir, exist_ok=True)
            vendor = self.files[idxs[0]]["vendor"] if idxs else ""
            targets = [self.files[i] for i in idxs]
            for attempt in (0, 1):
                try:
                    self._busy_text("正在检查登录状态…")
                    if vendor in ("aliyun", "quark", "pan123", "cloud189", "u115",
                                  "baidu", "uc", "xunlei", "mcloud", "wopan"):
                        self.ensure_login(vendor)
                    worker = {"aliyun": self._download_aliyun,
                              "quark": self._download_quark,
                              "lanzou": self._download_lanzou,
                              "pan123": self._download_pan123,
                              "cloud189": self._download_cloud189,
                              "u115": self._download_u115,
                              "github": self._download_git,
                              "gitee": self._download_git,
                              "onedrive": self._download_onedrive,
                              "baidu": self._download_baidu,
                              "uc": self._download_uc,
                              "xunlei": self._download_xunlei,
                              "mcloud": self._download_mcloud,
                              "wopan": self._download_wopan}.get(vendor)
                    if not worker:
                        msg = "未知网盘类型"
                        break
                    ok, fail = worker(targets, ddir)
                    done = True
                    break
                except AuthNeeded as e:
                    self._log("未完成登录：" + str(e))
                    msg = "未完成登录：%s" % e
                    break
                except ALL_ERRORS as e:
                    if attempt == 0 and self._is_auth_err(e):
                        self._log("登录态失效，正在重新登录…")
                        self._busy_text("登录态失效，正在打开登录窗口…")
                        self._drop_credential(vendor)
                        if vendor == "aliyun":
                            self.login_aliyun()
                        elif vendor == "quark":
                            self.login_quark()
                        else:
                            self.ensure_login(vendor)
                        continue
                    self._log("✘ 下载出错：" + str(e))
                    msg = "下载出错：%s" % e
                    break
                except Exception as e:
                    self._log("✘ 下载出错：" + str(e))
                    msg = "下载出错：%s" % e
                    break
        finally:
            self._log("—— 任务结束 ——")
            if done:
                msg = "下载完成：成功 %d 个，失败 %d 个\n保存到：%s" % (ok, fail, ddir)
                popup = True
            self._end_busy(done, msg, popup, ddir if done else None)

    def _download_aliyun(self, targets, ddir):
        token = self.cfg["access_token"]
        sid = self.cfg.get("share_id", "") or ac.parse_share_url(self.share_url)[0]
        self._ensure_aliyun_share_token(self.share_url, sid, force=self._aliyun_relogin)
        st = self.cfg.get("share_token", "")
        if not st:
            st = self._ensure_aliyun_share_token(self.share_url, sid, force=True)
        drive, _ = ac.resolve_drive(token, self.cfg.get("save_drive_id"))
        if drive != self.cfg.get("save_drive_id"):
            self.cfg["save_drive_id"] = drive
            ac.save_config(CONFIG, self.cfg)
        parent = "root"
        name = ac.TEMP_PREFIX + time.strftime("%Y%m%d_%H%M%S")
        folder = None
        ok = fail = 0
        try:
            self._busy_text("正在阿里网盘创建临时文件夹…")
            folder = ac.create_folder(token, drive, parent, name)
            self._log("已在阿里网盘创建临时文件夹 %s（盘 %s）" % (name, drive))
            st_box = {"st": st}
            st_lock = threading.Lock()

            def get_url(t):
                with st_lock:
                    cur = st_box["st"]
                    try:
                        new_id = ac.copy_to_drive(token, cur, sid, t["file_id"], folder, drive)
                    except ac.AliyunError as e:
                        if "shareid" not in str(e).lower().replace(" ", ""):
                            raise
                        self._log("分享凭证已失效，正在重新获取…")
                        cur = self._ensure_aliyun_share_token(self.share_url, sid, force=True)
                        st_box["st"] = cur
                        new_id = ac.copy_to_drive(token, cur, sid, t["file_id"], folder, drive)
                return ac.get_download_url(token, drive, new_id), t["name"]

            ok, fail = self._parallel_download(targets, ddir, get_url,
                                               ac.download_file, workers=3)
        finally:
            if folder:
                self._busy_text("正在清理网盘临时文件夹…")
                try:
                    ac.purge_folder(token, drive, folder)
                    self._log("已清理阿里网盘临时文件夹 %s" % name)
                except Exception as e:
                    self._log("清理临时文件夹失败：%s" % e)
        return ok, fail

    def _download_quark(self, targets, ddir):
        cookie = self._fresh_quark_cookie()
        pwd_id = self.cfg.get("quark_pwd_id", "")
        stoken = self.cfg.get("quark_stoken", "")
        name = qc.TEMP_PREFIX + time.strftime("%Y%m%d_%H%M%S")
        folder = None
        ok = fail = 0
        try:
            self._busy_text("正在夸克网盘创建临时文件夹…")
            folder = qc.mkdir(cookie, name)
            self._log("已在夸克网盘创建临时文件夹 %s" % name)
            self._busy_text("正在转存 %d 个文件…" % len(targets))
            top_fids = []
            for s in range(0, len(targets), 100):
                chunk = targets[s:s + 100]
                top_fids += qc.save_files(cookie, pwd_id, stoken,
                                          [t["fid"] for t in chunk],
                                          [t["share_fid_token"] for t in chunk],
                                          to_pdir_fid=folder)
            if len(top_fids) != len(targets):
                self._log("提示：转存返回 %d 项，勾选 %d 项" % (len(top_fids), len(targets)))
            pairs = [(t, top_fids[i]) for i, t in enumerate(targets)
                     if i < len(top_fids) and top_fids[i]]
            for t in targets[len(top_fids):]:
                self._log("✘ %s：未取得转存后文件 ID" % t["name"])
                fail += 1

            def get_url(p):
                t, fid = p
                return qc.get_download_url(cookie, fid), t["name"]

            o, f = self._parallel_download(pairs, ddir, get_url,
                                           qc.download_file, workers=3, cookie=cookie)
            ok += o
            fail += f
        finally:
            if folder:
                self._busy_text("正在清理网盘临时文件夹…")
                try:
                    qc.purge_fids(cookie, [folder])
                    self._log("已清理夸克网盘临时文件夹 %s" % name)
                except Exception as e:
                    self._log("清理临时文件夹失败：%s" % e)
        return ok, fail

    def _lanzou_browser_link(self, share_url):
        """内置浏览器打开分享页→下载页→跳转页，返回 (原始下载链接, 风控Cookie)。"""
        self.browser.ensure(share_url)
        for _ in range(5):
            if self._cancelled():
                raise lc.LanzouError("已取消")
            time.sleep(0.5)
        html = self.browser.evaluate("document.documentElement.outerHTML") or ""
        m = re.search(r'<iframe[^>]+src="(/fn\?[^"]+)"', html)
        origin = lc._origin(share_url)
        if m:
            self.browser.navigate(origin + m.group(1))
            for _ in range(7):
                if self._cancelled():
                    raise lc.LanzouError("已取消")
                time.sleep(0.5)
        links = json.loads(self.browser.evaluate(
            'JSON.stringify(Array.from(document.querySelectorAll("a")).map(a=>a.href))') or "[]")
        links = [u for u in links if "/file/" in u]
        if not links:
            raise lc.LanzouError("下载页未生成链接（可能失效）")
        self.browser.navigate(links[0])
        for _ in range(8):
            if self._cancelled():
                raise lc.LanzouError("已取消")
            time.sleep(0.5)
        ck, _ = self.browser.read_cookies([links[0]])
        return links[0], ck

    def _lanzou_verify_link(self, share_url):
        """蓝奏要求人机验证时：在内置浏览器里按线路提交验证，直接拿到直链。"""
        self.browser.show_window()
        link, ck = self._lanzou_browser_link(share_url)
        html = self.browser.evaluate("document.documentElement.outerHTML") or ""
        if lc.needs_verify(html):
            self._busy_text("正在通过蓝奏安全验证…")
            dl = lc.solve_verify(self.browser)
            if dl:
                self.browser.hide_window()
                return dl
            return ""
        dl, _ = lc.get_direct_url(share_url, self._share_pwd(), browser_cookie=ck)
        self.browser.hide_window()
        return dl

    def _download_lanzou(self, targets, ddir):
        ok = fail = 0
        total = len(targets)
        for n, t in enumerate(targets, 1):
            if self._cancelled():
                self._log("已取消，剩余文件未下载")
                break
            self._busy_text("正在解析 %d/%d：%s" % (n, total, t["name"][:20]))
            try:
                url = t.get("url", "")
                name = ""
                # 文件夹内文件带免密令牌，不能再提交提取码
                pwd = "" if "webpage=" in url else self._share_pwd()
                try:
                    dl, name = lc.get_direct_url(url, pwd)
                except lc.LanzouError:
                    # 风控/人机验证：内置浏览器完成验证后直接取直链
                    self._busy_text("正在通过安全验证 %d/%d…" % (n, total))
                    dl = self._lanzou_verify_link(url)
                    if not dl:
                        raise lc.LanzouError("安全验证未通过，请稍后重试")
                if self._cancelled():
                    break
                fname = t["name"] if t["name"] != "蓝奏文件" else (name or "lanzou_file")
                self._busy_text("正在下载 %d/%d：%s" % (n, total, fname[:20]))
                self._dl_with_speed(lc.download_file, dl,
                                    os.path.join(ddir, ac.safe_name(fname)))
                self._log("✔ 已下载 " + fname)
                ok += 1
                time.sleep(1.2)  # 蓝奏风控：慢速串行
            except InterruptedError:
                break
            except Exception as e:
                self._log("✘ %s：%s" % (t["name"], e))
                fail += 1
        return ok, fail


    def _download_pan123(self, targets, ddir):
        ok = fail = 0
        total = len(targets)
        token = self.cfg.get("pan123_token", "")
        for n, t in enumerate(targets, 1):
            if self._cancelled():
                self._log("已取消，剩余文件未下载")
                break
            self._busy_text("正在下载 %d/%d：%s" % (n, total, t["name"][:20]))
            try:
                try:
                    dl = pc.get_download_url(self.share_url, t, token=token)
                except pc.Pan123Error as e:
                    if self._is_auth_err(e) and not token:
                        self.ensure_login_extra("pan123")
                        token = self.cfg.get("pan123_token", "")
                        dl = pc.get_download_url(self.share_url, t, token=token)
                    else:
                        raise
                self._dl_with_speed(pc.download_file, dl,
                                    os.path.join(ddir, ac.safe_name(t["name"])))
                self._log("✔ 已下载 " + t["name"])
                ok += 1
            except InterruptedError:
                break
            except Exception as e:
                self._log("✘ %s：%s" % (t["name"], e))
                fail += 1
        return ok, fail

    def _download_cloud189(self, targets, ddir):
        ck = self._fresh_cookie("cloud189", ["https://cloud.189.cn"], "cloud189_cookie")
        info = self.cfg.get("cloud189_share_info") or {}
        if not info:
            _, info = tc.walk_share(self.share_url)
        name = tc.TEMP_PREFIX + time.strftime("%Y%m%d_%H%M%S")
        folder = None
        ok = fail = 0
        try:
            self._busy_text("正在天翼云盘创建临时文件夹…")
            folder = tc.mkdir(ck, name)
            self._busy_text("正在转存 %d 个文件…" % len(targets))
            tc.save_share(ck, info, targets, folder)
            own = {f.get("name"): f for f in tc.list_own(ck, folder)}
            total = len(targets)
            for n, t in enumerate(targets, 1):
                if self._cancelled():
                    self._log("已取消，剩余文件未下载")
                    break
                self._busy_text("正在下载 %d/%d：%s" % (n, total, t["name"][:20]))
                try:
                    f = own.get(t["name"])
                    if not f:
                        raise tc.Cloud189Error("转存后未找到文件")
                    dl = tc.get_download_url(ck, f.get("id"))
                    self._dl_with_speed(tc.download_file, dl,
                                        os.path.join(ddir, ac.safe_name(t["name"])),
                                        cookie=ck)
                    self._log("✔ 已下载 " + t["name"])
                    ok += 1
                except Exception as e:
                    self._log("✘ %s：%s" % (t["name"], e))
                    fail += 1
        finally:
            if folder:
                self._busy_text("正在清理网盘临时文件夹…")
                try:
                    tc.delete_files(ck, [folder])
                    self._log("已清理天翼临时文件夹")
                except Exception as e:
                    self._log("清理临时文件夹失败：%s" % e)
        return ok, fail

    def _download_u115(self, targets, ddir):
        ck = self._fresh_cookie("u115", ["https://115.com", "https://115cdn.com"],
                                "u115_cookie")
        code, pwd = uc.parse_share_url(self.share_url)
        pwd = self._share_pwd() or pwd
        name = uc.TEMP_PREFIX + time.strftime("%Y%m%d_%H%M%S")
        folder = None
        ok = fail = 0
        try:
            self._busy_text("正在115网盘创建临时文件夹…")
            folder = uc.mkdir(ck, name)
            self._busy_text("正在转存 %d 个文件…" % len(targets))
            uc.receive(ck, code, pwd, [t["file_id"] for t in targets], folder)
            own = {f.get("n"): f for f in uc.list_own(ck, folder)}
            total = len(targets)
            for n, t in enumerate(targets, 1):
                if self._cancelled():
                    self._log("已取消，剩余文件未下载")
                    break
                self._busy_text("正在下载 %d/%d：%s" % (n, total, t["name"][:20]))
                try:
                    f = own.get(t["name"])
                    pc_ = (f or {}).get("pc") or t.get("pickcode", "")
                    if not pc_:
                        raise uc.U115Error("未取得文件提取码")
                    dl = uc.get_download_url(ck, pc_)
                    self._dl_with_speed(uc.download_file, dl,
                                        os.path.join(ddir, ac.safe_name(t["name"])),
                                        cookie=ck)
                    self._log("✔ 已下载 " + t["name"])
                    ok += 1
                except Exception as e:
                    self._log("✘ %s：%s" % (t["name"], e))
                    fail += 1
        finally:
            if folder:
                self._busy_text("正在清理网盘临时文件夹…")
                try:
                    uc.delete(ck, [folder])
                    self._log("已清理115临时文件夹")
                except Exception as e:
                    self._log("清理临时文件夹失败：%s" % e)
        return ok, fail

    def _dl_with_speed(self, dl_fn, url, dest, **kw):
        """统一下载：实时网速上报 + 取消检查。dl_fn 需支持 progress_cb。"""
        state = {"last_t": time.time(), "last_b": 0, "acc": 0.0}

        def cb(done, total):
            if self._cancelled():
                raise InterruptedError("已取消")
            now = time.time()
            dt = now - state["last_t"]
            if dt >= 0.5:
                inst = (done - state["last_b"]) / dt
                state["acc"] = inst if state["acc"] == 0 else state["acc"] * 0.6 + inst * 0.4
                pct = ("%.0f%%" % (done * 100.0 / total)) if total else ""
                self._busy_speed("%s  %s" % (fmt_speed(state["acc"]), pct))
                state["last_t"] = now
                state["last_b"] = done

        try:
            return dl_fn(url, dest, progress_cb=cb, **kw)
        finally:
            self._busy_speed("")

    def _parallel_download(self, targets, ddir, get_url, dl_fn, workers=3, **dlkw):
        """多文件并发下载通用流程。get_url(t)→(url, filename)。
        并发数可在 config.json 的 download_threads 调整（1~6，默认3）。"""
        try:
            workers = int(self.cfg.get("download_threads", workers))
        except Exception:
            pass
        workers = max(1, min(6, workers))
        total = len(targets)
        counter = {"n": 0}
        lock = threading.Lock()

        def one(t):
            if self._cancelled():
                raise InterruptedError("已取消")
            url, name = get_url(t)
            with lock:
                counter["n"] += 1
                self._busy_text("正在下载 %d/%d：%s" % (counter["n"], total, name[:20]))
            self._dl_with_speed(dl_fn, url, os.path.join(ddir, ac.safe_name(name)), **dlkw)
            self._log("✔ 已下载 " + name)

        ok, fail, errs = run_parallel(one, targets, workers=workers,
                                      cancel=self.cancel_event)
        for e in errs:
            if "已取消" not in str(e):
                self._log("✘ 下载失败：%s" % str(e)[:160])
        return ok, fail

    def _download_git(self, targets, ddir):
        mirrors = self.cfg.get("github_mirrors")

        def dl(url, dest, progress_cb=None, **kw):
            return gc.download_file(url, dest, progress_cb=progress_cb, mirrors=mirrors)

        return self._parallel_download(
            targets, ddir,
            lambda t: (t["url"], re.sub(r"^\[(源码|Release)\] ", "", t["name"])),
            dl, workers=3)

    def _download_onedrive(self, targets, ddir):
        return self._parallel_download(
            targets, ddir, lambda t: (t.get("url", ""), t["name"]),
            od.download_file, workers=3)

    def _download_baidu(self, targets, ddir):
        ck = self._fresh_cookie("baidu", ["https://pan.baidu.com"], "baidu_cookie")
        info = self.cfg.get("baidu_share_info") or {}
        path = None
        ok = fail = 0
        try:
            if info.get("self"):
                self._busy_text("正在获取百度网盘文件直链…")
                own_files = [{"fs_id": t["file_id"], "server_filename": t["name"]}
                             for t in targets]
            else:
                path = bc.TEMP_PREFIX + time.strftime("%Y%m%d_%H%M%S")
                self._busy_text("正在百度网盘创建临时文件夹…")
                bc.mkdir(ck, path)
                self._busy_text("正在转存 %d 个文件…" % len(targets))
                bc.transfer(ck, info, [t["file_id"] for t in targets], path)
                # 勾选可能是文件夹：递归展开取内部文件的直链
                own_files = bc.walk_own(ck, path)
            if not own_files:
                raise bc.BaiduError("转存后未找到可下载文件")
            def get_url(f):
                return bc.get_dlink(ck, f), f.get("server_filename", "file")

            ok, fail = self._parallel_download(
                own_files, ddir, get_url, bc.download_file,
                workers=int(self.cfg.get("download_threads", 4)), cookie=ck)
        finally:
            if path:
                self._busy_text("正在清理网盘临时文件夹…")
                try:
                    bc.delete_own(ck, [path])
                    self._log("已清理百度临时文件夹")
                except Exception as e:
                    self._log("清理临时文件夹失败：%s" % e)
        return ok, fail

    def _download_uc(self, targets, ddir):
        ck = self._fresh_cookie("uc", ["https://drive.uc.cn", "https://pc-api.uc.cn"],
                                "uc_cookie")
        pid, _ = ucx.parse_share_url(self.share_url)
        st = self.cfg.get("uc_stoken", "")
        name = ucx.TEMP_PREFIX + time.strftime("%Y%m%d_%H%M%S")
        folder = None
        ok = fail = 0
        try:
            self._busy_text("正在UC网盘创建临时文件夹…")
            folder = ucx.mkdir(ck, name)
            self._busy_text("正在转存 %d 个文件…" % len(targets))
            saved_fids = ucx.save_files(ck, pid, st, [t["file_id"] for t in targets],
                                        [t.get("token", "") for t in targets], folder)
            if len(saved_fids) != len(targets):
                raise ucx.UcError("转存结果与所选文件数量不一致，请重试")
            ut = ucx.get_ut(ck)
            total = len(targets)
            for n, t in enumerate(targets, 1):
                if self._cancelled():
                    self._log("已取消，剩余文件未下载")
                    break
                self._busy_text("正在下载 %d/%d：%s" % (n, total, t["name"][:20]))
                try:
                    dl = ucx.get_download_url(ck, [saved_fids[n - 1]], ut)
                    if not dl:
                        raise ucx.UcError("未取得直链")
                    self._dl_with_speed(ucx.download_file, dl,
                                        os.path.join(ddir, ac.safe_name(t["name"])),
                                        cookie=ck)
                    self._log("✔ 已下载 " + t["name"])
                    ok += 1
                except Exception as e:
                    self._log("✘ %s：%s" % (t["name"], e))
                    fail += 1
        finally:
            if folder:
                self._busy_text("正在清理网盘临时文件夹…")
                try:
                    ucx.delete_fids(ck, [folder])
                    self._log("已清理UC临时文件夹")
                except Exception as e:
                    self._log("清理临时文件夹失败：%s" % e)
        return ok, fail

    def _download_xunlei(self, targets, ddir):
        auth, cap, dev = self._xunlei_creds()
        sid, _ = xc.parse_share_url(self.share_url)
        pct = self.cfg.get("xunlei_pct", "")
        name = xc.TEMP_PREFIX + time.strftime("%Y%m%d_%H%M%S")
        folder = None
        ok = fail = 0
        try:
            self._busy_text("正在迅雷云盘创建临时文件夹…")
            folder = xc.mkdir(auth, cap, dev, name)
            self._busy_text("正在转存 %d 个文件…" % len(targets))
            trace = xc.restore(auth, cap, dev, sid, pct,
                               [t["file_id"] for t in targets], folder)
            missing = [t["name"] for t in targets if not trace.get(t["file_id"])]
            if missing:
                raise xc.XunleiError("转存结果缺少文件 ID：%s，请重试" % "、".join(missing[:3]))
            total = len(targets)
            for n, t in enumerate(targets, 1):
                if self._cancelled():
                    self._log("已取消，剩余文件未下载")
                    break
                self._busy_text("正在下载 %d/%d：%s" % (n, total, t["name"][:20]))
                try:
                    new_id = trace[t["file_id"]]
                    dl = xc.get_download_url(auth, cap, dev, new_id)
                    self._dl_with_speed(xc.download_file, dl,
                                        os.path.join(ddir, ac.safe_name(t["name"])))
                    self._log("✔ 已下载 " + t["name"])
                    ok += 1
                except Exception as e:
                    self._log("✘ %s：%s" % (t["name"], e))
                    fail += 1
        finally:
            if folder:
                self._busy_text("正在清理网盘临时文件夹…")
                try:
                    xc.batch_trash(auth, cap, dev, [folder])
                    self._log("已清理迅雷临时文件夹")
                except Exception as e:
                    self._log("清理临时文件夹失败：%s" % e)
        return ok, fail

    def _download_mcloud(self, targets, ddir):
        lid, _ = mc.parse_share_url(self.share_url)
        auth = self.cfg.get("mcloud_auth", "")
        account = self.cfg.get("mcloud_account", "")
        ok = fail = 0
        total = len(targets)
        for n, t in enumerate(targets, 1):
            if self._cancelled():
                self._log("已取消，剩余文件未下载")
                break
            self._busy_text("正在下载 %d/%d：%s" % (n, total, t["name"][:20]))
            try:
                dl = mc.get_download_url(lid, t["file_id"], auth, account)
                self._dl_with_speed(mc.download_file, dl,
                                    os.path.join(ddir, ac.safe_name(t["name"])))
                self._log("✔ 已下载 " + t["name"])
                ok += 1
            except Exception as e:
                self._log("✘ %s：%s" % (t["name"], e))
                fail += 1
        return ok, fail

    def _download_wopan(self, targets, ddir):
        tok = self.cfg.get("wopan_token", "")
        ok = fail = 0
        total = len(targets)
        for n, t in enumerate(targets, 1):
            if self._cancelled():
                self._log("已取消，剩余文件未下载")
                break
            self._busy_text("正在下载 %d/%d：%s" % (n, total, t["name"][:20]))
            try:
                dl = wc.get_download_url(tok, [t["file_id"]])
                self._dl_with_speed(wc.download_file, dl,
                                    os.path.join(ddir, ac.safe_name(t["name"])))
                self._log("✔ 已下载 " + t["name"])
                ok += 1
            except Exception as e:
                self._log("✘ %s：%s" % (t["name"], e))
                fail += 1
        return ok, fail

    # ---------- 退出 ----------
    def _on_close(self):
        try:
            self.browser.close()
        except Exception:
            pass
        self.root.destroy()


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
