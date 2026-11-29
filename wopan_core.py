# -*- coding: utf-8 -*-
"""联通云盘（pan.wo.cn）—— 网关 dispatcher 协议（wopan-sdk-go 公开实现）。
AES-CBC 加密 body；登录需短信验证，token 从内置浏览器抓取。
分享接口未公开完整实现：先尝试网页分享页解析，失败提示需登录。
"""
import base64
import hashlib
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

import aes_lite

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
_CTX = ssl.create_default_context()
GATEWAY = "https://panservice.mail.wo.cn"
IV = b"wNSOYIB1k1DjY5lA"
CLIENT_SECRET = "XFmi9GS2hzk98jGX"
CLIENT_ID = "1001000021"


class WopanError(Exception):
    pass


def parse_share_url(url):
    m = re.search(r"/s/([A-Za-z0-9]+)", url or "")
    return m.group(1) if m else ""


def _encrypt_param(obj, key):
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()
    return base64.b64encode(aes_lite.cbc_encrypt(raw, key.encode()[:16], IV)).decode()


def _decrypt_param(text, key):
    raw = base64.b64decode(text)
    pt = aes_lite.cbc_decrypt(raw, key.encode()[:16], IV)
    return json.loads(pt)


def call(channel, key_name, param, token="", key=None):
    """网关调用。channel: api-user（登录类）/ wohome（业务类）。"""
    k = key or (CLIENT_SECRET if channel == "api-user" else (token or "")[:16])
    res_time = time.strftime("%Y%m%d%H%M%S")
    req_seq = str(int(time.time() * 1000))[-8:]
    sign = hashlib.md5((k + res_time + req_seq + channel + "").encode()).hexdigest()
    body = {"header": {"key": k, "resTime": res_time, "reqSeq": req_seq,
                       "channel": channel, "sign": sign, "version": ""},
            "body": {"param": _encrypt_param(param, k), "clientId": CLIENT_ID}}
    h = {"User-Agent": UA, "Content-Type": "application/json;charset=UTF-8",
         "Origin": "https://pan.wo.cn", "Referer": "https://pan.wo.cn/"}
    if token:
        h["Accesstoken"] = token
    req = urllib.request.Request(GATEWAY + "/" + channel + "/dispatcher",
                                 data=json.dumps(body).encode(), headers=h,
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            j = json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        raise WopanError("网关 %s" % e.code)
    except urllib.error.URLError as e:
        raise WopanError("网络错误: %s" % e)
    hd = j.get("header") or {}
    if hd.get("resultCode") not in ("0", 0, None):
        raise WopanError(hd.get("resultMsg") or "接口失败")
    enc = (j.get("body") or {}).get("param", "")
    if not enc:
        return j.get("body") or {}
    return _decrypt_param(enc, k)


def check_login(token):
    if not token:
        return False
    try:
        call("wohome", "QueryUserResource", {}, token=token)
        return True
    except WopanError:
        return False


def walk_share(url, token="", max_depth=8):
    """分享列目录：网关分享 key 未公开，先试常见 key；失败明确报错。"""
    sid = parse_share_url(url)
    if not sid:
        raise WopanError("联通云链接无法识别")
    last = None
    for key_name in ("GetShareInfo", "QueryShareFileList", "GetShareFileList"):
        try:
            d = call("wohome", key_name,
                     {"shareId": sid, "pageNum": 1, "pageSize": 200}, token=token)
            files = d.get("list") or d.get("files") or []
            if files:
                return [{"name": f.get("fileName") or f.get("name", ""),
                         "size": f.get("fileSize") or f.get("size", 0),
                         "kind": "dir" if (f.get("fileType") or f.get("type")) in (0, "0", "dir") else "file",
                         "fid": str(f.get("fid") or f.get("id", ""))} for f in files]
        except WopanError as e:
            last = e
    raise WopanError("联通云分享接口暂不可用（需登录或接口未公开）：%s" % last)


def get_download_url(token, fids):
    d = call("wohome", "GetDownloadUrlV2", {"fidList": fids}, token=token)
    lst = d.get("list") or []
    if lst:
        return lst[0].get("downloadUrl", "")
    raise WopanError("未取得直链")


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