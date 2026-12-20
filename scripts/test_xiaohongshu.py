import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from PIL import Image
import upload
import xiaohongshu as xhs


class MiniToolTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.cfg = dict(title="每日练习", zip="app.zip", version="1.0.0",
                        icon="icon.png", cover="poster.jpg", categories=["tools"],
                        slogan="复习知识点", authorizations=["storage"])
        for name in ["icon.png", "poster.jpg"]:
            Image.new("RGB", (90, 90)).save(self.root / name)
        self.pack()
        self.writes = []
        self.calls = []

    def pack(self, html='<script src="./main.js"></script>', extra=None):
        with zipfile.ZipFile(self.root / "app.zip", "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("index.html", '<meta name="viewport" content="width=device-width">' + html)
            z.writestr("main.js", "console.log('OK')")
            for key, val in (extra or {}).items():
                z.writestr(key, val)

    def prepare(self, **kwargs):
        return upload.prepare(self.cfg, "xiaohongshu", self.root, **kwargs)

    def test_offline_and_alias(self):
        plan = self.root / "publish.json"
        plan.write_text(json.dumps({"xiaohongshu": self.cfg}), encoding="utf8")
        for alias in ["xhs", "xiaohongshu"]:
            result = subprocess.run([sys.executable, "-X", "utf8", upload.__file__,
                                     plan, alias], capture_output=True, encoding="utf8")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("仅本地校验", result.stdout)
        with patch("upload.cli") as cli:
            self.prepare()
            cli.assert_not_called()

    def test_invalid_references(self):
        for text in ['<script>alert(1)</script>', '<script src="missing.js"></script>',
                     '<script src="MAIN.js"></script>', '<img src="/logo.jpg">',
                     '<script src="https://example.org/a.js"></script>', '<b onclick="x()">',
                     '<base href="/">', '<style>p{background:url(//example.com/bg)}</style>']:
            self.pack(text)
            with self.subTest(html=text), self.assertRaises(ValueError):
                self.prepare()
        for name in ["other.html", "main.map", "x.wasm", "favicon.ico", ".env"]:
            self.pack(extra={name: "body"})
            with self.subTest(name=name), self.assertRaises(ValueError):
                self.prepare()
        self.pack(extra={"assets/theme.css": "p{background:url('../logo.png')}", "logo.png": "a"})
        self.prepare()

    def test_limits(self):
        for key in ["MAX_ZIP", "MAX_ENTRIES", "MAX_UNPACKED"]:
            with self.subTest(key=key), patch.object(xhs, key, 1), self.assertRaises(ValueError):
                self.prepare()

    def test_block_writes(self):
        for kw in [dict(upload=True, cli_check=True), dict(preview=True), dict(submit=True),
                   dict(upload=True, preview=True, submit=True), dict(upload=True, visibility="public")]:
            with self.assertRaises(ValueError):
                self.prepare(**kw)
        for key, bad in [("categories", []), ("version", "1"), ("id", ""), ("appId", "xyz"),
                         ("authorizations", ["a", "a"]), ("advancedAbilities", ["ai_chat"])]:
            with patch.dict(self.cfg, {key: bad}), self.assertRaises(ValueError):
                self.prepare(upload=True, submit=True)

    def stub(self, args, base):
        self.calls.append(args)
        cmd = args[1]
        if "--yes" in args:
            self.writes.append(cmd)
        if cmd == "whoami":
            val = {"creatorId": "test"}
        elif cmd == "config":
            val = {"categories": [{"code": "tools"}], "authorizations": [{"code": "storage"}]}
        elif cmd == "status":
            val = {"appId": "known", "version": "0.9.9"}
        else:
            f = Path(args[args.index("--file") + 1])
            if cmd == "upload":
                summary = dict(md5="0" * 32, sha256=upload.digest(f))
                val = (dict(dryRun=True, file=summary) if "--dry-run" in args else
                       dict(fileId="uploaded-" + f.name, **summary))
            else:
                data = json.loads(f.read_text("utf8"))
                self.assertNotIn("source", data)
                if "--dry-run" in args:
                    val = {"dryRun": True}
                else:
                    self.assertEqual(data["pkgFileId"], "uploaded-app.zip")
                    if cmd == "preview":
                        self.assertNotIn("appId", data)
                        val = {"previewUrl": "https://example.test/preview"}
                    else:
                        self.assertEqual(data["appId"], "known")
                        self.assertEqual(data["coverFileId"], "uploaded-poster.jpg")
                        val = {"appId": "known"}
        return {"ok": True, "data": val}

    def test_official_dry_run(self):
        with patch("xiaohongshu.executable", return_value=["red"]), patch("upload.cli", self.stub):
            self.prepare(cli_check=True, submit=True)
        self.assertEqual(len(self.calls), 4)
        self.assertTrue(all("--dry-run" in args and "--yes" not in args for args in self.calls))

    def test_resume_and_duplicate_protection(self):
        self.cfg["id"] = "known"
        with patch("xiaohongshu.executable", return_value=["red"]), patch("upload.cli", self.stub), \
                patch("upload.Path.home", return_value=self.root):
            self.prepare(upload=True)
            self.prepare(upload=True, preview=True)
            self.prepare(upload=True, submit=True)
            self.prepare(upload=True, submit=True)
            self.assertEqual(self.writes, ["upload", "upload", "preview", "upload", "submit"])
            for key, invalid in [("creatorId", "other"), ("id", "another"), ("categories", ["no"])]:
                with patch.dict(self.cfg, {key: invalid}), self.assertRaises((RuntimeError, ValueError)):
                    self.prepare(upload=True, submit=True)
            self.assertEqual(len(self.writes), 5)

    def test_interrupted_receipt(self):
        def interrupted():
            raise TimeoutError()
        with patch("upload.Path.home", return_value=self.root):
            with self.assertRaises(TimeoutError):
                xhs.once(["test"], "pkg", "abc", interrupted)
            with self.assertRaisesRegex(RuntimeError, "未确认"):
                xhs.once(["test"], "pkg", "abc", interrupted)

    def test_duplicate_on_next_page_before_upload(self):
        self.cfg.pop("id", None)

        def paged(args, base):
            if args[1] != "list":
                return self.stub(args, base)
            page = int(args[args.index("--page-num") + 1])
            name = "其他" if page == 1 else self.cfg["title"]
            return {"ok": True, "data": {"total": 2, "apps": [
                {"appId": str(page), "appName": name}]}}

        with patch("xiaohongshu.executable", return_value=["red"]), patch("upload.cli", paged):
            with self.assertRaisesRegex(ValueError, "已有同名"):
                self.prepare(upload=True, submit=True)
        self.assertFalse(self.writes)

    def test_version_order(self):
        status = {"appId": "known", "version": "1.9.5"}
        for version in ["1.9.5", "1.8.20"]:
            with self.assertRaises(ValueError):
                xhs.check_target(dict(appId="known", version=version), lambda *a: status)
        xhs.check_target(dict(appId="known", version="1.10.0"), lambda *a: status)

    def test_wsl_file_arguments(self):
        command = ["wsl.exe", "-d", "dev", "--exec", "/opt/red"]
        for path in [self.root / "测试 空格.zip", self.root / "request.json"]:
            with patch("xiaohongshu.subprocess.check_output", return_value=b"/mnt/c/file name\n") as call:
                argv = xhs.arguments(command, ["upload", "--file", str(path), "--dry-run"])
            self.assertEqual(call.call_args.args[0][-1], str(path.resolve()))
            self.assertEqual(argv[argv.index("--file") + 1], "/mnt/c/file name")
            self.assertEqual(argv[-1], "--json")
            self.assertNotIn("--yes", argv)

    def test_status_omits_private_fields(self):
        from xhs import summary
        self.assertEqual(summary(dict(statusText="审核中", private="x", appId="a")),
                         dict(statusText="审核中", appId="a"))

    def test_receipt_lock_does_not_repeat_submission(self):
        sender = unittest.mock.Mock(return_value={"appId": "test"})
        replace = Path.replace
        attempts = []

        def locked(tmp, target):
            attempts.append(tmp)
            if len(attempts) == 1:
                raise PermissionError()
            return replace(tmp, target)

        with patch("upload.Path.home", return_value=self.root), patch.object(Path, "replace", locked):
            for _ in range(2):
                self.assertEqual(xhs.once(["test"], "submit", "a", sender)["appId"], "test")
        sender.assert_called_once()
        self.assertEqual(len(attempts), 2)
