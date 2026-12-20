"""Xiaohongshu MiniTool offline package checks and redminitool workflow."""

import datetime
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import tempfile
from html.parser import HTMLParser
from pathlib import Path
import receipts as receipt_store
from urllib.parse import unquote, urlsplit

TYPES = {".html", ".js", ".css", ".json", ".png", ".jpg", ".jpeg",
         ".gif", ".webp", ".svg", ".woff", ".woff2"}
MAX_ZIP = 10 * 1024**2
MAX_UNPACKED = 30 * 1024**2
MAX_ENTRIES = 2000


def resource(url, source, files, script=False):
    url = url.strip()
    if not script and url.startswith(("#", "data:image/", "data:font/")):
        return
    parts = urlsplit(url)
    name = unquote(parts.path)
    target = posixpath.normpath(posixpath.join(posixpath.dirname(source), name))
    if (not name or parts.scheme or parts.netloc or name.startswith("/") or
            "\\" in name or target not in files or (script and not target.endswith(".js"))):
        raise ValueError(f"{source} 引用了外部、无效或缺失的包内资源 {url[:100]}")


def styles(text, source, files):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    for match in re.finditer(r"""(?:url\(\s*|@import\s+)(['"]?)(.*?)\1\s*(?:\)|;|$)""", text, re.I):
        resource(match[2], source, files)


class Entry(HTMLParser):
    def __init__(self, files):
        super().__init__()
        self.files = files
        self.in_style = False
        self.viewport = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == "base" or any(key.startswith("on") for key in values):
            raise ValueError("入口不支持 base 或行内事件，请用包内脚本绑定事件")
        if tag == "meta" and (values.get("name") or "").lower() == "viewport":
            self.viewport = bool(values.get("content"))
        if tag == "script":
            if not values.get("src") or values.get("type") == "module":
                raise ValueError("请移除内联脚本和模块脚本，使用包内经典 JS 文件")
        if tag == "style":
            self.in_style = True
        for key in ("src", "href", "poster"):
            if key in values:
                resource(values[key] or "", "index.html", self.files, tag == "script")
        if values.get("style"):
            styles(values["style"], "index.html", self.files)

    def handle_data(self, data):
        if self.in_style:
            styles(data, "index.html", self.files)

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False


def inspect(archive, total):
    if len(archive.infolist()) > MAX_ENTRIES or total > MAX_UNPACKED:
        raise ValueError("小红书解压上限 30 MiB、2000 条目，请分包")
    files = {item.filename for item in archive.infolist() if not item.is_dir()}
    if {f for f in files if f.lower().endswith(".html")} != {"index.html"}:
        raise ValueError("小红书 ZIP 需要根目录唯一的 index.html")
    for name in sorted(files):
        ext = posixpath.splitext(name)[1].lower()
        if ext not in TYPES:
            raise ValueError(f"小红书不支持此文件类型 {name}")
        if ext == ".css":
            styles(archive.read(name).decode("utf-8-sig"), name, files)
    entry = Entry(files)
    entry.feed(archive.read("index.html").decode("utf-8-sig"))
    entry.close()
    if not entry.viewport:
        raise ValueError("请在 index.html 添加 viewport 元信息")


def wsl_command():
    file = Path.home() / ".toy-publish" / "xhs-wsl.json"
    if os.name != "nt" or not file.is_file():
        return None
    cfg = json.loads(file.read_text("utf-8-sig"))
    distro, path = cfg["distro"], cfg["executable"]
    if not re.fullmatch(r"[\w][\w.-]*", distro) or not path.startswith("/"):
        raise ValueError("请核对 xhs-wsl.json 的发行版和 Linux 可执行文件绝对路径")
    return ["wsl.exe", "-d", distro, "--exec", path]


def arguments(command, args):
    args = list(args)
    if command[0] == "wsl.exe":
        if "--file" in args:
            i = args.index("--file") + 1
            args[i] = subprocess.check_output(
                [*command[:-1], "wslpath", "-a", str(Path(args[i]).resolve())],
                stderr=subprocess.PIPE, timeout=30).decode().strip()
        for key in ("env", "source"):
            value = os.getenv("REDMINITOOL_" + key.upper())
            if value:
                args.extend(["--" + key, value])
    return [*command, *args, "--json"]


def request(command, args, cli, root):
    reply = cli(arguments(command, args), root)
    if reply.get("ok") is not True or not isinstance(reply.get("data"), dict):
        raise RuntimeError("小红书 CLI 未确认操作，请核对版本与平台记录")
    return reply["data"]


def apps(invoke):
    page, seen = 1, set()
    while True:
        data = invoke("list", "--page-num", str(page), "--page-size", "100")
        rows = data["apps"]
        for row in rows:
            if not row.get("appId") or row["appId"] in seen:
                raise RuntimeError("小红书列表分页异常，请重新核对作品")
            seen.add(row["appId"])
            yield row
        if len(seen) >= int(data["total"]):
            return
        if not rows:
            raise RuntimeError("小红书作品列表不完整")
        page += 1


def check_target(fields, invoke):
    if "appId" not in fields:
        for row in apps(invoke):
            if row["appName"].strip() == fields["appName"]:
                raise ValueError(f"已有同名小工具 {row['appId']}，更新请核对 id 和版本")
        return
    status = invoke("status", "--app-id", fields["appId"])
    if status.get("appId") != fields["appId"]:
        raise RuntimeError("待更新的小红书作品 ID 不匹配")
    current = status.get("version", "")
    if not re.fullmatch(r"\d+\.\d+\.\d+", current):
        raise RuntimeError("无法核对小红书线上版本")
    if tuple(map(int, fields["version"].split("."))) <= tuple(map(int, current.split("."))):
        raise ValueError(f"小红书当前版本为 {current}，请核对回执，更新须递增版本号")


def executable():
    wsl = wsl_command()
    if wsl:
        return wsl
    # Run npm's JavaScript entry directly on Windows, without a cmd shell.
    name = shutil.which("redminitool")
    if name and Path(name).suffix.lower() not in (".cmd", ".bat"):
        return [name]
    root = (Path(name).parent if name else
            Path(__file__).resolve().parents[2] / "toy-publish-tools" / "redminitool-management")
    entry = root / "node_modules" / "@skillbuilder" / "minitool-cli" / "bin" / "redminitool.js"
    if name and root.name == ".bin":
        entry = root.parent / "@skillbuilder" / "minitool-cli" / "bin" / "redminitool.js"
    node = shutil.which("node")
    if entry.is_file() and node:
        return [node, str(entry)]
    raise ValueError("未找到 redminitool 管理版，请按 README 安装 CLI 和 Node.js")


def codes(conf, key):
    values = conf.get(key, [])
    if (not isinstance(values, list) or
            not all(isinstance(v, str) and v.strip() == v and v for v in values)
            or len(set(values)) != len(values)):
        raise ValueError(f"{key} 必须是不重复的非空编码数组")
    return values


def metadata(conf, action):
    result = {"appName": conf["title"].strip()}
    if "version" in conf or action == "submit":
        version = conf.get("version", "")
        if not isinstance(version, str) or not re.fullmatch(r"(?:0|[1-9]\d*)(?:\.(?:0|[1-9]\d*)){2}", version):
            raise ValueError("小红书版本号请填写 x.y.z")
        result["version"] = version
    if conf.get("appId") is not None:
        raise ValueError("更新作品请在 publish.json 使用 id 字段填写 appId")
    if "id" in conf:
        app = conf["id"]
        if not isinstance(app, str) or not app.strip() or app.startswith("-") or app != app.strip():
            raise ValueError("更新作品需提供有效的小红书 id，新建请移除该字段")
        if action == "submit":
            result["appId"] = app
    if action == "submit":
        slogan = conf.get("slogan", "").strip()
        categories = codes(conf, "categories")
        if not slogan or len(categories) != 1:
            raise ValueError("提审需要 slogan 和一个来自 redminitool config 的类目编码")
        if conf.get("advancedAbilities"):
            raise ValueError("当前小红书管理版不支持提审高级能力")
        result.update(slogan=slogan, categories=categories, authorizations=codes(conf, "authorizations"))
    return result


def once(owner, action, fingerprint, send):
    # Separate upload, preview and review. Completed steps can be reused, but
    # an interrupted request must be reconciled on the platform first.
    key = json.dumps([owner, action, fingerprint], sort_keys=True).encode()
    folder = Path.home() / ".toy-publish" / "receipts"
    folder.mkdir(exist_ok=True, parents=True)
    record = folder / ("xhs-" + hashlib.sha256(key).hexdigest() + ".json")
    stamp = dict(platform="xiaohongshu", action=action, state="pending",
                 time=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                 fingerprint=fingerprint)
    try:
        with record.open("x", encoding="utf8") as stream:
            json.dump(stamp, stream)
    except FileExistsError:
        saved = json.loads(record.read_text("utf8"))
        if saved.get("state") != "returned":
            raise RuntimeError(f"小红书有未确认的 {action} 回执，请先核对平台状态 {record}")
        print("复用已完成回执，未重复请求", record)
        return saved["result"]
    print("回执", record, flush=True)
    result = send()
    stamp.update(state="returned", result=result)
    receipt_store.finish(record, stamp)
    return result


def run(conf, base, package, upload, preview, submit, cli_check, cli):
    action = "submit" if submit else "preview" if preview else "upload"
    fields = metadata(conf, action)
    assets = {"pkg": package}
    for key in ("icon", "cover"):
        if (key == "icon" and preview and conf.get(key)) or submit:
            if not conf.get(key):
                raise ValueError("小红书提审需提供 icon 和 cover")
            path = (base / conf[key]).resolve()
            from PIL import Image
            with Image.open(path) as img:
                if img.format not in ("PNG", "JPEG", "GIF", "WEBP"):
                    raise ValueError(f"{key} 不支持该图片格式")
                img.verify()
            assets[key] = path

    if not upload and not cli_check:
        print("仅本地校验，未上传")
        return

    command = executable()

    def invoke(*args):
        return request(command, args, cli, base)

    def parameters(body, flag):
        with tempfile.TemporaryDirectory(prefix="toy-xhs-") as folder:
            plan = Path(folder) / "request.json"
            plan.write_text(json.dumps(body, ensure_ascii=False), encoding="utf8")
            return invoke(action, "--file", str(plan), flag)

    def args(key):
        return ["upload", "--type", "pkg" if key == "pkg" else "image", "--file", str(assets[key])]

    # Validate every input before any write. Temporary IDs are only used for
    # redminitool's offline schema check and never sent to the platform.
    checks = {}
    for key in assets:
        result = invoke(*args(key), "--dry-run")
        if result.get("dryRun") is not True:
            raise RuntimeError("未收到小红书离线预检结果")
        checks[key] = result["file"]
    if action != "upload":
        dummy = {k + "FileId": "local-" + k for k in assets}
        check = parameters(dict(fields, **dummy, md5=checks["pkg"]["md5"]), "--dry-run")
        if check.get("dryRun") is not True:
            raise RuntimeError("小红书参数预检未确认")
    if not upload:
        print(f"redminitool {action} 预检通过，仅本地校验，未上传")
        return

    account = invoke("whoami").get("creatorId")
    if not account or (conf.get("creatorId") and conf["creatorId"] != account):
        raise RuntimeError("请用 redminitool whoami 核对创作者账号")
    owner = [account, os.getenv("REDMINITOOL_ENV", "prod"), os.getenv("REDMINITOOL_SOURCE", "thirdAgent")]
    if submit:
        config = invoke("config")
        for key in ("categories", "authorizations"):
            if set(fields[key]) - {item["code"] for item in config[key]}:
                raise ValueError(f"请根据 redminitool config 核对 {key}")
        check_target(fields, invoke)

    def send_asset(key):
        result = invoke(*args(key), "--yes")
        if (not result.get("fileId") or result.get("sha256") != checks[key]["sha256"]
                or result.get("md5") != checks[key]["md5"]):
            raise RuntimeError("文件回执不完整或摘要变化，先核对平台记录")
        return {"fileId": result["fileId"], "md5": result["md5"]}

    for key in assets:
        kind = "pkg" if key == "pkg" else "image"
        item = once(owner, kind, checks[key]["sha256"], lambda: send_asset(key))
        fields[key + "FileId"] = item["fileId"]
        if key == "pkg":
            fields["md5"] = item["md5"]
    if action == "upload":
        print("代码包已上传，尚未创建预览或提交审核", fields["pkgFileId"])
        return

    def send_request():
        result = parameters(fields, "--yes")
        key = "previewUrl" if preview else "appId"
        if not result.get(key) or ("appId" in fields and fields["appId"] != result[key]):
            raise RuntimeError("返回结果与预期不符，请先核对平台记录")
        return {key: result[key]}

    fingerprint = hashlib.sha256(json.dumps(fields, sort_keys=True).encode()).hexdigest()
    result = once(owner, action, fingerprint, send_request)
    print("手机预览" if preview else "已提交审核，尚未确认上线", result)
