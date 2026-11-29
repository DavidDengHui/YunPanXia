# -*- coding: utf-8 -*-
"""迅雷云盘分享下载 —— api-pan.xunlei.com/drive/v1。
登录：内置浏览器扫码后读 localStorage credentials/captcha；下载需登录令牌。
分享列目录可匿名；转存/直链需 Authorization + X-Captcha-Token。
"""
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
DL_UA = "Dalvik/2.1.0 (Linux; U; Android 12; M2004J7AC Build/SP1A.210812.016)"
_CTX = ssl.create_default_context()
BASE = "https://api-pan.xunlei.com/drive/v1"
CLIENT_ID = "Xqp0kJBXWhwaTpB6"
TEMP_PREFIX = "NetDL_"


class XunleiError(Exception):
    pass


def parse_share_url(url):
    url = (url or "").strip()
    m = re.search(r"/s/([A-Za-z0-9_-]+)", url)
    sid = m.group(1) if m else ""
    pwd = ""
    mp = re.search(r"[?&]pwd=(\w+)", url)
    if mp:
        pwd = mp.group(1)
    else:
        mp = re.search(r"(?:提取码|密码)[=:：\s]*(\w{4})", url)
        if mp:
            pwd = mp.group(1)
    return sid, pwd


def _req(method, path, auth="", captcha="", device="", body=None, query=None,
         base=BASE):
    url = path if path.startswith("http") else base + path
    if query:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(query)
    h = {"User-Agent": UA, "Origin": "https://pan.xunlei.com",
         "Referer": "https://pan.xunlei.com/",
         "X-Client-Id": CLIENT_ID, "X-Client-Version": "1.93.10"}
    if auth:
        h["Authorization"] = auth if auth.startswith("Bearer") else "Bearer " + auth
    if captcha:
        h["X-Captcha-Token"] = captcha
    if device:
        h["X-Device-Id"] = device
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            txt = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise XunleiError("网络错误: %s" % e)
    try:
        j = json.loads(txt) if txt else {}
    except Exception:
        raise XunleiError("响应非 JSON: " + txt[:100])
    if j.get("error"):
        raise XunleiError("%s: %s" % (j.get("error"), j.get("error_description", "")))
    return j


def share_list(sid, pwd="", parent="", page_token="", captcha="", device=""):
    q = {"share_id": sid, "limit": "100", "threshold": "100"}
    if pwd:
        q["pass_code"] = pwd
    if parent:
        q["parent_id"] = parent
    if page_token:
        q["page_token"] = page_token
    j = _req("GET", "/share", captcha=captcha, device=device, query=q)
    st = j.get("share_status", "")
    if st in ("PASS_CODE_EMPTY", "PASS_CODE_NEED", "NEED_PASS_CODE"):
        raise XunleiError("需要提取码才能查看")
    if st in ("PASS_CODE_ERROR",):
        raise XunleiError("提取码错误，请检查提取码")
    return j


def walk_share(url, pwd="", max_depth=8, captcha="", device=""):
    sid, mpwd = parse_share_url(url)
    pwd = pwd or mpwd
    if not sid:
        raise XunleiError("迅雷链接无法识别")
    j = share_list(sid, pwd, captcha=captcha, device=device)
    pct = j.get("pass_code_token", "")
    items = []

    def rec(files, parent, depth):
        if depth > max_depth:
            return
        for f in files:
            kind = f.get("kind", "")
            is_dir = kind == "drive#folder"
            items.append({"name": f.get("name", ""), "size": int(f.get("size") or 0),
                          "kind": "dir" if is_dir else "file",
                          "fid": f.get("id", ""), "gcid": f.get("gcid", "")})
            if is_dir:
                sub = share_list(sid, pwd, f.get("id"), captcha=captcha, device=device)
                rec(sub.get("files", []), f.get("id"), depth + 1)

    rec(j.get("files", []), "", 0)
    return items, pct


def check_login(auth, captcha="", device=""):
    if not auth:
        return False
    try:
        _req("GET", "/about", auth=auth, captcha=captcha, device=device)
        return True
    except XunleiError:
        return False


def restore(auth, captcha, device, sid, pct, fids, target=""):
    body = {"share_id": sid, "pass_code_token": pct, "file_ids": fids,
            "ancestor_ids": [], "specify_parent_id": True}
    if target:
        body["parent_id"] = target
    else:
        body["to_parent_id"] = "0"
    j = _req("POST", "/share/restore", auth=auth, captcha=captcha, device=device,
             body=body)
    # 同步完成：params.trace_file_ids 旧id→新id
    p = j.get("params") or {}
    trace = p.get("trace_file_ids", "")
    if trace:
        try:
            return json.loads(trace)
        except Exception:
            pass
    tid = j.get("restore_task_id") or j.get("task_id")
    if tid:
        for _ in range(60):
            time.sleep(1.5)
            t = _req("GET", "/tasks/" + tid, auth=auth, captcha=captcha,
                     device=device, query={"type": "share"})
            if t.get("phase") == "PHASE_TYPE_COMPLETE":
                pp = t.get("params") or {}
                try:
                    return json.loads(pp.get("trace_file_ids", "{}"))
                except Exception:
                    return {}
            if t.get("phase") == "PHASE_TYPE_ERROR":
                raise XunleiError("转存失败")
    return {}


def mkdir(auth, captcha, device, name, parent=""):
    j = _req("POST", "/files", auth=auth, captcha=captcha, device=device,
             body={"kind": "drive#folder", "name": name,
                   "parent_id": parent or ""})
    f = j.get("file") or j
    return f.get("id", "")


def get_download_url(auth, captcha, device, fid):
    j = _req("GET", "/files/" + fid, auth=auth, captcha=captcha, device=device,
             query={"_magic": "2021", "usage": "FETCH", "with": "url"})
    u = j.get("web_content_link", "")
    if not u:
        links = j.get("links") or {}
        u = (links.get("application/octet-stream") or {}).get("url", "")
    if not u:
        raise XunleiError("未取得直链")
    return u


def batch_trash(auth, captcha, device, ids):
    _req("POST", "/files:batchTrash", auth=auth, captcha=captcha, device=device,
         body={"ids": ids, "space": ""})


def download_file(url, dest, progress_cb=None):
    req = urllib.request.Request(url, headers={"User-Agent": DL_UA})
    with urllib.request.urlopen(req, timeout=60, context=_CTX) as r:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        with open(dest, "wb") as f:
            while True:
                chunk = r.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress_cb:
                    progress_cb(done, total)
    return dest