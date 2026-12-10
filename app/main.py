#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""FastAPI service for AI Image Text Overlay with Alipay Machine Pay (HTTP 402)."""
import os
from typing import List, Optional, Tuple

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from app.a2m_payment import A2MPaymentService
from app.config import load_alipay_config
from app.order_repository import SQLiteOrderRepository
from app.overlay_core import render_overlay_image

RESOURCE_PATH = "/api/overlay"

config = load_alipay_config()
order_repo = SQLiteOrderRepository(config.order_db_path)
a2m_service = A2MPaymentService(config=config, repository=order_repo)

app = FastAPI(title="AI Image Text Overlay Paid API (Alipay A2M 402)", version="1.0.0")


class OverlayRequest(BaseModel):
    image_base64: Optional[str] = Field(
        default=None,
        description="Base64 编码的无字底图（可选，省略时生成极简渐变底图）",
    )
    texts: List[str] = Field(..., min_length=1, description="要叠加的文字行列表")
    ratio: str = Field(default="5:2", description="输出宽高比，如 5:2 / 16:9 / 3:4")
    height: int = Field(default=768, ge=128, le=4096, description="输出高度像素")
    sizes: Optional[List[int]] = Field(default=None, description="各行字号")
    colors: Optional[List[str]] = Field(default=None, description="各行十六进制颜色，如 #ffffff")
    positions: Optional[List[Tuple[int, int]]] = Field(default=None, description="各行左上角坐标 [x, y]")
    crop_top: int = Field(default=0, ge=0)
    crop_bottom: int = Field(default=0, ge=0)
    extend_left: bool = Field(default=False)
    shadow: int = Field(default=4, ge=0)
    scrim: int = Field(default=140, ge=0, le=255)
    max_width: int = Field(default=0, ge=0)
    line_gap: int = Field(default=14, ge=0)
    strict_glyphs: bool = Field(default=False)


@app.get("/health")
def health():
    return {
        "status": "ok",
        "env": config.env,
        "resource_path": RESOURCE_PATH,
        "price": config.service_price,
    }


@app.post(RESOURCE_PATH)
def overlay_endpoint(
    req: OverlayRequest,
    payment_proof: Optional[str] = Header(default=None, alias="Payment-Proof"),
):
    if not payment_proof or not payment_proof.strip():
        return a2m_service.create_payment_required_response(RESOURCE_PATH)

    def _generate():
        try:
            return render_overlay_image(
                image_base64=req.image_base64,
                texts=req.texts,
                ratio=req.ratio,
                height=req.height,
                sizes=req.sizes,
                colors=req.colors,
                positions=req.positions,
                crop_top=req.crop_top,
                crop_bottom=req.crop_bottom,
                extend_left_enabled=req.extend_left,
                shadow=req.shadow,
                scrim=req.scrim,
                max_width=req.max_width,
                line_gap=req.line_gap,
                strict_glyphs=req.strict_glyphs,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    return a2m_service.verify_and_deliver(
        payment_proof_header=payment_proof,
        resource_id=RESOURCE_PATH,
        create_resource=_generate,
    )


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("app.main:app", host="127.0.0.1", port=port)
