"""Read MiniTool status or start the official interactive QR login."""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import upload
import xiaohongshu as xhs


def summary(item):
    return {key: item[key] for key in
            ("appId", "appName", "version", "statusText", "rejectReason")
            if key in item}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["whoami", "list", "status", "config", "login"])
    parser.add_argument("--app-id")
    args = parser.parse_args()
    if bool(args.app_id) != (args.action == "status") or (args.app_id or "").startswith("-"):
        parser.error("仅 status 需要 --app-id")
    command = xhs.executable()
    if args.action == "login":
        # The CLI prints a temporary QR and terminal user code. Never dump auth JSON.
        return subprocess.call(xhs.arguments(command, ["login"])[:-1])

    def invoke(*parts):
        return xhs.request(command, parts, upload.cli, Path.cwd())

    if args.action == "list":
        data = [summary(row) for row in xhs.apps(invoke)]
    elif args.action == "status":
        data = summary(invoke("status", "--app-id", args.app_id))
        if data.get("appId") != args.app_id:
            raise RuntimeError("返回的小工具 ID 不匹配")
    elif args.action == "config":
        config = invoke("config")
        data = {key: config[key] for key in ("categories", "authorizations")}
    else:
        account = invoke("whoami")
        data = {key: account.get(key) for key in ("creatorId", "displayName")}
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit("小红书管理命令失败 · " + str(error))
