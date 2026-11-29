# -*- coding: utf-8 -*-
"""UC网盘分享下载 —— 与夸克同构接口（alist quark_uc 驱动），改域名/pr/UA。
Cookie 键同夸克（__pus/__puus）。下载直链需 ut 参数（从 /file 接口取）。
"""
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/100.0.4896.160 Safari/537.36 "
      "uc-cloud-drive/2.5.20 Electron/18.3.5.4-b478491100 Channel/pckk_other_ch")
_CTX = ssl.create_default_context()
BASE = "https://pc-api.uc.cn/1/clouddrive"
TEMP_PREFIX = "NetDL_"


class UcError(Exception):
    pass


def parse_share_url(url):
    """返回 (pwd_id, passcode)。?public=1 表示公开无码。"""
    url = (url or "").strip()
    m = re.search(r"/s/([a-z0-9]+)", url)
    pid = m.group(1) if m else ""
    pwd = ""
    if "public=1" not in url:
        mp = re.search(r"[?&](?:pwd|password|passcode)=(\w+)", url)
        if mp:
            pwd = mp.group(1)
        else:
            mp = re.search(r"(?:提取码|密码)[=:：\s]*(\w{2,8})", url)
            if mp:
                pwd = mp.group(1)
    return pid, pwd


def _req(method, path, cookie="", body=None, query=None):
    q = {"pr": "UCBrowser", "fr": "pc"}
    q.update(query or {})
    url = BASE + path + "?" + urllib.parse.urlencode(q)
    h = {"User-Agent": UA, "Referer": "https://drive.uc.cn/",
         "Content-Type": "application/json"}
    if cookie:
        h["Cookie"] = cookie
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            txt = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise UcError("网络错误: %s" % e)
    try:
        j = json.loads(txt)
    except Exception:
        raise UcError("响应非 JSON: " + txt[:100])
    if j.get("code") not in (0, None) and j.get("status") not in (200, None):
        raise UcError("%s: %s" % (j.get("code"), j.get("message", "")))
    return j.get("data") or {}


def check_login(cookie):
    if not cookie or "__puus" not in cookie:
        return False
    try:
        _req("GET", "/config", cookie)
        return True
    except UcError:
        return False


def get_stoken(cookie, pid, pwd=""):
    d = _req("POST", "/share/sharepage/token", cookie,
             {"pwd_id": pid, "passcode": pwd})
    st = d.get("stoken", "")
    if not st:
        raise UcError("获取分享凭证失败（提取码错误或已失效）")
    return st


def detail(cookie, pid, stoken, pdir="0"):
    out = []
    page = 1
    while page <= 100:
        d = _req("GET", "/share/sharepage/detail", cookie, query={
            "pwd_id": pid, "stoken": stoken, "pdir_fid": pdir,
            "_page": str(page), "_size": "100",
            "_sort": "file_type:asc,file_name:asc"})
        lst = d.get("list") or []
        out.extend(lst)
        if len(lst) < 100:
            break
        page += 1
    return out


def walk_share(url, cookie="", max_depth=10):
    pid, pwd = parse_share_url(url)
    if not pid:
        raise UcError("UC链接无法识别")
    st = get_stoken(cookie, pid, pwd)
    items = []

    def rec(pdir, depth):
        if depth > max_depth:
            return
        for f in detail(cookie, pid, st, pdir):
            items.append({"name": f.get("file_name", ""), "size": f.get("size", 0),
                          "kind": "dir" if f.get("dir") else "file",
                          "fid": f.get("fid", ""),
                          "token": f.get("share_fid_token", "")})
            if f.get("dir"):
                rec(f.get("fid"), depth + 1)

    rec("0", 0)
    return items, st


def save_files(cookie, pid, stoken, fids, tokens, to_pdir="0"):
    d = _req("POST", "/share/sharepage/save", cookie, {
        "fid_list": fids, "fid_token_list": tokens,
        "to_pdir_fid": to_pdir, "pwd_id": pid, "stoken": stoken,
        "scene": "link"})
    tid = d.get("task_id")
    if not tid:
        raise UcError("转存任务创建失败")
    for i in range(40):
        time.sleep(1.0)
        t = _req("GET", "/task", cookie, {"task_id": tid, "retry_index": str(i)})
        if t.get("status") == 2:
            return (t.get("save_as") or {}).get("save_as_top_fids", [])
        if t.get("status") in (3, 4):
            raise UcError("转存失败")
    raise UcError("转存超时")


def mkdir(cookie, name, parent="0"):
    d = _req("POST", "/file", cookie, {
        "pdir_fid": parent, "file_name": name, "dir_path": "",
        "dir_init_lock": False})
    fid = d.get("fid")
    if not fid:
        raise UcError("建临时夹失败")
    return fid


def get_ut(cookie):
    """下载直链所需 ut 参数：/file 接口返回。"""
    try:
        d = _req("GET", "/file", cookie, {"pdir_fid": "0", "_page": "1", "_size": "1"})
        return d.get("ut") or ""
    except UcError:
        return ""


def get_download_url(cookie, fids, ut=""):
    q = {}
    if ut:
        q["ut"] = ut
    d = _req("POST", "/file/download", cookie, {"fids": fids}, query=q)
    if isinstance(d, list) and d:
        return d[0].get("download_url", "")
    return d.get("download_url", "")


def delete_fids(cookie, fids):
    _req("POST", "/file/delete", cookie, {
        "action_type": 2, "filelist": fids, "exclude_fids": []})


def download_file(url, dest, cookie="", progress_cb=None):
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Referer": "https://drive.uc.cn/",
        "Cookie": cookie or ""})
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