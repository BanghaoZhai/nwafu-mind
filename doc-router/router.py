import base64
import hashlib
import hmac
import io
import logging
import os
from collections import Counter
from urllib.parse import unquote

import fitz  # PyMuPDF
import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

logging.basicConfig(level=logging.INFO, format="%(asctime)s [doc-router] %(levelname)s %(message)s")
log = logging.getLogger("doc-router")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

TIKA_URL = os.getenv("TIKA_URL", "http://tika:9998/tika")
VISION_API_URL = os.getenv("VISION_API_URL", "http://ollama:11434/api/chat")
VISION_MODEL = os.getenv("VISION_MODEL", "qwen2.5vl:7b")
VISION_NUM_CTX = int(os.getenv("VISION_NUM_CTX", "4096"))
ROUTER_API_KEY = os.getenv("ROUTER_API_KEY", "").strip()
MAX_UPLOAD_BYTES = int(os.getenv("ROUTER_MAX_UPLOAD_BYTES", str(100 * 1024 * 1024)))
MAX_VISION_IMAGES = int(os.getenv("ROUTER_MAX_VISION_IMAGES", "40"))
MAX_VISION_PAGES = int(os.getenv("ROUTER_MAX_VISION_PAGES", "30"))
MIN_EMBED_IMG_PX = int(os.getenv("ROUTER_MIN_EMBED_IMG_PX", "150"))
MAX_IMG_SIDE_PX = int(os.getenv("ROUTER_MAX_IMG_SIDE_PX", "1600"))
PDF_SCANNED_TEXT_THRESHOLD = int(os.getenv("ROUTER_PDF_SCANNED_TEXT_THRESHOLD", "40"))

if not ROUTER_API_KEY:
    raise RuntimeError("ROUTER_API_KEY must be set and non-empty (fail-closed policy)")

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif")

VISION_PROMPT_IMAGE = (
    "你是高校科研知识库的文档解析助手。请完整提取这张图片中的所有中英文文字、表格和数学公式（公式用 LaTeX 格式）；"
    "如果图片是实验曲线图、流程图、系统架构图或实验装置照片，请详细描述其中的坐标轴、数据趋势、模块关系和核心结论，"
    "输出结构清晰、便于后续全文检索的中文文本。"
)

VISION_PROMPT_SLIDE = (
    "你是高校科研知识库的幻灯片与扫描件解析助手。请完整、准确地提取这张幻灯片/页面图片中的标题、全部中英文正文、要点列表、"
    "表格数据、数学公式（LaTeX 格式）以及图表/示意图中的关键信息与核心结论。不要寒暄或编造，直接输出清晰结构化的中文内容。"
)


def prepare_image_b64(img_bytes: bytes, skip_small: bool = False) -> str | None:
    """Validate, flatten alpha, resize to <= MAX_IMG_SIDE_PX, and encode as compact JPEG base64."""
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            w, h = im.size
            if skip_small and (w < MIN_EMBED_IMG_PX or h < MIN_EMBED_IMG_PX):
                return None
            if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
                rgba = im.convert("RGBA")
                bg = Image.new("RGB", rgba.size, (255, 255, 255))
                bg.paste(rgba, mask=rgba.split()[3])
                im_rgb = bg
            else:
                im_rgb = im.convert("RGB")
            if max(w, h) > MAX_IMG_SIDE_PX:
                scale = MAX_IMG_SIDE_PX / float(max(w, h))
                new_size = (max(1, int(w * scale)), max(1, int(h * scale)))
                im_rgb = im_rgb.resize(new_size, Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            im_rgb.save(buf, format="JPEG", quality=88, optimize=True)
            return base64.b64encode(buf.getvalue()).decode("ascii")
    except Exception as exc:
        log.warning("Failed to preprocess image (%d bytes): %s", len(img_bytes), exc)
        return None


async def call_vision_model(client: httpx.AsyncClient, b64_img: str, prompt: str) -> str:
    """Call Ollama native /api/chat with fixed num_ctx & keep_alive=-1 to keep 3 models co-resident in VRAM."""
    payload = {
        "model": VISION_MODEL,
        "stream": False,
        "keep_alive": -1,
        "options": {
            "num_ctx": VISION_NUM_CTX,
            "temperature": 0.1,
        },
        "messages": [
            {
                "role": "user",
                "content": prompt,
                "images": [b64_img],
            }
        ],
    }
    resp = await client.post(
        VISION_API_URL,
        headers={"Content-Type": "application/json"},
        json=payload,
    )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=resp.status_code,
            detail=f"Local Vision Model processing failed (status {resp.status_code})",
        )
    data = resp.json()
    content = (data.get("message") or {}).get("content", "")
    return content.strip()


async def call_tika(client: httpx.AsyncClient, raw_bytes: bytes) -> str:
    resp = await client.put(
        TIKA_URL,
        content=raw_bytes,
        headers={"Accept": "text/plain; charset=utf-8"},
    )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=resp.status_code,
            detail="Document parser processing failed",
        )
    return resp.content.decode("utf-8", errors="replace").strip()


def _iter_shapes_recursive(shapes):
    for shape in shapes:
        if shape.shape_type == MSO_SHAPE_TYPE.GROUP:
            yield from _iter_shapes_recursive(shape.shapes)
        else:
            yield shape


def _extract_table_md(table) -> str:
    rows_out: list[str] = []
    for row in table.rows:
        cells = [cell.text.replace("\n", " ").strip() for cell in row.cells]
        if any(cells):
            rows_out.append("| " + " | ".join(cells) + " |")
    return "\n".join(rows_out)


async def process_pptx(client: httpx.AsyncClient, raw_bytes: bytes, filename: str) -> str:
    prs = Presentation(io.BytesIO(raw_bytes))
    slides = list(prs.slides)
    total_slides = len(slides)

    # Pass 1: count image SHA-256 hashes across slides to skip repeated template logos/watermarks
    hash_slide_counts: Counter[str] = Counter()
    for slide in slides:
        seen_on_slide: set[str] = set()
        for shape in _iter_shapes_recursive(slide.shapes):
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    blob = shape.image.blob
                    h = hashlib.sha256(blob).hexdigest()
                    if h not in seen_on_slide:
                        seen_on_slide.add(h)
                        hash_slide_counts[h] += 1
                except Exception:
                    continue

    # If a presentation has >= 4 slides and an identical image appears on >= 3 slides, treat as template logo/bg
    template_hashes = {
        h for h, cnt in hash_slide_counts.items() if total_slides >= 4 and cnt >= 3
    }

    vision_cache: dict[str, str] = {}
    vision_calls = 0
    truncated_notice = False
    slide_sections: list[str] = []

    for idx, slide in enumerate(slides, start=1):
        parts: list[str] = []
        img_blobs: list[tuple[str, bytes]] = []

        for shape in _iter_shapes_recursive(slide.shapes):
            if shape.has_text_frame:
                txt = shape.text_frame.text.strip()
                if txt:
                    parts.append(txt)
            if shape.has_table:
                tbl_md = _extract_table_md(shape.table)
                if tbl_md:
                    parts.append(tbl_md)
            if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    blob = shape.image.blob
                    h = hashlib.sha256(blob).hexdigest()
                    if h not in template_hashes:
                        img_blobs.append((h, blob))
                except Exception:
                    continue

        # Speaker notes
        try:
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
                notes = slide.notes_slide.notes_text_frame.text.strip()
                if notes:
                    parts.append(f"【演讲者备注】\n{notes}")
        except Exception:
            pass

        # Vision OCR on meaningful slide images
        slide_img_idx = 0
        for h, blob in img_blobs:
            if h in vision_cache:
                v_text = vision_cache[h]
                if v_text:
                    slide_img_idx += 1
                    parts.append(f"【第 {idx} 页图 {slide_img_idx} 识别内容】\n{v_text}")
                continue
            b64_img = prepare_image_b64(blob, skip_small=True)
            if not b64_img:
                vision_cache[h] = ""
                continue
            if vision_calls >= MAX_VISION_IMAGES:
                truncated_notice = True
                continue
            vision_calls += 1
            log.info("PPTX %s: vision OCR slide %d (%d/%d)", filename, idx, vision_calls, MAX_VISION_IMAGES)
            v_text = await call_vision_model(client, b64_img, VISION_PROMPT_SLIDE)
            vision_cache[h] = v_text
            if v_text:
                slide_img_idx += 1
                parts.append(f"【第 {idx} 页图 {slide_img_idx} 识别内容】\n{v_text}")

        if parts:
            slide_sections.append(f"## 第 {idx} 页\n" + "\n\n".join(parts))

    if truncated_notice:
        slide_sections.append(
            f"> 注：本 PPT 嵌入图片较多，已自动完成前 {MAX_VISION_IMAGES} 张核心幻灯片图片的视觉识别。"
        )

    log.info("PPTX %s parsed: %d slides, %d vision OCR calls", filename, total_slides, vision_calls)
    return "\n\n---\n\n".join(slide_sections).strip()


async def process_pdf(client: httpx.AsyncClient, raw_bytes: bytes, filename: str) -> str:
    doc = fitz.open(stream=raw_bytes, filetype="pdf")
    try:
        if doc.needs_pass:
            raise HTTPException(status_code=422, detail="PDF is password-protected and cannot be parsed")

        total_pages = len(doc)
        vision_pages = 0
        truncated_notice = False
        page_sections: list[str] = []
        render_matrix = fitz.Matrix(150 / 72.0, 150 / 72.0)

        for idx, page in enumerate(doc, start=1):
            native_text = (page.get_text("text") or "").strip()
            if len(native_text) >= PDF_SCANNED_TEXT_THRESHOLD:
                page_sections.append(f"## 第 {idx} 页\n{native_text}")
            else:
                # Scanned or image-only PDF page -> render & run local vision model
                if vision_pages >= MAX_VISION_PAGES:
                    truncated_notice = True
                    if native_text:
                        page_sections.append(f"## 第 {idx} 页\n{native_text}")
                    continue
                pix = page.get_pixmap(matrix=render_matrix, alpha=False)
                png_bytes = pix.tobytes("png")
                b64_img = prepare_image_b64(png_bytes, skip_small=False)
                if not b64_img:
                    continue
                vision_pages += 1
                log.info("PDF %s: vision OCR scanned page %d/%d (%d/%d)", filename, idx, total_pages, vision_pages, MAX_VISION_PAGES)
                v_text = await call_vision_model(client, b64_img, VISION_PROMPT_SLIDE)
                combined = "\n".join(x for x in [native_text, v_text] if x).strip()
                if combined:
                    page_sections.append(f"## 第 {idx} 页（图像/扫描识别）\n{combined}")

        if truncated_notice:
            page_sections.append(
                f"> 注：本 PDF 扫描页数较多，已自动完成前 {MAX_VISION_PAGES} 页扫描页面的视觉识别。"
            )

        log.info("PDF %s parsed: %d pages, %d scanned pages OCR'd", filename, total_pages, vision_pages)
        return "\n\n---\n\n".join(page_sections).strip()
    finally:
        doc.close()


@app.get("/health")
def health():
    return {"status": "ok", "version": "2.0.0"}


@app.put("/process")
async def process_file(
    request: Request,
    authorization: str = Header(default=""),
    content_type: str = Header(default="application/octet-stream"),
    x_filename: str = Header(default="unknown"),
):
    # Fail-closed constant-time API key verification (MIND-07)
    if not ROUTER_API_KEY or not hmac.compare_digest(
        authorization or "", f"Bearer {ROUTER_API_KEY}"
    ):
        raise HTTPException(status_code=401, detail="Invalid API Key")

    # Enforce maximum request body size to prevent memory/VRAM DoS (MIND-07)
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) > MAX_UPLOAD_BYTES:
                raise HTTPException(status_code=413, detail="File exceeds size limit")
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid Content-Length")

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_UPLOAD_BYTES:
            raise HTTPException(status_code=413, detail="File exceeds size limit")
        chunks.append(chunk)
    raw_bytes = b"".join(chunks)

    filename = unquote(x_filename)
    lower_name = filename.lower()
    mime = content_type.split(";")[0].strip().lower()
    is_image = mime.startswith("image/") or lower_name.endswith(IMAGE_EXTS)
    is_pptx = (
        lower_name.endswith(".pptx")
        or mime == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    )
    is_pdf = lower_name.endswith(".pdf") or mime == "application/pdf"

    async with httpx.AsyncClient(timeout=300.0) as client:
        if is_image:
            b64_img = prepare_image_b64(raw_bytes, skip_small=False)
            if not b64_img:
                raise HTTPException(status_code=422, detail="Invalid or unreadable image file")
            text = await call_vision_model(client, b64_img, VISION_PROMPT_IMAGE)
        elif is_pptx:
            try:
                text = await process_pptx(client, raw_bytes, filename)
            except HTTPException:
                raise
            except Exception as exc:
                log.warning("PPTX native parser failed for %s (%s), falling back to Tika", filename, exc)
                text = await call_tika(client, raw_bytes)
        elif is_pdf:
            try:
                text = await process_pdf(client, raw_bytes, filename)
            except HTTPException:
                raise
            except Exception as exc:
                log.warning("PDF native parser failed for %s (%s), falling back to Tika", filename, exc)
                text = await call_tika(client, raw_bytes)
        else:
            text = await call_tika(client, raw_bytes)

    if not text:
        raise HTTPException(status_code=422, detail="Extracted content is empty")

    return {"page_content": text, "metadata": {"source": filename}}
