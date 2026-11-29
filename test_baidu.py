# -*- coding: utf-8 -*-
import io
import json
import os
import sys
import tempfile
import tkinter as tk
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import baidu_core as bc
import aliyun_dl as m


class BaiduCoreTests(unittest.TestCase):
    def test_string_isdir_values(self):
        for value in (1, "1", True):
            self.assertTrue(bc._is_dir({"isdir": value}))
        for value in (0, "0", False, None):
            self.assertFalse(bc._is_dir({"isdir": value}))

    def test_share_list_maps_string_isdir(self):
        response = {"errno": 0, "list": [
            {"fs_id": 11, "server_filename": "a.rar", "size": 12, "isdir": "0", "path": "/a.rar"},
            {"fs_id": 12, "server_filename": "dir", "size": 0, "isdir": "1", "path": "/dir"},
        ]}
        with mock.patch.object(bc, "_req", return_value=response):
            items = bc.list_share_dir("abc", "1", "2")
        self.assertEqual([f["is_dir"] for f in items], [False, True])

    def test_walk_share_does_not_recurse_into_file(self):
        session = mock.Mock()
        session.cookie_str.return_value = "BDCLND=key"
        session.open.return_value = '"shareid":"123","share_uk":"7890","uk":"7890"'
        response = {"errno": 0, "list": [
            {"fs_id": 11, "server_filename": "a.rar", "size": 12, "isdir": "0", "path": "/a.rar"},
        ]}
        with mock.patch.object(bc, "new_session", return_value=session), \
                mock.patch.object(bc, "verify_pwd", return_value=("key", session)), \
                mock.patch.object(bc, "_req", return_value=response) as request:
            items, info = bc.walk_share("https://pan.baidu.com/s/1abcdefghijklmnopqrst?pwd=1111", cookie="BDUSS=x")
        self.assertEqual(items[0]["kind"], "file")
        self.assertTrue(info["self"])
        self.assertEqual(request.call_count, 1)

    def test_walk_own_does_not_recurse_into_file(self):
        response = [{"fs_id": 11, "server_filename": "a.rar", "isdir": "0", "path": "/a.rar"}]
        with mock.patch.object(bc, "list_own", return_value=response) as listing:
            files = bc.walk_own("BDUSS=x", "/")
        self.assertEqual(len(files), 1)
        self.assertEqual(listing.call_count, 1)

    def test_get_dlink_uses_singular_parameter(self):
        response = {"errno": 0, "info": [{"fs_id": 11, "dlink": "https://example.invalid/a"}]}
        with mock.patch.object(bc, "_req", return_value=response) as request:
            link = bc.get_dlink("BDUSS=x", {"fs_id": 11})
        self.assertEqual(link, "https://example.invalid/a")
        self.assertIn("dlink=1", request.call_args.args[0])
        self.assertNotIn("dlinks=1", request.call_args.args[0])

    def test_download_sends_cookie_and_referer(self):
        class Response(io.BytesIO):
            headers = {"Content-Length": "5"}

        response = Response(b"hello")
        response.__enter__ = lambda self: self
        response.__exit__ = lambda self, *args: None
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(bc.urllib.request, "urlopen", return_value=response) as opened:
            dest = os.path.join(folder, "a.bin")
            bc.download_file("https://example.invalid/a", dest, cookie="BDUSS=x")
            request = opened.call_args.args[0]
            with open(dest, "rb") as f:
                self.assertEqual(f.read(), b"hello")
        self.assertEqual(request.get_header("Cookie"), "BDUSS=x")
        self.assertEqual(request.get_header("Referer"), bc.BASE + "/")

    def test_ui_selects_baidu_file(self):
        root = tk.Tk()
        try:
            app = m.App.__new__(m.App)
            app.tree = m.ttk.Treeview(root, columns=("check", "name", "size"), show="headings")
            app.checked = set()
            app._update_download_btn = lambda: None
            app._fill_tree([{"vendor": "baidu", "kind": "file", "name": "a.rar",
                             "size": 12, "file_id": "11"}])
            self.assertEqual(app.checked, {0})
            self.assertEqual(app.tree.set("0", "check"), "☑")
            app._toggle(0)
            self.assertEqual(app.checked, set())
            app._toggle(0)
            self.assertEqual(app.checked, {0})
        finally:
            root.destroy()

    def test_self_share_download_skips_transfer(self):
        app = m.App.__new__(m.App)
        app.cfg = {"baidu_share_info": {"self": True}, "download_threads": 4}
        app._fresh_cookie = lambda *args: "BDUSS=x"
        app._busy_text = lambda text: None
        app._parallel_download = mock.Mock(return_value=(1, 0))
        targets = [{"file_id": "11", "name": "a.rar"}]
        with mock.patch.object(bc, "mkdir") as mkdir, \
                mock.patch.object(bc, "transfer") as transfer, \
                mock.patch.object(bc, "walk_own") as walk_own, \
                mock.patch.object(bc, "delete_own") as delete_own:
            result = app._download_baidu(targets, "dest")
        self.assertEqual(result, (1, 0))
        mkdir.assert_not_called()
        transfer.assert_not_called()
        walk_own.assert_not_called()
        delete_own.assert_not_called()
        self.assertEqual(app._parallel_download.call_args.args[0][0]["fs_id"], "11")


if __name__ == "__main__":
    unittest.main()
