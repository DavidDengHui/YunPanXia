# -*- coding: utf-8 -*-
"""123云盘分享下载 —— 纯标准库。匿名列目录；直链走 share/download/info。
参考 netdisk-fast-download（Ye2Tool）与社区公开解析逻辑。
部分文件要求登录（5112），此时用已保存 token（浏览器登录获取）。
"""
import base64
import json
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
_CTX = ssl.create_default_context()
BASES = ("https://www.123pan.com", "https://www.123684.com",
         "https://www.123865.com", "https://www.123912.com")


class Pan123Error(Exception):
    pass


def parse_share_url(url):
    """返回 (shareKey, 提取码)。shareKey 含 '-' 后缀。"""
    url = (url or "").strip()
    m = re.search(r"/s/([A-Za-z0-9]+(?:-[A-Za-z0-9]+)?)", url)
    key = m.group(1) if m else ""
    pwd = ""
    mp = re.search(r"(?:提取码|密码|pwd|password)[=:：\s]*([A-Za-z0-9]{2,8})", url, re.I)
    if mp:
        pwd = mp.group(1)
    else:
        mq = re.search(r"[?&](?:pwd|password)=([A-Za-z0-9]{2,8})", url)
        if mq:
            pwd = mq.group(1)
    return key, pwd


def _origin(url):
    m = re.match(r"(https?://[^/]+)", url or "")
    return m.group(1) if m else BASES[0]


def _req(url, method="GET", body=None, token="", referer=""):
    h = {"User-Agent": UA, "Referer": referer or "https://www.123pan.com/",
         "Accept": "application/json, text/plain, */*",
         "platform": "web", "App-Version": "3"}
    if token:
        h["Authorization"] = "Bearer " + token
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json;charset=UTF-8"
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            txt = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise Pan123Error("网络错误: %s" % e)
    try:
        return json.loads(txt)
    except Exception:
        raise Pan123Error("响应非 JSON: " + txt[:100])


def list_share(origin, key, pwd="", parent=0, token=""):
    out = []
    page = 1
    while page <= 100:
        q = urllib.parse.urlencode({
            "limit": "100", "next": "0", "orderBy": "share_id",
            "orderDirection": "desc", "shareKey": key, "SharePwd": pwd,
            "ParentFileId": str(parent), "Page": str(page)})
        j = _req(origin + "/b/api/share/get?" + q, token=token,
                 referer=origin + "/s/" + key)
        if j.get("code") not in (0, None):
            raise Pan123Error("%s: %s" % (j.get("code"), j.get("message", "")))
        data = j.get("data") or {}
        lst = data.get("InfoList") or []
        out.extend(lst)
        if data.get("Next") in ("-1", -1, None) or not lst:
            break
        page += 1
    return out


def walk_share(share_url, pwd="", token="", max_depth=10):
    key, mpwd = parse_share_url(share_url)
    pwd = pwd or mpwd
    if not key:
        raise Pan123Error("123盘链接无法识别")
    origin = _origin(share_url)
    items = []

    def rec(parent, depth):
        if depth > max_depth:
            return
        for f in list_share(origin, key, pwd, parent, token):
            is_dir = f.get("Type") == 1 or f.get("Category") == 1
            items.append({
                "name": f.get("FileName", ""),
                "size": f.get("Size", 0),
                "kind": "dir" if is_dir else "file",
                "file_id": str(f.get("FileId", "")),
                "s3key": f.get("S3KeyFlag", ""),
                "etag": f.get("Etag", ""),
            })
            if is_dir:
                rec(f.get("FileId"), depth + 1)

    rec(0, 0)
    return items


def get_download_url(share_url, item, pwd="", token=""):
    key, mpwd = parse_share_url(share_url)
    pwd = pwd or mpwd
    origin = _origin(share_url)
    j = _req(origin + "/b/api/share/download/info", method="POST", body={
        "ShareKey": key, "FileID": int(item["file_id"]),
        "S3keyFlag": item.get("s3key", ""), "Size": int(item.get("size") or 0),
        "Etag": item.get("etag", ""), "SharePwd": pwd,
    }, token=token, referer=origin + "/s/" + key)
    if j.get("code") not in (0, None):
        raise Pan123Error("%s: %s" % (j.get("code"), j.get("message", "")))
    durl = (j.get("data") or {}).get("DownloadURL", "")
    if not durl:
        raise Pan123Error("未返回下载地址")
    # DownloadURL 是中间页，params= base64 里是真实接口
    mq = urllib.parse.urlparse(durl)
    params = urllib.parse.parse_qs(mq.query).get("params", [""])[0]
    if params:
        try:
            pad = params + "=" * (-len(params) % 4)
            inner = base64.b64decode(pad).decode("utf-8", "ignore")
        except Exception:
            inner = ""
        if inner.startswith("http"):
            sep = "&" if "?" in inner else "?"
            j2 = _req(inner + sep + "auto_redirect=0", token=token,
                      referer=origin + "/s/" + key)
            rd = (j2.get("data") or {}).get("redirect_url", "")
            if rd:
                return rd
    return durl


def download_file(url, dest, progress_cb=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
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