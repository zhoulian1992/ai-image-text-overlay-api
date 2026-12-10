# AI Image Text Overlay（AI 生图无字底图 + 代码精确叠字）

通过「图字分离」彻底解决 AI 生图写中文错笔、缺字、乱码问题：让 AI 只出无字底图，再用系统字体引擎精确叠字，并支持修复已有乱码错字的 AI 废图、自动换行、缺字检测防方框（`□`）、半透明暗板与去角标等比构图。

- **SkillHub 免费开源版**：https://skillhub.cn/skills/ai-image-text-overlay
- **本仓库包含**：
  1. `skill/ai-image-text-overlay/` — **开源免费本地版 Skill**（Python + Pillow 开箱即用，零服务器成本，推荐首选）
  2. `app/` + `skill/ai-image-text-overlay-paid/` — 可选云端版（FastAPI + 支付宝 AI 按量付费 HTTP 402 架构，供后续增值服务扩展）

## 开源免费版快速使用

### 方式一：通过 SkillHub 安装
前往 https://skillhub.cn/skills/ai-image-text-overlay 或使用 SkillHub CLI 安装 `ai-image-text-overlay`。

### 方式二：直接使用本仓库脚本
```bash
cd skill/ai-image-text-overlay
PY=$(bash scripts/detect_python.sh)
"$PY" scripts/overlay_text.py \
  --input base.png --output cover.png \
  --text "AI生图一写中文就乱码？" --text "用图字分离，汉字永不错笔" \
  --ratio 5:2 --sizes 66,88 --colors "#ffffff,#ff9f43" \
  --positions "48,180;48,320" --extend-left --crop-bottom 124 --scrim 150
```

## 核心特性
- **零错字**：调用系统真实字体轮廓渲染，内置 `find_missing_glyphs` 缺字检测（支持 `--strict-glyphs`）杜绝方框 `□`。
- **抢救已有乱码图**：保留满意底图，通过 `remove_watermark.py --mode patch` 或半透明暗板 `--scrim` 遮盖错字区再原位重叠。
- **防排版翻车**：支持最大宽度自动换行（`--max-width`）、防行间重叠、主体等比缩放 + 左侧延展（`--extend-left`），从 3:2 转 5:2 / 2.35:1 不压扁主体。
- **一图多发**：同一底图秒切小红书（3:4）、公众号（2.35:1 / 5:2）、X（16:9）与多版本文案。

## 目录结构

```text
.
├── skill/
│   ├── ai-image-text-overlay/       # 免费开源版 Skill（本地直接运行）
│   └── ai-image-text-overlay-paid/  # 支付宝 HTTP 402 Pay Skill 客户端模板
├── app/                             # 可选：FastAPI 402 服务端代码
├── requirements.txt
├── sample_request.json
└── .env.example
```

## 安全说明
`.gitignore` 已忽略 `.env`、`.alipay-sandbox.json`、`.venv/` 和 `data/`，请勿提交任何密钥或数据库文件。
