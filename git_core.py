# -*- coding: utf-8 -*-
"""GitHub / Gitee 仓库下载 —— 完整源码 zip 或最新 Release 附件。
GitHub 大陆加速：直连短超时 → 失败自动切镜像（prefix 型代理）。
"""
import json
import os
import re
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36")
_CTX = ssl.create_default_context()
# 实测可用的 prefix 镜像（2026-11）；可在 config 里覆盖
MIRRORS = ["https://cdn.gh-proxy.org/"]


class GitError(Exception):
    pass


def parse_repo(url):
    """返回 (site, owner, repo)。"""
    m = re.search(r"(github|gitee)\.com/([\w.-]+)/([\w.-]+)", url or "")
    if not m:
        return ("", "", "")
    site, owner, repo = m.groups()
    repo = re.sub(r"\.git$", "", repo)
    return (site, owner, repo)


def _get(url, timeout=12, binary=False):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout, context=_CTX) as r:
        data = r.read()
        return data if binary else data.decode("utf-8", "ignore")


def _api_json(url):
    try:
        return json.loads(_get(url))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise GitError("API %s: %s" % (e.code, url[:80]))
    except Exception as e:
        raise GitError("网络错误: %s" % e)


def repo_info(site, owner, repo):
    if site == "github":
        j = _api_json("https://api.github.com/repos/%s/%s" % (owner, repo))
    else:
        j = _api_json("https://gitee.com/api/v5/repos/%s/%s" % (owner, repo))
    if not j:
        raise GitError("仓库不存在或已删除")
    return j.get("default_branch") or "master"


def latest_release(site, owner, repo):
    if site == "github":
        j = _api_json("https://api.github.com/repos/%s/%s/releases/latest" % (owner, repo))
    else:
        j = _api_json("https://gitee.com/api/v5/repos/%s/%s/releases/latest" % (owner, repo))
    return j  # None = 无 release


def walk_share(url, mode="all"):
    """列出可下载项：源码包 + 最新 release 附件。
    mode: all=源码+附件；source=仅源码；release=仅附件。
    返回 [{name,size,kind,url,tag}]。
    """
    site, owner, repo = parse_repo(url)
    if not site:
        raise GitError("仓库链接无法识别")
    items = []
    branch = None
    if mode in ("all", "source"):
        try:
            branch = repo_info(site, owner, repo)
        except GitError:
            branch = "master"
        if site == "github":
            zurl = "https://codeload.github.com/%s/%s/zip/refs/heads/%s" % (owner, repo, branch)
        else:
            zurl = "https://gitee.com/%s/%s/repository/archive/%s.zip" % (owner, repo, branch)
        items.append({"name": "%s-%s-源码.zip" % (repo, branch), "size": 0,
                      "kind": "file", "url": zurl, "tag": "source"})
    if mode in ("all", "release"):
        rel = None
        try:
            rel = latest_release(site, owner, repo)
        except GitError:
            rel = None
        if rel:
            tag = rel.get("tag_name", "")
            for a in rel.get("assets", []):
                u = a.get("browser_download_url", "")
                if not u:
                    continue
                items.append({"name": a.get("name") or u.rsplit("/", 1)[-1],
                              "size": a.get("size", 0), "kind": "file",
                              "url": u, "tag": tag})
    if not items:
        raise GitError("该仓库没有可下载内容（无源码分支或 Release）")
    return items


def _candidates(url, mirrors=None):
    """GitHub 下载候选：直连 + 各镜像。Gitee 直连。"""
    if "gitee.com" in url:
        return [url]
    out = [url]
    for m in (mirrors if mirrors is not None else MIRRORS):
        out.append(m.rstrip("/") + "/" + url)
    return out


def download_file(url, dest, progress_cb=None, mirrors=None):
    """依次尝试直连与镜像；校验非 HTML 错误页。"""
    last = None
    for u in _candidates(url, mirrors):
        try:
            req = urllib.request.Request(u, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=15, context=_CTX) as r:
                ctype = (r.headers.get("Content-Type") or "").lower()
                total = int(r.headers.get("Content-Length") or 0)
                first = r.read(1024 * 64)
                if "text/html" in ctype and (b"<!DOCTYPE" in first[:200] or b"<html" in first[:200]):
                    raise GitError("镜像返回错误页")
                done = len(first)
                with open(dest, "wb") as f:
                    f.write(first)
                    while True:
                        chunk = r.read(1024 * 256)
                        if not chunk:
                            break
                        f.write(chunk)
                        done += len(chunk)
                        if progress_cb:
                            progress_cb(done, total)
            return dest
        except Exception as e:
            last = e
            continue
    if "gitee.com" in url:
        curl = shutil.which("curl") or shutil.which("curl.exe")
        if curl:
            try:
                kwargs = {"creationflags": 0x08000000} if os.name == "nt" else {}
                subprocess.run(
                    [curl, "--fail", "--location", "--silent", "--show-error",
                     "--retry", "2", "--max-time", "300", "--output", dest, url],
                    check=True, capture_output=True, timeout=320, **kwargs)
                with open(dest, "rb") as f:
                    if f.read(4) != b"PK\x03\x04":
                        raise GitError("Gitee 返回的不是 ZIP 文件")
                if progress_cb:
                    size = os.path.getsize(dest)
                    progress_cb(size, size)
                return dest
            except Exception as e:
                last = e
    raise GitError("下载失败（直连与镜像均不可用）：%s" % last)