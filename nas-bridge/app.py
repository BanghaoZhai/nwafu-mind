import asyncio
import hashlib
import hmac
import html
import json
import logging
import mimetypes
import os
import sqlite3
import tempfile
import time
import uuid
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, unquote

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

logging.basicConfig(level=logging.INFO, format="%(asctime)s [nas-bridge] %(levelname)s %(message)s")
log = logging.getLogger("nas-bridge")

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/_nas/static", StaticFiles(directory="/app/static"), name="nas-static")

# Configuration
NAS_LAN_URL = os.getenv("NAS_LAN_URL", "http://172.16.0.171:5000").rstrip("/")
NAS_QC_URL = os.getenv("NAS_QC_URL", "https://datahub-01.cn5.quickconnect.cn").rstrip("/")
NAS_USER = os.getenv("NAS_USER", "").strip()
NAS_PASS = os.getenv("NAS_PASS", "").strip()
NAS_ALLOWED_SHARES = [
    s.strip() for s in os.getenv("NAS_ALLOWED_SHARES", "Owner,Students,Teachers,项目组").split(",") if s.strip()
]
NAS_ALLOW_ALL_USERS = os.getenv("NAS_ALLOW_ALL_USERS", "false").lower() in ("1", "true", "yes")
NAS_MAX_FILE_BYTES = int(os.getenv("NAS_MAX_FILE_BYTES", str(5 * 1024 * 1024 * 1024)))
NAS_MAX_FILES_PER_JOB = int(os.getenv("NAS_MAX_FILES_PER_JOB", "200"))


def format_limit_label(num_bytes: int) -> str:
    if num_bytes >= 1024 * 1024 * 1024:
        gb = num_bytes / (1024 * 1024 * 1024)
        return f"{int(gb)} GB" if gb.is_integer() else f"{gb:.1f} GB"
    return f"{max(1, round(num_bytes / (1024 * 1024)))} MB"


NAS_MAX_FILE_LABEL = format_limit_label(NAS_MAX_FILE_BYTES)
OWUI_INTERNAL_URL = os.getenv("OWUI_INTERNAL_URL", "http://open-webui:8080").rstrip("/")
DB_PATH = os.getenv("NAS_DB_PATH", "/data/nas_sync.db")
CSRF_SECRET = os.getenv("NAS_CSRF_SECRET", "").strip() or os.urandom(32).hex()

CST = timezone(timedelta(hours=8))

IGNORED_NAMES = {"#recycle", "@eaDir", ".DS_Store", "Thumbs.db", "desktop.ini"}
SUPPORTED_EXTS = {
    ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx",
    ".txt", ".md", ".csv", ".tsv", ".json", ".xml", ".html", ".htm", ".rtf", ".epub",
    ".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif",
    ".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".mp4", ".webm", ".mov", ".mkv",
}


# ---------------------------------------------------------------------------
# SQLite Import Ledger & Job Store
# ---------------------------------------------------------------------------
def init_db() -> None:
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    try:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS import_ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kb_id TEXT NOT NULL,
                nas_path TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                mtime INTEGER NOT NULL,
                owui_file_id TEXT NOT NULL,
                owui_dir_id TEXT DEFAULT '',
                imported_by TEXT NOT NULL,
                imported_at INTEGER NOT NULL,
                UNIQUE(kb_id, nas_path)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS import_jobs (
                job_id TEXT PRIMARY KEY,
                kb_id TEXT NOT NULL,
                kb_name TEXT NOT NULL,
                actor_email TEXT NOT NULL,
                status TEXT NOT NULL,
                total_files INTEGER NOT NULL DEFAULT 0,
                done_files INTEGER NOT NULL DEFAULT 0,
                succeeded INTEGER NOT NULL DEFAULT 0,
                skipped INTEGER NOT NULL DEFAULT 0,
                failed INTEGER NOT NULL DEFAULT 0,
                current_file TEXT DEFAULT '',
                details_json TEXT DEFAULT '[]',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    return conn


def get_ledger_map(kb_id: str) -> dict[str, dict[str, Any]]:
    if not kb_id:
        return {}
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT nas_path, file_size, mtime, owui_file_id, imported_at FROM import_ledger WHERE kb_id=?",
            (kb_id,),
        ).fetchall()
        return {r["nas_path"]: dict(r) for r in rows}
    finally:
        conn.close()


def upsert_ledger(
    kb_id: str,
    nas_path: str,
    file_size: int,
    mtime: int,
    owui_file_id: str,
    owui_dir_id: str,
    actor: str,
) -> None:
    conn = get_db()
    try:
        conn.execute(
            """
            INSERT INTO import_ledger (kb_id, nas_path, file_size, mtime, owui_file_id, owui_dir_id, imported_by, imported_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(kb_id, nas_path) DO UPDATE SET
                file_size=excluded.file_size,
                mtime=excluded.mtime,
                owui_file_id=excluded.owui_file_id,
                owui_dir_id=excluded.owui_dir_id,
                imported_by=excluded.imported_by,
                imported_at=excluded.imported_at
            """,
            (kb_id, nas_path, file_size, mtime, owui_file_id, owui_dir_id or "", actor, int(time.time())),
        )
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Strictly Read-Only Synology FileStation Client (Dual-Mode LAN -> QuickConnect)
# ---------------------------------------------------------------------------
class SynologyReadOnlyClient:
    """Strictly read-only Synology FileStation WebAPI client (list & download ONLY)."""

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._base_url: Optional[str] = None
        self._mode: str = "连接检测中"
        self._syno_token: str = ""
        self._cookies: dict[str, str] = {}
        self._last_login: float = 0.0

    async def _choose_endpoint(self) -> tuple[str, str]:
        if NAS_LAN_URL:
            try:
                async with httpx.AsyncClient(verify=False, timeout=1.2) as c:
                    r = await c.get(
                        f"{NAS_LAN_URL}/webapi/query.cgi?api=SYNO.API.Info&version=1&method=query&query=SYNO.API.Auth"
                    )
                    if r.status_code == 200 and r.json().get("success"):
                        return NAS_LAN_URL, "内网千兆直连"
            except Exception:
                pass
        return NAS_QC_URL, "QuickConnect HTTPS"

    async def _ensure_login(self, force: bool = False) -> None:
        async with self._lock:
            now = time.time()
            if not force and self._base_url and self._syno_token and (now - self._last_login < 600):
                return
            if not NAS_USER or not NAS_PASS:
                raise HTTPException(status_code=503, detail="NAS credentials not configured")
            base, mode = await self._choose_endpoint()
            async with httpx.AsyncClient(verify=False, timeout=20.0) as c:
                r = await c.post(
                    f"{base}/webapi/entry.cgi",
                    data={
                        "api": "SYNO.API.Auth",
                        "version": "7",
                        "method": "login",
                        "account": NAS_USER,
                        "passwd": NAS_PASS,
                        "session": "FileStation",
                        "format": "cookie",
                        "enable_syno_token": "yes",
                    },
                )
                r.raise_for_status()
                res = r.json()
                if not res.get("success"):
                    raise HTTPException(status_code=502, detail=f"NAS login failed: {res.get('error')}")
                self._base_url = base
                self._mode = mode
                self._syno_token = (res.get("data") or {}).get("synotoken", "")
                self._cookies = dict(r.cookies)
                self._last_login = now
                log.info("Connected to Synology NAS (%s) as %s", mode, NAS_USER)

    async def _call(
        self,
        api_name: str,
        version: int,
        method: str,
        params: dict[str, Any] | None = None,
        retry: bool = True,
    ) -> dict[str, Any]:
        # Hard safety guard: strictly read-only listing calls!
        if api_name != "SYNO.FileStation.List" or method not in ("list_share", "list"):
            raise HTTPException(status_code=403, detail="Read-only NAS client forbids non-read API calls")
        await self._ensure_login()
        data = {"api": api_name, "version": str(version), "method": method}
        if params:
            data.update(params)
        async with httpx.AsyncClient(verify=False, timeout=30.0, cookies=self._cookies) as c:
            r = await c.post(
                f"{self._base_url}/webapi/entry.cgi",
                data=data,
                headers={"X-SYNO-TOKEN": self._syno_token},
            )
            r.raise_for_status()
            res = r.json()
        if not res.get("success"):
            code = (res.get("error") or {}).get("code")
            if retry and code in (105, 106, 107, 119):
                await self._ensure_login(force=True)
                return await self._call(api_name, version, method, params=params, retry=False)
            raise HTTPException(status_code=502, detail=f"NAS API error {code}")
        return res

    def validate_path(self, path: str) -> str:
        if not path or not path.startswith("/"):
            raise HTTPException(status_code=400, detail="Invalid NAS path")
        norm = "/" + "/".join(seg for seg in path.split("/") if seg)
        if ".." in norm.split("/"):
            raise HTTPException(status_code=400, detail="Path traversal blocked")
        if norm != "/":
            top = norm.strip("/").split("/")[0]
            if NAS_ALLOWED_SHARES and top not in NAS_ALLOWED_SHARES:
                raise HTTPException(status_code=403, detail="Access to this NAS share is not allowed")
        return norm

    async def list_shares(self) -> list[dict[str, Any]]:
        res = await self._call("SYNO.FileStation.List", 2, "list_share", {"additional": '["time"]'})
        shares = []
        for s in (res.get("data") or {}).get("shares", []):
            name = s.get("name", "")
            if NAS_ALLOWED_SHARES and name not in NAS_ALLOWED_SHARES:
                continue
            shares.append(
                {
                    "name": name,
                    "path": s.get("path", f"/{name}"),
                    "isdir": True,
                    "size": 0,
                    "mtime": int(((s.get("additional") or {}).get("time") or {}).get("mtime", 0)),
                    "supported": True,
                }
            )
        return shares

    async def list_dir(self, folder_path: str) -> list[dict[str, Any]]:
        norm = self.validate_path(folder_path)
        if norm == "/":
            return await self.list_shares()
        items: list[dict[str, Any]] = []
        offset = 0
        limit = 500
        while True:
            res = await self._call(
                "SYNO.FileStation.List",
                2,
                "list",
                {
                    "folder_path": norm,
                    "offset": str(offset),
                    "limit": str(limit),
                    "sort_by": "name",
                    "sort_direction": "asc",
                    "additional": '["size","time"]',
                },
            )
            data = res.get("data") or {}
            files = data.get("files") or []
            for f in files:
                name = f.get("name", "")
                if not name or name in IGNORED_NAMES or name.startswith("~$") or name.startswith("._"):
                    continue
                isdir = bool(f.get("isdir"))
                add = f.get("additional") or {}
                size = 0 if isdir else int(add.get("size") or 0)
                mtime = int((add.get("time") or {}).get("mtime") or 0)
                ext = Path(name).suffix.lower()
                supported = True if isdir else (ext in SUPPORTED_EXTS and 0 < size <= NAS_MAX_FILE_BYTES)
                items.append(
                    {
                        "name": name,
                        "path": f.get("path", f"{norm.rstrip('/')}/{name}"),
                        "isdir": isdir,
                        "size": size,
                        "mtime": mtime,
                        "ext": ext,
                        "supported": supported,
                        "too_large": (not isdir) and size > NAS_MAX_FILE_BYTES,
                    }
                )
            total = int(data.get("total") or 0)
            offset += len(files)
            if offset >= total or not files:
                break
        items.sort(key=lambda x: (0 if x["isdir"] else 1, x["name"].lower()))
        return items

    async def walk_files(self, paths: list[str]) -> list[dict[str, Any]]:
        collected: dict[str, dict[str, Any]] = {}

        async def _recurse(p: str) -> None:
            if len(collected) >= NAS_MAX_FILES_PER_JOB:
                return
            entries = await self.list_dir(p)
            for item in entries:
                if len(collected) >= NAS_MAX_FILES_PER_JOB:
                    return
                if item["isdir"]:
                    await _recurse(item["path"])
                elif item["supported"]:
                    collected[item["path"]] = item

        for raw_p in paths:
            norm = self.validate_path(raw_p)
            if norm == "/":
                continue
            parent = str(Path(norm).parent).replace("\\", "/")
            if parent == ".":
                parent = "/"
            entries = await self.list_dir(parent)
            match = next((e for e in entries if e["path"] == norm), None)
            if not match:
                continue
            if match["isdir"]:
                await _recurse(norm)
            elif match["supported"]:
                collected[match["path"]] = match
        return list(collected.values())

    async def download_file_to_temp(self, nas_path: str, retry: bool = True) -> Path:
        """Stream a NAS file to /tmp to support multi-GB files with minimal RAM usage."""
        norm = self.validate_path(nas_path)
        await self._ensure_login()
        params = {
            "api": "SYNO.FileStation.Download",
            "version": "2",
            "method": "download",
            "path": json.dumps([norm], ensure_ascii=False),
            "mode": "download",
        }
        tmp_path = Path(tempfile.gettempdir()) / f"nas_dl_{uuid.uuid4().hex}"
        stream_timeout = httpx.Timeout(connect=30.0, read=600.0, write=600.0, pool=30.0)
        try:
            async with httpx.AsyncClient(verify=False, timeout=stream_timeout, cookies=self._cookies) as c:
                async with c.stream(
                    "GET",
                    f"{self._base_url}/webapi/entry.cgi",
                    params=params,
                    headers={"X-SYNO-TOKEN": self._syno_token},
                ) as r:
                    r.raise_for_status()
                    ctype = (r.headers.get("content-type") or "").lower()
                    total = 0
                    first_buf = bytearray()
                    with open(tmp_path, "wb") as fp:
                        async for chunk in r.aiter_bytes(chunk_size=262144):
                            if not chunk:
                                continue
                            total += len(chunk)
                            if total > NAS_MAX_FILE_BYTES:
                                raise HTTPException(
                                    status_code=413,
                                    detail=f"NAS 文件超过单文件上限（{NAS_MAX_FILE_LABEL}）",
                                )
                            if len(first_buf) < 512:
                                first_buf.extend(chunk[: 512 - len(first_buf)])
                            fp.write(chunk)

                    if "application/json" in ctype and total < 512:
                        try:
                            j = json.loads(first_buf.decode("utf-8", errors="replace"))
                            if j.get("success") is False:
                                tmp_path.unlink(missing_ok=True)
                                code = (j.get("error") or {}).get("code")
                                if retry and code in (105, 106, 107, 119):
                                    await self._ensure_login(force=True)
                                    return await self.download_file_to_temp(nas_path, retry=False)
                                raise HTTPException(status_code=502, detail=f"NAS download error {code}")
                        except HTTPException:
                            raise
                        except Exception:
                            pass
            return tmp_path
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise


nas_client = SynologyReadOnlyClient()


# ---------------------------------------------------------------------------
# Auth & Open WebUI Bridge Helpers
# ---------------------------------------------------------------------------
def make_csrf_token(email: str) -> str:
    return hmac.new(CSRF_SECRET.encode("utf-8"), email.lower().encode("utf-8"), hashlib.sha256).hexdigest()


def verify_csrf(request: Request, email: str) -> None:
    sent = request.headers.get("x-csrf-token", "")
    expected = make_csrf_token(email)
    if not sent or not hmac.compare_digest(sent, expected):
        raise HTTPException(status_code=403, detail="Invalid CSRF token")


async def get_owui_context(request: Request) -> dict[str, Any]:
    email = (request.headers.get("x-user-email") or "").strip().lower()
    raw_name = request.headers.get("x-user-name") or email
    name = unquote(raw_name)
    gw_role = (request.headers.get("x-auth-role") or "user").strip().lower()
    if not email:
        raise HTTPException(status_code=401, detail="Authentication required")

    async with httpx.AsyncClient(timeout=15.0) as c:
        r = await c.post(
            f"{OWUI_INTERNAL_URL}/api/v1/auths/signin",
            json={"email": "", "password": ""},
            headers={"X-User-Email": email, "X-User-Name": quote(name, safe="")},
        )
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail="Failed to bridge Open WebUI session")
        user_data = r.json()

    owui_role = (user_data.get("role") or "user").lower()
    is_admin = (gw_role == "admin") or (owui_role == "admin")
    if not NAS_ALLOW_ALL_USERS and not is_admin:
        raise HTTPException(status_code=403, detail="当前 NAS 资料导入功能仅对管理员开放（如需放开请联系管理员）")

    return {
        "email": email,
        "name": user_data.get("name") or name,
        "is_admin": is_admin,
        "gw_admin": gw_role == "admin",
        "token": user_data["token"],
    }


async def ensure_kb_directory_path(
    client: httpx.AsyncClient,
    token: str,
    kb_id: str,
    rel_dir_parts: list[str],
    dir_cache: dict[tuple[str, str], str],
) -> Optional[str]:
    parent_id: Optional[str] = None
    headers = {"Authorization": f"Bearer {token}"}

    for part in rel_dir_parts:
        key = (parent_id or "", part)
        if key in dir_cache:
            parent_id = dir_cache[key]
            continue

        q_params = {"page": "1"}
        if parent_id:
            q_params["directory_id"] = parent_id
        r_list = await client.get(f"{OWUI_INTERNAL_URL}/api/v1/knowledge/{kb_id}/files", params=q_params, headers=headers)
        if r_list.status_code == 200:
            for d in (r_list.json().get("directories") or []):
                if d.get("name") and d.get("id"):
                    dir_cache[(parent_id or "", d["name"])] = d["id"]

        if key in dir_cache:
            parent_id = dir_cache[key]
            continue

        r_cr = await client.post(
            f"{OWUI_INTERNAL_URL}/api/v1/knowledge/{kb_id}/dirs/create",
            json={"name": part, "parent_id": parent_id},
            headers=headers,
        )
        if r_cr.status_code == 200:
            new_id = r_cr.json().get("id")
            if new_id:
                dir_cache[key] = new_id
                parent_id = new_id
                continue

        r_list2 = await client.get(f"{OWUI_INTERNAL_URL}/api/v1/knowledge/{kb_id}/files", params=q_params, headers=headers)
        if r_list2.status_code == 200:
            for d in (r_list2.json().get("directories") or []):
                if d.get("name") == part and d.get("id"):
                    dir_cache[key] = d["id"]
                    parent_id = d["id"]
                    break
    return parent_id


# ---------------------------------------------------------------------------
# Background Import Worker
# ---------------------------------------------------------------------------
_running_tasks: dict[str, asyncio.Task] = {}
_cancel_flags: set[str] = set()


def _update_job(job_id: str, **fields: Any) -> None:
    fields["updated_at"] = int(time.time())
    cols = ", ".join(f"{k}=?" for k in fields)
    vals = list(fields.values()) + [job_id]
    conn = get_db()
    try:
        conn.execute(f"UPDATE import_jobs SET {cols} WHERE job_id=?", vals)
        conn.commit()
    finally:
        conn.close()


async def _run_import_job(
    job_id: str,
    kb_id: str,
    selected_paths: list[str],
    preserve_dirs: bool,
    skip_existing: bool,
    actor_email: str,
    owui_token: str,
) -> None:
    details: list[dict[str, Any]] = []
    succeeded = 0
    skipped = 0
    failed = 0
    done = 0

    try:
        _update_job(job_id, status="scanning", current_file="正在扫描 NAS 选中目录...")
        files = await nas_client.walk_files(selected_paths)
        total = len(files)
        _update_job(job_id, status="running", total_files=total, current_file="")
        if total == 0:
            _update_job(job_id, status="completed", current_file="未找到可导入的支持格式文件")
            return

        ledger = get_ledger_map(kb_id)
        dir_cache: dict[tuple[str, str], str] = {}
        headers = {"Authorization": f"Bearer {owui_token}"}

        ow_timeout = httpx.Timeout(connect=30.0, read=1800.0, write=1800.0, pool=30.0)
        async with httpx.AsyncClient(timeout=ow_timeout) as ow_cli:
            for item in files:
                if job_id in _cancel_flags:
                    _update_job(
                        job_id,
                        status="cancelled",
                        current_file="任务已手动取消",
                        details_json=json.dumps(details, ensure_ascii=False),
                    )
                    return

                nas_path = item["path"]
                fname = item["name"]
                fsize = item["size"]
                mtime = item["mtime"]

                _update_job(
                    job_id,
                    current_file=nas_path,
                    done_files=done,
                    succeeded=succeeded,
                    skipped=skipped,
                    failed=failed,
                )

                prev = ledger.get(nas_path)
                if skip_existing and prev and prev["file_size"] == fsize and prev["mtime"] == mtime:
                    skipped += 1
                    done += 1
                    details.append({"path": nas_path, "status": "skipped", "msg": "已导入且未变动，自动跳过"})
                    _update_job(job_id, done_files=done, skipped=skipped, details_json=json.dumps(details, ensure_ascii=False))
                    continue

                tmp_file: Optional[Path] = None
                try:
                    tmp_file = await nas_client.download_file_to_temp(nas_path)
                    mime, _ = mimetypes.guess_type(fname)
                    mime = mime or "application/octet-stream"

                    with open(tmp_file, "rb") as fp:
                        r_up = await ow_cli.post(
                            f"{OWUI_INTERNAL_URL}/api/v1/files/",
                            params={"process": "true"},
                            files={"file": (fname, fp, mime)},
                            headers=headers,
                        )
                    tmp_file.unlink(missing_ok=True)
                    tmp_file = None
                    if r_up.status_code != 200:
                        raise RuntimeError(f"上传 Open WebUI 失败 (HTTP {r_up.status_code}): {r_up.text[:180]}")
                    file_id = r_up.json().get("id")
                    if not file_id:
                        raise RuntimeError("Open WebUI 未返回有效 file_id")

                    proc_ok = False
                    proc_err = ""
                    for _ in range(1800):
                        if job_id in _cancel_flags:
                            break
                        r_st = await ow_cli.get(f"{OWUI_INTERNAL_URL}/api/v1/files/{file_id}/process/status", headers=headers)
                        if r_st.status_code == 200:
                            st_data = r_st.json()
                            st_val = st_data.get("status")
                            if st_val == "completed":
                                proc_ok = True
                                break
                            if st_val == "failed":
                                proc_err = str(st_data.get("error") or "文档解析失败")
                                break
                        await asyncio.sleep(1.0)

                    if not proc_ok:
                        raise RuntimeError(proc_err or "文档解析超时（>1800秒）")

                    dir_id: Optional[str] = None
                    if preserve_dirs:
                        parts = [p for p in nas_path.strip("/").split("/")[:-1] if p]
                        if parts:
                            dir_id = await ensure_kb_directory_path(ow_cli, owui_token, kb_id, parts, dir_cache)

                    add_payload: dict[str, Any] = {"file_id": file_id}
                    if dir_id:
                        add_payload["directory_id"] = dir_id
                    r_add = await ow_cli.post(
                        f"{OWUI_INTERNAL_URL}/api/v1/knowledge/{kb_id}/file/add",
                        json=add_payload,
                        headers=headers,
                    )
                    if r_add.status_code != 200:
                        if "duplicate" in r_add.text.lower() or "already" in r_add.text.lower():
                            upsert_ledger(kb_id, nas_path, fsize, mtime, file_id, dir_id or "", actor_email)
                            skipped += 1
                            done += 1
                            details.append({"path": nas_path, "status": "skipped", "msg": "知识库已存在相同内容，自动跳过"})
                            _update_job(job_id, done_files=done, skipped=skipped, details_json=json.dumps(details, ensure_ascii=False))
                            continue
                        raise RuntimeError(f"加入知识库失败 (HTTP {r_add.status_code}): {r_add.text[:180]}")

                    upsert_ledger(kb_id, nas_path, fsize, mtime, file_id, dir_id or "", actor_email)
                    succeeded += 1
                    done += 1
                    details.append({"path": nas_path, "status": "ok", "msg": "已解析并入库"})
                except Exception as exc:
                    if tmp_file is not None:
                        tmp_file.unlink(missing_ok=True)
                    log.warning("Import failed for %s: %s", nas_path, exc)
                    failed += 1
                    done += 1
                    details.append({"path": nas_path, "status": "error", "msg": str(exc)[:220]})

                _update_job(
                    job_id,
                    done_files=done,
                    succeeded=succeeded,
                    skipped=skipped,
                    failed=failed,
                    details_json=json.dumps(details, ensure_ascii=False),
                )

        _update_job(
            job_id,
            status="completed",
            current_file="",
            done_files=done,
            succeeded=succeeded,
            skipped=skipped,
            failed=failed,
            details_json=json.dumps(details, ensure_ascii=False),
        )
    except Exception as exc:
        log.exception("Import job %s crashed: %s", job_id, exc)
        _update_job(
            job_id,
            status="failed",
            current_file=str(exc)[:220],
            details_json=json.dumps(details, ensure_ascii=False),
        )
    finally:
        _cancel_flags.discard(job_id)
        _running_tasks.pop(job_id, None)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------
@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/_nas/health")
def health() -> dict[str, Any]:
    return {
        "status": "ok",
        "service": "nas-bridge",
        "version": "1.0.1",
        "max_file_bytes": NAS_MAX_FILE_BYTES,
        "max_file_label": NAS_MAX_FILE_LABEL,
    }


@app.get("/_nas/", response_class=HTMLResponse)
@app.get("/_nas", response_class=HTMLResponse)
async def nas_page(request: Request) -> HTMLResponse:
    try:
        ctx = await get_owui_context(request)
    except HTTPException as exc:
        if exc.status_code == 403:
            return HTMLResponse(
                status_code=403,
                content=f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>无访问权限 - 科研助手 NAS 导入</title><link rel="stylesheet" href="/_nas/static/nas.css"></head>
<body><div class="deny-box"><h2>无访问权限</h2><p>{html.escape(str(exc.detail))}</p><a class="btn primary" href="/">返回科研助手</a></div></body></html>""",
            )
        raise

    csrf = make_csrf_token(ctx["email"])
    user_name = html.escape(ctx["name"])
    user_email = html.escape(ctx["email"])
    admin_btn = '<a class="btn" href="/_gateway/admin">账号后台</a>' if ctx.get("gw_admin") else ""
    page_html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="csrf-token" content="{csrf}">
  <title>群晖 NAS 资料导入 - 科研助手</title>
  <link rel="stylesheet" href="/_nas/static/nas.css">
</head>
<body>
  <header class="topbar">
    <div class="brand">
      <span class="logo-dot">NAS</span>
      <div>
        <h1>科研助手 · 群晖 NAS 资料导入中心</h1>
        <div class="sub">群晖 Datahub-01（只读安全通道） · 当前用户：{user_name}（{user_email}）</div>
      </div>
    </div>
    <div class="top-actions">
      <span id="conn-badge" class="badge">连接检测中...</span>
      {admin_btn}
      <a class="btn primary" href="/">返回科研助手</a>
    </div>
  </header>

  <main class="container">
    <section class="card kb-bar">
      <div class="kb-left">
        <label for="kb-select">目标知识库：</label>
        <select id="kb-select"></select>
        <button id="btn-new-kb" class="btn" type="button">+ 新建知识库</button>
      </div>
      <div class="kb-opts">
        <label class="chk"><input type="checkbox" id="opt-preserve-dirs" checked> 保留 NAS 子文件夹结构</label>
        <label class="chk"><input type="checkbox" id="opt-skip-existing" checked> 自动跳过已导入且未变动文件</label>
      </div>
    </section>

    <section id="new-kb-panel" class="card new-kb hidden">
      <input id="new-kb-name" type="text" placeholder="新知识库名称（例如：肉牛项目知识库）" maxlength="60">
      <input id="new-kb-desc" type="text" placeholder="简介说明（选填）" maxlength="120">
      <button id="btn-create-kb" class="btn primary" type="button">确认创建</button>
      <button id="btn-cancel-kb" class="btn" type="button">取消</button>
    </section>

    <section id="job-panel" class="card job-card hidden">
      <div class="job-head">
        <div>
          <strong id="job-title">导入任务进行中...</strong>
          <span id="job-stats" class="job-stats"></span>
        </div>
        <div class="job-actions">
          <button id="btn-cancel-job" class="btn danger hidden" type="button">取消任务</button>
          <button id="btn-toggle-log" class="btn" type="button">展开明细</button>
        </div>
      </div>
      <div class="progress-wrap"><div id="job-progress-bar" class="progress-bar"></div></div>
      <div id="job-current" class="job-current"></div>
      <div id="job-log" class="job-log hidden"></div>
    </section>

    <section class="card browser-card">
      <div class="browser-toolbar">
        <div id="breadcrumbs" class="breadcrumbs"></div>
        <div class="toolbar-right">
          <input id="search-input" type="search" placeholder="筛选当前目录文件名...">
          <button id="btn-refresh" class="btn" type="button">刷新</button>
          <button id="btn-import" class="btn primary" type="button" disabled>一键导入选中项 (0)</button>
        </div>
      </div>

      <div id="toast" class="toast hidden"></div>

      <div class="table-wrap">
        <table class="file-table">
          <thead>
            <tr>
              <th class="col-chk"><input type="checkbox" id="chk-all" aria-label="全选"></th>
              <th>名称（支持勾选单个文件或整文件夹）</th>
              <th class="col-size">大小</th>
              <th class="col-time">修改时间</th>
              <th class="col-status">导入状态</th>
            </tr>
          </thead>
          <tbody id="file-tbody">
            <tr><td colspan="5" class="empty">正在连接群晖 NAS...</td></tr>
          </tbody>
        </table>
      </div>
      <div class="footer-tip">
        提示：本页面采用只读方式读取群晖 NAS，绝不会修改或删除 NAS 原始文件。支持 PDF（含扫描版）、PPTX（含图片版）、Word、Excel、图片及音视频文件自动解析入库（单文件上限 {NAS_MAX_FILE_LABEL}）。
      </div>
    </section>
  </main>

  <script src="/_nas/static/nas.js" defer></script>
</body>
</html>"""
    return HTMLResponse(content=page_html)


@app.get("/_nas/api/kbs")
async def api_list_kbs(request: Request) -> JSONResponse:
    ctx = await get_owui_context(request)
    async with httpx.AsyncClient(timeout=15.0) as c:
        r = await c.get(f"{OWUI_INTERNAL_URL}/api/v1/knowledge/", headers={"Authorization": f"Bearer {ctx['token']}"})
        if r.status_code != 200:
            raise HTTPException(status_code=502, detail="无法获取 Open WebUI 知识库列表")
        data = r.json()
    raw_items = data.get("items", data) if isinstance(data, dict) else data
    kbs = [
        {
            "id": k["id"],
            "name": k.get("name", "未命名知识库"),
            "description": k.get("description", ""),
            "file_count": k.get("file_count", 0),
        }
        for k in raw_items
        if k.get("write_access", True)
    ]
    return JSONResponse({"kbs": kbs, "nas_mode": nas_client._mode})


@app.post("/_nas/api/kbs")
async def api_create_kb(request: Request) -> JSONResponse:
    ctx = await get_owui_context(request)
    verify_csrf(request, ctx["email"])
    body = await request.json()
    name = (body.get("name") or "").strip()
    desc = (body.get("description") or "由群晖 NAS 导入创建").strip()
    if not name or len(name) > 80:
        raise HTTPException(status_code=400, detail="知识库名称不能为空且不超过 80 字")
    async with httpx.AsyncClient(timeout=15.0) as c:
        r = await c.post(
            f"{OWUI_INTERNAL_URL}/api/v1/knowledge/create",
            json={"name": name, "description": desc},
            headers={"Authorization": f"Bearer {ctx['token']}"},
        )
        if r.status_code != 200:
            raise HTTPException(status_code=r.status_code, detail=r.text[:200])
        kb = r.json()
    return JSONResponse({"id": kb["id"], "name": kb["name"], "description": kb.get("description", "")})


@app.get("/_nas/api/list")
async def api_list_nas(request: Request, path: str = "/", kb_id: str = "") -> JSONResponse:
    await get_owui_context(request)
    norm = nas_client.validate_path(path)
    items = await nas_client.list_dir(norm)
    ledger = get_ledger_map(kb_id) if kb_id else {}

    out = []
    for it in items:
        status = "dir"
        if not it["isdir"]:
            if not it["supported"]:
                status = "too_large" if it.get("too_large") else "unsupported"
            else:
                prev = ledger.get(it["path"])
                if not prev:
                    status = "new"
                elif prev["file_size"] == it["size"] and prev["mtime"] == it["mtime"]:
                    status = "imported"
                else:
                    status = "updated"
        mtime_str = ""
        if it["mtime"] > 0:
            mtime_str = datetime.fromtimestamp(it["mtime"], tz=CST).strftime("%Y-%m-%d %H:%M")
        out.append({**it, "sync_status": status, "mtime_str": mtime_str})

    return JSONResponse({
        "path": norm,
        "mode": nas_client._mode,
        "max_file_label": NAS_MAX_FILE_LABEL,
        "items": out,
    })


@app.post("/_nas/api/import")
async def api_start_import(request: Request) -> JSONResponse:
    ctx = await get_owui_context(request)
    verify_csrf(request, ctx["email"])
    body = await request.json()
    kb_id = (body.get("kb_id") or "").strip()
    kb_name = (body.get("kb_name") or kb_id).strip()
    paths = body.get("paths") or []
    preserve_dirs = bool(body.get("preserve_dirs", True))
    skip_existing = bool(body.get("skip_existing", True))

    if not kb_id:
        raise HTTPException(status_code=400, detail="请先选择目标知识库")
    if not isinstance(paths, list) or not paths:
        raise HTTPException(status_code=400, detail="请至少勾选一个文件或文件夹")
    validated = [nas_client.validate_path(p) for p in paths if isinstance(p, str)]
    if not validated:
        raise HTTPException(status_code=400, detail="未包含有效路径")

    job_id = uuid.uuid4().hex[:12]
    now = int(time.time())
    conn = get_db()
    try:
        conn.execute(
            """
            INSERT INTO import_jobs (job_id, kb_id, kb_name, actor_email, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'queued', ?, ?)
            """,
            (job_id, kb_id, kb_name, ctx["email"], now, now),
        )
        conn.commit()
    finally:
        conn.close()

    task = asyncio.create_task(
        _run_import_job(job_id, kb_id, validated, preserve_dirs, skip_existing, ctx["email"], ctx["token"])
    )
    _running_tasks[job_id] = task
    return JSONResponse({"job_id": job_id, "status": "queued"})


@app.get("/_nas/api/jobs")
async def api_list_jobs(request: Request) -> JSONResponse:
    await get_owui_context(request)
    conn = get_db()
    try:
        rows = conn.execute("SELECT * FROM import_jobs ORDER BY created_at DESC LIMIT 5").fetchall()
        jobs = []
        for r in rows:
            d = dict(r)
            d["details"] = json.loads(d.pop("details_json", "[]") or "[]")
            jobs.append(d)
    finally:
        conn.close()
    return JSONResponse({"jobs": jobs})


@app.get("/_nas/api/jobs/{job_id}")
async def api_get_job(request: Request, job_id: str) -> JSONResponse:
    await get_owui_context(request)
    conn = get_db()
    try:
        row = conn.execute("SELECT * FROM import_jobs WHERE job_id=?", (job_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Job not found")
        d = dict(row)
        d["details"] = json.loads(d.pop("details_json", "[]") or "[]")
    finally:
        conn.close()
    return JSONResponse(d)


@app.post("/_nas/api/jobs/{job_id}/cancel")
async def api_cancel_job(request: Request, job_id: str) -> JSONResponse:
    ctx = await get_owui_context(request)
    verify_csrf(request, ctx["email"])
    _cancel_flags.add(job_id)
    return JSONResponse({"status": "cancelling", "job_id": job_id})
