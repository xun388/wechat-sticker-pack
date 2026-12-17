# 微信表情包流水线 Skill

一套把 AI 生成的表情图整理成**可直接投稿微信表情开放平台**的素材包的工具，封装成 Agent Skill，也可以纯手工当脚本用。

它解决的问题不是「画得好不好看」，而是这条链上最容易崩的三件事：**角色一致性、平台硬规格、审核红线**。

![示例：一套 8 张的小橘猫表情](docs/preview.png)

*上图是仓库自带的示例角色（小橘猫），由本项目的提示词方法生成并跑完全流程，不是成品表情包。*

## 它能产出什么

| 素材 | 规格 |
|---|---|
| 表情本体 | 240×240 透明底 PNG，8～24 张，单张 ≤500KB |
| 聊天页图标 | 50×50 PNG 透明底，≤100KB |
| 表情封面 | 240×240 PNG 透明底，≤500KB |
| 详情页横幅 | 750×400，≤500KB |
| 赞赏引导图 | 750×560，≤500KB |
| 赞赏致谢图 | 750×750，≤500KB |
| 投稿 zip | 以上全部打成一个包 |

## 快速开始

```bash
git clone https://github.com/xun388/wechat-sticker-pack.git
cd wechat-sticker-pack
pip install -r requirements.txt
```

先跑一遍自带的示例，确认环境没问题（示例图在 `docs/sample/`，不依赖外网）：

```bash
python wechat-sticker-pack/scripts/sticker_pipeline.py --manifest examples/pack.json --stage all
```

看到 `ZIP: .../微信表情包_示例小橘.zip` 就说明跑通了。

然后做自己的：

```bash
mkdir mypack
cp examples/pack.json mypack/pack.json
# 把自己的图片放进 mypack/raw/，再把 pack.json 里的 src_url 改成 raw/01.jpg 这样
python wechat-sticker-pack/scripts/sticker_pipeline.py --manifest mypack/pack.json --stage all
```

> `src_url` 的相对路径按**清单文件所在目录**解析。示例里写 `../docs/sample/01.jpg`，就是因为清单在 `examples/` 下。

如果需要赞赏的两张图：

```bash
python wechat-sticker-pack/scripts/make_tip_assets.py --manifest mypack/pack.json
```

## 清单文件怎么写

```json
{
  "pack_name": "你的专辑名",
  "output_dir": "./output",
  "icon_id": "01",
  "cover_id": "02",
  "banner_ids": ["01", "02", "05", "06"],
  "items": [
    { "id": "01", "name": "开心欢呼", "src_url": "https://.../01.png" },
    { "id": "02", "name": "害羞比心", "src_url": "raw/02.png" }
  ]
}
```

- `src_url` 支持 http(s) 链接，也支持本地路径（相对清单所在目录，或绝对路径）。
- `id` 必须唯一，会用来命名文件，建议两位数。
- `icon_id` / `cover_id` / `banner_ids` 指定用哪几张做图标、封面和横幅，可以省略，默认取前几张。
- `output_dir` 可选，填了才会额外同步一份到指定目录；省略则只在工作目录产出。

## 抠图后端

抠图这一步用哪个工具，通过 `--cutter` 切换：

| 值 | 说明 |
|---|---|
| `auto` | 默认。依次探测 rembg、mediakit-cli，用第一个可用的 |
| `rembg` | 开源方案，`pip install rembg onnxruntime`。对卡通角色建议用 isnet-anime 模型（脚本已默认） |
| `mediakit` | 需要 mediakit-cli，属于字节内部工具，外部一般装不上 |
| `none` | 不抠图，要求你自己把透明底 PNG 放到 `cutout/<id>.png` |

**只想用开源方案**，装 rembg 即可：

```bash
pip install rembg onnxruntime
python wechat-sticker-pack/scripts/sticker_pipeline.py --manifest mypack.json --stage all
```

首次运行 rembg 会自动下载模型（约 170MB）。如果不方便装，就自己用在线抠图工具处理好，放成 `cutout/01.png` 这样，再跑 `--cutter none`。

脚本对每张抠图结果都会校验四角 alpha 是否为 0，白底冒充透明底会被单独标出来。

## 目录结构

```
.
├── wechat-sticker-pack/        # Skill 本体，可直接放进 Agent 的 skills 目录
│   ├── SKILL.md                # 工作流主文档
│   ├── references/
│   │   ├── platform-specs.md   # 平台规格与审核红线
│   │   ├── content-strategy.md # 选题规律与变现逻辑
│   │   └── copywriting.md      # 专辑名、简介、表情名模板
│   ├── scripts/
│   │   ├── sticker_pipeline.py # 下载 / 抠图 / 裁切 / 打包
│   │   └── make_tip_assets.py  # 赞赏引导图与致谢图
│   └── assets/pack.example.json
├── examples/pack.json          # 可直接跑的示例清单
├── docs/                       # README 用图与示例素材
│   └── sample/                 # 示例角色的 8 张原图
└── requirements.txt
```

## 作为 Skill 使用

把 `wechat-sticker-pack/` 整个目录放进 Agent 的 skills 目录（如 `~/.claude/skills/` 或你自己的 skills 路径），Agent 就能在你说「做一套微信表情包」时自动读到这份工作流。

SKILL.md 里的流程包含：选题 → 定妆图与一致性控制 → 逐张复核 → 批量后期 → 赞赏图 → 文案与投稿。

## 重要说明

- **平台规则会变**。`references/platform-specs.md` 里的尺寸和审核要求整理自公开资料，投稿前请以 `sticker.weixin.qq.com` 的官方说明为准。
- **收入部分不是承诺**。`references/content-strategy.md` 里的收入区间来自创作者公开分享，个体差异极大。
- **示例图仅作演示**。`docs/` 里的橘猫角色由 AI 生成，供你了解产出形态，不构成素材授权。
- **原创性要自己把关**。用 AI 出图也要确保形象原创，平台按「整体印象」判定侵权。

## 许可证

[MIT](LICENSE)
