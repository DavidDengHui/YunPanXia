# -*- coding: utf-8 -*-
"""百度网盘分享下载 —— 验证提取码(匿名) → 列目录 → 登录转存临时夹 → dlink 下载 → 清理。
注意：非会员 dlink 限速（约百KB/s），单线程慢速下载避免触发全账号风控。
参考 BaiduPanFilesTransfers / BaiduPCS-Go 公开接口逻辑。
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
DL_UA = "netdisk;2.2.51.6;netdisk;10.0.63;PC;android-android"
_CTX = ssl.create_default_context()
BASE = "https://pan.baidu.com"
TEMP_PREFIX = "/NetDL_"


class BaiduError(Exception):
    pass


def parse_share_url(url):
    """返回 (surl, pwd)。/s/1xxx 的 surl 去掉开头 1。"""
    url = (url or "").strip()
    m = re.search(r"/s/1([A-Za-z0-9_-]{20,})", url) or re.search(r"/s/([A-Za-z0-9_-]{20,})", url)
    surl = m.group(1) if m else ""
    pwd = ""
    mp = re.search(r"[?&](?:pwd|password)=(\w+)", url)
    if mp:
        pwd = mp.group(1)
    else:
        mp = re.search(r"(?:提取码|密码)[=:：\s]*(\w{4})", url)
        if mp:
            pwd = mp.group(1)
    return surl, pwd


def _req(url, form=None, cookie="", referer=BASE + "/", ua=UA):
    h = {"User-Agent": ua, "Referer": referer}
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
        raise BaiduError("网络错误: %s" % e)
    try:
        return json.loads(txt)
    except Exception:
        raise BaiduError("响应非 JSON: " + txt[:100])


class Session:
    """带 BAIDUID 会话的 opener（百度接口强依赖会话 Cookie）。"""

    def __init__(self, cookie=""):
        import http.cookiejar
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=_CTX))
        self.op.addheaders = [("User-Agent", UA), ("Referer", BASE + "/")]
        self.extra = cookie  # 登录 Cookie（BDUSS 等）

    def open(self, url, form=None, referer=None):
        h = {}
        if referer:
            h["Referer"] = referer
        ck = self.cookie_str()
        if ck:
            h["Cookie"] = ck
        data = None
        if form is not None:
            data = urllib.parse.urlencode(form).encode()
            h["Content-Type"] = "application/x-www-form-urlencoded"
        req = urllib.request.Request(url, data=data, headers=h)
        try:
            r = self.op.open(req, timeout=30)
            return r.read().decode("utf-8", "ignore")
        except urllib.error.HTTPError as e:
            return e.read().decode("utf-8", "ignore")
        except urllib.error.URLError as e:
            raise BaiduError("网络错误: %s" % e)

    def cookie_str(self):
        parts = ["%s=%s" % (c.name, c.value) for c in self.cj]
        base = "; ".join(parts)
        if self.extra:
            names = {c.name for c in self.cj}
            extra = "; ".join(p.strip() for p in self.extra.split(";")
                              if p.strip() and p.split("=")[0].strip() not in names)
            base = (base + "; " + extra) if extra else base
        return base

    def json(self, url, form=None, referer=None):
        txt = self.open(url, form, referer)
        try:
            return json.loads(txt)
        except Exception:
            raise BaiduError("响应非 JSON: " + txt[:100])


def new_session(cookie=""):
    s = Session(cookie)
    s.open(BASE + "/")  # 建立 BAIDUID
    return s


def verify_pwd(surl, pwd, cookie="", session=None):
    """验证提取码 → BDCLND 值（randsk）。需先建立会话。"""
    s = session or new_session(cookie)
    url = (BASE + "/share/verify?surl=%s&t=%d&channel=chunlei&web=1&clienttype=0"
           % (surl, int(time.time() * 1000)))
    j = s.json(url, form={"pwd": pwd, "vcode": "", "vcode_str": ""},
               referer=BASE + "/share/init?surl=" + surl)
    if j.get("errno") == 0:
        return j.get("randsk", ""), s
    if j.get("errno") in (-9, -12):
        raise BaiduError("提取码错误，请检查提取码")
    raise BaiduError("验证提取码失败 errno=%s（访问过频请稍后再试）" % j.get("errno"))


def _is_dir(f):
    return f.get("isdir") in (1, "1", True)


def share_page_info(surl, cookie=""):
    """从分享页 HTML 提取 shareid/uk/fs_id 列表。"""
    url = BASE + "/s/1" + surl
    req = urllib.request.Request(url, headers={"User-Agent": UA,
                                               "Cookie": cookie or ""})
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            html = r.read().decode("utf-8", "ignore")
    except Exception as e:
        raise BaiduError("打开分享页失败: %s" % e)
    m = re.search(r'"shareid"\s*:\s*(\d+)', html) or re.search(r"shareid\s*=\s*(\d+)", html)
    shareid = m.group(1) if m else ""
    m = re.search(r'"uk"\s*:\s*(\d+)', html) or re.search(r"uk\s*=\s*(\d+)", html)
    uk = m.group(1) if m else ""
    m = re.search(r'"bdstoken"\s*:\s*"([0-9a-f]+)"', html)
    bdstoken = m.group(1) if m else ""
    files = []
    m = re.search(r'setData\((\{.*?\})\);', html, re.S) or \
        re.search(r'locals\.mset\((\{.*?\})\);', html, re.S)
    if m:
        try:
            data = json.loads(m.group(1))
            fl = data.get("file_list") or data.get("server_file_list") or []
            for f in fl:
                files.append({"fs_id": str(f.get("fs_id", "")),
                              "name": f.get("server_filename", ""),
                              "size": f.get("size", 0),
                              "is_dir": _is_dir(f)})
        except Exception:
            pass
    if not shareid:
        if "分享的文件已经被取消" in html or "链接不存在" in html or "已失效" in html:
            raise BaiduError("分享已失效或被取消")
        if "提取码" in html or "verify" in html:
            raise BaiduError("需要提取码才能查看")
        raise BaiduError("分享页结构无法识别（可能需登录或已改版）")
    return {"shareid": shareid, "uk": uk, "bdstoken": bdstoken, "files": files}


def list_share_dir(surl, shareid, uk, dir_path="/", cookie=""):
    j = _req(BASE + "/share/list?shareid=%s&uk=%s&dir=%s&page=1&num=1000&channel=chunlei&web=1&clienttype=0"
             % (shareid, uk, urllib.parse.quote(dir_path)), cookie=cookie,
             referer=BASE + "/s/1" + surl)
    if j.get("errno") != 0:
        raise BaiduError("列目录失败 errno=%s" % j.get("errno"))
    return [{"fs_id": str(f.get("fs_id", "")), "name": f.get("server_filename", ""),
             "size": f.get("size", 0), "is_dir": _is_dir(f),
             "path": f.get("path", "")} for f in j.get("list", [])]


def walk_share(url, pwd="", cookie=""):
    surl, mpwd = parse_share_url(url)
    pwd = pwd or mpwd
    if not surl:
        raise BaiduError("百度链接无法识别")
    s = new_session(cookie)
    randsk = ""
    if pwd:
        randsk, s = verify_pwd(surl, pwd, cookie, session=s)
    # 打开分享页（会话内），提取 shareid/uk 与首层文件
    html = s.open(BASE + "/s/1" + surl)
    m = re.search(r'"shareid"\s*:\s*"?(\d+)', html) or re.search(r"shareid\s*[:=]\s*\"?(\d+)", html)
    shareid = m.group(1) if m else ""
    m = re.search(r'"share_uk"\s*:\s*"?(\d+)', html) or re.search(r'"uk"\s*:\s*"?(\d{4,})', html)
    uk = m.group(1) if m else ""
    m = re.search(r'"uk"\s*:\s*"?(\d{4,})', html)
    own_uk = m.group(1) if m else ""
    if not shareid:
        if "访问过于频繁" in html or "请稍后再试" in html or "网络繁忙" in html:
            raise BaiduError("百度访问过于频繁，请等待几分钟后再试")
        if "提取码" in html or "verify" in html:
            raise BaiduError("需要提取码才能查看")
        if "分享的文件已经被取消" in html or "链接不存在" in html or "分享已失效" in html:
            raise BaiduError("分享已失效或被取消")
        raise BaiduError("分享页结构无法识别（可能需登录或已改版）")
    ck = s.cookie_str()
    if randsk and "BDCLND" not in ck:
        ck += "; BDCLND=" + urllib.parse.quote(randsk)
    items = []

    def rec(dir_path, depth):
        if depth > 8:
            return
        if dir_path == "/":
            q = "root=1"
        else:
            q = "dir=" + urllib.parse.quote(dir_path)
        j = _req(BASE + "/share/list?shareid=%s&uk=%s&%s&page=1&num=1000&channel=chunlei&web=1&clienttype=0"
                 % (shareid, uk, q), cookie=ck, referer=BASE + "/s/1" + surl)
        if j.get("errno") != 0:
            raise BaiduError("列目录失败 errno=%s" % j.get("errno"))
        for f in j.get("list", []):
            is_dir = _is_dir(f)
            items.append({"name": f.get("server_filename", ""), "size": f.get("size", 0),
                          "kind": "dir" if is_dir else "file",
                          "fs_id": str(f.get("fs_id", "")), "path": f.get("path", "")})
            if is_dir:
                rec(f.get("path", ""), depth + 1)

    rec("/", 0)
    if not items:
        raise BaiduError("分享内容为空")
    return items, {"surl": surl, "shareid": shareid, "uk": uk,
                   "cookie": ck, "bdstoken": "",
                   "self": bool(own_uk and own_uk == uk)}


def check_login(cookie):
    if not cookie or "BDUSS=" not in cookie:
        return False
    try:
        j = _req(BASE + "/api/gettemplatevariable?fields=[%22bdstoken%22]&app_id=38824127&web=1&clienttype=0",
                 cookie=cookie)
        return j.get("errno") == 0 and bool((j.get("result") or {}).get("bdstoken"))
    except BaiduError:
        return False


def get_bdstoken(cookie):
    j = _req(BASE + "/api/gettemplatevariable?fields=[%22bdstoken%22]&app_id=38824127&web=1&clienttype=0",
             cookie=cookie)
    return (j.get("result") or {}).get("bdstoken", "")


def mkdir(cookie, path):
    tok = get_bdstoken(cookie)
    j = _req(BASE + "/api/create?a=commit&bdstoken=%s&channel=chunlei&web=1&clienttype=0" % tok,
             form={"path": path, "isdir": "1", "block_list": "[]"}, cookie=cookie)
    if j.get("errno") not in (0, -8):  # -8 已存在
        raise BaiduError("建临时夹失败 errno=%s" % j.get("errno"))
    return path


def transfer(cookie, info, fs_ids, target_path):
    tok = info.get("bdstoken") or get_bdstoken(cookie)
    url = (BASE + "/share/transfer?shareid=%s&from=%s&bdstoken=%s&channel=chunlei&web=1&clienttype=0"
           % (info["shareid"], info["uk"], tok))
    ck = info.get("cookie") or cookie
    if "BDCLND" in ck and "BDCLND" not in cookie:
        m = re.search(r"BDCLND=([^;]+)", ck)
        if m:
            cookie = cookie + "; BDCLND=" + m.group(1)
    j = _req(url, form={"fsidlist": json.dumps([int(i) for i in fs_ids]),
                        "path": target_path}, cookie=cookie,
             referer=BASE + "/s/1" + info["surl"])
    if j.get("errno") != 0:
        raise BaiduError("转存失败 errno=%s（-10容量不足/12文件数超限/-62访问过频）" % j.get("errno"))
    extra = j.get("extra") or {}
    return extra.get("list") or []


def list_own(cookie, path):
    j = _req(BASE + "/api/list?dir=%s&num=1000&page=1&order=name&channel=chunlei&web=1&clienttype=0"
             % urllib.parse.quote(path), cookie=cookie)
    if j.get("errno") != 0:
        raise BaiduError("列自有目录失败 errno=%s" % j.get("errno"))
    return j.get("list", [])


def get_dlink(cookie, f):
    """取文件直链：列表自带 → filemetas → download 接口依次兜底。"""
    if f.get("dlink"):
        return f["dlink"]
    fid = f.get("fs_id")
    if not fid:
        raise BaiduError("缺少文件 ID")
    ids = urllib.parse.quote(json.dumps([int(fid)]))
    try:
        j = _req(BASE + "/api/filemetas?dlink=1&app_id=250528&fsids=%s"
                 "&channel=chunlei&web=1&clienttype=0" % ids, cookie=cookie)
        for i in (j.get("info") or []):
            if i.get("dlink"):
                return i["dlink"]
    except BaiduError:
        pass
    try:
        tok = get_bdstoken(cookie)
        j = _req(BASE + "/api/download?fidlist=%s&type=dlink&bdstoken=%s"
                 "&channel=chunlei&web=1&clienttype=0" % (ids, tok), cookie=cookie)
        dl = j.get("dlink") or ""
        if isinstance(dl, list) and dl:
            dl = dl[0].get("dlink", "")
        if dl:
            return dl
    except BaiduError:
        pass
    raise BaiduError("未取得直链（该文件可能受限或需会员，可在网盘客户端下载）")


def walk_own(cookie, path, max_depth=8):
    """递归列自有目录，返回全部文件（含 dlink），文件夹本身不算文件。"""
    out = []

    def rec(p, depth):
        if depth > max_depth:
            return
        for f in list_own(cookie, p):
            if _is_dir(f):
                rec(f.get("path", ""), depth + 1)
            else:
                out.append(f)

    rec(path, 0)
    return out


def delete_own(cookie, paths):
    tok = get_bdstoken(cookie)
    j = _req(BASE + "/api/filemanager?opera=delete&bdstoken=%s&channel=chunlei&web=1&clienttype=0" % tok,
             form={"filelist": json.dumps(paths)}, cookie=cookie)
    return j.get("errno") == 0


def download_file(url, dest, progress_cb=None, cookie=""):
    headers = {"User-Agent": DL_UA, "Referer": BASE + "/"}
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(url, headers=headers)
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