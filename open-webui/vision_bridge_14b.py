"""
title: 本地 14B 统一多模态视觉桥接（Vision Bridge）
author: NWAFU Lab AI Ops
version: 1.0.0
description: 当用户在使用 Qwen2.5 14B（本地）时直接上传或粘贴图片，自动在后台调用常驻显存的 Qwen2.5-VL 7B 识别图文、公式与图表内容，再无缝交由 Qwen2.5 14B 深度推理回答。
"""

import base64
import hashlib
import io
import logging
from collections import OrderedDict
from typing import Any, Awaitable, Callable, Optional

import httpx
from PIL import Image
from pydantic import BaseModel, Field

log = logging.getLogger("vision_bridge_14b")

VISION_EXTRACT_PROMPT = (
    "你是高校科研助手的后台多模态视觉解析引擎。请客观、完整、精准地提取这张图片中的所有信息：\n"
    "1. 完整抄录图片中的全部中英文文字、标题、标签、数字与表格内容（表格可用 Markdown 格式）；\n"
    "2. 数学公式请严格使用标准 LaTeX 格式还原；\n"
    "3. 若为实验曲线图、柱状图、流程图、系统架构图、农作物/生物标本照片或界面截图，请详细说明坐标轴含义、关键数值/趋势、模块结构、异常特征及核心视觉事实。\n"
    "要求：只输出准确客观的视觉提取内容，不要寒暄、不要猜测图中没有的信息。"
)


class Filter:
    class Valves(BaseModel):
        priority: int = Field(default=0, description="过滤器执行优先级（越小越先执行）")
        ollama_chat_url: str = Field(
            default="http://ollama:11434/api/chat",
            description="Ollama 原生 /api/chat 地址（用于锁定 num_ctx 保活同驻显存）",
        )
        vision_model: str = Field(
            default="qwen2.5vl:7b",
            description="后台多模态视觉识别模型名称",
        )
        vision_num_ctx: int = Field(
            default=4096,
            description="视觉模型固定上下文长度（须与显存预热一致，避免驱逐 14B）",
        )
        max_image_side: int = Field(
            default=1600,
            description="送入视觉模型前的最大边长像素上限",
        )
        cache_size: int = Field(
            default=128,
            description="内存中缓存已识别图片的条数上限（多轮追问免重复识图）",
        )

    def __init__(self):
        self.valves = self.Valves()
        self._cache: OrderedDict[str, str] = OrderedDict()

    def _prepare_b64_jpeg(self, raw_bytes: bytes) -> str:
        with Image.open(io.BytesIO(raw_bytes)) as im:
            w, h = im.size
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                im_rgb = bg
            else:
                im_rgb = im.convert("RGB")
            max_side = self.valves.max_image_side
            if max(w, h) > max_side:
                scale = max_side / float(max(w, h))
                im_rgb = im_rgb.resize(
                    (max(1, int(w * scale)), max(1, int(h * scale))),
                    Image.Resampling.LANCZOS,
                )
            buf = io.BytesIO()
            im_rgb.save(buf, format="JPEG", quality=88, optimize=True)
            return base64.b64encode(buf.getvalue()).decode("ascii")

    def _decode_image_url(self, url: str) -> Optional[bytes]:
        if not url or not isinstance(url, str):
            return None
        if url.startswith("data:") and ";base64," in url:
            try:
                b64_part = url.split(";base64,", 1)[1]
                return base64.b64decode(b64_part)
            except Exception as exc:
                log.warning("Failed to decode data URI image: %s", exc)
                return None
        return None

    async def _recognize_image(self, client: httpx.AsyncClient, raw_bytes: bytes) -> str:
        img_hash = hashlib.sha256(raw_bytes).hexdigest()
        if img_hash in self._cache:
            self._cache.move_to_end(img_hash)
            return self._cache[img_hash]

        b64_jpeg = self._prepare_b64_jpeg(raw_bytes)
        payload = {
            "model": self.valves.vision_model,
            "stream": False,
            "keep_alive": -1,
            "options": {
                "num_ctx": self.valves.vision_num_ctx,
                "temperature": 0.1,
            },
            "messages": [
                {
                    "role": "user",
                    "content": VISION_EXTRACT_PROMPT,
                    "images": [b64_jpeg],
                }
            ],
        }
        resp = await client.post(
            self.valves.ollama_chat_url,
            headers={"Content-Type": "application/json"},
            json=payload,
        )
        resp.raise_for_status()
        text = ((resp.json().get("message") or {}).get("content") or "").strip()
        if text:
            self._cache[img_hash] = text
            while len(self._cache) > self.valves.cache_size:
                self._cache.popitem(last=False)
        return text

    async def inlet(
        self,
        body: dict,
        __user__: Optional[dict] = None,
        __event_emitter__: Optional[Callable[[dict], Awaitable[None]]] = None,
    ) -> dict:
        messages = body.get("messages")
        if not isinstance(messages, list) or not messages:
            return body

        total_images = 0
        for msg in messages:
            content = msg.get("content")
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and part.get("type") in ("image_url", "input_image"):
                        total_images += 1
            if isinstance(msg.get("images"), list) and msg.get("images"):
                total_images += len(msg["images"])

        if total_images == 0:
            return body

        if __event_emitter__:
            await __event_emitter__(
                {
                    "type": "status",
                    "data": {
                        "description": f"正在通过本地多模态视觉引擎识别 {total_images} 张图片内容...",
                        "done": False,
                    },
                }
            )

        processed = 0
        async with httpx.AsyncClient(timeout=180.0) as client:
            for msg in messages:
                content = msg.get("content")
                extracted_blocks: list[str] = []
                text_parts: list[str] = []
                had_images = False

                if isinstance(content, list):
                    for part in content:
                        if not isinstance(part, dict):
                            continue
                        ptype = part.get("type")
                        if ptype == "text":
                            t = (part.get("text") or "").strip()
                            if t:
                                text_parts.append(t)
                        elif ptype in ("image_url", "input_image"):
                            had_images = True
                            img_field = part.get("image_url")
                            url = img_field.get("url") if isinstance(img_field, dict) else (img_field or part.get("url") or "")
                            raw_bytes = self._decode_image_url(url)
                            if raw_bytes:
                                processed += 1
                                try:
                                    v_text = await self._recognize_image(client, raw_bytes)
                                    if v_text:
                                        extracted_blocks.append(f"【图片 {processed} 视觉识别内容】\n{v_text}")
                                except Exception as exc:
                                    log.exception("Vision bridge failed on image %d: %s", processed, exc)
                                    extracted_blocks.append(f"【图片 {processed} 识别失败】：{exc}")
                elif isinstance(content, str) and content.strip():
                    text_parts.append(content.strip())

                if isinstance(msg.get("images"), list) and msg.get("images"):
                    had_images = True
                    for b64_raw in msg.pop("images", []):
                        try:
                            raw_bytes = base64.b64decode(b64_raw)
                            processed += 1
                            v_text = await self._recognize_image(client, raw_bytes)
                            if v_text:
                                extracted_blocks.append(f"【图片 {processed} 视觉识别内容】\n{v_text}")
                        except Exception as exc:
                            log.exception("Vision bridge failed on raw image %d: %s", processed, exc)

                if had_images:
                    merged_sections: list[str] = []
                    if extracted_blocks:
                        merged_sections.append(
                            "以下是用户上传图片经本地多模态视觉引擎自动识别出的完整内容，请直接基于这些图文信息结合你的专业知识准确回答用户问题：\n\n"
                            + "\n\n".join(extracted_blocks)
                        )
                    user_txt = "\n".join(text_parts).strip()
                    if user_txt:
                        merged_sections.append(f"用户提问：\n{user_txt}")
                    else:
                        merged_sections.append("用户提问：\n请全面解读、总结这张图片的内容与核心要点。")
                    msg["content"] = "\n\n".join(merged_sections)

        if __event_emitter__:
            await __event_emitter__(
                {
                    "type": "status",
                    "data": {
                        "description": f"已完成 {processed} 张图片识别，正在交由 Qwen2.5 14B（本地）深度分析...",
                        "done": True,
                    },
                }
            )

        return body
