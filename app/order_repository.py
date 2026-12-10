#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""SQLite persistent order repository with atomic idempotent fulfillment."""
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, Optional


class SQLiteOrderRepository:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS a2m_orders (
                    out_trade_no TEXT PRIMARY KEY,
                    trade_no TEXT UNIQUE,
                    amount TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    resource_id TEXT NOT NULL,
                    goods_name TEXT NOT NULL,
                    pay_before TEXT NOT NULL,
                    order_status TEXT NOT NULL,
                    fulfill_status TEXT NOT NULL,
                    service_result TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    def create_pending(self, record: Dict[str, Any]) -> None:
        now = self._now_iso()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO a2m_orders (
                        out_trade_no, trade_no, amount, currency, resource_id,
                        goods_name, pay_before, order_status, fulfill_status,
                        service_result, created_at, updated_at
                    ) VALUES (?, NULL, ?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)
                    """,
                    (
                        record["out_trade_no"],
                        record["amount"],
                        record["currency"],
                        record["resource_id"],
                        record["goods_name"],
                        record["pay_before"],
                        record.get("order_status", "PENDING_PAYMENT"),
                        record.get("fulfill_status", "UNFULFILLED"),
                        now,
                        now,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def find_by_out_trade_no(self, out_trade_no: str) -> Optional[Dict[str, Any]]:
        if not out_trade_no:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM a2m_orders WHERE out_trade_no = ?",
                (out_trade_no,),
            ).fetchone()
            return dict(row) if row else None

    def find_by_trade_no(self, trade_no: str) -> Optional[Dict[str, Any]]:
        if not trade_no:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM a2m_orders WHERE trade_no = ?",
                (trade_no,),
            ).fetchone()
            return dict(row) if row else None

    def prepare_fulfillment(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        """Atomically verify order, bind trade_no, generate resource once, persist PENDING_CONFIRM."""
        out_trade_no: str = payload["out_trade_no"]
        trade_no: str = payload["trade_no"]
        expected_amount: str = payload["expected_amount"]
        expected_resource_id: str = payload["expected_resource_id"]
        create_resource: Callable[[], Any] = payload["create_resource"]

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT * FROM a2m_orders WHERE out_trade_no = ?",
                    (out_trade_no,),
                ).fetchone()
                if not row:
                    raise ValueError(f"订单不存在: {out_trade_no}")
                order = dict(row)

                # 防止 trade_no 跨订单复用
                existing_trade = conn.execute(
                    "SELECT out_trade_no FROM a2m_orders WHERE trade_no = ?",
                    (trade_no,),
                ).fetchone()
                if existing_trade and existing_trade["out_trade_no"] != out_trade_no:
                    raise ValueError(f"trade_no 已被其他订单使用: {trade_no}")

                if order["trade_no"] and order["trade_no"] != trade_no:
                    raise ValueError(f"订单已绑定其他 trade_no: {out_trade_no}")

                if order["amount"] != expected_amount or order["resource_id"] != expected_resource_id:
                    raise ValueError("订单金额或资源标识不匹配")

                # 已经生成过资源（PENDING_CONFIRM 或 FULFILLED），直接返回已持久化结果（幂等）
                if order["fulfill_status"] in ("PENDING_CONFIRM", "FULFILLED") and order["service_result"]:
                    conn.execute("COMMIT")
                    return {
                        "state": order["fulfill_status"],
                        "service_result": json.loads(order["service_result"]),
                    }

                if order["fulfill_status"] != "UNFULFILLED":
                    raise ValueError(f"订单履约状态异常: {order['fulfill_status']}")

                service_result = create_resource()
                serialized = json.dumps(service_result, ensure_ascii=False)
                now = self._now_iso()
                conn.execute(
                    """
                    UPDATE a2m_orders
                    SET trade_no = ?, order_status = 'PAID', fulfill_status = 'PENDING_CONFIRM',
                        service_result = ?, updated_at = ?
                    WHERE out_trade_no = ? AND fulfill_status = 'UNFULFILLED'
                    """,
                    (trade_no, serialized, now, out_trade_no),
                )
                conn.execute("COMMIT")
                return {
                    "state": "PENDING_CONFIRM",
                    "service_result": service_result,
                }
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def mark_fulfilled(self, out_trade_no: str, trade_no: str) -> None:
        now = self._now_iso()
        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    UPDATE a2m_orders
                    SET order_status = 'PAID', fulfill_status = 'FULFILLED', updated_at = ?
                    WHERE out_trade_no = ? AND trade_no = ?
                    """,
                    (now, out_trade_no, trade_no),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
