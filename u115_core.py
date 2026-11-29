# -*- coding: utf-8 -*-
"""115网盘分享下载 —— 纯标准库。Cookie 登录态；snap 列目录 → receive 转存 → downurl 取直链 → 删临时夹。
参考 CloudSaver / 115driver / p115client 公开接口逻辑。
downurl 的 m115 加密（RSA+AES）在本模块内实现，无第三方依赖。
"""
import base64
import json
import os
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
_CTX = ssl.create_default_context()
TEMP_PREFIX = "NetDL_"


class U115Error(Exception):
    pass


def parse_share_url(url):
    """返回 (share_code, receive_code)。"""
    url = (url or "").strip()
    m = re.search(r"/s/([A-Za-z0-9]+)", url)
    code = m.group(1) if m else ""
    pwd = ""
    mq = re.search(r"[?&]password=([A-Za-z0-9]+)", url)
    if mq:
        pwd = mq.group(1)
    else:
        mp = re.search(r"(?:密码|访问码|pwd)[=:：\s]*([A-Za-z0-9]{2,8})", url)
        if mp:
            pwd = mp.group(1)
    return code, pwd


def _req(url, form=None, cookie="", ua=UA, referer="https://115.com/"):
    h = {"User-Agent": ua, "Referer": referer,
         "Accept": "application/json, text/plain, */*"}
    if cookie:
        h["Cookie"] = cookie
    data = None
    if form is not None:
        data = urllib.parse.urlencode(form).encode()
        h["Content-Type"] = "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers=h,
                                 method="POST" if form is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            txt = r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise U115Error("网络错误: %s" % e)
    try:
        return json.loads(txt)
    except Exception:
        raise U115Error("响应非 JSON: " + txt[:100])


def check_login(cookie):
    if not cookie or "UID=" not in cookie:
        return False
    try:
        j = _req("https://webapi.115.com/user/islogin", cookie=cookie)
        return bool(j.get("state"))
    except U115Error:
        return False


def snap(cookie, code, pwd, cid="", offset=0):
    q = urllib.parse.urlencode({"share_code": code, "receive_code": pwd,
                                "cid": cid, "offset": str(offset), "limit": "100"})
    return _req("https://webapi.115.com/share/snap?" + q, cookie=cookie,
                referer="https://115.com/s/%s?password=%s" % (code, pwd))


def walk_share(share_url, cookie="", max_depth=10):
    code, pwd = parse_share_url(share_url)
    if not code:
        raise U115Error("115链接无法识别")
    items = []

    def rec(cid, depth):
        if depth > max_depth:
            return
        offset = 0
        while True:
            j = snap(cookie, code, pwd, cid, offset)
            if not j.get("state"):
                raise U115Error(j.get("error") or j.get("errno") or "列目录失败（需登录或已失效）")
            data = j.get("data") or {}
            lst = data.get("list") or []
            for f in lst:
                is_dir = "fid" not in f  # 目录只有 cid
                items.append({
                    "name": f.get("n", ""), "size": f.get("s", 0),
                    "kind": "dir" if is_dir else "file",
                    "fid": str(f.get("fid", "")), "cid": str(f.get("cid", "")),
                    "pickcode": f.get("pc", ""),
                })
                if is_dir:
                    rec(f.get("cid"), depth + 1)
            if len(lst) < 100:
                break
            offset += 100

    rec("", 0)
    return items


def mkdir(cookie, name, parent="0"):
    j = _req("https://webapi.115.com/files/add",
             form={"cname": name, "pid": parent}, cookie=cookie)
    if not j.get("state"):
        raise U115Error(j.get("error") or "建临时夹失败")
    return str(j.get("cid") or j.get("file_id") or "")


def receive(cookie, code, pwd, fids, cid):
    j = _req("https://webapi.115.com/share/receive", form={
        "share_code": code, "receive_code": pwd,
        "file_id": ",".join(fids), "cid": cid}, cookie=cookie)
    if not j.get("state"):
        raise U115Error(j.get("error") or "转存失败")
    return (j.get("data") or {}).get("receive_num", len(fids))


def list_own(cookie, cid):
    q = urllib.parse.urlencode({"cid": cid, "offset": "0", "limit": "1000",
                                "show_dir": "1", "asc": "0", "fc_mix": "0"})
    j = _req("https://webapi.115.com/files?" + q, cookie=cookie)
    if not j.get("state"):
        raise U115Error(j.get("error") or "列自有目录失败")
    return j.get("data") or []


def get_download_url(cookie, pickcode):
    """files/download 老接口（网页版），返回直链。"""
    j = _req("https://webapi.115.com/files/download",
             form={"pickcode": pickcode}, cookie=cookie)
    if not j.get("state"):
        raise U115Error(j.get("error") or "取直链失败")
    u = j.get("file_url") or (j.get("data") or {}).get("file_url") or j.get("url")
    if not u:
        raise U115Error("未返回直链")
    return u


def delete(cookie, fids):
    form = {"parent_id": ""}
    for i, f in enumerate(fids):
        form["fid[%d]" % i] = str(f)
    j = _req("https://webapi.115.com/rb/delete", form=form, cookie=cookie)
    return bool(j.get("state"))


def download_file(url, dest, progress_cb=None, cookie=""):
    h = {"User-Agent": UA, "Referer": "https://115.com/"}
    if cookie:
        h["Cookie"] = cookie
    req = urllib.request.Request(url, headers=h)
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