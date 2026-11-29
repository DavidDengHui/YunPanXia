# -*- coding: utf-8 -*-
"""通过系统 Edge 的 CDP 远程调试通道打开页面、读取 localStorage（不依赖 WebView2 Runtime）。"""
import json
import os
import subprocess
import time
import urllib.request

import websocket  # websocket-client

BROWSER_PATHS = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Chromium\Application\chrome.exe",
    r"C:\Program Files\BraveSoftware\Brave-Browser\Application\brave.exe",
    r"C:\Program Files\Vivaldi\Application\vivaldi.exe",
]


def _edge_path():
    """按优先级找可用的 Chromium 内核浏览器（Edge 优先，其次 Chrome/Chromium 等）。"""
    for p in BROWSER_PATHS:
        if os.path.exists(p):
            return p
    raise RuntimeError("未找到 Edge / Chrome 等 Chromium 内核浏览器")


class CdpBrowser:
    def __init__(self, port=9222, profile_dir=None, command=None, cwd=None, log=None,
                 win_title=""):
        self.port = port
        self._win_title = win_title
        self.profile_dir = profile_dir or os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "edge-profile")
        self.command = command          # 给了就用它启动（内置浏览器）；否则找系统 Chromium
        self.cwd = cwd
        self.log = log or (lambda m: None)
        self.proc = None
        self.ws = None
        self._target_ws = None
        self._msg_id = 0

    def start(self, url="about:blank"):
        os.makedirs(self.profile_dir, exist_ok=True)
        if self.command:
            args = list(self.command) + [str(self.port), self.profile_dir]
        else:
            args = [
                _edge_path(),
                f"--remote-debugging-port={self.port}",
                f"--user-data-dir={self.profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-sync",
                "--disable-notifications",
                "--disable-popup-blocking",
                "--disable-features=Translate,PermissionPromptOnStartup",
                "--remote-allow-origins=*",
                "about:blank",
            ]
        kw = {}
        if os.name == "nt":
            # 只隐藏控制台，绝不能隐藏 GUI 窗口（SW_HIDE 会连登录窗一起藏掉）
            kw["creationflags"] = subprocess.CREATE_NO_WINDOW
        self.proc = subprocess.Popen(args, cwd=self.cwd, **kw)
        self._wait_devtools(timeout=40 if self.command else 15)
        if url and url != "about:blank":
            self.navigate(url)

    def _http(self, path):
        with urllib.request.urlopen(
                f"http://127.0.0.1:{self.port}{path}", timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))

    def _put(self, path):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", method="PUT")
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode("utf-8"))

    def _wait_devtools(self, timeout=15):
        end = time.time() + timeout
        while time.time() < end:
            try:
                self._http("/json")          # QtWebEngine 只支持 /json，/json/version 会挂住
                return
            except Exception:
                time.sleep(0.5)
        raise RuntimeError("浏览器调试端口未就绪")

    def _page_ws(self):
        tabs = self._http("/json")
        for t in tabs:
            if t.get("type") == "page":
                return t["webSocketDebuggerUrl"]
        raise RuntimeError("未找到页面标签")

    def connect(self):
        ws_url = self._target_ws or self._page_ws()
        self.ws = websocket.create_connection(ws_url, timeout=10)

    def call(self, method, params=None):
        """调用任意 CDP 方法并返回 result。"""
        if self.ws is None:
            self.connect()
        self._msg_id += 1
        mid = self._msg_id
        self.ws.send(json.dumps({
            "id": mid, "method": method, "params": params or {},
        }))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError("CDP %s: %s" % (method, msg["error"]))
                return msg.get("result", {})

    def evaluate(self, expression, await_promise=False):
        res = self.call("Runtime.evaluate", {
            "expression": expression, "returnByValue": True,
            "awaitPromise": await_promise,
        })
        if "exceptionDetails" in res:
            raise RuntimeError(str(res["exceptionDetails"]))
        return res.get("result", {}).get("value")

    def is_alive(self):
        try:
            self._http("/json")
            return True
        except Exception:
            return False

    def ensure(self, url):
        """确保浏览器与调试端口可用；端口失效则重启。"""
        if self.is_alive():
            if url:
                self.navigate(url)
            return
        self.close()
        self.ws = None
        self._target_ws = None
        self.start(url or "about:blank")

    def navigate(self, url, timeout=30):
        """在已有标签里直接跳转（内置浏览器没有 /json/new，统一走 Page.navigate）。"""
        if self.ws is None:
            self._target_ws = self._page_ws()
            self.connect()
        try:
            self.call("Page.enable")
        except Exception:
            pass
        self.call("Page.navigate", {"url": url})
        end = time.time() + timeout
        while time.time() < end:
            try:
                if self.evaluate("document.readyState") == "complete":
                    break
            except Exception:
                pass
            time.sleep(0.4)
        time.sleep(0.6)

    def read_local_storage(self):
        js = r"""
        (function(){
          function g(k){try{return JSON.parse(localStorage.getItem(k)||'{}');}catch(e){return {};}}
          var t=g('token'), s=g('shareToken'), sp=[];
          try{sp=JSON.parse(localStorage.getItem('ADRIVE_SHARE_SAVEPATH')||'[]');}catch(e){}
          var p=sp[0]||{};
          return JSON.stringify({
            access_token:t.access_token||'', refresh_token:t.refresh_token||'',
            user_id:t.user_id||'', domain_id:t.domain_id||'', nick_name:t.nick_name||'',
            share_id:s.share_id||'', share_token:s.share_token||'',
            save_drive_id:p.driveId||'', save_folder_id:p.folderId||''
          });
        })()
        """
        val = self.evaluate(js)
        return json.loads(val) if val else {}

    def read_cookie(self):
        """读取当前页面 document.cookie（会漏掉 HttpOnly 键）。"""
        return self.evaluate("document.cookie") or ""

    def set_cookies(self, header, url):
        """把已有 Cookie 灌进浏览器（免登录迁移用）。"""
        cookies = []
        for pair in (header or "").split(";"):
            pair = pair.strip()
            if not pair or "=" not in pair:
                continue
            name, value = pair.split("=", 1)
            cookies.append({
                "name": name, "value": value, "url": url,
                "path": "/", "secure": True, "httpOnly": True,
            })
        if not cookies:
            return 0
        try:
            self.call("Network.setCookies", {"cookies": cookies})
        except Exception:
            for c in cookies:
                self.call("Network.setCookie", c)
        return len(cookies)

    def set_storage(self, items):
        """把 localStorage 键值写进当前页面。"""
        payload = json.dumps(items, ensure_ascii=False)
        self.evaluate(
            "(function(d){for(var k in d){localStorage.setItem(k,d[k]);}"
            "return Object.keys(d).length;})(%s)" % payload)

    def read_cookies(self, urls):
        """通过 CDP 读取指定 URL 的全部 cookie（含 HttpOnly），更可靠。"""
        res = self.call("Network.getCookies", {"urls": list(urls)})
        cookies = res.get("cookies", [])
        parts = ["%s=%s" % (c.get("name", ""), c.get("value", ""))
                 for c in cookies if c.get("name")]
        return "; ".join(parts), cookies

    def read_quark(self):
        """读取夸克全部 cookie 并判定登录态。"""
        try:
            ck, raw = self.read_cookies(["https://pan.quark.cn", "https://drive-pc.quark.cn"])
        except Exception:
            ck, raw = self.read_cookie(), []
        names = {c.get("name") for c in raw} if raw else set()
        logged_in = "__puus" in names and ("__pus" in names or "__uid" in names) \
            or "__puus=" in ck
        return {"cookie": ck, "logged_in": bool(logged_in), "with_httponly": bool(raw)}

    def hide_window(self):
        """登录完成后收起浏览器窗口（进程保留，登录态还在）。"""
        try:
            self.call("Browser.setWindowBounds",
                      {"windowId": self._window_id(), "bounds": {"windowState": "minimized"}})
            return
        except Exception:
            pass
        # QtWebEngine 不支持 Browser 域：按窗口标题最小化
        if os.name == "nt":
            try:
                import ctypes
                u = ctypes.windll.user32
                title = self._win_title or ""

                @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                def cb(h, l):
                    n = ctypes.create_unicode_buffer(256)
                    u.GetWindowTextW(h, n, 256)
                    if title and title in n.value and u.IsWindowVisible(h):
                        u.ShowWindow(h, 6)  # SW_MINIMIZE
                    return True
                u.EnumWindows(cb, None)
            except Exception:
                pass

    def show_window(self):
        """需要用户操作（登录/验证）时把窗口带到前台。"""
        if os.name == "nt":
            try:
                import ctypes
                u = ctypes.windll.user32
                title = self._win_title or ""

                @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
                def cb(h, l):
                    n = ctypes.create_unicode_buffer(256)
                    u.GetWindowTextW(h, n, 256)
                    if title and title in n.value:
                        u.ShowWindow(h, 9)  # SW_RESTORE
                        u.SetForegroundWindow(h)
                    return True
                u.EnumWindows(cb, None)
            except Exception:
                pass

    def _window_id(self):
        return self.call("Browser.getWindowForTarget")["windowId"]

    def close(self):
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass
        try:
            if self.proc:
                self.proc.terminate()
        except Exception:
            pass


import urllib.parse  # noqa: E402
