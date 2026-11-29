# -*- coding: utf-8 -*-
"""夸克网盘分享下载 —— 核心 API 封装（仅标准库，cookie 鉴权，便于打包）。

链路：解析链接 → token 换 stoken → detail 递归列目录 → save 转存（轮询任务）
      → file/download 取直链 → 带 Referer 下载。
鉴权：登录后从浏览器读取的整段 Cookie（关键键 __puus）。
"""
import json
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://drive-pc.quark.cn"
REFERER = "https://pan.quark.cn/"
ORIGIN = "https://pan.quark.cn"
TEMP_PREFIX = "NetDL_"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/137.0.0.0 Safari/537.36")

_CTX = ssl.create_default_context()


class QuarkError(Exception):
    pass


def _headers(cookie, extra=None):
    h = {
        "Content-Type": "application/json",
        "User-Agent": UA,
        "Referer": REFERER,
        "Origin": ORIGIN,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    if cookie:
        h["Cookie"] = cookie
    if extra:
        h.update(extra)
    return h


def _params(extra=None):
    p = {"pr": "ucpro", "fr": "pc", "uc_param_str": ""}
    if extra:
        p.update(extra)
    return p


def _time_params():
    """夸克写操作所需的防重放时间参数。"""
    import random
    return {"__dt": int(random.uniform(1, 5) * 60000),
            "__t": int(time.time() * 1000)}


def _request(method, path, cookie, body=None, query=None, referer=None):
    url = BASE + path + "?" + urllib.parse.urlencode(_params(query))
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(url, data=data,
                                 headers=_headers(cookie, {"Referer": referer} if referer else None),
                                 method=method)
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            txt = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise QuarkError("网络错误: %s" % e)
    try:
        j = json.loads(txt)
    except Exception:
        raise QuarkError("响应非 JSON: " + txt[:120])
    if isinstance(j, dict) and j.get("code") not in (0, None):
        raise QuarkError("%s: %s" % (j.get("code"), j.get("message", "")))
    return j


def parse_share_url(url):
    """返回 (pwd_id, passcode)。"""
    url = (url or "").strip()
    m = re.search(r"pan\.quark\.cn/s/([A-Za-z0-9]+)", url)
    pwd_id = m.group(1) if m else ""
    mp = re.search(r"pwd=([A-Za-z0-9]+)", url)
    passcode = mp.group(1) if mp else ""
    return pwd_id, passcode


def get_stoken(cookie, pwd_id, passcode=""):
    """匿名/登录均可：换取分享 stoken。"""
    j = _request("POST", "/1/clouddrive/share/sharepage/token", cookie,
                 {"pwd_id": pwd_id, "passcode": passcode})
    return j["data"]["stoken"]


def detail(cookie, pwd_id, stoken, pdir_fid="0", page=1, size=100):
    """列分享目录（根或子目录），返回 (list, total)。"""
    q = {
        "pwd_id": pwd_id,
        "stoken": stoken,
        "pdir_fid": str(pdir_fid),
        "force": "0",
        "_page": page,
        "_size": size,
        "_fetch_banner": "0",
        "_fetch_share": "0",
        "_fetch_total": "1",
        "_sort": "file_type:asc,updated_at:desc",
        "ver": "2",
    }
    j = _request("GET", "/1/clouddrive/share/sharepage/detail", cookie, query=q)
    data = j.get("data", {})
    return data.get("list", []), j.get("metadata", {}).get("_total", 0)


def walk_share(cookie, pwd_id, stoken, root_fid="0", max_depth=12):
    """递归列出分享内全部文件/文件夹，返回扁平列表。"""
    items = []

    def rec(pid, depth):
        if depth > max_depth:
            return
        page = 1
        while True:
            lst, _ = detail(cookie, pwd_id, stoken, pid, page)
            for f in lst:
                items.append(f)
                if f.get("dir"):
                    rec(f["fid"], depth + 1)
            if len(lst) < 100:
                break
            page += 1

    rec(root_fid, 0)
    return items


def query_task(cookie, task_id, timeout=60):
    """轮询转存任务，返回转存后自己网盘的顶层 fid 列表（顺序与入参对应）。"""
    end = time.time() + timeout
    idx = 0
    while time.time() < end:
        j = _request("GET", "/1/clouddrive/task", cookie,
                     query=dict({"task_id": task_id, "retry_index": idx}, **_time_params()))
        d = j.get("data", {})
        status = d.get("status")
        if status == 2:
            return d.get("save_as", {}).get("save_as_top_fids", []) or []
        if status == 3:
            raise QuarkError("转存任务失败")
        idx += 1
        time.sleep(0.8)
    raise QuarkError("转存任务超时")


def save_files(cookie, pwd_id, stoken, fid_list, fid_token_list, to_pdir_fid="0"):
    """批量转存到自己网盘，返回转存后顶层 fid 列表（与 fid_list 顺序对齐）。"""
    body = {
        "fid_list": fid_list,
        "fid_token_list": fid_token_list,
        "to_pdir_fid": to_pdir_fid,
        "pwd_id": pwd_id,
        "stoken": stoken,
        "pdir_fid": "0",
        "scene": "link",
    }
    j = _request("POST", "/1/clouddrive/share/sharepage/save", cookie, body,
                 query=_time_params(),
                 referer="https://pan.quark.cn/s/" + pwd_id)
    data = j.get("data", {}) or {}
    if data.get("task_sync"):
        tr = data.get("task_resp", {}) or {}
        if tr.get("code") == 0:
            d = tr.get("data", {}) or {}
            fids = (d.get("save_as", {}) or {}).get("save_as_top_fids") or []
            if fids:
                return fids
            tid = d.get("task_id") or data.get("task_id")
            if tid:
                return query_task(cookie, tid)
            return []
        raise QuarkError("转存同步失败: " + (tr.get("message") or ""))
    task_id = data.get("task_id")
    if not task_id:
        return []
    return query_task(cookie, task_id)


def check_login(cookie):
    """服务端校验 Cookie 是否处于登录态（比自己判断 cookie 键更准）。"""
    try:
        _request("GET", "/1/clouddrive/file/sort", cookie,
                 query={"pdir_fid": "0", "_page": 1, "_size": 1, "_fetch_total": 1})
        return True
    except QuarkError as e:
        if "31001" in str(e) or "require login" in str(e):
            return False
        raise


def mkdir(cookie, name, pdir_fid="0"):
    """在自己网盘建文件夹，返回 fid。"""
    body = {"pdir_fid": pdir_fid, "file_name": name,
            "dir_path": "", "dir_init_lock": False}
    j = _request("POST", "/1/clouddrive/file", cookie, body, query=_time_params())
    return j.get("data", {}).get("fid", "")


def delete_fids(cookie, fids):
    """删除文件/文件夹（进回收站）。"""
    body = {"action_type": 2, "filelist": list(fids), "exclude_fids": []}
    j = _request("POST", "/1/clouddrive/file/delete", cookie, body, query=_time_params())
    task_id = j.get("data", {}).get("task_id")
    if task_id:
        query_task(cookie, task_id, timeout=30)


def recycle_list(cookie, page=1, size=50):
    j = _request("GET", "/1/clouddrive/file/recycle/list", cookie,
                 query={"_page": page, "_size": size})
    return j.get("data", {}).get("list", [])


def recycle_remove(cookie, record_ids):
    """按 record_id 从回收站彻底删除。"""
    if not record_ids:
        return
    body = {"select_mode": 2, "record_list": list(record_ids)}
    _request("POST", "/1/clouddrive/file/recycle/remove", cookie, body,
             query={"uc_param_str": "", "fr": "pc", "pr": "ucpro"})


def purge_fids(cookie, fids):
    """删除并彻底清理（回收站按 fid 匹配后移除）。"""
    delete_fids(cookie, fids)
    fids = set(fids)
    try:
        items = recycle_list(cookie)
        record_ids = [i.get("record_id") for i in items
                      if i.get("fid") in fids and i.get("record_id")]
        recycle_remove(cookie, record_ids)
    except Exception:
        pass


def get_download_url(cookie, fid):
    """取自己网盘文件的下载直链。"""
    j = _request("POST", "/1/clouddrive/file/download", cookie, {"fids": [fid]},
                 query=_time_params())
    lst = j.get("data", [])
    if isinstance(lst, dict):
        lst = lst.get("list", [])
    if not lst:
        raise QuarkError("未返回下载地址")
    url = lst[0].get("download_url")
    if not url:
        raise QuarkError("下载地址为空")
    return url


def download_file(url, dest, cookie=None, progress_cb=None):
    headers = {"User-Agent": UA, "Referer": REFERER}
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
