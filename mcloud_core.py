# -*- coding: utf-8 -*-
"""移动云盘（和彩云个人云 yun.139.com）分享下载。
分享接口请求/响应 AES-128-CBC 加密（key 公开自 alist 139 驱动）。
列目录尝试匿名；下载直链通常需登录 Authorization（浏览器抓取）。
"""
import base64
import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

import aes_lite

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
_CTX = ssl.create_default_context()
SHARE_BASE = "https://share-kd-njs.yun.139.com"
AES_KEY = b"PVGDwmcvfs1uV3d1"
DEVICE_INFO = "||9|7.14.0|chrome|120.0.0.0|||windows 10||zh-CN|||"


class McloudError(Exception):
    pass


def parse_share_url(url):
    """返回 (linkID, 提取码)。"""
    url = (url or "").strip()
    m = re.search(r"/w/i/([A-Za-z0-9]+)", url) or \
        re.search(r"/m/i\?([A-Za-z0-9]+)", url) or \
        re.search(r"linkID=([A-Za-z0-9]+)", url)
    lid = m.group(1) if m else ""
    pwd = ""
    mp = re.search(r"(?:提取码|密码|访问码)[=:：\s]*(\w{4})", url)
    if mp:
        pwd = mp.group(1)
    return lid, pwd


def _enc_body(obj):
    iv = os.urandom(16)
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    return base64.b64encode(iv + aes_lite.cbc_encrypt(raw, AES_KEY, iv)).decode()


def _dec_body(text):
    try:
        raw = base64.b64decode(text)
        iv, ct = raw[:16], raw[16:]
        pt = aes_lite.cbc_decrypt(ct, AES_KEY, iv)
        return json.loads(pt)
    except Exception:
        try:
            return json.loads(text)
        except Exception:
            raise McloudError("响应解密失败")


def _post(path, obj, auth="", account=""):
    h = {"User-Agent": UA, "Content-Type": "application/json;charset=UTF-8",
         "Origin": "https://yun.139.com", "Referer": "https://yun.139.com/",
         "x-DeviceInfo": DEVICE_INFO, "hcy-cool-flag": "1",
         "X-Yun-Api-Version": "v1", "x-SvcType": "1"}
    if auth:
        token = auth if auth.startswith("Basic") else \
            "Basic " + base64.b64encode(("pc:%s:%s" % (account, auth)).encode()).decode()
        h["Authorization"] = token
    req = urllib.request.Request(SHARE_BASE + path, data=_enc_body(obj).encode(),
                                 headers=h, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            txt = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise McloudError("网络错误: %s" % e)
    j = _dec_body(txt.strip().strip('"'))
    rc = str(j.get("resultCode") or j.get("code") or "0")
    if rc not in ("0", "0000", ""):
        desc = j.get("desc") or j.get("message") or rc
        if rc in ("9530", "9531", "9532"):
            raise McloudError("分享链接无效或已失效（%s）" % desc)
        raise McloudError(desc)
    if not j.get("success", True):
        raise McloudError(j.get("message") or j.get("code") or "接口失败")
    return j.get("data") or {}


def get_outlink_info(lid, pwd="", auth="", account="", ca_id="root"):
    req = {"getOutLinkInfoReq": {"linkID": lid, "pCaID": ca_id,
                                 "account": account or ""}}
    if pwd:
        req["getOutLinkInfoReq"]["passwd"] = pwd
    return _post("/yun-share/richlifeApp/devapp/IOutLink/getOutLinkInfoV6",
                 req, auth, account)


def walk_share(url, pwd="", auth="", account="", max_depth=8):
    lid, mpwd = parse_share_url(url)
    pwd = pwd or mpwd
    if not lid:
        raise McloudError("移动云链接无法识别")
    items = []

    def rec(ca_id, depth):
        if depth > max_depth:
            return
        d = get_outlink_info(lid, pwd, auth, account, ca_id)
        for f in d.get("coLst") or []:
            items.append({"name": f.get("coName", ""), "size": f.get("coSize", 0),
                          "kind": "file", "co_id": f.get("coID", "")})
        for c in d.get("caLst") or []:
            items.append({"name": c.get("caName", ""), "size": 0,
                          "kind": "dir", "co_id": c.get("caID", "")})
            rec(c.get("caID"), depth + 1)

    rec("root", 0)
    if not items:
        raise McloudError("分享为空或需要登录/提取码")
    return items


def get_download_url(lid, co_id, auth="", account=""):
    d = _post("/yun-share/richlifeApp/devapp/IOutLink/getContentInfoFromOutLink",
              {"getContentInfoFromOutLinkReq": {
                  "contentId": co_id, "linkID": lid, "account": account or ""}},
              auth, account)
    info = d.get("contentInfo") or {}
    u = info.get("downloadURL", "")
    if not u:
        raise McloudError("未取得直链（可能需要登录）")
    return u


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