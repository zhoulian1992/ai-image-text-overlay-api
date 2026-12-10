#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Alipay Machine Pay (HTTP 402 / A2M) protocol handler."""
import base64
import json
import re
import time
import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable, Dict, Optional

from Crypto.Hash import SHA256
from Crypto.PublicKey import RSA
from Crypto.Signature import pkcs1_15
from alipay.aop.api.AlipayClientConfig import AlipayClientConfig
from alipay.aop.api.DefaultAlipayClient import DefaultAlipayClient
from alipay.aop.api.domain.AlipayAipayAgentFulfillmentConfirmModel import (
    AlipayAipayAgentFulfillmentConfirmModel,
)
from alipay.aop.api.domain.AlipayAipayAgentPaymentVerifyModel import (
    AlipayAipayAgentPaymentVerifyModel,
)
from alipay.aop.api.request.AlipayAipayAgentFulfillmentConfirmRequest import (
    AlipayAipayAgentFulfillmentConfirmRequest,
)
from alipay.aop.api.request.AlipayAipayAgentPaymentVerifyRequest import (
    AlipayAipayAgentPaymentVerifyRequest,
)
from fastapi.responses import JSONResponse

from app.config import AlipayA2MConfig
from app.order_repository import SQLiteOrderRepository


def base64url_encode(data: Any) -> str:
    if isinstance(data, str):
        data = data.encode("utf-8")
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("utf-8")


def base64url_decode(data: str) -> str:
    padding = 4 - len(data) % 4
    if padding != 4:
        data += "=" * padding
    return base64.urlsafe_b64decode(data).decode("utf-8")


def normalize_amount(value: Any) -> Optional[str]:
    if isinstance(value, bool) or not isinstance(value, (str, int, float, Decimal)):
        return None
    text = str(value).strip()
    if not re.fullmatch(r"\d+(?:\.\d{1,2})?", text):
        return None
    return f"{Decimal(text):.2f}"


def amounts_equal(left: Any, right: Any) -> bool:
    l_amt = normalize_amount(left)
    r_amt = normalize_amount(right)
    return l_amt is not None and r_amt is not None and l_amt == r_amt


def is_future(iso_ts: Optional[str]) -> bool:
    if not iso_ts:
        return False
    try:
        return datetime.fromisoformat(iso_ts).timestamp() > time.time()
    except (TypeError, ValueError):
        return False


def generate_seller_signature(params: Dict[str, Any], raw_private_key: str) -> str:
    """Sign sorted non-empty bill fields with SHA256WithRSA using temporary DER key object."""
    sign_parts = [
        f"{k}={params[k]}"
        for k in sorted(params.keys())
        if params[k] is not None and params[k] != ""
    ]
    sign_string = "&".join(sign_parts)
    key_der = base64.b64decode(raw_private_key, validate=True)
    key = RSA.import_key(key_der)
    digest = SHA256.new(sign_string.encode("utf-8"))
    signature = pkcs1_15.new(key).sign(digest)
    return base64.b64encode(signature).decode("utf-8")


class A2MPaymentService:
    def __init__(self, config: AlipayA2MConfig, repository: SQLiteOrderRepository):
        self.config = config
        self.repository = repository

    def _init_alipay_client(self) -> DefaultAlipayClient:
        client_cfg = AlipayClientConfig()
        client_cfg.server_url = self.config.gateway
        client_cfg.app_id = self.config.app_id
        client_cfg.app_private_key = self.config.private_key
        client_cfg.alipay_public_key = self.config.alipay_public_key
        client_cfg.charset = "utf-8"
        client_cfg.sign_type = "RSA2"
        return DefaultAlipayClient(alipay_client_config=client_cfg)

    def create_payment_required_response(self, resource_id: str) -> JSONResponse:
        out_trade_no = f"OVERLAY_{int(time.time() * 1000)}_{uuid.uuid4().hex[:12]}"
        amount = self.config.service_price
        currency = "CNY"
        goods_name = self.config.goods_name
        pay_before = (datetime.now(timezone.utc).astimezone() + timedelta(minutes=30)).isoformat()

        seller_signature = generate_seller_signature(
            {
                "amount": amount,
                "currency": currency,
                "goods_name": goods_name,
                "out_trade_no": out_trade_no,
                "pay_before": pay_before,
                "resource_id": resource_id,
                "seller_id": self.config.seller_id,
                "service_id": self.config.service_id,
            },
            self.config.private_key,
        )

        self.repository.create_pending(
            {
                "out_trade_no": out_trade_no,
                "amount": normalize_amount(amount),
                "currency": currency,
                "resource_id": resource_id,
                "goods_name": goods_name,
                "pay_before": pay_before,
                "order_status": "PENDING_PAYMENT",
                "fulfill_status": "UNFULFILLED",
            }
        )

        payment_needed = {
            "protocol": {
                "out_trade_no": out_trade_no,
                "amount": amount,
                "currency": currency,
                "resource_id": resource_id,
                "pay_before": pay_before,
                "seller_signature": seller_signature,
                "seller_sign_type": "RSA2",
                "seller_unique_id": self.config.seller_id,
            },
            "method": {
                "seller_name": self.config.seller_name,
                "seller_id": self.config.seller_id,
                "seller_app_id": self.config.app_id,
                "goods_name": goods_name,
                "seller_unique_id_key": "seller_id",
                "service_id": self.config.service_id,
            },
        }
        encoded = base64url_encode(json.dumps(payment_needed, ensure_ascii=False))
        return JSONResponse(
            status_code=402,
            content={
                "code": "Payment-Needed",
                "message": "需要支付后获取精确叠字结果",
                "out_trade_no": out_trade_no,
                "amount": amount,
                "currency": currency,
                "goods_name": goods_name,
            },
            headers={"Payment-Needed": encoded},
        )

    def _send_fulfillment_confirm(self, trade_no: str) -> bool:
        if not trade_no:
            return False
        try:
            client = self._init_alipay_client()
            req = AlipayAipayAgentFulfillmentConfirmRequest()
            model = AlipayAipayAgentFulfillmentConfirmModel()
            model.trade_no = trade_no
            req.biz_model = model
            resp_raw = client.execute(req)
            resp = json.loads(resp_raw)
            data = resp.get("alipay_aipay_agent_fulfillment_confirm_response", resp)
            return data.get("code") == "10000"
        except Exception as exc:
            print(f"[A2M] fulfillment.confirm error trade_no={trade_no}: {exc}")
            return False

    @staticmethod
    def _success_response(
        trade_no: str,
        out_trade_no: str,
        resource_id: str,
        service_result: Dict[str, Any],
        already_fulfilled: bool,
    ) -> JSONResponse:
        payment_validation = base64url_encode(
            json.dumps(
                {
                    "trade_no": trade_no,
                    "out_trade_no": out_trade_no,
                    "validated": True,
                    "resource_id": resource_id,
                },
                ensure_ascii=False,
            )
        )
        return JSONResponse(
            status_code=200,
            content={
                "ok": True,
                "resource_id": resource_id,
                "content": service_result,
                "trade_no": trade_no,
                "out_trade_no": out_trade_no,
                "already_fulfilled": already_fulfilled,
                "fulfillment_confirmed": True,
                **service_result,
            },
            headers={"Payment-Validation": payment_validation},
        )

    def verify_and_deliver(
        self,
        payment_proof_header: str,
        resource_id: str,
        create_resource: Callable[[], Dict[str, Any]],
    ) -> JSONResponse:
        try:
            decoded = base64url_decode(payment_proof_header.strip())
            proof_json = json.loads(decoded)
            protocol = proof_json.get("protocol") or {}
            method = proof_json.get("method") or {}
            payment_proof_val = str(protocol.get("payment_proof") or "").strip()
            trade_no = str(protocol.get("trade_no") or "").strip()
            client_session = str(method.get("client_session") or "").strip() or None
            if not payment_proof_val or not trade_no:
                return self.create_payment_required_response(resource_id)
        except Exception:
            return self.create_payment_required_response(resource_id)

        client = self._init_alipay_client()
        verify_req = AlipayAipayAgentPaymentVerifyRequest()
        model = AlipayAipayAgentPaymentVerifyModel()
        model.payment_proof = payment_proof_val
        model.trade_no = trade_no
        if client_session:
            model.client_session = client_session
        verify_req.biz_model = model

        try:
            verify_raw = client.execute(verify_req)
            verify_resp = json.loads(verify_raw)
        except Exception as exc:
            return JSONResponse(
                status_code=502,
                content={"code": "VERIFY_GATEWAY_ERROR", "message": f"支付凭证校验调用异常: {exc}"},
            )

        data = verify_resp.get("alipay_aipay_agent_payment_verify_response", verify_resp)
        if data.get("code") != "10000":
            return self.create_payment_required_response(resource_id)

        returned_trade_no = str(data.get("trade_no") or data.get("tradeNo") or "").strip()
        verify_out_trade_no = str(data.get("out_trade_no") or data.get("outTradeNo") or "").strip()
        returned_amount = data.get("amount")
        returned_resource_id = str(data.get("resource_id") or data.get("resourceId") or "").strip()
        active = data.get("active")

        order = self.repository.find_by_out_trade_no(verify_out_trade_no) if verify_out_trade_no else None
        sandbox_mode = self.config.is_exact_sandbox
        verify_trade_no = returned_trade_no or (trade_no if sandbox_mode else "")
        amount_missing = returned_amount is None or returned_amount == ""
        verify_amount = order["amount"] if (amount_missing and sandbox_mode and order) else returned_amount
        resource_id_verified = returned_resource_id or (order["resource_id"] if (sandbox_mode and order) else "")

        if (
            active is not True
            or not verify_trade_no
            or verify_trade_no != trade_no
            or not verify_out_trade_no
            or not resource_id_verified
        ):
            return self.create_payment_required_response(resource_id)

        amount_matches = bool(order) and amounts_equal(order["amount"], verify_amount)
        resource_matches = (
            bool(order)
            and order["resource_id"] == resource_id_verified
            and resource_id_verified == resource_id
        )
        fulfill_status = order["fulfill_status"] if order else None
        in_progress_or_done = fulfill_status in ("PENDING_CONFIRM", "FULFILLED")
        order_usable = (
            bool(order)
            and order["currency"] == "CNY"
            and order["order_status"] in ("PENDING_PAYMENT", "PAID")
            and fulfill_status in ("UNFULFILLED", "PENDING_CONFIRM", "FULFILLED")
            and (in_progress_or_done or is_future(order["pay_before"]))
        )
        if not amount_matches or not resource_matches or not order_usable:
            return self.create_payment_required_response(resource_id)

        # 防止同一 trade_no 被其他订单重复履约
        existing_trade = self.repository.find_by_trade_no(verify_trade_no)
        if existing_trade and existing_trade["out_trade_no"] != verify_out_trade_no:
            return self.create_payment_required_response(resource_id)

        fulfillment = self.repository.prepare_fulfillment(
            {
                "out_trade_no": verify_out_trade_no,
                "trade_no": verify_trade_no,
                "expected_amount": normalize_amount(verify_amount),
                "expected_resource_id": resource_id_verified,
                "create_resource": create_resource,
            }
        )
        service_result = fulfillment["service_result"]
        if fulfillment["state"] == "FULFILLED":
            return self._success_response(
                verify_trade_no, verify_out_trade_no, resource_id_verified, service_result, True
            )

        if not self._send_fulfillment_confirm(verify_trade_no):
            return JSONResponse(
                status_code=502,
                content={
                    "code": "FULFILLMENT_CONFIRM_FAILED",
                    "message": "资源已生成但履约确认失败，请使用同一 Payment-Proof 重试",
                },
            )

        self.repository.mark_fulfilled(verify_out_trade_no, verify_trade_no)
        return self._success_response(
            verify_trade_no, verify_out_trade_no, resource_id_verified, service_result, False
        )
