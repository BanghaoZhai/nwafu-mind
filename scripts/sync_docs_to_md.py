#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Syncs the 3 Desktop Word (.docx) documents into:
  1. docs/word/*.docx  (direct downloadable Word copies)
  2. docs/DEPLOY.md, docs/FEATURES.md, docs/TROUBLESHOOTING.md (clean GitHub Markdown)
Also runs a strict automated secret-leak scanner across the entire repository
(both text files and .docx XML content) before returning exit code 0.
"""
import re
import shutil
import sys
import zipfile
from pathlib import Path
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph

REPO_ROOT = Path(__file__).resolve().parent.parent
DESKTOP_DIR = Path(r"C:\Users\bhz\Desktop\知识库软件调研")
DOCS_DIR = REPO_ROOT / "docs"
WORD_DIR = DOCS_DIR / "word"

DOC_MAP = [
    ("科研助手_从0完整部署手册.docx", "DEPLOY.md"),
    ("科研助手_不同功能的实现.docx", "FEATURES.md"),
    ("科研助手_部署安全加固与运维排障全记录.docx", "TROUBLESHOOTING.md"),
]

# Generic secret patterns that MUST NEVER appear in any committed file
FORBIDDEN_REGEXES = [
    (re.compile(r"ROUTER_API_KEY=(?!CHANGE_ME)[0-9a-fA-F]{16,}"), "Real ROUTER_API_KEY value"),
    (re.compile(r"NAS_CSRF_SECRET=(?!CHANGE_ME)[0-9a-fA-F]{16,}"), "Real NAS_CSRF_SECRET value"),
    (re.compile(r"NAS_PASS=(?!CHANGE_ME|<|&lt;|\$\{)\S+"), "Real NAS_PASS value"),
    (re.compile(r"ADMIN_INIT_PASSWORD=(?!CHANGE_ME|<|&lt;|\$\{)\S+"), "Real ADMIN_INIT_PASSWORD value"),
    (re.compile(r"AUDIT_INIT_PASSWORD=(?!CHANGE_ME|<|&lt;|\$\{)\S+"), "Real AUDIT_INIT_PASSWORD value"),
    (re.compile(r"secret_key:\s*['\"]?[0-9a-fA-F]{32,}['\"]?"), "Real SearXNG secret_key"),
    (re.compile(r"sk-[A-Za-z0-9]{20,}"), "OpenAI/DeepSeek API key"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"), "Private key block"),
    (re.compile(r"\b[A-Z2-7]{32}\b"), "Possible 32-char Base32 TOTP secret"),
]


def iter_block_items(doc: Document):
    body = doc.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def cell_bg_hex(cell) -> str:
    shd = cell._tc.xpath(".//w:shd/@w:fill")
    return (shd[0] if shd else "").upper()


def is_monospace_cell(cell) -> bool:
    for p in cell.paragraphs:
        for r in p.runs:
            if r.font.name and r.font.name.lower() in ("consolas", "courier new", "menlo", "monospace"):
                return True
    return False


def escape_md_cell(text: str) -> str:
    text = text.replace("|", "\\|").strip()
    return "<br>".join(line.strip() for line in text.splitlines() if line.strip())


def para_font_size(para: Paragraph) -> float:
    for r in para.runs:
        if r.font.size:
            return r.font.size.pt
    return 9.8


def docx_to_markdown(docx_path: Path) -> str:
    doc = Document(str(docx_path))
    lines: list[str] = []
    title_emitted = False

    for block in iter_block_items(doc):
        if isinstance(block, Paragraph):
            txt = block.text.strip()
            if not txt:
                continue
            sz = para_font_size(block)
            is_bold = any(r.bold for r in block.runs if r.text.strip())

            # Document main title
            if not title_emitted and sz >= 15.0:
                clean_title = " — ".join(x.strip() for x in txt.splitlines() if x.strip())
                lines.append(f"# {clean_title}\n")
                title_emitted = True
                continue
            if not title_emitted and sz >= 12.0 and ("西北农林" in txt or "课题组" in txt):
                lines.append(f"> **{txt}**\n")
                continue
            if sz >= 12.4 and is_bold:
                lines.append(f"\n## {txt}\n")
                continue
            if (sz >= 10.4 and is_bold) or re.match(r"^(F\d{2}|P\d{2}|\d+\.\d+)\s+", txt):
                lines.append(f"\n### {txt}\n")
                continue
            if txt.startswith("• "):
                body = txt[2:].strip()
                # Preserve bold prefix if first two runs had bold prefix
                if "：" in body and body.index("：") < 32:
                    k, v = body.split("：", 1)
                    lines.append(f"- **{k}**：{v}")
                else:
                    lines.append(f"- {body}")
                continue
            if sz <= 9.6 and ("|" in txt or "版本：" in txt or "记录周期：" in txt or "文档定位：" in txt):
                lines.append(f"> {txt}\n")
                continue

            # Regular paragraph (preserve bold prefix when present)
            parts = []
            for r in block.runs:
                t = r.text
                if not t:
                    continue
                if r.bold and len(t.strip()) > 0 and len(block.runs) > 1:
                    parts.append(f"**{t}**")
                else:
                    parts.append(t)
            joined = "".join(parts).strip()
            if joined:
                lines.append(f"{joined}\n")

        elif isinstance(block, Table):
            nrows = len(block.rows)
            ncols = len(block.columns)
            if nrows == 1 and ncols == 1:
                cell = block.rows[0].cells[0]
                bg = cell_bg_hex(cell)
                raw = "\n".join(p.text for p in cell.paragraphs).strip()
                if not raw:
                    continue
                if is_monospace_cell(cell) or bg == "F1F5F9":
                    lines.append(f"\n```bash\n{raw}\n```\n")
                else:
                    quoted = "\n".join(f"> {ln}" for ln in raw.splitlines())
                    lines.append(f"\n{quoted}\n")
                continue

            # Multi-cell table -> standard GitHub Markdown table
            rows_data = []
            for row in block.rows:
                rows_data.append([escape_md_cell(c.text) for c in row.cells])
            if not rows_data:
                continue
            header = rows_data[0]
            lines.append("")
            lines.append("| " + " | ".join(header) + " |")
            lines.append("| " + " | ".join(["---"] * len(header)) + " |")
            for r in rows_data[1:]:
                if len(r) < len(header):
                    r += [""] * (len(header) - len(r))
                lines.append("| " + " | ".join(r[: len(header)]) + " |")
            lines.append("")

    md = "\n".join(lines)
    md = re.sub(r"\n{3,}", "\n\n", md).strip() + "\n"
    return md


def scan_repo_for_secrets() -> list[str]:
    findings: list[str] = []
    for p in sorted(REPO_ROOT.rglob("*")):
        if not p.is_file():
            continue
        if ".git" in p.parts or p.name == "sync_docs_to_md.py":
            continue
        rel = p.relative_to(REPO_ROOT).as_posix()

        # Check forbidden filenames
        if p.name == ".env" or p.name.startswith("MEMORY_") or p.suffix in (".db", ".sqlite", ".sqlite3"):
            findings.append(f"[FORBIDDEN FILE] {rel}")
            continue

        content_blobs: list[str] = []
        if p.suffix.lower() == ".docx":
            try:
                with zipfile.ZipFile(p, "r") as zf:
                    for zn in zf.namelist():
                        if zn.endswith(".xml"):
                            content_blobs.append(zf.read(zn).decode("utf-8", errors="ignore"))
            except Exception as exc:
                findings.append(f"[DOCX READ ERR] {rel}: {exc}")
        else:
            try:
                content_blobs.append(p.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                continue

        joined = "\n".join(content_blobs)
        for rx, desc in FORBIDDEN_REGEXES:
            if rx.search(joined):
                findings.append(f"[SECRET REGEX] {rel} matched {desc}")
    return findings


def main() -> int:
    DOCS_DIR.mkdir(parents=True, exist_ok=True)
    WORD_DIR.mkdir(parents=True, exist_ok=True)

    for docx_name, md_name in DOC_MAP:
        src = DESKTOP_DIR / docx_name
        if not src.exists():
            print(f"ERROR: Missing desktop doc: {src}", file=sys.stderr)
            return 1
        dst_word = WORD_DIR / docx_name
        shutil.copy2(src, dst_word)
        md_content = docx_to_markdown(src)
        dst_md = DOCS_DIR / md_name
        dst_md.write_text(md_content, encoding="utf-8")
        print(f"Synced {docx_name} -> docs/word/ + docs/{md_name} ({len(md_content)} chars)")

    findings = scan_repo_for_secrets()
    if findings:
        print("\nSECRET SCAN FAILED!! Blocking commit/push:", file=sys.stderr)
        for f in findings:
            print("  ", f, file=sys.stderr)
        return 2

    print("\nSECRET SCAN PASSED: 0 leaks across all files (including .docx XML)!")
    return 0


if __name__ == "__main__":
    sys.exit(main())
