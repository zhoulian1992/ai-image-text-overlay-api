# 踩坑清单（实测）

## 1. 生成底图时角标残留

提示词里只写中文「不要文字」不够，模型仍会加角标。用英文写死：

```
Absolutely no text, no letters, no words, no numbers, no logo, no watermark.
```

即便如此，某些图像生成工具仍会在右下角自动加「AI生成 xxx」角标。导出后必须逐角检查。

## 2. 3:2 原图直接裁成 5:2 会切掉主体

原图 1536×1024（3:2）直接裁 5:2 横带，角色脚部/产品底部会被切掉。正确做法：

1. 先裁掉含水印的底部区域（角标多在 y>930）；
2. 主体等比缩放到目标高度，靠右放置；
3. 左侧留白用原图左边缘 80 列横向延展（`--extend-left`）；
4. 再叠字。

`scripts/overlay_text.py` 的 `--extend-left` 与 `scripts/overlay_text.m` 的 `extendLeft` 即为该构图。

## 3. 导出尺寸不等于设定尺寸

`exportgraphics`（MATLAB）按 DPI 换算，figure 设 1920×768 导出后可能变成 2004×802。因此导出后要按目标尺寸 `imresize` 归一，不要假设尺寸一致。裁切比例必须基于**实际导出尺寸**计算。

## 4. 文字压字/重叠

- 文字放安全区，同时满足目标比例和信息流方图裁切；
- 每行字号与坐标分开设置（`--sizes` / `--positions`），不要所有行用同一位置；
- 阴影先画、正文后画，否则阴影盖住正文。

## 5. Python 环境探测

默认 `python3` 导入 PIL 失败时，先用 `scripts/detect_python.sh` 探测虚拟环境与常见安装路径，不要直接判定未安装。

## 6. 字体路径与缺字检查

必须显式指定可被 FreeType 打开的中文字体文件，否则会报错或渲染成方框。部分新版 macOS 上 `/System/Library/Fonts/PingFang.ttc` 不可直接读取，`overlay_text.py` 的 `find_font()` 会逐个尝试打开并自动回退到 `Hiragino Sans GB.ttc` / `STHeiti Medium.ttc` 等字体，同时通过 `find_missing_glyphs()` 检测生僻字或 Emoji 是否缺字。
