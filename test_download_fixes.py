# -*- coding: utf-8 -*-
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import aliyun_dl as m
import aliyun_core as ac
import cloud189_core as tc
import git_core as gc


class DownloadFixTests(unittest.TestCase):
    def test_uc_uses_saved_file_ids(self):
        app = m.App.__new__(m.App)
        app.cfg = {"uc_stoken": "token"}
        app.share_url = "https://drive.uc.cn/s/abc?public=1"
        app._fresh_cookie = lambda *args: "cookie"
        app._busy_text = lambda text: None
        app._cancelled = lambda: False
        app._log = lambda text: None
        app._dl_with_speed = mock.Mock()
        targets = [{"file_id": "share-1", "name": "a.bin"}]
        with mock.patch.object(m.ucx, "parse_share_url", return_value=("abc", "")), \
                mock.patch.object(m.ucx, "mkdir", return_value="folder"), \
                mock.patch.object(m.ucx, "save_files", return_value=["own-1"]) as save, \
                mock.patch.object(m.ucx, "get_ut", return_value="ut"), \
                mock.patch.object(m.ucx, "get_download_url", return_value="https://example.invalid/a") as get, \
                mock.patch.object(m.ucx, "delete_fids"):
            self.assertEqual(app._download_uc(targets, "dest"), (1, 0))
        self.assertEqual(get.call_args.args[1], ["own-1"])
        self.assertEqual(save.call_args.args[3], ["share-1"])

    def test_xunlei_missing_mapping_does_not_use_share_id(self):
        app = m.App.__new__(m.App)
        app.cfg = {"xunlei_pct": "token"}
        app.share_url = "https://pan.xunlei.com/s/abc"
        app._xunlei_creds = lambda: ("auth", "captcha", "device")
        app._busy_text = lambda text: None
        app._log = lambda text: None
        targets = [{"file_id": "share-1", "name": "a.bin"}]
        with mock.patch.object(m.xc, "parse_share_url", return_value=("abc", "")), \
                mock.patch.object(m.xc, "mkdir", return_value="folder"), \
                mock.patch.object(m.xc, "restore", return_value={}), \
                mock.patch.object(m.xc, "get_download_url") as get, \
                mock.patch.object(m.xc, "batch_trash"):
            with self.assertRaises(m.xc.XunleiError):
                app._download_xunlei(targets, "dest")
        get.assert_not_called()

    def test_cloud189_share_queries_use_cookie(self):
        with mock.patch.object(tc, "_req", return_value={"shareId": 1}) as request:
            tc.share_info("abc", cookie="session")
        self.assertEqual(request.call_args.kwargs["cookie"], "session")
        with mock.patch.object(tc, "share_info", return_value={"fileId": 1, "isFolder": False, "fileName": "a"}) as info, \
                mock.patch.object(tc, "check_access_code") as access:
            tc.walk_share("https://cloud.189.cn/t/abc", pwd="1234", cookie="session")
        info.assert_called_once_with("abc", cookie="session")
        access.assert_called_once_with("abc", "1234", cookie="session")

    def test_aliyun_purge_only_deletes_temp_folder(self):
        with mock.patch.object(ac, "delete_file") as delete, \
                mock.patch.object(ac, "post_json") as request:
            ac.purge_folder("token", "drive", "folder")
        delete.assert_called_once_with("token", "drive", "folder")
        request.assert_not_called()

    def test_frozen_browser_command_uses_system_browser_without_qt(self):
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(m.sys, "frozen", True, create=True), \
                mock.patch.object(m.sys, "executable", "YunPanXia.exe"):
            self.assertIsNone(m.browser_command(folder))
            os.makedirs(os.path.join(folder, "_internal", "PySide6"))
            self.assertEqual(m.browser_command(folder), ["YunPanXia.exe", "--browser-helper"])
        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(m.sys, "frozen", True, create=True), \
                mock.patch.object(m.sys, "executable", "YunPanXia.exe"):
            os.mkdir(os.path.join(folder, "PySide6"))
            self.assertEqual(m.browser_command(folder), ["YunPanXia.exe", "--browser-helper"])

    def test_gitee_curl_fallback_validates_zip(self):
        def fake_run(command, **kwargs):
            with open(command[command.index("--output") + 1], "wb") as f:
                f.write(b"PK\x03\x04data")
            return mock.Mock(returncode=0)

        with tempfile.TemporaryDirectory() as folder, \
                mock.patch.object(gc.urllib.request, "urlopen", side_effect=OSError("blocked")), \
                mock.patch.object(gc.shutil, "which", return_value="curl"), \
                mock.patch.object(gc.subprocess, "run", side_effect=fake_run) as run:
            dest = os.path.join(folder, "a.zip")
            gc.download_file("https://gitee.com/a/b/archive/master.zip", dest)
            self.assertTrue(os.path.exists(dest))
            self.assertIn("https://gitee.com/a/b/archive/master.zip", run.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
