# toy-publish

一个用官方 CLI 上传 B 站 Toy、抖音小站和小红书小工具的 Codex Skill。可以让 Codex 按 [SKILL.md](SKILL.md) 操作，也可以单独运行 Python 脚本。默认只检查本地文件。

## 安装

在 PowerShell 中运行以下命令。如果已经安装过，请在原目录更新，避免覆盖已有文件。

```powershell
$skill = Join-Path $HOME ".codex/skills/toy-publish"
git clone https://github.com/guohuiyuan/toy-publish.git $skill
python -m pip install -r "$skill/requirements.txt"
```

在新会话里试试「用 $toy-publish 校验当前目录的 publish.json，检查所选平台，只做本地检查」。

本地检查需要 Python 3 和 Pillow。上传时，请安装对应的 [B 站 Toy CLI](https://github.com/bilibili/toy) 或 [抖音小站 CLI](https://creator.douyin.com/doubridge/sdk?tab=cli)，加入 PATH，并通过官方流程登录。小红书 CLI 安装方式见下文。仓库不分发平台工具。

## 校验一件作品

在作品目录里，将 [publish.example.json](publish.example.json) 复制为 `publish.json`，填写自己的文件名和标题。所有相对路径都从配置文件所在目录算起。只投一个平台时可删除其他平台的配置。

| 平台 | ZIP 根目录入口 | 配图 | 作品标识 |
| --- | --- | --- | --- |
| B 站 Toy | `index.html`，使用相对路径 | 4:3 封面、1:1 图标 | 新建时填写独立的 `slug`，更新时填 `id` |
| 抖音小站 | 官方工具转换后的 `game.js` | 9:16 竖版封面 | 新建时省略 `id`，更新时填平台允许更新的任务 ID |
| 小红书小工具 | 离线 H5，唯一的 `index.html` 位于根目录 | 预览可选图标，提审需要图标和封面 | 新建省略 `id`，更新填平台 appId |

```powershell
python "$skill/scripts/upload.py" ./publish.json bilibili
python "$skill/scripts/upload.py" ./publish.json douyin
python "$skill/scripts/upload.py" ./publish.json xiaohongshu
```

B 站和抖音要求单个 ZIP 小于 50,000,000 字节、解压后不超过 256 MiB、条目不超过 10,000 个。它还会检查图片比例、归档路径和入口文件。平台审核规则以官方工具及发布页为准。

## 小红书小工具

`xiaohongshu` 可简写为 `xhs`。只做本地检查需要 `title` 和 `zip`。按[资源规范](https://miniapp-sandbox.xiaohongshu.com/minitool/guide/docs/capability-resource-loading)把脚本、样式和图片放在包内。脚本检查入口、viewport、文件类型、常见静态引用和[体积限制](https://miniapp-sandbox.xiaohongshu.com/minitool/guide/docs/h5-zip)（压缩 10 MiB、解压 30 MiB、2000 个条目）。静态检查无法验证运行时动态加载、客户端兼容性或平台权限。

官方 [redminitool](https://www.npmjs.com/package/@skillbuilder/minitool-cli) 管理版 0.1.13 已验证离线预检。实测 0.2.2 返回 `CAPABILITY_DISABLED` 时只能管理技能和文档。若在 Windows 上初始化账号时报 `fchmod EPERM`，请在 Linux 或 WSL 的 Linux 文件系统里安装 CLI 并执行发布流程。使用 Node.js 22 或以上版本。

```sh
npm install -g @skillbuilder/minitool-cli@0.1.13 --registry=https://registry.npmjs.org/
python scripts/upload.py publish.json xhs --cli-check
python scripts/upload.py publish.json xhs --cli-check --preview
```

### 查询账号与作品

以下命令在技能目录运行。查询无需提供 ZIP。列表自动翻页，按作品显示版本、审核状态及退回原因。

```powershell
python scripts/xhs.py whoami
python scripts/xhs.py list
python scripts/xhs.py status --app-id <作品ID>
python scripts/xhs.py config
```

首次登录或登录失效时运行 `python scripts/xhs.py login`，小红书 App 扫码后输入同一终端显示的授权码。不要向他人发送二维码、授权码或认证响应。

Windows 也可调用已安装在 WSL 内的管理版。用 WSL 内的 `command -v redminitool` 确认绝对路径，并确保非交互执行时可找到 Node。在 Windows 用户目录的 `.toy-publish/xhs-wsl.json` 写入本机配置，例如

```json
{"distro": "Ubuntu", "executable": "/usr/local/bin/redminitool"}
```

该配置仅放在本机，使用本人信任的可执行文件。设置后，管理命令和上传命令都通过同一发行版运行，文件路径由 `wslpath` 转换。移走配置可恢复原生 CLI。无需复制令牌或单独维护发布脚本。

### 预检与提审

提交审核前，脚本查询该账号的作品列表，遇到同名作品会停止新建。更新时先核对原作品 ID 和平台版本，新版本号应高于平台返回的版本。离线预检只校验文件和参数，不查询账号。每册独立发布时请使用独立标题和配置。

学习类工具的示例可使用 `"categories": ["learning_education"]`。需要排行榜公开展示头像和昵称时，核对 `"authorizations": ["apiCloudStore"]`。以当前账号的 `config` 返回值和实际功能为准。若设备缺少榜单接口，应保留本地功能。大量配图可采用无损 WebP 和包内嵌入，提交前验证图片与原图一致。

预检使用 CLI 的 `--dry-run`，不需要登录。实际操作前运行 `redminitool login`、`redminitool whoami --json`、`redminitool list --json` 核对账号和已有作品。可在配置写入 `creatorId` 校验目标账号。按需单独执行下列步骤。

| 命令末尾参数 | 对应操作 |
| --- | --- |
| `--upload` | 只上传代码包，返回文件 ID |
| `--upload --preview` | 上传包和可选图标，生成手机预览链接 |
| `--cli-check --submit` | 本地检查提审材料与参数，不上传 |
| `--upload --submit` | 上传所需文件并提交审核。新建省略 id，更新填写 id 并递增 version |

提审需填写 `icon`、`cover`、`slogan`、`version`（如 `1.0.0`）。用 `redminitool config --json` 查询可用编码，`categories` 数组填写一个类目，`authorizations` 按需填写。示例刻意留空类目，避免误投。使用[排行榜](https://miniapp-sandbox.xiaohongshu.com/minitool/guide/docs/platform-api-leaderboard)时核对内测资格和头像昵称授权。管理版不支持的高级能力会中止提审。

文件、预览和提审分别记录回执，按创作者与环境隔离。相同文件可跨阶段复用。中断时先查平台状态，勿重复请求。提交后用 `redminitool status --app-id <id> --json` 查看结果。小工具上线与发布笔记分开操作。

## 上传与投稿

核对账号、作品 ID 和版本后，在对应命令后加 `--upload`。B 站默认创建预览，抖音上传待处理版本。抖音的 `topics` 用于生成话题清单，投稿前请在发布页核实选中的标签并完成确认。

如果要直接提交 B 站公开审核，首次上传时就使用 `--upload --submit --visibility public`。已有预览请先在作品管理页检查，避免重复创建。

脚本按平台和包摘要将回执写到 `~/.toy-publish/receipts/`。同一个包再次上传会被拦截。如果上传中断，先查平台记录。请勿公开回执、登录信息或私有预览链接。

## 测试

在仓库根目录执行 `python -m unittest discover -s scripts -v`。测试使用临时素材和模拟 CLI，不会实际投稿。

发布流程参考了 [麦田](https://github.com/CzzzzzzJ/mdldm-maitian)。本项目采用 [GNU AGPL v3](LICENSE)。
