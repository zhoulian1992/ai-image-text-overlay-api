#!/bin/bash
# 找出装有 Pillow 的 Python 解释器并打印绝对路径；找不到则退出码 1。
# 用法：PY=$(bash detect_python.sh) && "$PY" overlay_text.py ...

candidates=()

# 1. 优先检查当前激活的虚拟环境
if [ -n "${VIRTUAL_ENV:-}" ] && [ -x "${VIRTUAL_ENV}/bin/python" ]; then
  candidates+=("${VIRTUAL_ENV}/bin/python")
fi
if [ -n "${CONDA_PREFIX:-}" ] && [ -x "${CONDA_PREFIX}/bin/python" ]; then
  candidates+=("${CONDA_PREFIX}/bin/python")
fi

# 2. 检查常见系统与包管理器路径
candidates+=(
  python3
  python
  /opt/homebrew/bin/python3
  /usr/local/bin/python3
  /usr/bin/python3
)

for py in "${candidates[@]}"; do
  resolved=$(command -v "$py" 2>/dev/null)
  if [ -n "$resolved" ] && "$resolved" -c "import PIL" >/dev/null 2>&1; then
    echo "$resolved"
    exit 0
  fi
done

echo "未找到带 Pillow 的 Python；请 pip install pillow 或改用 MATLAB 脚本 overlay_text.m" >&2
exit 1
