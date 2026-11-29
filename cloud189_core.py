# -*- coding: utf-8 -*-
"""天翼云盘分享下载 —— 纯标准库。匿名列目录；下载走登录转存（SHARE_SAVE）→ 自有直链 → 删临时夹。
参考 cloudpan189-api（tickstep）等公开接口逻辑。登录态为浏览器 Cookie。
"""
import json
import random
import re
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
_CTX = ssl.create_default_context()
BASE = "https://cloud.189.cn"
TEMP_PREFIX = "NetDL_"


class Cloud189Error(Exception):
    pass


def parse_share_url(url):
    """返回 (shareCode, 访问码)。"""
    url = (url or "").strip()
    m = re.search(r"/t/([A-Za-z0-9]+)", url) or \
        re.search(r"[?&]code=([A-Za-z0-9]+)", url)
    code = m.group(1) if m else ""
    pwd = ""
    mp = re.search(r"(?:访问码|提取码|密码)[=:：\s]*([A-Za-z0-9]{2,8})", url)
    if mp:
        pwd = mp.group(1)
    return code, pwd


def _req(path, query=None, form=None, cookie="", referer=BASE + "/"):
    url = path if path.startswith("http") else BASE + path
    if query:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(query)
    h = {"User-Agent": UA, "Accept": "application/json;charset=UTF-8",
         "Referer": referer}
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
        raise Cloud189Error("网络错误: %s" % e)
    try:
        return json.loads(txt)
    except Exception:
        raise Cloud189Error("响应非 JSON: " + txt[:100])


def share_info(code, cookie=""):
    j = _req("/api/open/share/getShareInfoByCodeV2.action",
             {"shareCode": code, "noCache": str(random.random())}, cookie=cookie)
    msg = str(j.get("res_message", ""))
    if "sessionKey=null" in msg or "shareUserRightcheck" in msg:
        raise Cloud189Error("需要登录后才能查看该分享")
    if j.get("res_code") not in (0, None) and not j.get("shareId"):
        raise Cloud189Error(msg or "分享不存在或已失效")
    return j


def check_access_code(code, pwd, cookie=""):
    try:
        _req("/api/open/share/checkAccessCode.action",
             {"shareCode": code, "accessCode": pwd}, cookie=cookie)
    except Cloud189Error:
        pass  # 部分环境 400，可容错


def list_dir(info, fid, pwd="", is_folder=True, cookie=""):
    j = _req("/api/open/share/listShareDir.action", {
        "pageNum": "1", "pageSize": "1000", "fileId": str(fid),
        "shareDirFileId": str(fid), "isFolder": "true" if is_folder else "false",
        "shareId": str(info.get("shareId", "")),
        "shareMode": str(info.get("shareMode", 1)),
        "accessCode": pwd, "iconOption": "5",
        "orderBy": "lastOpTime", "descending": "true",
    }, cookie=cookie)
    msg = str(j.get("errorMsg", "")) + str(j.get("res_message", ""))
    if j.get("errorCode") in ("InvalidSessionKey", "UserNotLogin") or \
            "sessionKey=null" in msg or "shareUserRightcheck" in msg:
        raise Cloud189Error("需要登录后才能查看该分享")
    ao = j.get("fileListAO") or {}
    return ao.get("fileList") or [], ao.get("folderList") or []


def walk_share(share_url, pwd="", max_depth=10, cookie=""):
    code, mpwd = parse_share_url(share_url)
    pwd = pwd or mpwd
    if not code:
        raise Cloud189Error("天翼链接无法识别")
    info = share_info(code, cookie=cookie)
    if pwd:
        check_access_code(code, pwd, cookie=cookie)
    items = []
    root_fid = info.get("fileId")
    is_folder = info.get("isFolder")

    def rec(fid, folder, depth):
        if depth > max_depth:
            return
        files, folders = list_dir(info, fid, pwd, folder, cookie=cookie)
        for f in files:
            items.append({"name": f.get("name", ""), "size": f.get("size", 0),
                          "kind": "file", "file_id": str(f.get("id", "")),
                          "md5": f.get("md5", "")})
        for d in folders:
            items.append({"name": d.get("name", ""), "size": 0, "kind": "dir",
                          "file_id": str(d.get("id", ""))})
            rec(d.get("id"), True, depth + 1)

    if is_folder:
        rec(root_fid, True, 0)
    else:
        items.append({"name": info.get("fileName", ""), "size": info.get("fileSize", 0),
                      "kind": "file", "file_id": str(root_fid), "md5": ""})
    return items, info


def check_login(cookie):
    if not cookie:
        return False
    try:
        j = _req("/api/portal/getUserBriefInfo.action", cookie=cookie)
        return bool(j.get("sessionKey") or j.get("userAccount") or j.get("nickname"))
    except Cloud189Error:
        return False


def mkdir(cookie, name, parent="-11"):
    j = _req("/api/open/file/createFolder.action",
             form={"parentFolderId": parent, "folderName": name}, cookie=cookie)
    fid = j.get("id") or (j.get("data") or {}).get("id")
    if not fid:
        raise Cloud189Error(j.get("errorMsg") or j.get("res_message") or "建临时夹失败")
    return str(fid)


def save_share(cookie, info, targets, target_folder):
    """SHARE_SAVE 批量转存，轮询任务完成。"""
    task_infos = [{"fileId": t["file_id"], "fileName": t["name"],
                   "isFolder": 0} for t in targets]
    j = _req("/api/open/batch/createBatchTask.action", form={
        "type": "SHARE_SAVE",
        "taskInfos": json.dumps(task_infos, ensure_ascii=False),
        "targetFolderId": target_folder,
        "shareId": str(info.get("shareId", "")),
    }, cookie=cookie)
    tid = j.get("taskId")
    if not tid:
        raise Cloud189Error(j.get("errorMsg") or j.get("res_message") or "转存任务创建失败")
    for _ in range(60):
        time.sleep(1.5)
        s = _req("/api/open/batch/checkBatchTask.action",
                 {"type": "SHARE_SAVE", "taskId": str(tid)}, cookie=cookie)
        st = s.get("taskStatus")
        if st == 4:
            return s
        if st == 2:  # 冲突：覆盖
            _req("/api/open/batch/manageBatchTask.action", form={
                "taskId": str(tid), "type": "SHARE_SAVE", "dealWay": "1"}, cookie=cookie)
        if st in (3, 5):
            raise Cloud189Error("转存失败：%s" % s.get("errorInfo", ""))
    raise Cloud189Error("转存超时")


def list_own(cookie, folder):
    j = _req("/api/portal/listFiles.action",
             {"pageSize": "1000", "pageNum": "1", "fileId": folder,
              "mediaType": "0", "orderBy": "1", "descending": "true"}, cookie=cookie)
    return (j.get("fileListAO") or {}).get("fileList") or j.get("data") or []


def get_download_url(cookie, file_id):
    j = _req("/api/portal/getFileInfo.action", {"fileId": str(file_id)}, cookie=cookie)
    u = j.get("downloadUrl") or (j.get("data") or {}).get("downloadUrl")
    if not u:
        raise Cloud189Error("未取得直链")
    return u


def delete_files(cookie, file_ids):
    infos = [{"fileId": str(f), "fileName": ""} for f in file_ids]
    j = _req("/api/open/batch/createBatchTask.action", form={
        "type": "DELETE", "taskInfos": json.dumps(infos, ensure_ascii=False),
    }, cookie=cookie)
    tid = j.get("taskId")
    if tid:
        for _ in range(20):
            time.sleep(1.0)
            s = _req("/api/open/batch/checkBatchTask.action",
                     {"type": "DELETE", "taskId": str(tid)}, cookie=cookie)
            if s.get("taskStatus") in (3, 4, 5):
                break


def download_file(url, dest, progress_cb=None, cookie=""):
    h = {"User-Agent": UA, "Referer": BASE + "/"}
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