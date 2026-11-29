# -*- coding: utf-8 -*-
"""蓝奏云分享解析 —— 纯标准库。单文件/文件夹分享 → 直链下载（匿名，无需登录）。
参考开源 LanzouAPI（hanximeng）与 netdisk-fast-download 的公开解析逻辑。
风控：sign 短时效、高频封 IP；本模块串行慢速请求。
"""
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


class LanzouError(Exception):
    pass


def parse_share_url(url):
    """返回 (id, 密码, 是否文件夹)。兼容 '密码:xxx'/'pwd=xxx' 附带写法。"""
    url = (url or "").strip()
    m = re.search(r"lanzou[a-z]*\.com/(i?[A-Za-z0-9]+|b[A-Za-z0-9]+)", url)
    if not m:
        m = re.search(r"/([ib][A-Za-z0-9]{6,})", url)
    sid = m.group(1) if m else ""
    is_folder = sid.startswith("b")
    pwd = ""
    mp = re.search(r"(?:密码|pwd|password)[=:：\s]*([A-Za-z0-9]{2,8})", url, re.I)
    if mp:
        pwd = mp.group(1)
    return sid, pwd, is_folder


def _origin(url):
    m = re.match(r"(https?://[^/]+)", url or "")
    return m.group(1) if m else "https://www.lanzouq.com"


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _decode(raw, headers):
    enc = (headers.get("Content-Encoding") or "").lower()
    if "gzip" in enc or raw[:2] == b"\x1f\x8b":
        import gzip
        try:
            raw = gzip.decompress(raw)
        except Exception:
            pass
    elif "deflate" in enc:
        import zlib
        try:
            raw = zlib.decompress(raw, -zlib.MAX_WBITS)
        except Exception:
            pass
    return raw.decode("utf-8", "ignore")


def _get(url, referer=None, follow=True, cookie=None):
    h = {"User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9"}
    if referer:
        h["Referer"] = referer
    if cookie:
        h["Cookie"] = cookie
    req = urllib.request.Request(url, headers=h)
    opener = urllib.request.build_opener(
        urllib.request.HTTPSHandler(context=_CTX),
        *([] if follow else [_NoRedirect()]))
    try:
        r = opener.open(req, timeout=30)
        hd = dict(r.headers)
        return r.status, hd, _decode(r.read(), hd)
    except urllib.error.HTTPError as e:
        hd = dict(e.headers)
        return e.code, hd, _decode(e.read(), hd)
    except urllib.error.URLError as e:
        raise LanzouError("网络错误: %s" % e)


def _post(url, form, referer):
    data = urllib.parse.urlencode(form).encode()
    req = urllib.request.Request(url, data=data, headers={
        "User-Agent": UA, "Referer": referer,
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept-Language": "zh-CN,zh;q=0.9",
        "X-Requested-With": "XMLHttpRequest",
    })
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            return r.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as e:
        return e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise LanzouError("网络错误: %s" % e)


def _acw_sc_v2(arg1):
    """阿里 ESA 挑战页 Cookie 计算（LanzouAPI 公开算法）。"""
    pos = [15, 35, 29, 24, 33, 16, 1, 38, 10, 9, 19, 31, 40, 27, 22, 23,
           25, 13, 6, 11, 39, 18, 20, 8, 14, 21, 32, 26, 2, 30, 7, 4,
           17, 5, 3, 28, 34, 37, 12, 36]
    mask = "3000176000856006061501533003690027800375"
    if len(arg1) != 40:
        return ""
    out = [""] * 40
    for i, p in enumerate(pos):
        out[p - 1] = arg1[i]
    s = "".join(out)
    return "".join("%02x" % (int(s[i:i + 2], 16) ^ int(mask[i:i + 2], 16))
                   for i in range(0, min(len(s), len(mask)), 2))


def _get_with_challenge(url, referer=None):
    st, hd, body = _get(url, referer)
    m = re.search(r"var\s+arg1\s*=\s*'([0-9A-Fa-f]{40})'", body)
    if m:
        ck = "acw_sc__v2=" + _acw_sc_v2(m.group(1))
        time.sleep(0.3)
        st, hd, body = _get(url, referer, cookie=ck)
        return body, ck
    return body, ""


def get_direct_url(share_url, pwd="", browser_cookie=""):
    """单文件分享 → (直链, 文件名)。browser_cookie 为内置浏览器过风控后的 Cookie。"""
    origin = _origin(share_url)
    sid, mpwd, is_folder = parse_share_url(share_url)
    if not sid or is_folder:
        raise LanzouError("不是蓝奏单文件分享链接")
    pwd = pwd or mpwd
    page_url = origin + "/" + sid
    html, ck = _get_with_challenge(page_url)

    # 文件夹内的文件链接自带 ?webpage= 免密令牌，此时不能再提交提取码
    has_token = "webpage=" in (share_url or "")
    if pwd and not has_token and ("passwd" in html or "密码" in html or "id=\"pwd\"" in html):
        # 带密码：从页面 JS 取 sign（可能是变量）
        ms = re.search(r"'sign'\s*:\s*'([^']+)'", html) or \
             re.search(r"'sign'\s*:\s*([A-Za-z_][A-Za-z0-9_]*)", html)
        if not ms:
            raise LanzouError("未找到密码校验参数")
        sign = ms.group(1)
        if not re.match(r"^[A-Za-z0-9+/=_-]{16,}$", sign):
            mv = re.search(r"(?:var\s+)?%s\s*=\s*'([^']+)'" % re.escape(sign), html)
            if not mv:
                raise LanzouError("未找到密码校验参数值")
            sign = mv.group(1)
        api = origin + "/ajaxm.php"
        maf = re.search(r"(ajaxm\.php\?file=\d+)", html)
        if maf:
            api = origin + "/" + maf.group(1)
        txt = _post(api, {"action": "downprocess", "sign": sign,
                          "p": pwd, "kd": "1"}, page_url)
    else:
        # 无密码：iframe → fn 页 → ajaxm/ajaxfile
        mi = re.search(r'<iframe[^>]+src="(/fn\?[^"]+)"', html) or \
             re.search(r'src="(/fn\?[^"]+)"', html)
        if not mi:
            if "已取消" in html or "不存在" in html or "违规" in html:
                raise LanzouError("分享已失效或被取消")
            if "ajaxm.php" not in html and "ajaxfile.php" not in html:
                raise LanzouError("分享页结构无法识别（可能已改版）")
            fn_url, fn_html = page_url, html
        else:
            fn_url = origin + mi.group(1)
            fn_html, _ = _get_with_challenge(fn_url, page_url)
        msign = re.search(r"wp_sign\s*=\s*'([^']+)'", fn_html) or \
                re.search(r"'sign'\s*:\s*'([^']+)'", fn_html)
        mdata = re.search(r"ajaxdata\s*=\s*'([^']+)'", fn_html)
        # 新版：domain2 = 'https://apifile.lanzouw.com/ajaxfile.php?file=N'
        mapi = re.search(r"(https?://[^'\"]+/ajax(?:m|file)\.php\?file=\d+)", fn_html) or \
               re.search(r"(/ajax(?:m|file)\.php\?file=\d+)", fn_html)
        if not (msign and mapi):
            raise LanzouError("未找到下载参数（页面可能已改版）")
        api = mapi.group(1)
        if api.startswith("/"):
            api = origin + api
        mkd = re.search(r"var\s+kdns\s*=\s*(\d+)", fn_html)
        form = {"action": "downprocess", "sign": msign.group(1),
                "kd": mkd.group(1) if mkd else "1", "ves": "1"}
        if mdata:
            form["signs"] = mdata.group(1)
            form["websignkey"] = mdata.group(1)
            mws = re.search(r"'websign'\s*:\s*'([^']*)'", fn_html)
            form["websign"] = mws.group(1) if mws else ""
        txt = _post(api, form, fn_url)

    try:
        j = json.loads(txt)
    except Exception:
        raise LanzouError("下载接口响应异常：" + txt[:80])
    if str(j.get("zt")) != "1" and j.get("zt") != 1:
        raise LanzouError(j.get("inf") or "解析失败（密码错误或已失效）")
    dom, u = j.get("dom", ""), j.get("url", "")
    if not dom or not u:
        raise LanzouError("下载接口未返回地址")
    link = dom + "/file/" + u
    name = j.get("inf") or ""
    st, hd, body = _get(link, referer=page_url, follow=False,
                        cookie=browser_cookie or ck or None)
    loc = hd.get("Location") or hd.get("location")
    if st in (301, 302, 303, 307, 308) and loc:
        return loc, name
    # 跳转页也可能是云盾挑战页：算 Cookie 重试
    m = re.search(r"var\s+arg1\s*=\s*'([0-9A-Fa-f]{40})'", body)
    if m:
        ck2 = "acw_sc__v2=" + _acw_sc_v2(m.group(1))
        time.sleep(0.3)
        st, hd, body = _get(link, referer=page_url, follow=False, cookie=ck2)
        loc = hd.get("Location") or hd.get("location")
        if st in (301, 302, 303, 307, 308) and loc:
            return loc, name
    m2 = re.search(r'href="(https?://[^"]+)"', body)
    if m2:
        return m2.group(1), name
    raise LanzouError("未取得直链（风控或改版）")


VERIFY_JS = """(function(){
  var s=document.documentElement.outerHTML;
  var f=s.match(/'file':'([^']+)'/); var g=s.match(/'sign':'([^']+)'/);
  if(!f||!g) return '';
  return fetch('ajax.php',{method:'POST',
    headers:{'Content-Type':'application/x-www-form-urlencoded'},
    body:'file='+encodeURIComponent(f[1])+'&el=__EL__&sign='+encodeURIComponent(g[1]),
    credentials:'include'}).then(function(r){return r.text();});
})()"""


def needs_verify(html):
    """下载页是否要求人机验证。"""
    return bool(html) and ("验证并下载" in html or "down_r(" in html)


def solve_verify(browser, lines=(2, 3, 1)):
    """在内置浏览器里依次尝试各下载线路完成验证，返回直链或空。
    蓝奏的验证是页面按钮（非图形验证码），服务端按线路 el 校验。"""
    for el in lines:
        try:
            r = browser.evaluate(VERIFY_JS.replace("__EL__", str(el)),
                                 await_promise=True) or ""
            j = json.loads(r)
        except Exception:
            continue
        if str(j.get("zt")) == "1":
            u = j.get("url") or ""
            if u.startswith("http"):
                return u
        time.sleep(0.8)
    return ""


def list_folder(share_url, pwd=""):
    """文件夹分享 → [{id,name,size}]（仅第一层+递归子夹，慢速）。"""
    origin = _origin(share_url)
    sid, mpwd, _ = parse_share_url(share_url)
    pwd = pwd or mpwd
    page_url = origin + "/" + sid
    html, ck = _get_with_challenge(page_url)
    if pwd and ("passwd" in html or "id=\"pwd\"" in html):
        ms = re.search(r"'sign'\s*:\s*'([^']+)'", html) or \
             re.search(r"var\s+websign\s*=\s*'([^']+)'", html)
        # 文件夹密码页：POST filemoreajax 带 pwd
        pass
    def _val(pattern):
        """取 'x':value；value 可能是变量名，再找 var 赋值。"""
        m = re.search(pattern, html)
        if not m:
            return ""
        v = m.group(1).strip().strip("'\"")
        if re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", v) and not v.isdigit():
            mv = re.search(r"var\s+%s\s*=\s*'([^']+)'" % re.escape(v), html)
            if mv:
                return mv.group(1)
        return v

    t = _val(r"'t'\s*:\s*([A-Za-z0-9_']+)")
    k = _val(r"'k'\s*:\s*([A-Za-z0-9_']+)")
    fid = _val(r"'fid'\s*:\s*'?(\d+)")
    uid = _val(r"'uid'\s*:\s*'?(\d+)")
    mpuid = re.search(r"'puid'\s*:\s*'([^']+)'", html)
    mapi = re.search(r"/filemoreajax\.php(?:\?file=\d+)?", html)
    api = origin + (mapi.group(0) if mapi else "/filemoreajax.php")
    if not (t and k and fid and uid):
        raise LanzouError("文件夹页参数无法识别（可能已改版）")
    items = []
    pg = 1
    while pg <= 50:
        form = {"lx": "2", "fid": fid, "uid": uid,
                "pg": str(pg), "rep": "0", "t": t, "k": k, "up": "1"}
        if mpuid:
            form["puid"] = mpuid.group(1)
        if pwd:
            form["pwd"] = pwd
            form["ls"] = "1"
        txt = _post(api, form, page_url)
        try:
            j = json.loads(txt)
        except Exception:
            raise LanzouError("文件夹接口响应异常")
        if j.get("zt") != 1 and str(j.get("zt")) != "1":
            if pg == 1:
                raise LanzouError(j.get("info") or "文件夹解析失败")
            break
        for f in j.get("text", []):
            items.append({"id": f.get("id", ""), "name": f.get("name_all") or f.get("name", ""),
                          "size": f.get("size", ""), "is_dir": False})
        if len(j.get("text", [])) < 50:
            break
        pg += 1
        time.sleep(1.6)
    return items


def walk_share(share_url, pwd=""):
    """统一入口：返回 [{name,size,kind,url|id}]。单文件 1 项；文件夹逐文件。"""
    sid, mpwd, is_folder = parse_share_url(share_url)
    pwd = pwd or mpwd
    if not sid:
        raise LanzouError("蓝奏链接无法识别")
    if not is_folder:
        return [{"name": "", "size": 0, "kind": "file", "id": sid,
                 "url": _origin(share_url) + "/" + sid}]
    out = []
    for f in list_folder(share_url, pwd):
        out.append({"name": f["name"], "size": f["size"], "kind": "file",
                    "id": f["id"], "url": _origin(share_url) + "/" + f["id"]})
    return out


def download_file(url, dest, progress_cb=None, referer=None):
    """url 为 get_direct_url 返回的直链。"""
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept-Language": "zh-CN,zh;q=0.9",
        "Referer": referer or "https://www.lanzouq.com/",
    })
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