# -*- coding: utf-8 -*-
"""阿里云盘分享下载 —— 核心 API 封装（仅标准库，便于打包）。"""
import json
import os
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request

BASE = "https://api.aliyundrive.com"
REFERER = "https://www.alipan.com/"
TEMP_PREFIX = "NetDL_"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36")

_CTX = ssl.create_default_context()


class AliyunError(Exception):
    pass


def _headers(token=None, share_token=None, extra=None):
    h = {"Content-Type": "application/json", "User-Agent": UA, "Referer": REFERER}
    if token:
        h["Authorization"] = "Bearer " + token
    if share_token:
        h["x-share-token"] = share_token
    if extra:
        h.update(extra)
    return h


def post_json(path, body, token=None, share_token=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode("utf-8"),
        headers=_headers(token, share_token),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30, context=_CTX) as r:
            txt = r.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        txt = e.read().decode("utf-8", "ignore")
    except urllib.error.URLError as e:
        raise AliyunError("网络错误: %s" % e)
    try:
        j = json.loads(txt)
    except Exception:
        if not txt.strip():
            return {}
        raise AliyunError("响应非 JSON: " + txt[:120])
    if isinstance(j, dict) and j.get("code") and j["code"] != "ok":
        raise AliyunError("%s: %s" % (j.get("code"), j.get("message", "")))
    return j


def parse_share_url(url):
    """从分享链接解析 (share_id, root_file_id)。"""
    url = (url or "").strip()
    m = re.search(r"/s/([A-Za-z0-9]+)", url)
    sid = m.group(1) if m else ""
    mf = re.search(r"/folder/([A-Za-z0-9]+)", url)
    fid = mf.group(1) if mf else ""
    return sid, fid


def share_anonymous(sid):
    """匿名获取分享信息（不需要登录态）。"""
    q = urllib.parse.quote(sid)
    return post_json(
        "/adrive/v3/share_link/get_share_by_anonymous?share_id=" + q,
        {"share_id": sid, "share_pwd": ""},
    )


def list_share(sid, share_token, parent_file_id, marker=""):
    body = {
        "share_id": sid,
        "share_pwd": "",
        "parent_file_id": parent_file_id,
        "limit": 100,
        "marker": marker,
    }
    j = post_json("/adrive/v2/file/list_by_share", body, share_token=share_token)
    return j.get("items", []), j.get("next_marker", "") or ""


def walk_share(sid, share_token, root_id, max_depth=12):
    """递归列出分享内全部文件/文件夹，返回扁平列表。"""
    items = []

    def rec(pid, depth):
        if depth > max_depth:
            return
        marker = ""
        while True:
            lst, marker = list_share(sid, share_token, pid, marker)
            for f in lst:
                items.append(f)
                if f.get("type") == "folder":
                    rec(f["file_id"], depth + 1)
            if not marker:
                break

    rec(root_id, 0)
    return items


def copy_to_drive(token, share_token, sid, file_id, to_parent, drive_id):
    """把分享文件转存到自己网盘目录，返回新 file_id。"""
    body = {
        "share_id": sid,
        "share_pwd": "",
        "file_id": file_id,
        "to_parent_file_id": to_parent,
        "drive_id": drive_id,
        "to_drive_id": drive_id,
    }
    j = post_json("/adrive/v2/file/copy", body, token=token, share_token=share_token)
    return j.get("file_id")


def get_download_url(token, drive_id, file_id):
    j = post_json(
        "/adrive/v2/file/get_download_url",
        {"drive_id": drive_id, "file_id": file_id},
        token=token,
    )
    return j.get("url")


def create_folder(token, drive_id, parent_file_id, name):
    """在自己网盘建文件夹，返回新 file_id。"""
    j = post_json(
        "/adrive/v2/file/create",
        {"drive_id": drive_id, "parent_file_id": parent_file_id,
         "name": name, "type": "folder", "check_name_mode": "refuse"},
        token=token,
    )
    return j.get("file_id", "")


def verify_token(token):
    """校验 access_token 是否有效，返回账号信息。"""
    return post_json("/adrive/v2/user/get", {}, token=token)


def resolve_drive(token, prefer=None):
    """挑一个可写入的盘：优先已保存的资源盘，其次账号默认盘。"""
    candidates = []
    if prefer:
        candidates.append(str(prefer))
    default = ""
    nick = ""
    try:
        u = verify_token(token)
        nick = u.get("nick_name", "")
        default = str(u.get("default_drive_id", "") or "")
        if default:
            candidates.append(default)
    except AliyunError:
        raise
    for d in candidates:
        try:
            post_json("/adrive/v2/file/list",
                      {"drive_id": d, "parent_file_id": "root", "limit": 1},
                      token=token)
            return d, nick
        except AliyunError:
            continue
    raise AliyunError("没有可用网盘（drive_id 均不可写）")


def delete_file(token, drive_id, file_id):
    """删除文件/文件夹（进回收站）。"""
    post_json("/adrive/v3/file/delete",
              {"drive_id": drive_id, "file_id": file_id}, token=token)


def recycle_list(token, drive_id):
    j = post_json("/adrive/v2/recyclebin/list",
                  {"drive_id": drive_id, "limit": 200}, token=token)
    return j.get("items", [])


def purge_folder(token, drive_id, file_id):
    """删除本次下载创建的临时文件夹。"""
    delete_file(token, drive_id, file_id)


def download_file(url, dest, progress_cb=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": REFERER})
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


# ---------- 配置持久化 ----------

def load_config(path):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_config(path, cfg):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def safe_name(name):
    return re.sub(r'[\\/:*?"<>|]', "_", name or "unnamed")
