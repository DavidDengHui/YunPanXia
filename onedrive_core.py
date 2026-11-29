# -*- coding: utf-8 -*-
"""OneDrive 分享下载 —— 匿名 Badger 令牌 + Graph shares API；旧链接 redir→download 兜底。
仅支持"任何人可查看"的公开分享；组织内限定链接会报错。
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
APP_ID = "5cbed6ac-a083-4e14-b191-b4ba07653de2"


class OneDriveError(Exception):
    pass


def encode_share_url(url):
    b = base64.b64encode(url.encode()).decode()
    return "u!" + b.rstrip("=").replace("/", "_").replace("+", "-")


def _req(url, method="GET", body=None, headers=None, follow=True):
    h = {"User-Agent": UA}
    h.update(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        h["Content-Type"] = "application/json"

    class _NoRedir(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a):
            return None

    ops = [urllib.request.HTTPSHandler(context=_CTX)]
    if not follow:
        ops.append(_NoRedir())
    opener = urllib.request.build_opener(*ops)
    req = urllib.request.Request(url, data=data, headers=h, method=method)
    try:
        r = opener.open(req, timeout=30)
        return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()
    except urllib.error.URLError as e:
        raise OneDriveError("网络错误: %s" % e)


def _badger_token():
    st, hd, body = _req("https://api-badgerp.svc.ms/v1.0/token", "POST",
                        {"appId": APP_ID})
    try:
        return json.loads(body).get("token", "")
    except Exception:
        return ""


def _resolve_short(url):
    """1drv.ms 短链 → 真实分享 URL。"""
    if "1drv.ms" not in url:
        return url
    st, hd, _ = _req(url, follow=False)
    loc = hd.get("Location") or hd.get("location")
    if loc:
        return loc
    return url


def _graph_items(url, token):
    enc = encode_share_url(url)
    base = "https://my.microsoftpersonalcontent.com/_api/v2.0/shares/" + enc
    h = {"Authorization": "Badger " + token, "Prefer": "autoredeem"}
    st, hd, body = _req(base + "/driveItem?$select=name,size,folder,file,@content.downloadUrl",
                        headers=h)
    if st != 200:
        raise OneDriveError("分享不可匿名访问（%s）" % st)
    return json.loads(body), base, h


def walk_share(url, max_depth=8):
    """返回 [{name,size,kind,url|api}]；文件夹递归列子项。"""
    # 企业版 SharePoint：?download=1 直接下
    if "sharepoint.com" in url and "/:b:" in url or "/:u:" in url:
        u = url + ("&" if "?" in url else "?") + "download=1"
        return [{"name": url.rsplit("/", 1)[-1][:60] or "onedrive文件",
                 "size": 0, "kind": "file", "url": u}]
    real = _resolve_short(url.strip())
    # 旧式 redir 链接兜底
    if "onedrive.live.com/redir" in real:
        dl = real.replace("redir", "download")
        return [{"name": "onedrive文件", "size": 0, "kind": "file", "url": dl}]
    token = _badger_token()
    if not token:
        raise OneDriveError("无法获取匿名访问令牌")
    item, base, h = _graph_items(real, token)
    items = []
    if item.get("folder"):
        # 文件夹：列 children（一层，子夹再递归）
        def rec(api, depth):
            if depth > max_depth:
                return
            st, _, body = _req(api + "/children?$top=200", headers=h)
            if st != 200:
                return
            for c in json.loads(body).get("value", []):
                if c.get("folder"):
                    items.append({"name": c.get("name", ""), "size": 0,
                                  "kind": "dir", "url": ""})
                    rec("https://my.microsoftpersonalcontent.com/_api/v2.0/drives/%s/items/%s"
                        % (c.get("parentReference", {}).get("driveId", ""), c.get("id", "")),
                        depth + 1)
                else:
                    items.append({"name": c.get("name", ""), "size": c.get("size", 0),
                                  "kind": "file",
                                  "url": c.get("@content.downloadUrl", ""),
                                  "item_id": c.get("id", ""),
                                  "drive_id": c.get("parentReference", {}).get("driveId", "")})
        rec(base + "/driveItem", 0)
    else:
        items.append({"name": item.get("name", ""), "size": item.get("size", 0),
                      "kind": "file", "url": item.get("@content.downloadUrl", ""),
                      "item_id": item.get("id", "")})
    if not items:
        raise OneDriveError("分享为空或不可访问")
    return items


def download_file(url, dest, progress_cb=None):
    if not url:
        raise OneDriveError("缺少下载地址")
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