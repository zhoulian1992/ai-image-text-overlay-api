# AI Image Text Overlay (Alipay Machine Pay HTTP 402 / SkillPay)

AI 生图无字底图 + 字体引擎精确叠字与乱码修复服务（接入支付宝 AI 按量付费 HTTP 402 / SkillHub Pay Skill）。

## 目录结构

```text
.
├── app/
│   ├── main.py              # FastAPI 入口（POST /api/overlay，HTTP 402 收费保护）
│   ├── a2m_payment.py       # 支付宝 AI 按量付费 402 账单、Payment-Proof 验付、履约确认
│   ├── order_repository.py  # SQLite 持久化订单与原子幂等履约
│   ├── overlay_core.py      # Pillow 精确叠字、自动换行、缺字检测、半透明暗板、等比延展
│   └── config.py            # 沙箱/生产配置加载器（环境隔离）
├── skill/
│   └── ai-image-text-overlay-paid/  # SkillHub Pay Skill 客户端包（不含私钥与后端源码）
├── requirements.txt
├── sample_request.json
└── .env.example
```

## 快速启动（本地 / 生产部署）

1. 安装依赖：
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
2. 复制 `.env.example` 为 `.env`，生产环境设置 `ALIPAY_ENV=production` 并填入真实配置（`ALIPAY_APP_ID`、`ALIPAY_PRIVATE_KEY`、`ALIPAY_PUBLIC_KEY`、`ALIPAY_SELLER_ID`、`ALIPAY_SERVICE_ID`、`SERVICE_PRICE=0.10`）：
   ```bash
   cp .env.example .env
   ```
3. 启动服务：
   ```bash
   uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```

## 安全说明

- `.gitignore` 已忽略 `.env`、`.alipay-sandbox.json`、`.venv/` 和 `data/`，请勿将任何密钥或数据库文件提交到 Git 仓库。
