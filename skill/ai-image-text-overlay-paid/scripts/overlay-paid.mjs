#!/usr/bin/env node
/**
 * Alipay AI Machine Pay (HTTP 402 / A2M) client orchestrator for ai-image-text-overlay.
 *
 * Subcommands:
 *   probe    - Send original POST request; on HTTP 402, persist Payment-Needed & request body.
 *   pay      - Delegate buyer payment initiation to official `alipay-bot 402-buyer-pay`.
 *   complete - Query original order via `alipay-bot 402-query-payment-status` with Payment-Proof retry.
 *
 * This script NEVER touches merchant private keys and NEVER implements payment signing itself.
 */
import { execFile } from "node:child_process";
import { mkdir, readFile, writeFile } from "node:fs/promises";
import path from "node:path";
import { promisify } from "node:util";

const execFileAsync = promisify(execFile);

function parseArgs(argv) {
  const args = { text: [] };
  const positional = [];
  for (let i = 0; i < argv.length; i += 1) {
    const token = argv[i];
    if (!token.startsWith("--")) {
      positional.push(token);
      continue;
    }
    const key = token.slice(2);
    if (key === "extend-left" || key === "strict-glyphs") {
      args[key] = true;
      continue;
    }
    const val = argv[i + 1];
    if (val === undefined || val.startsWith("--")) {
      throw new Error(`参数 --${key} 缺少取值`);
    }
    i += 1;
    if (key === "text") {
      args.text.push(val);
    } else {
      args[key] = val;
    }
  }
  return { command: positional[0], args };
}

function decodeBase64UrlJson(raw) {
  const padded = raw.replace(/-/g, "+").replace(/_/g, "/") + "=".repeat((4 - (raw.length % 4)) % 4);
  return JSON.parse(Buffer.from(padded, "base64").toString("utf8"));
}

function parseNumberList(raw) {
  if (!raw) return undefined;
  return raw
    .split(",")
    .map((s) => Number(s.trim()))
    .filter((n) => Number.isFinite(n));
}

function parseColorList(raw) {
  if (!raw) return undefined;
  return raw
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
}

function parsePositions(raw) {
  if (!raw) return undefined;
  return raw
    .split(";")
    .map((pair) => pair.trim())
    .filter(Boolean)
    .map((pair) => {
      const [x, y] = pair.split(",").map((n) => Number(n.trim()));
      return [x, y];
    });
}

async function buildRequestBody(args) {
  const texts = [];
  for (const item of args.text || []) {
    texts.push(...item.split("|"));
  }
  if (texts.length === 0) {
    throw new Error("至少提供一个 --text 参数");
  }

  let imageBase64 = null;
  if (args.input) {
    const buf = await readFile(args.input);
    imageBase64 = buf.toString("base64");
  }

  const body = {
    texts,
    ratio: args.ratio || "5:2",
    height: Number(args.height || 768),
    crop_top: Number(args["crop-top"] || 0),
    crop_bottom: Number(args["crop-bottom"] || 0),
    extend_left: Boolean(args["extend-left"]),
    shadow: args.shadow !== undefined ? Number(args.shadow) : 4,
    scrim: args.scrim !== undefined ? Number(args.scrim) : 140,
    max_width: Number(args["max-width"] || 0),
    line_gap: Number(args["line-gap"] || 14),
    strict_glyphs: Boolean(args["strict-glyphs"]),
  };
  if (imageBase64) body.image_base64 = imageBase64;
  const sizes = parseNumberList(args.sizes);
  if (sizes?.length) body.sizes = sizes;
  const colors = parseColorList(args.colors);
  if (colors?.length) body.colors = colors;
  const positions = parsePositions(args.positions);
  if (positions?.length) body.positions = positions;

  return body;
}

async function saveImageIfPresent(jsonPayload, outputPath) {
  if (!outputPath || !jsonPayload) return null;
  const b64 = jsonPayload.image_base64 || jsonPayload.content?.image_base64;
  if (!b64) return null;
  await mkdir(path.dirname(path.resolve(outputPath)), { recursive: true });
  await writeFile(outputPath, Buffer.from(b64, "base64"));
  return path.resolve(outputPath);
}

async function cmdProbe(args) {
  const resourceUrl = args.url || process.env.OVERLAY_API_URL;
  if (!resourceUrl) {
    throw new Error("缺少业务接口地址，请传入 --url 或设置环境变量 OVERLAY_API_URL");
  }
  const stateDir = path.resolve(args["state-dir"] || ".state/default");
  await mkdir(stateDir, { recursive: true, mode: 0o700 });

  const payload = await buildRequestBody(args);
  const requestBodyFile = path.join(stateDir, "request-body.json");
  await writeFile(requestBodyFile, JSON.stringify(payload), { encoding: "utf8", mode: 0o600 });

  const resp = await fetch(resourceUrl, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
    signal: AbortSignal.timeout(30_000),
  });

  const textBody = await resp.text();
  if (resp.status === 200) {
    const parsed = JSON.parse(textBody);
    const savedPath = await saveImageIfPresent(parsed, args.output);
    console.log(
      JSON.stringify(
        {
          kind: "resource",
          status: 200,
          saved_output: savedPath,
          width: parsed.width ?? parsed.content?.width,
          height: parsed.height ?? parsed.content?.height,
        },
        null,
        2
      )
    );
    return;
  }

  if (resp.status !== 402) {
    throw new Error(`资源接口返回非预期状态 HTTP ${resp.status}: ${textBody.slice(0, 300)}`);
  }

  const paymentNeeded = resp.headers.get("payment-needed")?.trim();
  if (!paymentNeeded) {
    throw new Error("HTTP 402 响应缺少 Payment-Needed 响应头");
  }

  const bill = decodeBase64UrlJson(paymentNeeded);
  const paymentNeededFile = path.join(stateDir, "payment-needed.txt");
  const stateFile = path.join(stateDir, "state.json");

  await writeFile(paymentNeededFile, paymentNeeded, { encoding: "utf8", mode: 0o600 });

  const state = {
    resourceUrl,
    method: "POST",
    requestBodyFile,
    paymentNeededFile,
    outputPath: args.output ? path.resolve(args.output) : null,
    outTradeNo: bill?.protocol?.out_trade_no || null,
    amount: bill?.protocol?.amount || null,
    currency: bill?.protocol?.currency || "CNY",
    goodsName: bill?.method?.goods_name || "AI图像精确叠字与乱码修复",
    serviceId: bill?.method?.service_id || null,
  };
  await writeFile(stateFile, JSON.stringify(state, null, 2), { encoding: "utf8", mode: 0o600 });

  console.log(
    JSON.stringify(
      {
        kind: "payment_required",
        status: 402,
        out_trade_no: state.outTradeNo,
        amount: state.amount,
        currency: state.currency,
        goods_name: state.goodsName,
        state_dir: stateDir,
        next_step: "请先向用户确认金额，再执行 pay 子命令调起官方 alipay-bot 支付入口",
      },
      null,
      2
    )
  );
}

async function runAlipayBot(botArgs) {
  const bin = process.env.ALIPAY_BOT_BIN || "alipay-bot";
  try {
    const { stdout, stderr } = await execFileAsync(bin, botArgs, { timeout: 120_000 });
    return { exitCode: 0, stdout, stderr };
  } catch (err) {
    return {
      exitCode: typeof err.code === "number" ? err.code : 1,
      stdout: err.stdout || "",
      stderr: err.stderr || err.message || String(err),
    };
  }
}

export function buildBuyerPayArgs(state, sessionId) {
  return [
    "402-buyer-pay",
    "--session-id",
    sessionId,
    "--file",
    state.paymentNeededFile,
    "--resource-url",
    state.resourceUrl,
    "--method",
    state.method,
    "--body",
    `@${state.requestBodyFile}`,
    "--header",
    "Content-Type: application/json",
    "--intent-summary",
    `原始请求：${state.goodsName}（金额 ${state.amount} ${state.currency}）`,
  ];
}

export function buildQueryStatusArgs(state, outShakeNo) {
  return [
    "402-query-payment-status",
    "--out-shake-no",
    outShakeNo,
    "--resource-url",
    state.resourceUrl,
    "--method",
    state.method,
    "--body",
    `@${state.requestBodyFile}`,
    "--header",
    "Content-Type: application/json",
  ];
}

async function cmdPay(args) {
  const stateDir = path.resolve(args["state-dir"] || ".state/default");
  const sessionId = args["session-id"] || path.basename(stateDir);
  const state = JSON.parse(await readFile(path.join(stateDir, "state.json"), "utf8"));
  const result = await runAlipayBot(buildBuyerPayArgs(state, sessionId));
  if (result.stdout) process.stdout.write(result.stdout);
  if (result.stderr) process.stderr.write(result.stderr);
  process.exitCode = result.exitCode;
}

async function cmdComplete(args) {
  const stateDir = path.resolve(args["state-dir"] || ".state/default");
  const outShakeNo = args["out-shake-no"];
  if (!outShakeNo) {
    throw new Error("complete 子命令必须提供 --out-shake-no（复用原订单，不重新下单）");
  }
  const state = JSON.parse(await readFile(path.join(stateDir, "state.json"), "utf8"));
  // 官方 CLI 取得非空资源后自动完成回执，成功路径不追加独立 ack
  const result = await runAlipayBot(buildQueryStatusArgs(state, outShakeNo));
  if (result.stdout) {
    try {
      const parsed = JSON.parse(result.stdout);
      const saved = await saveImageIfPresent(parsed, state.outputPath);
      if (saved) {
        process.stderr.write(`已保存成品图片至: ${saved}\n`);
      }
    } catch {
      // 非纯 JSON 输出时原样透传官方 CLI 输出
    }
    process.stdout.write(result.stdout);
  }
  if (result.stderr) process.stderr.write(result.stderr);
  process.exitCode = result.exitCode;
}

async function main() {
  const { command, args } = parseArgs(process.argv.slice(2));
  if (command === "probe") {
    await cmdProbe(args);
  } else if (command === "pay") {
    await cmdPay(args);
  } else if (command === "complete") {
    await cmdComplete(args);
  } else {
    console.error("用法: node scripts/overlay-paid.mjs <probe|pay|complete> [options]");
    process.exit(2);
  }
}

const isDirectRun =
  process.argv[1] && path.resolve(process.argv[1]) === path.resolve(new URL(import.meta.url).pathname);
if (isDirectRun) {
  main().catch((err) => {
    console.error(`[overlay-paid] ${err.message}`);
    process.exit(1);
  });
}
