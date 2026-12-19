---
name: toy-publish
description: 为 Bilibili Toy 、抖音小站（DouBridge）和小红书小工具（redminitool）准备互动作品工程、核验封面与游戏包、上传预览、查重和记录回执。用于上传或更新 Toy、抖音小站 Canvas 作品和小红书离线 H5 包。视频稿件走单独的视频流程。
---

# 上传互动作品

借鉴 [麦田发布流程](https://github.com/CzzzzzzJ/mdldm-maitian) 的一作一工程、素材校验、查重、填好待确认和回填。麦田的视频上传表单不接收互动作品。各平台默认使用官方 CLI 上传。浏览器用于授权、模拟器、补填话题和平台要求用户完成的投稿确认。上传、提交审核、公开发布是三个不同结果。

## 准备

确定本次授权的平台、作品、账号和动作。只要求制作或打包时仅本地校验。合集、每个独立游戏各建一份 publish.json，路径相对于该文件。用真实作品标题和对应封面，没选的平台可省略。已有作品填平台返回的 id（抖音用 task id），更新目标不明确时先查后台，不能当成新建。

```json
{
  "bilibili": {"title":"玩点啥","slug":"playpocket","category":"COLLECTION","zip":"bilibili/main.zip","cover":"cover.jpg","icon":"icon.png"},
  "xiaohongshu": {"title":"玩点啥","zip":"xiaohongshu/app.zip","version":"1.0.0"},
  "douyin": {"title":"玩点啥","zip":"douyin/main.zip","cover":"vertical.jpg","topics":["小游戏合集","像素钓鱼","休闲小游戏"]}
}
```

1. 使用 Python 3 和 Pillow。脚本先从 PATH 查找官方 CLI，再校验同级 toy-publish-tools 里的固定版本。Windows 手动检查时可用该目录下 toy.exe 和 douyin-interact-bridge-cli.exe 的绝对路径。运行 `python <技能目录>/scripts/upload.py <publish.json> bilibili` 或将末尾换为 `douyin`。默认只读。B 站和抖音校验采用 50,000,000 字节的保守总预算，解压不超过 256 MiB，最多一万条。禁止混入多作品总包、凭证和工作目录。
2. B 站入口为根目录 index.html，相对路径。用 320×320、390×422 和全屏检查首页和返回。封面 4:3，图标 1:1。运行 `toy whoami --json` 和 `toy mylist --json`，核对账号、slug、历史 ID。以 [官方 Toy 工具](https://github.com/bilibili/toy) 的 `toy create --help-json` 或 `toy update --help-json` 为准。绘画类如需水印应按工具要求走人工配置。
3. 抖音小站使用 [官方 CLI](https://creator.douyin.com/doubridge/sdk?tab=cli)。检查 `douyin-interact-bridge-cli auth status --json` 和 `douyin-interact-bridge-cli list --json`。未登录时用 `login --no-open --json`，由用户在官方页面完成扫码和授权，随后 `auth wait --json`。上传要求竖版 9:16 封面及包含 game.js 的最终包。Canvas 工程先执行 `check <目录> --json`、`pack <目录> --out <包.zip> --json`，用 `preview --help` 指引模拟器验证 Feed、进入详情、返回与详情冷启动。单纯 H5 预览不等同于小站验收。
4. 登录只在平台页面完成。不要读取或复制浏览器 Cookie、用户数据目录、令牌。回执可能含私有预览链接，不放入公开仓库。

## 小红书小工具

* 阅读 [README 的小红书流程](README.md#小红书小工具)。使用 `python <技能目录>/scripts/upload.py <publish.json> xhs` 检查离线 H5。包体不超过 10 MiB，解压不超过 30 MiB，最多 2000 条目。检查入口、静态首屏、无外链、版本兼容与权限降级。对照[官方开发者文档](https://miniapp-sandbox.xiaohongshu.com/minitool/guide)验证模拟器和目标手机。不要直接改名复用其他平台包。
* 用 `--cli-check` 做离线预检。CLI 需支持管理功能。检查身份和目标版本，用户授权后才使用 `--upload`。仅预览用 `--upload --preview`，返回私有预览链接。上传文件不会创建工具。
* 取得提审授权后，按平台配置核实类目、简介、封面、图标、版本、权限及新建或更新目标。先 `--cli-check --submit` 再 `--upload --submit`。不要猜测权限编码，勿为未授权的题库投稿。保留原许可和署名。提审后查状态，不能当作已经上线。
* 未开放管理能力、登录目录异常、无法确认账号或授权时只做本地校验，报告具体原因。切勿复制凭据。小红书文件、预览和审核阶段各自保存回执，已完成阶段可复用。

## 抖音话题

每次抖音投稿都要为每个作品准备相关话题，写在 publish.json 的 douyin.topics 中。通常选三个，涵盖玩法、主题或系列，避免无关热词和重复标签。上传前查看本机 upload --help 和 publish --help 是否提供话题参数。1.2.0 没有这个参数，上传仍走官方 CLI，不把 #话题 拼进作品名。

取得待确认的发布页后，若已有发布授权且可操作网页，核对作品和版本，用页面上的「添加话题」逐个选择并核实选中标签，保留用户已有的话题。若只能由用户操作，第一时间把发布链接和可复制的话题一起发给用户，在用户点击投稿之前提醒。不要只发裸链接。区分「已备好话题」「页面已选中」和「已投稿」。页面无此能力时说明限制。已投稿的作品不擅自重传、撤回或修改。

## 上传、核实与停止条件

仅当用户已授权指定作品的上传且账号、文件一致时，在本地校验命令末尾加 `--upload`。一个平台一次。脚本默认不带审核确认参数，B 站默认仅创建预览，抖音仅上传待处理版本。明确要求直接发布时，B 站可在上传命令加 --submit --visibility public 一次提审，避免先传一次重复创建。抖音上传后用 publish --task <id> --version <版本> --no-open --json 取得官方确认链接，交给用户本人核对投稿。它在用户目录 .toy-publish/receipts 保存以平台和包摘要区分的记录。不要复用旧作品 ID 给新游戏。

* B 站把 preview_url 交给用户检查。用户明确授权直接发布时可按上述命令直接提交审核。不要自行填写原创声明、可见性或协议。
* 抖音用 `douyin-interact-bridge-cli status --task <id> --json` 复核版本和处理状态。需要投稿时由用户在官方发布页完成最终确认。
* 断网、超时、未知回执或 pending 先查作品管理和本地记录。确认远端无该版本且用户仍授权后，归档旧回执再重试。成功要记录平台账号、作品 ID、版本、审核状态、最终链接，逐项报告已验证的阶段。

## CLI 不可用时

优先修复 CLI，并保留回执。只在用户明确要求网页操作时，使用浏览器打开 [B 站 Toy 发布管理](https://www.bilibili.com/toy/publish) 或 [抖音小站](https://creator.douyin.com/doubridge/)。按可见的作品管理列表比对标题和 ID，进入匹配的编辑页或明确的新建页。只在已授权上传时选择单个 ZIP，等待解析完成，再按标签分别选封面和图标、填写标题和简介。逐项回读上传文件名、缩略图、账号、可见性及平台校验信息。无法区分按钮是保存或投稿时停在该页，保留预览，不盲点。若当前浏览器无法选择本机文件，使用官方 CLI 或让用户完成文件选择，切勿改用视频投稿页。
