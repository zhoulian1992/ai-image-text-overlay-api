#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alipay Machine Pay (A2M) configuration loader.

Strictly locates `.alipay-sandbox.json` relative to this project root
(never relying on os.getcwd()). For Python, always uses `appPrivatePkcsKey`
(PKCS#1 raw string without PEM headers/footers).
"""
import json
import os
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
import re

import certifi
from dotenv import load_dotenv

os.environ.setdefault("SSL_CERT_FILE", certifi.where())
os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SANDBOX_CONFIG_FILE = PROJECT_ROOT / ".alipay-sandbox.json"
SANDBOX_GATEWAY = "https://openapi-sandbox.dl.alipaydev.com/gateway.do"
SANDBOX_SERVICE_ID = "api_mock_service_id"
PRODUCTION_GATEWAY = "https://openapi.alipay.com/gateway.do"

load_dotenv(PROJECT_ROOT / ".env", override=False)


@dataclass(frozen=True)
class AlipayA2MConfig:
    env: str
    app_id: str
    private_key: str
    alipay_public_key: str
    gateway: str
    seller_id: str
    service_id: str
    seller_name: str
    goods_name: str
    service_price: str
    order_db_path: Path

    @property
    def is_exact_sandbox(self) -> bool:
        return self.gateway == SANDBOX_GATEWAY and self.service_id == SANDBOX_SERVICE_ID


def _validate_price(raw: str) -> str:
    text = str(raw or "").strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", text):
        raise RuntimeError(f"SERVICE_PRICE 格式非法: {raw!r}（应为 0.01~50.00，最多两位小数）")
    dec = Decimal(text)
    if dec < Decimal("0.01") or dec > Decimal("50.00"):
        raise RuntimeError(f"SERVICE_PRICE 超出 AI 按量付费范围 (0.01~50.00): {dec}")
    return f"{dec:.2f}"


def load_alipay_config() -> AlipayA2MConfig:
    env = os.environ.get("ALIPAY_ENV", "sandbox").strip().lower()
    seller_name = os.environ.get("SELLER_NAME", "AI图像精确叠字服务").strip() or "AI图像精确叠字服务"
    goods_name = os.environ.get("GOODS_NAME", "AI图像精确叠字与乱码修复").strip() or "AI图像精确叠字与乱码修复"
    service_price = _validate_price(os.environ.get("SERVICE_PRICE", "0.10"))
    db_rel = os.environ.get("ORDER_DB_PATH", "data/orders.db").strip() or "data/orders.db"
    order_db_path = Path(db_rel) if os.path.isabs(db_rel) else (PROJECT_ROOT / db_rel)

    if env == "sandbox":
        if not SANDBOX_CONFIG_FILE.is_file():
            raise RuntimeError(f"沙箱配置文件不存在: {SANDBOX_CONFIG_FILE}")
        data = json.loads(SANDBOX_CONFIG_FILE.read_text(encoding="utf-8"))
        app_list = data.get("appIds") or []
        app_entry = app_list[0] if isinstance(app_list, list) and app_list else data
        partner = (data.get("sandboxAccounts") or {}).get("partner") or {}
        app_id = str(app_entry.get("appId") or "").strip()
        # Python (non-Java) MUST use appPrivatePkcsKey (PKCS#1) verbatim
        private_key = str(app_entry.get("appPrivatePkcsKey") or "").strip()
        alipay_public_key = str(app_entry.get("alipayPublicKey") or "").strip()
        seller_id = str(partner.get("userId") or app_entry.get("pid") or "").strip()
        gateway = str(data.get("gateway") or SANDBOX_GATEWAY).strip()
        if gateway != SANDBOX_GATEWAY:
            raise RuntimeError(f"沙箱模式仅允许使用沙箱网关 {SANDBOX_GATEWAY}，当前为: {gateway}")
        missing = [
            name for name, val in (
                ("appIds[0].appId", app_id),
                ("appIds[0].appPrivatePkcsKey", private_key),
                ("appIds[0].alipayPublicKey", alipay_public_key),
                ("sandboxAccounts.partner.userId", seller_id),
            ) if not val
        ]
        if missing:
            raise RuntimeError(f"沙箱配置缺少必填字段: {', '.join(missing)}")
        return AlipayA2MConfig(
            env="sandbox",
            app_id=app_id,
            private_key=private_key,
            alipay_public_key=alipay_public_key,
            gateway=SANDBOX_GATEWAY,
            seller_id=seller_id,
            service_id=SANDBOX_SERVICE_ID,
            seller_name=seller_name,
            goods_name=goods_name,
            service_price=service_price,
            order_db_path=order_db_path,
        )

    if env == "production":
        app_id = os.environ.get("ALIPAY_APP_ID", "").strip()
        private_key = os.environ.get("ALIPAY_PRIVATE_KEY", "").strip()
        alipay_public_key = os.environ.get("ALIPAY_PUBLIC_KEY", "").strip()
        seller_id = os.environ.get("ALIPAY_SELLER_ID", "").strip()
        service_id = os.environ.get("ALIPAY_SERVICE_ID", "").strip()
        gateway = os.environ.get("ALIPAY_GATEWAY", PRODUCTION_GATEWAY).strip()
        if service_id == SANDBOX_SERVICE_ID:
            raise RuntimeError("生产环境禁止使用沙箱固定值 api_mock_service_id，请配置服务市场真实 serviceId")
        if gateway == SANDBOX_GATEWAY:
            raise RuntimeError("生产环境禁止使用沙箱网关，请配置 https://openapi.alipay.com/gateway.do")
        missing = [
            name for name, val in (
                ("ALIPAY_APP_ID", app_id),
                ("ALIPAY_PRIVATE_KEY", private_key),
                ("ALIPAY_PUBLIC_KEY", alipay_public_key),
                ("ALIPAY_SELLER_ID", seller_id),
                ("ALIPAY_SERVICE_ID", service_id),
            ) if not val
        ]
        if missing:
            raise RuntimeError(f"生产环境缺少必填环境变量: {', '.join(missing)}")
        return AlipayA2MConfig(
            env="production",
            app_id=app_id,
            private_key=private_key,
            alipay_public_key=alipay_public_key,
            gateway=gateway,
            seller_id=seller_id,
            service_id=service_id,
            seller_name=seller_name,
            goods_name=goods_name,
            service_price=service_price,
            order_db_path=order_db_path,
        )

    raise RuntimeError(f"不支持的 ALIPAY_ENV={env!r}，仅支持 sandbox 或 production")
