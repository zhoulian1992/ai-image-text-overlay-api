# 工具对比与行业现状

## 各工具实现同一原理

| 工具 | 做法 | 适用 |
|---|---|---|
| Python + Pillow | `ImageDraw.text()` + `ImageFont.truetype(中文字体)`；`Image.open` 读图、`save` 导出 | 首选，跨平台，可批量、可复现 |
| MATLAB | `figure/axes` + `image(I)` + `text()` + `exportgraphics`；中文渲染已实测 | 开箱即用，无需装包 |
| PPT / WPS 演示 | 底图设为背景 → 插入文本框 → 另存为 PNG | 零代码，偶尔做一张 |
| Canva / 稿定设计 | 上传底图 → 加文字层 → 导出 | 零代码，模板丰富 |
| Photoshop / GIMP | 打开底图 → 文字工具 → 导出 | 零代码，GIMP 免费 |
| 醒图 / 美图秀秀 | 导入图片 → 加文字 → 保存 | 手机端 |
| HTML + CSS / Canvas | 绝对定位文字 → 浏览器截图 | 前端环境 |

注意：在线设计工具的「艺术字模板」可能是预渲染图片，照样有错字风险；用系统字体的普通文本框才可靠。

## 行业现状（2026-11 检索）

- Pillow 是 Python 图像处理的事实标准：官网称超过 **200 万个代码仓库、3 万多个软件包**依赖它，Django / Wagtail / Home Assistant / Matplotlib 均在使用。
- PyPI 近 30 天下载量约 **4.36 亿次**（exa.ai 统计），远超 imageio（3710 万）、opencv-python（2990 万）、torchvision（1550 万）。另一份调研给出约 1 亿的绝对数字，口径不同，但都指向断层第一。
- 中文叠字教程在百度智能云、百度开发者中心等大量存在，`ImageDraw` + `ImageFont` 是常规操作。
- **但把「AI 出无字底图」和「代码叠字」串成一条工作流专门规避乱码，未见广泛普及的统计证据**——这是信息差点，也是对外内容的核心卖点。

## 环境探测要点

本机可能有多个 Python（系统 Python、Homebrew、Conda、venv），Pillow 未必装在默认的 `python3` 上。

因此必须先跑 `scripts/detect_python.sh`（会优先检查 `VIRTUAL_ENV`、`CONDA_PREFIX` 及常见系统路径）找出可用解释器，不要因为默认 `python3` 导入失败就判定「没装」。
