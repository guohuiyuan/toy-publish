# toy-publish

一个用官方 CLI 上传 B 站 Toy 和抖音小站互动作品的 Codex Skill。可以让 Codex 按 [SKILL.md](SKILL.md) 操作，也可以单独运行 Python 脚本。默认只检查本地文件。

## 安装

在 PowerShell 中运行以下命令。如果已经安装过，请在原目录更新，避免覆盖已有文件。

```powershell
$skill = Join-Path $HOME ".codex/skills/toy-publish"
git clone https://github.com/guohuiyuan/toy-publish.git $skill
python -m pip install -r "$skill/requirements.txt"
```

在新会话里试试「用 $toy-publish 校验当前目录的 publish.json，检查两个平台，只做本地检查」。

本地检查需要 Python 3 和 Pillow。上传时，请安装对应的 [B 站 Toy CLI](https://github.com/bilibili/toy) 或 [抖音小站 CLI](https://creator.douyin.com/doubridge/sdk?tab=cli)，加入 PATH，并通过官方流程登录。仓库不分发这两个工具。

## 校验一件作品

在作品目录里，将 [publish.example.json](publish.example.json) 复制为 `publish.json`，填写自己的文件名和标题。所有相对路径都从配置文件所在目录算起。只投一个平台时可删除另一段配置。

| 平台 | ZIP 根目录入口 | 配图 | 作品标识 |
| --- | --- | --- | --- |
| B 站 Toy | `index.html`，使用相对路径 | 4:3 封面、1:1 图标 | 新建时填写独立的 `slug`，更新时填 `id` |
| 抖音小站 | 官方工具转换后的 `game.js` | 9:16 竖版封面 | 新建时省略 `id`，更新时填平台允许更新的任务 ID |

```powershell
python "$skill/scripts/upload.py" ./publish.json bilibili
python "$skill/scripts/upload.py" ./publish.json douyin
```

脚本要求单个 ZIP 小于 50,000,000 字节、解压后不超过 256 MiB、条目不超过 10,000 个。它还会检查图片比例、归档路径和入口文件。平台审核规则以官方工具及发布页为准。

## 上传与投稿

核对账号、作品 ID 和版本后，在对应命令后加 `--upload`。B 站默认创建预览，抖音上传待处理版本。抖音的 `topics` 用于生成话题清单，投稿前请在发布页核实选中的标签并完成确认。

如果要直接提交 B 站公开审核，首次上传时就使用 `--upload --submit --visibility public`。已有预览请先在作品管理页检查，避免重复创建。

脚本按平台和包摘要将回执写到 `~/.toy-publish/receipts/`。同一个包再次上传会被拦截。如果上传中断，先查平台记录。请勿公开回执、登录信息或私有预览链接。

## 测试

在仓库根目录执行 `python -m unittest discover -s scripts -v`。测试使用临时素材和模拟 CLI，不会实际投稿。

发布流程参考了 [麦田](https://github.com/CzzzzzzJ/mdldm-maitian)。本项目采用 [GNU AGPL v3](LICENSE)。
