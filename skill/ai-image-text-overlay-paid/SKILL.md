---
name: ai-image-text-overlay-paid
slug: ai-image-text-overlay-paid
version: 2.0.0
displayName: AI 生图精确叠字与乱码修复（Pay Skill）
summary: 接入支付宝 AI 按量付费（HTTP 402）的图像精确叠字与乱码修复 Skill：AI 出无字底图 + 云端字体引擎精确叠字、自动换行、缺字检测与半透明暗板。
description: 为 AI 生成图像叠加精确中文文字并修复乱码错字的付费 Skill（支持支付宝 AI 按量付费 HTTP 402 / SkillPay）。当视觉物料同时需要生成式画面与不可出错的中文标题、品牌名、数字时，让 AI 只产出无字底图，再调用已部署的 402 收费接口由字体引擎精确渲染叠字导出。完整支持 402 Payment-Needed 账单下发、alipay-bot 买家扫码付款、携带 Payment-Proof 重试原请求、服务端验付（alipay.aipay.agent.payment.verify）、商家履约确认（alipay.aipay.agent.fulfillment.confirm）与订单持久化幂等交付。
tags:
  - ai-image
  - chinese-typography
  - skillpay
  - alipay-402
  - text-overlay
license: MIT
---

# AI 生图精确叠字与乱码修复（Pay Skill）

本 Skill 已完成**支付宝 AI 按量付费（HTTP 402 / A2M）**付费改造，通过「图字分离」彻底解决 AI 生图写中文错笔、缺字、乱码问题，并支持抢救已有乱码错字的 AI 废图。

## 计费与依赖说明

- **单次价格**：`0.10 元/次`（实际收费以服务端 402 `Payment-Needed` 账单和支付宝服务登记价为准，上线前请确保支付宝登记价、服务端 `SERVICE_PRICE` 与 SkillHub 展示价一致）。
- **资源端点**：`POST <RESOURCE_URL>`（默认读取环境变量 `OVERLAY_API_URL`，或在命令中通过 `--url` 传入已部署的公网 HTTPS 业务端点，例如 `https://your-domain.example.com/api/overlay`）。
- **买家侧官方支付依赖**（必须安装，脚本不自行实现付款或签名）：
  ```bash
  npx -y @alipay/agent-payment@latest install
  ```
  安装后确认本机可用 `alipay-bot` CLI 与 `alipay-payment-skill`。
- **运行环境**：Node.js 18+（无额外 npm 依赖，不接触任何商户私钥）。

---

## 适用场景与触发条件

满足以下任一场景即触发：
1. **从零制作带字视觉物料**：公众号头图（2.35:1 / 5:2）、小红书封面（3:4）、X 配图（16:9）、海报、Banner、证书——先用 AI 生成无字底图（英文强约束：`Absolutely no text, no letters, no words, no numbers, no logo, no watermark.`），再调用本付费接口精确叠字。
2. **修复已有文字乱码的 AI 图**：保留满意的画面底图，擦除/遮盖错字区域后原位叠上清晰中文（可开启 `--scrim` 半透明暗板）。
3. **一套底图多平台复用 / 批量换文案**：底图不变，按不同宽高比、字号、配色与文案重新渲染。

---

## 输入参数与输出说明

### 输入参数（通过 `scripts/overlay-paid.mjs` 传入）
- `--url`：已部署的公网 HTTPS 接口地址（也可通过环境变量 `OVERLAY_API_URL` 指定）
- `--text`：要叠加的文字行（可多次传入，如 `--text "主标题" --text "副标题"`）
- `--input`：本地无字底图路径（可选，自动转为 `image_base64`；省略时由服务端生成极简渐变底图）
- `--output`：成品 PNG 保存路径（如 `cover.png`）
- `--ratio`：输出宽高比，默认 `5:2`（支持 `16:9`、`3:4`、`2.35:1`、`1:1`）
- `--height`：输出高度像素，默认 `768`
- `--sizes`：各行字号，逗号分隔，如 `58,42`
- `--colors`：各行颜色，逗号分隔，如 `#ffffff,#ff9f43`
- `--positions`：各行左上角坐标，分号分隔，如 `64,180;64,300`
- `--extend-left`：主体等比缩放到目标高度后左侧延展补足宽度（防压扁）
- `--crop-bottom` / `--crop-top`：裁除底部/顶部角标像素
- `--scrim`：半透明暗板透明度 `0-255`（默认 `140`）
- `--shadow`：文字阴影偏移像素（默认 `4`）
- `--strict-glyphs`：严格缺字检测，防止生僻字/Emoji 渲染成方框 `□`

### 成功响应字段
服务端在验付及履约确认成功后返回 HTTP 200、`Payment-Validation` 响应头及 JSON：
- `ok`: `true`
- `resource_id`: `/api/overlay`
- `trade_no` / `out_trade_no`: 支付宝交易号与商户订单号
- `fulfillment_confirmed`: `true`（商家履约确认已完成）
- `already_fulfilled`: 是否为同一订单幂等重试返回
- `content`: `{ width, height, format, font, warnings, image_base64 }`

---

## 支付宝 402 完整调用链路（严格遵循官方契约）

### 1. 探测资源并获取 402 账单（`probe`）
发起原始业务 `POST` 请求；未付款时服务端返回 **HTTP 402** 及 Base64URL 编码的 **`Payment-Needed`** 响应头，并将订单持久化为 `PENDING_PAYMENT`。脚本将账单和原始请求体安全保存到临时状态目录（权限 `0600`）：

```bash
node scripts/overlay-paid.mjs probe \
  --url "${OVERLAY_API_URL}" \
  --state-dir ".state/session-001" \
  --text "AI生图一写中文就乱码？" \
  --text "用图字分离，汉字永不错笔" \
  --ratio "16:9" --height 720 --scrim 150 \
  --output "cover.png"
```

### 2. 发起支付授权，等待用户扫码付款（`pay`）
将保存的 `Payment-Needed` 账单与原始 `POST` 请求交给支付宝官方 CLI（`alipay-bot 402-buyer-pay`），向用户展示商品名称、金额（`0.10` 元）和付款入口，**停在付款确认前等待用户完成支付**：

```bash
node scripts/overlay-paid.mjs pay \
  --state-dir ".state/session-001" \
  --session-id "session-001"
```

### 3. 查单并携带 `Payment-Proof` 重试交付（`complete`）
用户完成付款后，使用原订单号（`out_shake_no`）调用官方 CLI（`alipay-bot 402-query-payment-status`）查询原订单并自动携带 **`Payment-Proof`** 重试同一原始请求（**绝不重新下单或重复扣费**）：

```bash
node scripts/overlay-paid.mjs complete \
  --state-dir ".state/session-001" \
  --out-shake-no "<OUT_SHAKE_NO>"
```

服务端收到 `Payment-Proof` 后执行以下强校验与履约：
1. **验付调用**：调用 `alipay.aipay.agent.payment.verify` 校验 `active=true`、`trade_no`、`out_trade_no`、`amount`、`resource_id` 与本地持久化订单完全一致；
2. **订单持久化与幂等**：通过 SQLite 事务与唯一约束原子锁定订单，同一订单只生成一次图片并持久化结果，重复重试直接返回已保存结果，不重复扣费、不重复生成；
3. **履约确认**：资源生成后调用 `alipay.aipay.agent.fulfillment.confirm` 完成商家履约确认；若履约确认临时失败返回 HTTP 502，支持携带同一 `Payment-Proof` 安全重试，确认成功后标记 `FULFILLED` 并返回 HTTP 200 与 `Payment-Validation` 响应头；
4. **买家回执说明**：官方买家 CLI 在取得非空资源后会按当前流程自动处理回执，成功路径不再追加独立 `ack`；若状态不明，先调用 `complete` 查询原订单状态，禁止重新发起 `probe` 重复付款。

---

## 打包与安全规范

- 本 Skill 包仅包含 `SKILL.md`、`scripts/overlay-paid.mjs` 和 `references/`，**不包含**后端源码、任何私钥、`.env`、`.alipay-sandbox.json`、`.state/` 或 `node_modules/`。
- 运行状态目录 `.state/` 仅在本地临时使用，文件权限为 `0600`，请勿提交到仓库或打包上传。
