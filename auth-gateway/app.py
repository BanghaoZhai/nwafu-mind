import asyncio
import base64
import hashlib
import hmac
import html
import io
import ipaddress
import json
import logging
import os
import random
import secrets
import sqlite3
import sys
import time
import urllib.request
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import quote

import pyotp
import qrcode
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# Structured JSON Audit Logger (stdout -> Docker log driver / SIEM) (MIND-01)
# ---------------------------------------------------------------------------
audit_logger = logging.getLogger("auth_gateway.audit")
audit_logger.setLevel(logging.INFO)
if not audit_logger.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    audit_logger.addHandler(_handler)
audit_logger.propagate = False

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
if os.path.isdir(STATIC_DIR):
    app.mount("/_gateway/static", StaticFiles(directory=STATIC_DIR), name="gw_static")

# ---------------------------------------------------------------------------
# Configuration (Zero hardcoded credentials or real identities) (MIND-10)
# ---------------------------------------------------------------------------
DB_PATH = os.getenv("AUTH_DB_PATH", "/data/auth.db")
APP_NAME = os.getenv("APP_NAME", "科研助手")
TOTP_ISSUER = os.getenv("TOTP_ISSUER", "NWAFU-Mind")
# Secure-by-default: mandatory TOTP 2FA enabled unless explicitly toggled off via REQUIRE_TOTP=false
REQUIRE_TOTP = os.getenv("REQUIRE_TOTP", "true").strip().lower() not in (
    "0",
    "false",
    "no",
    "off",
)
IDLE_TIMEOUT_SEC = int(os.getenv("SESSION_IDLE_TIMEOUT", str(2 * 3600)))
ABS_TIMEOUT_SEC = int(os.getenv("SESSION_ABS_TIMEOUT", str(12 * 3600)))
PENDING_TTL_SEC = int(os.getenv("PENDING_TTL_SEC", "300"))
CAPTCHA_TTL_SEC = int(os.getenv("CAPTCHA_TTL_SEC", "300"))
MAX_FAILURES = int(os.getenv("MAX_FAILURES", "5"))
IP_SPRAY_MAX_FAILURES = int(os.getenv("IP_SPRAY_MAX_FAILURES", "15"))
LOCKOUT_SEC = int(os.getenv("LOCKOUT_SEC", str(15 * 60)))
REG_DAILY_IP_LIMIT = int(os.getenv("REG_DAILY_IP_LIMIT", "5"))
ALLOWED_EMAIL_DOMAINS = [
    d.strip().lower()
    for d in os.getenv("ALLOWED_EMAIL_DOMAINS", "nwafu.edu.cn").split(",")
    if d.strip()
]

# Secure-by-default cookie policy: "always" enforces Secure=True regardless of headers (MIND-03)
# Set COOKIE_SECURE_MODE=auto only during temporary pre-DNS intranet HTTP review.
COOKIE_SECURE_MODE = os.getenv("COOKIE_SECURE_MODE", "always").strip().lower()

# Trusted reverse proxy CIDR list; headers from non-trusted peers are ignored (MIND-03)
TRUSTED_PROXY_NETS = []
for _cidr in os.getenv("TRUSTED_PROXIES", "172.16.0.0/12").split(","):
    _cidr = _cidr.strip()
    if _cidr:
        try:
            TRUSTED_PROXY_NETS.append(ipaddress.ip_network(_cidr, strict=False))
        except ValueError:
            pass

ADMIN_INIT_EMAIL = os.getenv("ADMIN_INIT_EMAIL", "").strip().lower()
ADMIN_INIT_NAME = os.getenv("ADMIN_INIT_NAME", "").strip()
ADMIN_INIT_PASSWORD = os.getenv("ADMIN_INIT_PASSWORD", "")
AUDIT_INIT_EMAIL = os.getenv("AUDIT_INIT_EMAIL", "").strip().lower()
AUDIT_INIT_NAME = os.getenv("AUDIT_INIT_NAME", "").strip()
AUDIT_INIT_PASSWORD = os.getenv("AUDIT_INIT_PASSWORD", "")
AUDIT_INIT_TOTP_BOUND = 1 if os.getenv("AUDIT_INIT_TOTP_BOUND", "0") == "1" else 0

OWUI_INTERNAL_URL = os.getenv("OWUI_INTERNAL_URL", "http://open-webui:8080").rstrip("/")
COOKIE_SESSION = "_gw_session"
COOKIE_PENDING = "_gw_pending"
COOKIE_CSRF = "_gw_csrf"

ph = PasswordHasher()
# Precomputed dummy hash to equalize timing on unknown usernames (MIND-09)
_DUMMY_HASH = ph.hash("DummyTimingEqualizer#9kQ!")
_CSRF_SECRET_CACHE: Optional[str] = None


# ---------------------------------------------------------------------------
# Database & Schema Migration Helpers
# ---------------------------------------------------------------------------
def get_db() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_db() -> None:
    global _CSRF_SECRET_CACHE
    conn = get_db()
    cur = conn.cursor()
    cur.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            username TEXT UNIQUE NOT NULL,
            name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL DEFAULT 'user',
            enabled INTEGER NOT NULL DEFAULT 0,
            totp_secret TEXT NOT NULL,
            totp_bound INTEGER NOT NULL DEFAULT 0,
            last_totp_step INTEGER NOT NULL DEFAULT 0,
            must_change_password INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            created_at INTEGER NOT NULL,
            last_active INTEGER NOT NULL,
            ip TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS pending_auth (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            purpose TEXT NOT NULL DEFAULT 'login',
            expires_at INTEGER NOT NULL,
            ip TEXT,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS rate_limits (
            key TEXT PRIMARY KEY,
            failures INTEGER NOT NULL DEFAULT 0,
            locked_until INTEGER NOT NULL DEFAULT 0,
            updated_at INTEGER NOT NULL
        );

        CREATE TABLE IF NOT EXISTS captchas (
            captcha_id TEXT PRIMARY KEY,
            answer_hash TEXT NOT NULL,
            expires_at INTEGER NOT NULL,
            ip TEXT
        );

        CREATE TABLE IF NOT EXISTS audit_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts INTEGER NOT NULL,
            event_type TEXT NOT NULL,
            actor_id INTEGER,
            actor_email TEXT,
            target_id INTEGER,
            target_email TEXT,
            ip TEXT NOT NULL,
            user_agent TEXT,
            result TEXT NOT NULL,
            detail TEXT
        );
        CREATE INDEX IF NOT EXISTS idx_audit_logs_ts ON audit_logs(ts);
        CREATE INDEX IF NOT EXISTS idx_audit_logs_event ON audit_logs(event_type);

        CREATE TABLE IF NOT EXISTS app_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        """
    )

    # Non-destructive migration for existing databases
    cols = {r["name"] for r in cur.execute("PRAGMA table_info(users)").fetchall()}
    if "must_change_password" not in cols:
        cur.execute("ALTER TABLE users ADD COLUMN must_change_password INTEGER NOT NULL DEFAULT 0")

    # Persistent CSRF signing secret (env override or auto-generated once in SQLite)
    env_csrf = os.getenv("CSRF_SECRET", "").strip()
    if env_csrf:
        _CSRF_SECRET_CACHE = env_csrf
    else:
        row = cur.execute("SELECT value FROM app_meta WHERE key='csrf_secret'").fetchone()
        if row:
            _CSRF_SECRET_CACHE = row["value"]
        else:
            sec = secrets.token_hex(32)
            cur.execute("INSERT INTO app_meta (key, value) VALUES ('csrf_secret', ?)", (sec,))
            _CSRF_SECRET_CACHE = sec

    now = int(time.time())

    # Bootstrap admin ONLY when explicitly provided via deployment environment
    if ADMIN_INIT_EMAIL and ADMIN_INIT_PASSWORD:
        if not cur.execute("SELECT 1 FROM users WHERE email=?", (ADMIN_INIT_EMAIL,)).fetchone():
            uname = ADMIN_INIT_EMAIL.split("@")[0].lower()
            errs = validate_password_policy(ADMIN_INIT_PASSWORD, uname, ADMIN_INIT_EMAIL)
            if errs:
                raise RuntimeError(f"Invalid ADMIN_INIT_PASSWORD: {errs}")
            cur.execute(
                """
                INSERT INTO users (
                    email, username, name, password_hash, role, enabled,
                    totp_secret, totp_bound, last_totp_step, must_change_password,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, 'admin', 1, ?, 0, 0, 0, ?, ?)
                """,
                (
                    ADMIN_INIT_EMAIL,
                    uname,
                    ADMIN_INIT_NAME or uname,
                    ph.hash(ADMIN_INIT_PASSWORD),
                    pyotp.random_base32(),
                    now,
                    now,
                ),
            )

    # Optional audit account bootstrap (defaults to totp_bound=0 for first-login QR bind)
    if AUDIT_INIT_EMAIL and AUDIT_INIT_PASSWORD:
        if not cur.execute("SELECT 1 FROM users WHERE email=?", (AUDIT_INIT_EMAIL,)).fetchone():
            uname = AUDIT_INIT_EMAIL.split("@")[0].lower()
            errs = validate_password_policy(AUDIT_INIT_PASSWORD, uname, AUDIT_INIT_EMAIL)
            if errs:
                raise RuntimeError(f"Invalid AUDIT_INIT_PASSWORD: {errs}")
            cur.execute(
                """
                INSERT INTO users (
                    email, username, name, password_hash, role, enabled,
                    totp_secret, totp_bound, last_totp_step, must_change_password,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, 'user', 1, ?, ?, 0, 0, ?, ?)
                """,
                (
                    AUDIT_INIT_EMAIL,
                    uname,
                    AUDIT_INIT_NAME or uname,
                    ph.hash(AUDIT_INIT_PASSWORD),
                    pyotp.random_base32(),
                    AUDIT_INIT_TOTP_BOUND,
                    now,
                    now,
                ),
            )

    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Audit Logging (SQLite + JSON stdout) (MIND-01)
# ---------------------------------------------------------------------------
def log_audit(
    conn: sqlite3.Connection,
    event_type: str,
    request: Request,
    result: str,
    actor: Optional[sqlite3.Row] = None,
    target: Optional[sqlite3.Row] = None,
    actor_email: str = "",
    target_email: str = "",
    detail: str = "",
) -> None:
    now = int(time.time())
    ip = get_client_ip(request)
    ua = (request.headers.get("user-agent") or "")[:240]
    a_id = actor["id"] if actor else None
    a_email = (actor["email"] if actor else actor_email) or ""
    t_id = target["id"] if target else None
    t_email = (target["email"] if target else target_email) or ""

    conn.execute(
        """
        INSERT INTO audit_logs (
            ts, event_type, actor_id, actor_email, target_id, target_email,
            ip, user_agent, result, detail
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (now, event_type, a_id, a_email, t_id, t_email, ip, ua, result, detail[:500]),
    )
    conn.commit()

    payload = {
        "timestamp": datetime.fromtimestamp(now, tz=timezone.utc).isoformat(),
        "service": "auth-gateway",
        "event": event_type,
        "result": result,
        "actor_id": a_id,
        "actor_email": a_email,
        "target_id": t_id,
        "target_email": t_email,
        "ip": ip,
        "user_agent": ua,
        "detail": detail[:500],
    }
    audit_logger.info(json.dumps(payload, ensure_ascii=False))


# ---------------------------------------------------------------------------
# Trusted Proxy IP & Protocol Cleansing (MIND-03)
# ---------------------------------------------------------------------------
def _is_trusted_proxy_ip(ip_str: str) -> bool:
    if not ip_str:
        return False
    try:
        addr = ipaddress.ip_address(ip_str.strip())
    except ValueError:
        return False
    return any(addr in net for net in TRUSTED_PROXY_NETS)


def get_client_ip(request: Request) -> str:
    peer = request.client.host if request.client else ""
    # Only honor proxy headers when the direct TCP peer is a trusted proxy (e.g. nginx)
    if _is_trusted_proxy_ip(peer):
        xri = (request.headers.get("x-real-ip") or "").strip()
        if xri and not _is_trusted_proxy_ip(xri):
            return xri
        xff = (request.headers.get("x-forwarded-for") or "").strip()
        if xff:
            # Take the rightmost non-trusted proxy hop (unforgeable by client)
            hops = [h.strip() for h in xff.split(",") if h.strip()]
            for hop in reversed(hops):
                if not _is_trusted_proxy_ip(hop):
                    return hop
            if hops:
                return hops[-1]
        if xri:
            return xri
    return peer or "unknown"


def is_https(request: Request) -> bool:
    if COOKIE_SECURE_MODE == "always":
        return True
    peer = request.client.host if request.client else ""
    if _is_trusted_proxy_ip(peer):
        xfp = (request.headers.get("x-forwarded-proto") or "").strip()
        if xfp:
            # Rightmost value written by trusted proxy
            return xfp.split(",")[-1].strip().lower() == "https"
    return request.url.scheme == "https"


# ---------------------------------------------------------------------------
# CSRF Protection (Signed Double-Submit Cookie + Form Token) (MIND-11)
# ---------------------------------------------------------------------------
def _get_csrf_secret() -> str:
    global _CSRF_SECRET_CACHE
    if not _CSRF_SECRET_CACHE:
        init_db()
    return _CSRF_SECRET_CACHE or ""


def compute_csrf_token(cookie_val: str) -> str:
    return hmac.new(
        _get_csrf_secret().encode("utf-8"),
        cookie_val.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def prepare_csrf(request: Request) -> tuple[str, bool, str]:
    cval = (request.cookies.get(COOKIE_CSRF) or "").strip()
    is_new = False
    if len(cval) < 24:
        cval = secrets.token_urlsafe(32)
        is_new = True
    return cval, is_new, compute_csrf_token(cval)


def attach_csrf_cookie(response: Response, request: Request, cval: str, is_new: bool) -> None:
    if is_new or COOKIE_CSRF not in request.cookies:
        set_cookie_safe(response, request, COOKIE_CSRF, cval, max_age=ABS_TIMEOUT_SEC)


def verify_csrf(request: Request, data: dict) -> bool:
    cval = (request.cookies.get(COOKIE_CSRF) or "").strip()
    submitted = (
        data.get("csrf_token") or request.headers.get("x-csrf-token") or ""
    ).strip()
    if not cval or not submitted:
        return False
    expected = compute_csrf_token(cval)
    return hmac.compare_digest(submitted, expected)


# ---------------------------------------------------------------------------
# Offline Image Captcha (Pillow) (MIND-04 & Web Scan Brute-Force Protection)
# ---------------------------------------------------------------------------
_CAPTCHA_CHARS = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"


def create_captcha(conn: sqlite3.Connection, ip: str) -> tuple[str, str]:
    now = int(time.time())
    conn.execute("DELETE FROM captchas WHERE expires_at < ?", (now,))
    code = "".join(secrets.choice(_CAPTCHA_CHARS) for _ in range(4))
    cid = secrets.token_urlsafe(24)
    ahash = hashlib.sha256(f"{cid}:{code.lower()}".encode("utf-8")).hexdigest()
    conn.execute(
        "INSERT INTO captchas (captcha_id, answer_hash, expires_at, ip) VALUES (?, ?, ?, ?)",
        (cid, ahash, now + CAPTCHA_TTL_SEC, ip),
    )
    conn.commit()

    # Render distorted PNG offline using Pillow
    w, h = 132, 42
    img = Image.new("RGB", (w, h), (15, 23, 42))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.load_default(size=24)
    except TypeError:
        font = ImageFont.load_default()

    # Background noise lines & dots
    for _ in range(6):
        x1, y1 = random.randint(0, w), random.randint(0, h)
        x2, y2 = random.randint(0, w), random.randint(0, h)
        draw.line((x1, y1, x2, y2), fill=(51, 65, 85), width=1)
    for _ in range(45):
        draw.point(
            (random.randint(0, w - 1), random.randint(0, h - 1)),
            fill=(71, 85, 105),
        )

    palette = [(56, 189, 248), (74, 222, 128), (250, 204, 21), (248, 113, 113), (192, 132, 252)]
    for idx, ch in enumerate(code):
        x = 12 + idx * 29 + random.randint(-3, 3)
        y = random.randint(4, 10)
        draw.text((x, y), ch, fill=random.choice(palette), font=font)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    data_uri = "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
    return cid, data_uri


def verify_captcha(conn: sqlite3.Connection, captcha_id: str, user_code: str) -> bool:
    cid = (captcha_id or "").strip()
    uc = (user_code or "").strip().lower()
    if not cid or not uc:
        return False
    now = int(time.time())
    row = conn.execute(
        "SELECT answer_hash, expires_at FROM captchas WHERE captcha_id=?", (cid,)
    ).fetchone()
    # Single-use: always consume immediately to prevent replay
    conn.execute("DELETE FROM captchas WHERE captcha_id=?", (cid,))
    conn.commit()
    if not row or row["expires_at"] < now:
        return False
    expected = hashlib.sha256(f"{cid}:{uc}".encode("utf-8")).hexdigest()
    return hmac.compare_digest(expected, row["answer_hash"])


# ---------------------------------------------------------------------------
# Strong Password Policy (Strict 5-Rule Validator)
# ---------------------------------------------------------------------------
def validate_password_policy(password: str, username: str = "", email: str = "") -> list[str]:
    errors: list[str] = []
    if not password or len(password) < 8 or len(password) > 64:
        errors.append("密码长度必须在 8～64 位之间")

    has_upper = any("A" <= c <= "Z" for c in password)
    has_lower = any("a" <= c <= "z" for c in password)
    has_digit = any("0" <= c <= "9" for c in password)
    has_special = any((not c.isalnum()) and (not c.isspace()) for c in password)
    if sum([has_upper, has_lower, has_digit, has_special]) < 3:
        errors.append("密码至少需包含大写字母、小写字母、数字、特殊字符中的 3 种")

    pw_low = password.lower()

    identifiers: list[str] = []
    if username and username.strip():
        identifiers.append(username.strip().lower())
    if email and email.strip():
        prefix = email.strip().lower().split("@")[0]
        if prefix and prefix not in identifiers:
            identifiers.append(prefix)

    username_hit = False
    for ident in identifiers:
        if len(ident) >= 2 and ident in pw_low:
            username_hit = True
            break
        if len(ident) >= 3:
            for i in range(len(ident) - 2):
                if ident[i : i + 3] in pw_low:
                    username_hit = True
                    break
        if username_hit:
            break
    if username_hit:
        errors.append("密码不能包含全部或部分用户名/邮箱前缀（连续 3 位及以上片段）")

    seq_hit = False
    for i in range(len(pw_low) - 2):
        a, b, c = pw_low[i], pw_low[i + 1], pw_low[i + 2]
        if ("0" <= a <= "9" and "0" <= b <= "9" and "0" <= c <= "9") or (
            "a" <= a <= "z" and "a" <= b <= "z" and "a" <= c <= "z"
        ):
            d1 = ord(b) - ord(a)
            d2 = ord(c) - ord(b)
            if (d1 == 1 and d2 == 1) or (d1 == -1 and d2 == -1):
                seq_hit = True
                break
    if seq_hit:
        errors.append("密码不能包含 3 位及以上连续递增或递减的数字或英文字母（如 123、321、abc、cba）")

    rep_hit = False
    for i in range(len(pw_low) - 2):
        if pw_low[i] == pw_low[i + 1] == pw_low[i + 2]:
            rep_hit = True
            break
    if rep_hit:
        errors.append("密码不能包含 3 个及以上连续相同字符（如 666、000、aaa）")

    return errors


# ---------------------------------------------------------------------------
# Open WebUI Trusted-Header Session Bridge & Cookie Helpers
# ---------------------------------------------------------------------------
def mint_owui_token(email: str, name: str) -> Optional[str]:
    try:
        req = urllib.request.Request(
            f"{OWUI_INTERNAL_URL}/api/v1/auths/signin",
            data=json.dumps({"email": "", "password": ""}).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "X-User-Email": email,
                "X-User-Name": quote(name, safe=""),
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=8) as r:
            if r.status == 200:
                payload = json.loads(r.read().decode("utf-8"))
                return payload.get("token")
    except Exception:
        return None
    return None


def revoke_owui_token(owui_token: Optional[str]) -> None:
    if not owui_token:
        return
    try:
        req = urllib.request.Request(
            f"{OWUI_INTERNAL_URL}/api/v1/auths/signout",
            data=b"{}",
            headers={"Content-Type": "application/json", "Cookie": f"token={owui_token}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=4):
            pass
    except Exception:
        pass


def wants_json(request: Request) -> bool:
    ct = request.headers.get("content-type", "").lower()
    accept = request.headers.get("accept", "").lower()
    return ("application/json" in ct) or (
        "application/json" in accept and "text/html" not in accept
    )


def set_cookie_safe(
    response: Response,
    request: Request,
    key: str,
    value: str,
    max_age: Optional[int] = None,
) -> None:
    response.set_cookie(
        key=key,
        value=value,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        path="/",
        secure=is_https(request),
    )


def clear_all_auth_cookies(response: Response, request: Request) -> None:
    sec = is_https(request)
    for k in (
        COOKIE_SESSION,
        COOKIE_PENDING,
        "token",
        "owui-session",
        "oui-session",
        "oauth_session_id",
        "oauth_id_token",
    ):
        response.delete_cookie(key=k, path="/", httponly=True, samesite="lax", secure=sec)
        response.set_cookie(key=k, value="", max_age=0, path="/", httponly=True, samesite="lax", secure=sec)


def make_qr_data_uri(secret: str, email: str) -> str:
    uri = pyotp.TOTP(secret).provisioning_uri(name=email, issuer_name=TOTP_ISSUER)
    img = qrcode.make(uri)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


# ---------------------------------------------------------------------------
# DoS-Resistant Rate Limiting ((IP, Account) + Pure-IP Spray + Progressive Delay) (MIND-02)
# ---------------------------------------------------------------------------
def check_rate_limit(conn: sqlite3.Connection, keys: list[str]) -> Optional[int]:
    now = int(time.time())
    max_wait = 0
    for k in keys:
        row = conn.execute("SELECT locked_until FROM rate_limits WHERE key=?", (k,)).fetchone()
        if row and row["locked_until"] > now:
            wait = row["locked_until"] - now
            if wait > max_wait:
                max_wait = wait
    return max_wait if max_wait > 0 else None


def record_failure(
    conn: sqlite3.Connection, pair_key: str, ip_key: str
) -> tuple[int, bool]:
    now = int(time.time())
    limits = [(pair_key, MAX_FAILURES), (ip_key, IP_SPRAY_MAX_FAILURES)]
    pair_fails = 0
    locked_now = False
    for k, threshold in limits:
        row = conn.execute(
            "SELECT failures, locked_until FROM rate_limits WHERE key=?", (k,)
        ).fetchone()
        if row and row["locked_until"] > now:
            fails = row["failures"]
            locked_now = True
        else:
            fails = (row["failures"] if row and row["locked_until"] <= now else 0) + 1
            locked_until = now + LOCKOUT_SEC if fails >= threshold else 0
            if locked_until > 0:
                locked_now = True
            conn.execute(
                """
                INSERT INTO rate_limits (key, failures, locked_until, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    failures=excluded.failures,
                    locked_until=excluded.locked_until,
                    updated_at=excluded.updated_at
                """,
                (k, fails, locked_until, now),
            )
        if k == pair_key:
            pair_fails = fails
    conn.commit()
    return pair_fails, locked_now


def reset_rate_limit(conn: sqlite3.Connection, keys: list[str]) -> None:
    for k in keys:
        conn.execute("DELETE FROM rate_limits WHERE key=?", (k,))
    conn.commit()


def format_wait(seconds: int) -> str:
    mins, secs = divmod(max(1, seconds), 60)
    if mins > 0:
        return f"{mins} 分 {secs} 秒"
    return f"{secs} 秒"


# ---------------------------------------------------------------------------
# TOTP Verification with Anti-Replay
# ---------------------------------------------------------------------------
def verify_totp_anti_replay(
    conn: sqlite3.Connection, user: sqlite3.Row, code: str
) -> tuple[bool, str, bool]:
    cleaned = "".join(ch for ch in (code or "") if not ch.isspace())
    if len(cleaned) != 6 or not cleaned.isdigit():
        return False, "请输入 6 位数字动态口令", False

    totp = pyotp.TOTP(user["totp_secret"], digits=6, interval=30)
    now = time.time()
    cur_step = int(now // 30)
    matched_step = None
    for offset in (0, -1, 1):
        step = cur_step + offset
        expected = totp.at(step * 30)
        if hmac.compare_digest(cleaned, expected):
            matched_step = step
            break

    if matched_step is None:
        return False, "动态口令错误，请检查手机时间是否准确后重试", False

    if matched_step <= int(user["last_totp_step"]):
        return False, "该动态口令已使用过（防重放保护），请等待下一个 30 秒周期的新口令", True

    conn.execute(
        "UPDATE users SET totp_bound=1, last_totp_step=?, updated_at=? WHERE id=?",
        (matched_step, int(now), user["id"]),
    )
    conn.commit()
    return True, "", False


# ---------------------------------------------------------------------------
# Session Helpers
# ---------------------------------------------------------------------------
def get_active_session_user(request: Request, conn: sqlite3.Connection) -> Optional[sqlite3.Row]:
    sid = request.cookies.get(COOKIE_SESSION)
    if not sid:
        return None
    now = int(time.time())
    row = conn.execute(
        """
        SELECT s.session_id, s.created_at, s.last_active, u.*
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.session_id = ?
        """,
        (sid,),
    ).fetchone()
    if not row:
        return None
    if (now - row["last_active"] > IDLE_TIMEOUT_SEC) or (now - row["created_at"] > ABS_TIMEOUT_SEC):
        conn.execute("DELETE FROM sessions WHERE session_id=?", (sid,))
        conn.commit()
        return None
    if row["enabled"] != 1 or (REQUIRE_TOTP and row["totp_bound"] != 1):
        conn.execute("DELETE FROM sessions WHERE session_id=?", (sid,))
        conn.commit()
        return None
    if now - row["last_active"] >= 30:
        conn.execute("UPDATE sessions SET last_active=? WHERE session_id=?", (now, sid))
        conn.commit()
    return row


def create_session(conn: sqlite3.Connection, user_id: int, ip: str) -> str:
    now = int(time.time())
    sid = secrets.token_urlsafe(32)
    conn.execute(
        "DELETE FROM sessions WHERE (? - last_active) > ? OR (? - created_at) > ?",
        (now, IDLE_TIMEOUT_SEC, now, ABS_TIMEOUT_SEC),
    )
    conn.execute("DELETE FROM pending_auth WHERE expires_at < ?", (now,))
    conn.execute(
        "INSERT INTO sessions (session_id, user_id, created_at, last_active, ip) VALUES (?, ?, ?, ?, ?)",
        (sid, user_id, now, now, ip),
    )
    conn.commit()
    return sid


def create_pending_token(conn: sqlite3.Connection, user_id: int, purpose: str, ip: str) -> str:
    now = int(time.time())
    tok = secrets.token_urlsafe(32)
    conn.execute("DELETE FROM pending_auth WHERE expires_at < ?", (now,))
    conn.execute(
        "INSERT INTO pending_auth (token, user_id, purpose, expires_at, ip) VALUES (?, ?, ?, ?, ?)",
        (tok, user_id, purpose, now + PENDING_TTL_SEC, ip),
    )
    conn.commit()
    return tok


def lookup_user(conn: sqlite3.Connection, account: str) -> Optional[sqlite3.Row]:
    acc = (account or "").strip().lower()
    if not acc:
        return None
    return conn.execute(
        "SELECT * FROM users WHERE email=? OR username=?",
        (acc, acc),
    ).fetchone()


async def read_input_dict(request: Request) -> dict:
    ct = request.headers.get("content-type", "").lower()
    if "application/json" in ct:
        try:
            data = await request.json()
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}
    form = await request.form()
    return {k: str(v) for k, v in form.items()}


# ---------------------------------------------------------------------------
# HTML Template Helpers (Zero Inline Style/Script -> Strict CSP Ready)
# ---------------------------------------------------------------------------
PW_RULES_HTML = """
<ul class="rules">
  <li id="r-len"><span>○ </span>长度不少于 8 位（8～64 位）</li>
  <li id="r-cls"><span>○ </span>至少包含大写字母、小写字母、数字、特殊字符中的 3 种</li>
  <li id="r-user"><span>○ </span>不能包含全部或部分用户名/邮箱前缀（连续 ≥3 位）</li>
  <li id="r-seq"><span>○ </span>不能包含 3 位及以上连续数字或字母（如 123、321、abc）</li>
  <li id="r-rep"><span>○ </span>不能包含 3 个及以上连续相同字符（如 666、aaa）</li>
</ul>
"""


def render_page(title: str, body: str, wide: bool = False) -> str:
    cls = "card wide" if wide else "card"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} - {html.escape(APP_NAME)}</title>
<link rel="stylesheet" href="/_gateway/static/app.css">
</head>
<body>
<div class="{cls}">
{body}
</div>
<script src="/_gateway/static/app.js" defer></script>
</body>
</html>"""


def render_captcha_block(cid: str, img_uri: str) -> str:
    return f"""
      <label for="captcha_code">图形验证码（点击图片刷新）</label>
      <input type="hidden" id="captcha_id" name="captcha_id" value="{html.escape(cid)}">
      <div class="captcha-row">
        <input id="captcha_code" name="captcha_code" type="text" maxlength="6" required autocomplete="off" placeholder="请输入右侧 4 位字符">
        <img id="captcha-img" class="captcha-img" src="{img_uri}" alt="验证码" title="点击刷新验证码">
      </div>
    """


def fmt_ts(ts: int) -> str:
    if not ts:
        return "-"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


# ---------------------------------------------------------------------------
# Startup
# ---------------------------------------------------------------------------
@app.on_event("startup")
def on_startup():
    init_db()


# ---------------------------------------------------------------------------
# Health, Captcha API & Nginx auth_request Verify
# ---------------------------------------------------------------------------
@app.get("/_gateway/health")
def health():
    return {"status": "ok"}


@app.get("/_gateway/api/captcha")
def api_captcha(request: Request):
    conn = get_db()
    try:
        cval, is_new, csrf_tok = prepare_csrf(request)
        cid, img_uri = create_captcha(conn, get_client_ip(request))
        resp = JSONResponse(
            status_code=200,
            content={"captcha_id": cid, "image_data_uri": img_uri, "csrf_token": csrf_tok},
        )
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


@app.get("/_gateway/verify")
def verify_session(request: Request):
    conn = get_db()
    try:
        user = get_active_session_user(request, conn)
        if not user or user["must_change_password"] == 1:
            return Response(status_code=401)
        resp = Response(status_code=200)
        resp.headers["X-Auth-Email"] = user["email"]
        resp.headers["X-Auth-Name"] = quote(user["name"], safe="")
        resp.headers["X-Auth-Role"] = user["role"]
        return resp
    finally:
        conn.close()


@app.post("/_gateway/api/validate-password")
async def api_validate_password(request: Request):
    data = await read_input_dict(request)
    pw = data.get("password", "")
    username = data.get("username", "")
    email = data.get("email", "")
    errs = validate_password_policy(pw, username=username, email=email)
    if errs:
        return JSONResponse(
            status_code=400, content={"valid": False, "errors": errs, "detail": "；".join(errs)}
        )
    return {"valid": True, "errors": []}


# ---------------------------------------------------------------------------
# Step 1: Login (Username/Email + Password + Offline Captcha + CSRF)
# ---------------------------------------------------------------------------
def render_login_html(
    csrf_tok: str, cid: str, img_uri: str, error: str = "", info: str = "", account: str = ""
) -> str:
    err_html = f'<div class="alert alert-err">{html.escape(error)}</div>' if error else ""
    info_html = f'<div class="alert alert-ok">{html.escape(info)}</div>' if info else ""
    cap_html = render_captcha_block(cid, img_uri)
    sub_txt = (
        "需通过图形验证码、强密码与动态口令（微信「数盾OTP」/ Authenticator）多重认证"
        if REQUIRE_TOTP
        else "请输入校内邮箱/用户名、密码与图形验证码登录"
    )
    btn_txt = "下一步：动态口令验证" if REQUIRE_TOTP else "安全登录"
    body = f"""
    <h1>{html.escape(APP_NAME)} · 安全登录</h1>
    <p class="sub">{sub_txt}</p>
    {err_html}{info_html}
    <form method="post" action="/_gateway/login" autocomplete="off">
      <input type="hidden" name="csrf_token" value="{html.escape(csrf_tok)}">
      <label for="account">邮箱或用户名</label>
      <input id="account" name="account" type="text" required autocomplete="off" value="{html.escape(account)}" placeholder="例如 user@nwafu.edu.cn">
      <label for="password">密码</label>
      <input id="password" name="password" type="password" required autocomplete="off" placeholder="请输入登录密码">
      {cap_html}
      <button type="submit">{btn_txt}</button>
    </form>
    <div class="links">
      <a href="/_gateway/register">新用户注册</a>
      <a href="/_gateway/password">修改密码</a>
    </div>
    """
    return render_page("安全登录", body)


@app.get("/_gateway/login")
def login_get(request: Request, msg: str = ""):
    conn = get_db()
    try:
        user = get_active_session_user(request, conn)
        if user:
            if user["must_change_password"] == 1:
                return RedirectResponse(url="/_gateway/password?force=1", status_code=302)
            return RedirectResponse(url="/", status_code=302)
        cval, is_new, csrf_tok = prepare_csrf(request)
        cid, img_uri = create_captcha(conn, get_client_ip(request))
        info = ""
        if msg == "logout":
            info = "已安全退出登录。"
        elif msg == "pw_changed":
            info = "密码修改成功，请使用新密码重新登录。"
        resp = HTMLResponse(render_login_html(csrf_tok, cid, img_uri, info=info))
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


@app.post("/_gateway/login")
async def login_post(request: Request):
    data = await read_input_dict(request)
    account = (
        data.get("account") or data.get("email") or data.get("username") or ""
    ).strip().lower()
    password = data.get("password") or ""
    captcha_id = data.get("captcha_id") or ""
    captcha_code = data.get("captcha_code") or ""
    ip = get_client_ip(request)
    as_json = wants_json(request)

    conn = get_db()
    try:
        cval, is_new, csrf_tok = prepare_csrf(request)

        def fail_resp(msg: str, status_code: int, extra: Optional[dict] = None) -> Response:
            if as_json:
                payload = {"detail": msg}
                if extra:
                    payload.update(extra)
                r = JSONResponse(status_code=status_code, content=payload)
            else:
                cid, img_uri = create_captcha(conn, ip)
                r = HTMLResponse(
                    render_login_html(csrf_tok, cid, img_uri, error=msg, account=account),
                    status_code=status_code,
                )
            attach_csrf_cookie(r, request, cval, is_new)
            return r

        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor_email=account, detail="login")
            return fail_resp("安全校验令牌失效，请刷新页面后重试", 403)

        if not account or not password:
            return fail_resp("请输入用户名/邮箱和密码", 400)

        pair_key = f"pwd:pair:{ip}:{account}"
        ip_key = f"pwd:ip:{ip}"
        wait = check_rate_limit(conn, [pair_key, ip_key])
        if wait is not None:
            log_audit(conn, "login_locked", request, "blocked", actor_email=account, detail=f"wait={wait}s")
            return fail_resp(
                f"连续认证失败过多，当前来源已锁定 15 分钟，请 {format_wait(wait)} 后再试",
                429,
                {"retry_after": wait},
            )

        if not verify_captcha(conn, captcha_id, captcha_code):
            log_audit(conn, "captcha_failed", request, "denied", actor_email=account, detail="login")
            return fail_resp("图形验证码错误或已过期，请刷新后重试", 400)

        user = lookup_user(conn, account)
        ok = False
        reason = "user_not_found"
        if user:
            try:
                ok = ph.verify(user["password_hash"], password)
                reason = "ok" if ok else "bad_password"
            except VerifyMismatchError:
                ok = False
                reason = "bad_password"
            except Exception:
                ok = False
                reason = "verify_error"
            if ok and user["enabled"] != 1:
                ok = False
                reason = "account_disabled_or_pending"
        else:
            # Equalize timing for non-existent users (MIND-09)
            try:
                ph.verify(_DUMMY_HASH, password)
            except Exception:
                pass

        if not ok:
            fails, locked = record_failure(conn, pair_key, ip_key)
            log_audit(
                conn,
                "login_password_fail",
                request,
                "failed",
                actor=user,
                actor_email=account,
                detail=f"reason={reason}, fails={fails}, locked={locked}",
            )
            # Progressive delay after 3rd failure (MIND-02)
            if fails >= 3 and not locked:
                await asyncio.sleep(min(fails - 2, 3))
            # Uniform message prevents account/status enumeration (MIND-09)
            if locked:
                msg = f"用户名、密码或账号状态验证失败（已连续失败 {MAX_FAILURES} 次，当前来源已锁定 15 分钟）"
            else:
                msg = f"用户名、密码或账号状态验证失败（还可尝试 {max(0, MAX_FAILURES - fails)} 次；新注册账号需管理员审核启用）"
            return fail_resp(msg, 401, {"failures": fails, "locked": locked})

        reset_rate_limit(conn, [pair_key])
        if not REQUIRE_TOTP:
            sid = create_session(conn, user["id"], ip)
            must_chg = user["must_change_password"] == 1
            owui_token = None if must_chg else mint_owui_token(user["email"], user["name"])
            log_audit(
                conn,
                "login_password_ok",
                request,
                "success",
                actor=user,
                detail=f"totp_required=False, must_change_password={must_chg}",
            )
            if as_json:
                resp = JSONResponse(
                    status_code=200,
                    content={
                        "status": "password_change_required" if must_chg else "authenticated",
                        "email": user["email"],
                        "name": user["name"],
                        "role": user["role"],
                        "totp_required": False,
                        "next": "/_gateway/password?force=1" if must_chg else "/",
                    },
                )
            else:
                resp = RedirectResponse(
                    url="/_gateway/password?force=1" if must_chg else "/", status_code=303
                )
            set_cookie_safe(resp, request, COOKIE_SESSION, sid, max_age=ABS_TIMEOUT_SEC)
            if owui_token:
                set_cookie_safe(resp, request, "token", owui_token, max_age=ABS_TIMEOUT_SEC)
            resp.delete_cookie(
                COOKIE_PENDING, path="/", httponly=True, samesite="lax", secure=is_https(request)
            )
            attach_csrf_cookie(resp, request, cval, is_new)
            return resp

        ptok = create_pending_token(conn, user["id"], "login", ip)
        log_audit(conn, "login_password_ok", request, "success", actor=user)

        if as_json:
            resp = JSONResponse(
                status_code=200,
                content={
                    "status": "totp_required",
                    "totp_bound": bool(user["totp_bound"]),
                    "pending_token": ptok,
                    "next": "/_gateway/totp",
                },
            )
        else:
            resp = RedirectResponse(url="/_gateway/totp", status_code=303)
        set_cookie_safe(resp, request, COOKIE_PENDING, ptok, max_age=PENDING_TTL_SEC)
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Step 2: Mandatory TOTP Bind / Verify
# ---------------------------------------------------------------------------
def get_pending_user(
    request: Request,
    conn: sqlite3.Connection,
    purpose: str = "login",
    body_token: str = "",
) -> tuple[Optional[str], Optional[sqlite3.Row]]:
    tok = body_token or request.cookies.get(COOKIE_PENDING)
    if not tok:
        return None, None
    now = int(time.time())
    row = conn.execute(
        """
        SELECT p.token, p.expires_at, p.purpose, u.*
        FROM pending_auth p
        JOIN users u ON u.id = p.user_id
        WHERE p.token = ? AND p.purpose = ?
        """,
        (tok, purpose),
    ).fetchone()
    if not row or row["expires_at"] < now:
        if row:
            conn.execute("DELETE FROM pending_auth WHERE token=?", (tok,))
            conn.commit()
        return None, None
    return tok, row


def render_totp_html(user: sqlite3.Row, csrf_tok: str, error: str = "") -> str:
    err_html = f'<div class="alert alert-err">{html.escape(error)}</div>' if error else ""
    u_email = user["email"]
    u_secret = user["totp_secret"]
    if user["totp_bound"] == 0:
        qr_uri = make_qr_data_uri(u_secret, u_email)
        bind_block = f"""
        <div class="alert alert-info">
          <strong>首次绑定步骤（兼容微信小程序「数盾OTP」及 Google Authenticator）：</strong><br>
          1. 微信搜索并打开小程序 <b>「数盾OTP」</b>（或手机端 Authenticator）；<br>
          2. 点击「添加令牌 / 扫一扫」，扫描下方二维码（或手动输入下方密钥）；<br>
          3. 输入小程序显示的 <b>6 位动态数字</b> 完成绑定（绑定完成后密钥不再重复展示）。
        </div>
        <div class="qr-box"><img src="{qr_uri}" alt="TOTP QR Code"></div>
        <div class="secret-hint">手动输入密钥（Base32，发行方 {html.escape(TOTP_ISSUER)}）：</div>
        <div class="secret-code">{html.escape(u_secret)}</div>
        """
        heading = "绑定二次验证（TOTP 动态口令）"
        btn_txt = "验证并完成绑定"
    else:
        bind_block = f"""
        <p class="sub">当前账号：<b>{html.escape(u_email)}</b><br>请打开微信 <b>「数盾OTP」</b> 或身份验证器，输入 6 位动态口令：</p>
        """
        heading = "二次验证（TOTP 动态口令）"
        btn_txt = "验证并登录"

    body = f"""
    <h1>{html.escape(APP_NAME)} · {heading}</h1>
    {bind_block}
    {err_html}
    <form method="post" action="/_gateway/totp" autocomplete="off">
      <input type="hidden" name="csrf_token" value="{html.escape(csrf_tok)}">
      <label for="code">6 位动态口令</label>
      <input id="code" name="code" type="text" inputmode="numeric" pattern="[0-9]{{6}}" maxlength="6" required autofocus autocomplete="off" placeholder="请输入 6 位数字">
      <button type="submit">{btn_txt}</button>
    </form>
    <div class="links">
      <a href="/_gateway/login">返回登录</a>
    </div>
    """
    return render_page(heading, body)


@app.get("/_gateway/totp")
def totp_get(request: Request):
    conn = get_db()
    try:
        if not REQUIRE_TOTP:
            sess_user = get_active_session_user(request, conn)
            if sess_user:
                if sess_user["must_change_password"] == 1:
                    return RedirectResponse(url="/_gateway/password?force=1", status_code=302)
                return RedirectResponse(url="/", status_code=302)
            return RedirectResponse(url="/_gateway/login", status_code=302)
        tok, user = get_pending_user(request, conn, "login")
        if not user:
            return RedirectResponse(url="/_gateway/login", status_code=302)
        cval, is_new, csrf_tok = prepare_csrf(request)
        resp = HTMLResponse(render_totp_html(user, csrf_tok))
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


@app.post("/_gateway/totp")
async def totp_post(request: Request):
    if not REQUIRE_TOTP:
        if wants_json(request):
            return JSONResponse(
                status_code=400,
                content={"detail": "当前已关闭动态口令二次验证，请直接通过登录页登录"},
            )
        return RedirectResponse(url="/_gateway/login", status_code=302)
    data = await read_input_dict(request)
    code = data.get("code", "")
    body_tok = data.get("pending_token", "")
    ip = get_client_ip(request)
    as_json = wants_json(request)

    conn = get_db()
    try:
        cval, is_new, csrf_tok = prepare_csrf(request)
        tok, user = get_pending_user(request, conn, "login", body_token=body_tok)
        if not user:
            msg = "登录临时凭证已过期，请重新输入账号密码"
            if as_json:
                return JSONResponse(status_code=401, content={"detail": msg})
            return RedirectResponse(url="/_gateway/login", status_code=302)

        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor=user, detail="totp")
            if as_json:
                return JSONResponse(status_code=403, content={"detail": "CSRF 校验失败"})
            resp = HTMLResponse(render_totp_html(user, csrf_tok, error="安全校验令牌失效，请重试"), status_code=403)
            attach_csrf_cookie(resp, request, cval, is_new)
            return resp

        pair_key = f"totp:pair:{ip}:{user['id']}"
        ip_key = f"totp:ip:{ip}"
        wait = check_rate_limit(conn, [pair_key, ip_key])
        if wait is not None:
            log_audit(conn, "totp_locked", request, "blocked", actor=user, detail=f"wait={wait}s")
            msg = f"动态口令连续验证失败过多，当前来源已锁定 15 分钟，请 {format_wait(wait)} 后再试"
            if as_json:
                return JSONResponse(status_code=429, content={"detail": msg, "retry_after": wait})
            resp = HTMLResponse(render_totp_html(user, csrf_tok, error=msg), status_code=429)
            attach_csrf_cookie(resp, request, cval, is_new)
            return resp

        ok, err_msg, is_replay = verify_totp_anti_replay(conn, user, code)
        if not ok:
            fails, locked = record_failure(conn, pair_key, ip_key)
            log_audit(
                conn,
                "totp_replay_blocked" if is_replay else "totp_verify_fail",
                request,
                "failed",
                actor=user,
                detail=f"fails={fails}, locked={locked}",
            )
            if fails >= 3 and not locked:
                await asyncio.sleep(min(fails - 2, 3))
            if locked:
                err_msg = f"{err_msg}（已连续失败 {MAX_FAILURES} 次，当前来源已锁定 15 分钟）"
            if as_json:
                return JSONResponse(
                    status_code=401,
                    content={"detail": err_msg, "failures": fails, "locked": locked},
                )
            resp = HTMLResponse(render_totp_html(user, csrf_tok, error=err_msg), status_code=401)
            attach_csrf_cookie(resp, request, cval, is_new)
            return resp

        reset_rate_limit(conn, [pair_key])
        conn.execute("DELETE FROM pending_auth WHERE token=?", (tok,))
        sid = create_session(conn, user["id"], ip)
        must_chg = user["must_change_password"] == 1
        owui_token = None if must_chg else mint_owui_token(user["email"], user["name"])
        log_audit(
            conn,
            "totp_verify_ok",
            request,
            "success",
            actor=user,
            detail=f"must_change_password={must_chg}",
        )

        if as_json:
            resp = JSONResponse(
                status_code=200,
                content={
                    "status": "password_change_required" if must_chg else "authenticated",
                    "email": user["email"],
                    "name": user["name"],
                    "role": user["role"],
                    "next": "/_gateway/password?force=1" if must_chg else "/",
                },
            )
        else:
            resp = RedirectResponse(
                url="/_gateway/password?force=1" if must_chg else "/", status_code=303
            )

        set_cookie_safe(resp, request, COOKIE_SESSION, sid, max_age=ABS_TIMEOUT_SEC)
        if owui_token:
            set_cookie_safe(resp, request, "token", owui_token, max_age=ABS_TIMEOUT_SEC)
        resp.delete_cookie(
            COOKIE_PENDING, path="/", httponly=True, samesite="lax", secure=is_https(request)
        )
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# New User Registration (Captcha + Domain + Daily IP Quota + Anti-Enumeration) (MIND-04, MIND-09)
# ---------------------------------------------------------------------------
def render_register_html(
    csrf_tok: str, cid: str, img_uri: str, error: str = "", info: str = "", email: str = "", name: str = ""
) -> str:
    err_html = f'<div class="alert alert-err">{html.escape(error)}</div>' if error else ""
    info_html = f'<div class="alert alert-ok">{html.escape(info)}</div>' if info else ""
    doms = " / ".join(f"@{d}" for d in ALLOWED_EMAIL_DOMAINS)
    cap_html = render_captcha_block(cid, img_uri)
    reg_sub = (
        f"仅开放校内邮箱（{html.escape(doms)}）注册；提交后由管理员审核启用，首次登录时扫码绑定「数盾OTP」。"
        if REQUIRE_TOTP
        else f"仅开放校内邮箱（{html.escape(doms)}）注册；提交后由管理员审核启用即可登录使用。"
    )
    body = f"""
    <h1>{html.escape(APP_NAME)} · 新用户注册</h1>
    <p class="sub">{reg_sub}</p>
    {err_html}{info_html}
    <form method="post" action="/_gateway/register" autocomplete="off">
      <input type="hidden" name="csrf_token" value="{html.escape(csrf_tok)}">
      <label for="email">校内邮箱（作为登录账号）</label>
      <input id="email" name="email" type="email" required autocomplete="off" value="{html.escape(email)}" placeholder="例如 zhangsan@nwafu.edu.cn">
      <label for="name">真实姓名</label>
      <input id="name" name="name" type="text" required autocomplete="off" value="{html.escape(name)}" placeholder="例如 张三">
      <label for="password">设置强密码</label>
      <input id="password" name="password" type="password" required autocomplete="off" data-pw-check="1" data-pw-user="name" data-pw-email="email" placeholder="至少 8 位，需满足下方全部 5 条规则">
      {PW_RULES_HTML}
      <label for="confirm_password">确认密码</label>
      <input id="confirm_password" name="confirm_password" type="password" required autocomplete="off" placeholder="请再次输入密码">
      {cap_html}
      <button type="submit">提交注册申请</button>
    </form>
    <div class="links">
      <a href="/_gateway/login">已有账号？返回登录</a>
    </div>
    """
    return render_page("新用户注册", body)


@app.get("/_gateway/register")
def register_get(request: Request):
    conn = get_db()
    try:
        cval, is_new, csrf_tok = prepare_csrf(request)
        cid, img_uri = create_captcha(conn, get_client_ip(request))
        resp = HTMLResponse(render_register_html(csrf_tok, cid, img_uri))
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


@app.post("/_gateway/register")
async def register_post(request: Request):
    data = await read_input_dict(request)
    email = (data.get("email") or "").strip().lower()
    name = (data.get("name") or "").strip()
    password = data.get("password") or ""
    captcha_id = data.get("captcha_id") or ""
    captcha_code = data.get("captcha_code") or ""
    as_json = wants_json(request)
    confirm = data.get("confirm_password", password if as_json else "")
    ip = get_client_ip(request)

    conn = get_db()
    try:
        cval, is_new, csrf_tok = prepare_csrf(request)

        def fail_resp(msg: str, status_code: int, errors: Optional[list[str]] = None) -> Response:
            if as_json:
                body = {"detail": msg}
                if errors:
                    body["errors"] = errors
                r = JSONResponse(status_code=status_code, content=body)
            else:
                cid, img_uri = create_captcha(conn, ip)
                r = HTMLResponse(
                    render_register_html(csrf_tok, cid, img_uri, error=msg, email=email, name=name),
                    status_code=status_code,
                )
            attach_csrf_cookie(r, request, cval, is_new)
            return r

        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor_email=email, detail="register")
            return fail_resp("安全校验令牌失效，请刷新页面后重试", 403)

        # Daily per-IP registration quota (MIND-04)
        since = int(time.time()) - 86400
        reg_cnt = conn.execute(
            "SELECT COUNT(*) FROM audit_logs WHERE event_type IN ('register_submit','register_duplicate') AND ip=? AND ts>=?",
            (ip, since),
        ).fetchone()[0]
        if reg_cnt >= REG_DAILY_IP_LIMIT:
            log_audit(conn, "register_quota_exceeded", request, "blocked", actor_email=email, detail=f"daily_cnt={reg_cnt}")
            return fail_resp("当前网络今日注册次数已达上限，请 24 小时后再试或联系管理员", 429)

        if not verify_captcha(conn, captcha_id, captcha_code):
            log_audit(conn, "captcha_failed", request, "denied", actor_email=email, detail="register")
            return fail_resp("图形验证码错误或已过期，请刷新后重试", 400)

        if not email or "@" not in email or not name or len(name) > 64:
            return fail_resp("请填写有效的校内邮箱和真实姓名", 400)

        domain = email.split("@", 1)[1]
        if ALLOWED_EMAIL_DOMAINS and domain not in ALLOWED_EMAIL_DOMAINS:
            doms = " / ".join(f"@{d}" for d in ALLOWED_EMAIL_DOMAINS)
            return fail_resp(f"仅限校内邮箱（{doms}）注册", 400)

        if password != confirm:
            return fail_resp("两次输入的密码不一致", 400)

        username = email.split("@")[0]
        errs = validate_password_policy(password, username=username, email=email)
        if errs:
            return fail_resp("；".join(errs), 400, errors=errs)

        # Anti-enumeration: identical response for new vs existing email, zero TOTP secret echo (MIND-04, MIND-09)
        uniform_msg = (
            "注册申请已提交！如该邮箱尚未注册，您的账号已进入待审核队列，"
            "管理员审核启用后在首次登录时扫码绑定「数盾OTP」即可使用。"
            if REQUIRE_TOTP
            else "注册申请已提交！如该邮箱尚未注册，您的账号已进入待审核队列，管理员审核启用后即可使用账号密码登录。"
        )
        existing = conn.execute(
            "SELECT id, email FROM users WHERE email=? OR username=?", (email, username)
        ).fetchone()
        if existing:
            log_audit(
                conn,
                "register_duplicate",
                request,
                "ignored",
                actor_email=email,
                target=existing,
                detail="duplicate_email_or_username",
            )
        else:
            now = int(time.time())
            totp_secret = pyotp.random_base32()
            cur = conn.execute(
                """
                INSERT INTO users (
                    email, username, name, password_hash, role, enabled,
                    totp_secret, totp_bound, last_totp_step, must_change_password,
                    created_at, updated_at
                )
                VALUES (?, ?, ?, ?, 'user', 0, ?, 0, 0, 0, ?, ?)
                """,
                (email, username, name, ph.hash(password), totp_secret, now, now),
            )
            uid = cur.lastrowid
            conn.commit()
            log_audit(
                conn,
                "register_submit",
                request,
                "success",
                actor_email=email,
                target_email=email,
                detail=f"uid={uid}, enabled=0",
            )

        if as_json:
            resp = JSONResponse(
                status_code=200,
                content={"status": "submitted", "detail": uniform_msg},
            )
        else:
            cid, img_uri = create_captcha(conn, ip)
            resp = HTMLResponse(render_login_html(csrf_tok, cid, img_uri, info=uniform_msg))
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Change Password (Requires Current Password + TOTP 2FA + Captcha + CSRF) (MIND-08)
# ---------------------------------------------------------------------------
def render_password_html(
    csrf_tok: str,
    cid: str,
    img_uri: str,
    error: str = "",
    info: str = "",
    account: str = "",
    logged_in: bool = False,
    forced: bool = False,
) -> str:
    err_html = f'<div class="alert alert-err">{html.escape(error)}</div>' if error else ""
    info_html = f'<div class="alert alert-ok">{html.escape(info)}</div>' if info else ""
    force_html = (
        (
            '<div class="alert alert-info">管理员已为您重置或初始化密码，请先设置个人强密码并输入动态口令后继续使用。</div>'
            if REQUIRE_TOTP
            else '<div class="alert alert-info">管理员已为您重置或初始化密码，请先设置个人强密码后继续使用。</div>'
        )
        if forced
        else ""
    )
    ro = "readonly" if logged_in else ""
    back_link = (
        f'<a href="/">返回{html.escape(APP_NAME)}</a>'
        if (logged_in and not forced)
        else '<a href="/_gateway/login">返回登录</a>'
    )
    cap_html = render_captcha_block(cid, img_uri)
    pw_sub = (
        "修改密码需校验当前密码与 6 位动态口令（数盾OTP），新密码须满足全部 5 项强密码策略。"
        if REQUIRE_TOTP
        else "修改密码需校验当前密码与图形验证码，新密码须满足全部 5 项强密码策略。"
    )
    totp_field_html = (
        """
      <label for="totp_code">6 位动态口令（数盾OTP / Authenticator）</label>
      <input id="totp_code" name="totp_code" type="text" inputmode="numeric" pattern="[0-9]{6}" maxlength="6" required autocomplete="off" placeholder="请输入 6 位动态数字">"""
        if REQUIRE_TOTP
        else ""
    )
    body = f"""
    <h1>{html.escape(APP_NAME)} · 修改密码</h1>
    <p class="sub">{pw_sub}</p>
    {force_html}{err_html}{info_html}
    <form method="post" action="/_gateway/password" autocomplete="off">
      <input type="hidden" name="csrf_token" value="{html.escape(csrf_tok)}">
      <label for="account">邮箱或用户名</label>
      <input id="account" name="account" type="text" required {ro} autocomplete="off" value="{html.escape(account)}" placeholder="例如 user@nwafu.edu.cn">
      <label for="old_password">当前密码</label>
      <input id="old_password" name="old_password" type="password" required autocomplete="off" placeholder="请输入当前密码">{totp_field_html}
      <label for="new_password">新密码</label>
      <input id="new_password" name="new_password" type="password" required autocomplete="off" data-pw-check="1" data-pw-user="account" data-pw-email="account" placeholder="请输入符合下方全部 5 条规则的新密码">
      {PW_RULES_HTML}
      <label for="confirm_password">确认新密码</label>
      <input id="confirm_password" name="confirm_password" type="password" required autocomplete="off" placeholder="请再次输入新密码">
      {cap_html}
      <button type="submit">确认修改密码</button>
    </form>
    <div class="links">
      {back_link}
    </div>
    """
    return render_page("修改密码", body)


@app.get("/_gateway/password")
def password_get(request: Request, force: str = ""):
    conn = get_db()
    try:
        user = get_active_session_user(request, conn)
        cval, is_new, csrf_tok = prepare_csrf(request)
        cid, img_uri = create_captcha(conn, get_client_ip(request))
        forced = bool(user and (user["must_change_password"] == 1 or force == "1"))
        resp = HTMLResponse(
            render_password_html(
                csrf_tok,
                cid,
                img_uri,
                account=user["email"] if user else "",
                logged_in=bool(user),
                forced=forced,
            )
        )
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


@app.post("/_gateway/password")
async def password_post(request: Request):
    data = await read_input_dict(request)
    ip = get_client_ip(request)
    as_json = wants_json(request)

    conn = get_db()
    try:
        cval, is_new, csrf_tok = prepare_csrf(request)
        sess_user = get_active_session_user(request, conn)
        forced = bool(sess_user and sess_user["must_change_password"] == 1)
        account = (
            sess_user["email"]
            if sess_user
            else (data.get("account") or data.get("email") or data.get("username") or "")
        ).strip().lower()
        old_pw = data.get("old_password") or ""
        totp_code = data.get("totp_code") or data.get("code") or ""
        new_pw = data.get("new_password") or ""
        confirm = data.get("confirm_password", new_pw if as_json else "")
        captcha_id = data.get("captcha_id") or ""
        captcha_code = data.get("captcha_code") or ""

        def fail_resp(msg: str, status_code: int, errors: Optional[list[str]] = None) -> Response:
            if as_json:
                body = {"detail": msg}
                if errors:
                    body["errors"] = errors
                r = JSONResponse(status_code=status_code, content=body)
            else:
                cid, img_uri = create_captcha(conn, ip)
                r = HTMLResponse(
                    render_password_html(
                        csrf_tok,
                        cid,
                        img_uri,
                        error=msg,
                        account=account,
                        logged_in=bool(sess_user),
                        forced=forced,
                    ),
                    status_code=status_code,
                )
            attach_csrf_cookie(r, request, cval, is_new)
            return r

        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor=sess_user, actor_email=account, detail="password")
            return fail_resp("安全校验令牌失效，请刷新页面后重试", 403)

        if not account or not old_pw or not new_pw or (REQUIRE_TOTP and not totp_code):
            req_msg = (
                "请完整填写账号、当前密码、6 位动态口令和新密码"
                if REQUIRE_TOTP
                else "请完整填写账号、当前密码和新密码"
            )
            return fail_resp(req_msg, 400)

        pair_key = f"pwd:pair:{ip}:{account}"
        ip_key = f"pwd:ip:{ip}"
        wait = check_rate_limit(conn, [pair_key, ip_key])
        if wait is not None:
            log_audit(conn, "password_change_fail", request, "blocked", actor=sess_user, actor_email=account, detail=f"locked wait={wait}s")
            return fail_resp(f"失败次数过多，当前来源已锁定 15 分钟，请 {format_wait(wait)} 后再试", 429)

        if not verify_captcha(conn, captcha_id, captcha_code):
            log_audit(conn, "captcha_failed", request, "denied", actor=sess_user, actor_email=account, detail="password")
            return fail_resp("图形验证码错误或已过期，请刷新后重试", 400)

        if new_pw != confirm:
            return fail_resp("两次输入的新密码不一致", 400)

        user = lookup_user(conn, account)
        ok = False
        reason = "user_not_found"
        if user:
            try:
                ok = ph.verify(user["password_hash"], old_pw)
                reason = "ok" if ok else "bad_old_password"
            except Exception:
                ok = False
                reason = "bad_old_password"
        else:
            try:
                ph.verify(_DUMMY_HASH, old_pw)
            except Exception:
                pass

        # Disallow unauthenticated password change for accounts that have NOT yet bound TOTP (MIND-08)
        if REQUIRE_TOTP and ok and user["totp_bound"] != 1:
            ok = False
            reason = "totp_not_bound"

        if not ok:
            fails, locked = record_failure(conn, pair_key, ip_key)
            log_audit(
                conn,
                "password_change_fail",
                request,
                "failed",
                actor=user,
                actor_email=account,
                detail=f"reason={reason}, fails={fails}",
            )
            if fails >= 3 and not locked:
                await asyncio.sleep(min(fails - 2, 3))
            err_auth = (
                "账号、当前密码或动态口令校验失败（未绑定动态口令请先登录后绑定）"
                if REQUIRE_TOTP
                else "账号或当前密码校验失败"
            )
            return fail_resp(err_auth, 401)

        # Mandatory TOTP second-factor verification on password change when REQUIRE_TOTP=true (MIND-08)
        if REQUIRE_TOTP:
            totp_ok, totp_err, is_replay = verify_totp_anti_replay(conn, user, totp_code)
            if not totp_ok:
                fails, locked = record_failure(conn, pair_key, ip_key)
                log_audit(
                    conn,
                    "password_change_fail",
                    request,
                    "failed",
                    actor=user,
                    detail=f"totp_fail replay={is_replay} fails={fails}",
                )
                if fails >= 3 and not locked:
                    await asyncio.sleep(min(fails - 2, 3))
                return fail_resp(totp_err, 401)

        reset_rate_limit(conn, [pair_key])

        errs = validate_password_policy(new_pw, username=user["username"], email=user["email"])
        if errs:
            return fail_resp("；".join(errs), 400, errors=errs)

        conn.execute(
            "UPDATE users SET password_hash=?, must_change_password=0, updated_at=? WHERE id=?",
            (ph.hash(new_pw), int(time.time()), user["id"]),
        )
        conn.execute("DELETE FROM sessions WHERE user_id=?", (user["id"],))
        conn.commit()
        revoke_owui_token(request.cookies.get("token"))
        log_audit(conn, "password_change_ok", request, "success", actor=user, target=user)

        if as_json:
            resp = JSONResponse(status_code=200, content={"status": "password_updated"})
        else:
            resp = RedirectResponse(url="/_gateway/login?msg=pw_changed", status_code=303)
        clear_all_auth_cookies(resp, request)
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Logout: GET shows confirmation page, POST executes logout with CSRF (MIND-11)
# Internal signout endpoint handles intercepted Open WebUI POST /api/v1/auths/signout
# ---------------------------------------------------------------------------
def _do_logout(request: Request, conn: sqlite3.Connection) -> None:
    sid = request.cookies.get(COOKIE_SESSION)
    ptok = request.cookies.get(COOKIE_PENDING)
    owui_tok = request.cookies.get("token")
    user = get_active_session_user(request, conn)
    if sid:
        conn.execute("DELETE FROM sessions WHERE session_id=?", (sid,))
    if ptok:
        conn.execute("DELETE FROM pending_auth WHERE token=?", (ptok,))
    conn.commit()
    revoke_owui_token(owui_tok)
    log_audit(conn, "logout", request, "success", actor=user)


@app.get("/_gateway/logout")
def logout_get(request: Request):
    cval, is_new, csrf_tok = prepare_csrf(request)
    body = f"""
    <h1>{html.escape(APP_NAME)} · 退出登录</h1>
    <p class="sub">点击下方按钮确认安全退出并注销当前会话。</p>
    <form method="post" action="/_gateway/logout" autocomplete="off">
      <input type="hidden" name="csrf_token" value="{html.escape(csrf_tok)}">
      <button class="btn-danger" type="submit">确认退出登录</button>
    </form>
    <div class="links">
      <a href="/">返回{html.escape(APP_NAME)}</a>
    </div>
    """
    resp = HTMLResponse(render_page("退出登录", body))
    attach_csrf_cookie(resp, request, cval, is_new)
    return resp


@app.post("/_gateway/logout")
async def logout_post(request: Request):
    data = await read_input_dict(request)
    conn = get_db()
    try:
        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", detail="logout")
            return JSONResponse(status_code=403, content={"detail": "CSRF 校验失败"})
        _do_logout(request, conn)
        if wants_json(request):
            resp = JSONResponse(
                status_code=200,
                content={"status": True, "redirect_url": "/_gateway/login?msg=logout"},
            )
        else:
            resp = RedirectResponse(url="/_gateway/login?msg=logout", status_code=303)
        clear_all_auth_cookies(resp, request)
        return resp
    finally:
        conn.close()


@app.post("/_gateway/signout-internal")
def signout_internal(request: Request):
    """Called solely via Nginx proxy from Open WebUI POST /api/v1/auths/signout."""
    conn = get_db()
    try:
        _do_logout(request, conn)
        resp = JSONResponse(
            status_code=200,
            content={
                "status": True,
                "redirect_url": "/_gateway/login?msg=logout",
                "redirect": "/_gateway/login?msg=logout",
            },
        )
        clear_all_auth_cookies(resp, request)
        return resp
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Admin User & Audit Management (/_gateway/admin) (MIND-01, MIND-04, MIND-10, MIND-11)
# ---------------------------------------------------------------------------
def require_admin(
    request: Request, conn: sqlite3.Connection
) -> tuple[Optional[sqlite3.Row], Optional[Response]]:
    user = get_active_session_user(request, conn)
    if not user:
        if wants_json(request):
            return None, JSONResponse(status_code=401, content={"detail": "未登录"})
        return None, RedirectResponse(url="/_gateway/login", status_code=302)
    if user["must_change_password"] == 1:
        if wants_json(request):
            return None, JSONResponse(status_code=403, content={"detail": "需先修改初始密码"})
        return None, RedirectResponse(url="/_gateway/password?force=1", status_code=302)
    if user["role"] != "admin":
        if wants_json(request):
            return None, JSONResponse(status_code=403, content={"detail": "仅管理员可访问"})
        err_body = (
            '<h1>权限不足</h1>'
            '<div class="alert alert-err">仅管理员账号可访问用户管理后台。</div>'
            f'<a class="btn" href="/">返回{html.escape(APP_NAME)}</a>'
        )
        return None, HTMLResponse(render_page("权限不足", err_body), status_code=403)
    return user, None


def render_admin_html(
    conn: sqlite3.Connection,
    admin: sqlite3.Row,
    csrf_tok: str,
    error: str = "",
    info: str = "",
) -> str:
    users = conn.execute("SELECT * FROM users ORDER BY id ASC").fetchall()
    now = int(time.time())
    csrf_input = f'<input type="hidden" name="csrf_token" value="{html.escape(csrf_tok)}">'
    rows_html: list[str] = []
    for u in users:
        uid = u["id"]
        u_email = u["email"]
        u_name = u["name"]
        u_role = u["role"]
        u_enabled = u["enabled"]
        u_bound = u["totp_bound"]
        u_must_chg = u["must_change_password"]
        u_upd = fmt_ts(u["updated_at"])

        st_badge = (
            '<span class="badge b-ok">已启用</span>'
            if u_enabled
            else '<span class="badge b-no">待审核/禁用</span>'
        )
        if u_must_chg:
            st_badge += ' <span class="badge b-warn">待改密</span>'
        role_badge = '<span class="badge b-adm">管理员</span>' if u_role == "admin" else "普通用户"
        # MIND-10: Never show any prefix/fragment of totp_secret
        totp_badge = (
            f'<span class="badge b-ok">已绑定</span><br><span class="mono-sm">更新: {html.escape(u_upd)}</span>'
            if u_bound
            else '<span class="badge b-no">未绑定</span>'
        )

        rl = conn.execute(
            "SELECT locked_until FROM rate_limits WHERE key LIKE ? AND locked_until > ? LIMIT 1",
            (f"%:{u_email}", now),
        ).fetchone()
        rl2 = conn.execute(
            "SELECT locked_until FROM rate_limits WHERE key LIKE ? AND locked_until > ? LIMIT 1",
            (f"%:{uid}", now),
        ).fetchone()
        is_locked = bool(rl or rl2)
        lock_btn = (
            f'<form class="inline-form" method="post" action="/_gateway/admin/users/{uid}/unlock" autocomplete="off">'
            f'{csrf_input}<button class="btn-sm btn-ok" type="submit">解除锁定</button></form>'
            if is_locked
            else ""
        )
        toggle_btn = ""
        if uid != admin["id"]:
            t_cls = "btn-danger" if u_enabled else "btn-ok"
            t_txt = "禁用" if u_enabled else "审核通过"
            toggle_btn = (
                f'<form class="inline-form" method="post" action="/_gateway/admin/users/{uid}/toggle" autocomplete="off">'
                f'{csrf_input}<button class="btn-sm {t_cls}" type="submit">{t_txt}</button></form>'
            )
        reset_totp_btn = (
            f'<form class="inline-form" method="post" action="/_gateway/admin/users/{uid}/reset-totp" autocomplete="off">'
            f'{csrf_input}<button class="btn-sm btn-warn" type="submit">重置2FA</button></form>'
        )
        reset_pw_form = (
            f'<form class="reset-pw-form" method="post" action="/_gateway/admin/users/{uid}/reset-password" autocomplete="off">'
            f'{csrf_input}'
            f'<input class="reset-pw-input" name="new_password" type="password" autocomplete="off" placeholder="新强密码" required>'
            f'<button class="btn-sm btn-sec" type="submit">改密</button></form>'
        )
        rows_html.append(
            f"<tr>"
            f"<td>{uid}</td>"
            f"<td><b>{html.escape(u_name)}</b><br>"
            f"<span class='muted'>{html.escape(u_email)}</span></td>"
            f"<td>{role_badge}</td>"
            f"<td>{st_badge}</td>"
            f"<td>{totp_badge}</td>"
            f"<td>{toggle_btn}{reset_totp_btn}{lock_btn}{reset_pw_form}</td>"
            f"</tr>"
        )

    logs = conn.execute(
        "SELECT ts, event_type, actor_email, target_email, ip, result, detail FROM audit_logs ORDER BY id DESC LIMIT 30"
    ).fetchall()
    log_rows: list[str] = []
    for lg in logs:
        log_rows.append(
            f"<tr>"
            f"<td class='mono-sm'>{html.escape(fmt_ts(lg['ts']))}</td>"
            f"<td class='mono-sm'>{html.escape(lg['event_type'])}</td>"
            f"<td class='mono-sm'>{html.escape(lg['actor_email'] or '-')}</td>"
            f"<td class='mono-sm'>{html.escape(lg['target_email'] or '-')}</td>"
            f"<td class='mono-sm'>{html.escape(lg['ip'])}</td>"
            f"<td class='mono-sm'>{html.escape(lg['result'])}</td>"
            f"<td class='mono-sm'>{html.escape((lg['detail'] or '')[:80])}</td>"
            f"</tr>"
        )

    err_html = f'<div class="alert alert-err">{html.escape(error)}</div>' if error else ""
    info_html = f'<div class="alert alert-ok">{html.escape(info)}</div>' if info else ""
    totp_status_html = (
        ""
        if REQUIRE_TOTP
        else (
            '<div class="alert alert-info">'
            "当前二次验证（数盾OTP / TOTP）开关状态：<b>已关闭（REQUIRE_TOTP=false）</b>。"
            "所有用户原有 TOTP 密钥均完整保留；如需重新开启强制二次验证，在服务器 <code>.env</code> 中设为 "
            "<code>REQUIRE_TOTP=true</code> 并重启 <code>auth-gateway</code> 即可即时恢复。"
            "</div>"
        )
    )
    create_heading = (
        "新增用户（自动启用，首次登录强制扫码绑定数盾OTP并修改初始密码）"
        if REQUIRE_TOTP
        else "新增用户（自动启用，首次登录强制修改初始密码）"
    )
    adm_name = html.escape(admin["name"])
    adm_email = html.escape(admin["email"])
    rows_str = "".join(rows_html)
    logs_str = "".join(log_rows)

    body = f"""
    <div class="topbar">
      <div>
        <h1>{html.escape(APP_NAME)} · 用户与 2FA 管理</h1>
        <p class="sub sub-tight">当前管理员：{adm_name}（{adm_email}）</p>
      </div>
      <div>
        <a class="btn btn-sm btn-sec" href="/">返回{html.escape(APP_NAME)}</a>
        <a class="btn btn-sm btn-sec" href="/_gateway/password">修改我的密码</a>
        <form class="inline-form" method="post" action="/_gateway/logout" autocomplete="off">
          {csrf_input}
          <button class="btn-sm btn-danger" type="submit">退出登录</button>
        </form>
      </div>
    </div>
    {totp_status_html}{err_html}{info_html}
    <table>
      <thead><tr><th>ID</th><th>姓名 / 邮箱</th><th>角色</th><th>状态</th><th>TOTP 2FA</th><th>管理操作</th></tr></thead>
      <tbody>{rows_str}</tbody>
    </table>

    <h2>{create_heading}</h2>
    <form method="post" action="/_gateway/admin/users/create" autocomplete="off">
      {csrf_input}
      <div class="grid-2">
        <div>
          <label for="c_email">邮箱</label>
          <input id="c_email" name="email" type="email" required autocomplete="off" placeholder="teacher@nwafu.edu.cn">
        </div>
        <div>
          <label for="c_name">姓名</label>
          <input id="c_name" name="name" type="text" required autocomplete="off" placeholder="张老师">
        </div>
        <div>
          <label for="c_password">初始强密码</label>
          <input id="c_password" name="password" type="password" required autocomplete="off" data-pw-check="1" data-pw-user="c_name" data-pw-email="c_email" placeholder="需满足全部 5 条强密码策略">
        </div>
        <div>
          <label for="c_role">角色</label>
          <select id="c_role" name="role">
            <option value="user">普通用户</option>
            <option value="admin">管理员</option>
          </select>
        </div>
      </div>
      {PW_RULES_HTML}
      <button class="btn-create" type="submit">创建并启用用户</button>
    </form>

    <h2>安全审计日志（最近 30 条，完整记录持久化于数据库并输出至 stdout）</h2>
    <div class="audit-table-wrap">
      <table>
        <thead><tr><th>时间</th><th>事件</th><th>操作者</th><th>目标</th><th>来源 IP</th><th>结果</th><th>详情</th></tr></thead>
        <tbody>{logs_str}</tbody>
      </table>
    </div>
    """
    return render_page("用户管理", body, wide=True)


@app.get("/_gateway/admin")
def admin_page(request: Request, msg: str = "", err: str = ""):
    conn = get_db()
    try:
        admin, deny = require_admin(request, conn)
        if deny:
            return deny
        cval, is_new, csrf_tok = prepare_csrf(request)
        resp = HTMLResponse(render_admin_html(conn, admin, csrf_tok, error=err, info=msg))
        attach_csrf_cookie(resp, request, cval, is_new)
        return resp
    finally:
        conn.close()


@app.post("/_gateway/admin/users/create")
async def admin_create_user(request: Request):
    data = await read_input_dict(request)
    email = (data.get("email") or "").strip().lower()
    name = (data.get("name") or "").strip()
    password = data.get("password") or ""
    role = (data.get("role") or "user").strip().lower()
    if role not in ("admin", "user"):
        role = "user"
    as_json = wants_json(request)

    conn = get_db()
    try:
        admin, deny = require_admin(request, conn)
        if deny:
            return deny
        cval, is_new, csrf_tok = prepare_csrf(request)
        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor=admin, detail="admin_create_user")
            return JSONResponse(status_code=403, content={"detail": "CSRF 校验失败"})

        if not email or "@" not in email or not name:
            msg = "请填写有效邮箱和姓名"
            if as_json:
                return JSONResponse(status_code=400, content={"detail": msg})
            return HTMLResponse(render_admin_html(conn, admin, csrf_tok, error=msg), status_code=400)

        username = email.split("@")[0]
        errs = validate_password_policy(password, username=username, email=email)
        if errs:
            msg = "；".join(errs)
            if as_json:
                return JSONResponse(status_code=400, content={"detail": msg, "errors": errs})
            return HTMLResponse(render_admin_html(conn, admin, csrf_tok, error=msg), status_code=400)

        if conn.execute(
            "SELECT 1 FROM users WHERE email=? OR username=?", (email, username)
        ).fetchone():
            msg = "该邮箱或用户名已存在"
            if as_json:
                return JSONResponse(status_code=400, content={"detail": msg})
            return HTMLResponse(render_admin_html(conn, admin, csrf_tok, error=msg), status_code=400)

        now = int(time.time())
        secret = pyotp.random_base32()
        conn.execute(
            """
            INSERT INTO users (
                email, username, name, password_hash, role, enabled,
                totp_secret, totp_bound, last_totp_step, must_change_password,
                created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, 1, ?, 0, 0, 1, ?, ?)
            """,
            (email, username, name, ph.hash(password), role, secret, now, now),
        )
        conn.commit()
        log_audit(
            conn,
            "admin_create_user",
            request,
            "success",
            actor=admin,
            target_email=email,
            detail=f"role={role}, must_change_password=1",
        )
        # MIND-04: NEVER echo totp_secret in JSON response or redirect URL!
        if as_json:
            return JSONResponse(
                status_code=200,
                content={"status": "created", "email": email, "must_change_password": True},
            )
        ok_msg = (
            f"已创建用户 {email}，请通知用户首次登录扫码绑定「数盾OTP」并修改初始密码"
            if REQUIRE_TOTP
            else f"已创建用户 {email}，请通知用户首次登录后修改初始密码"
        )
        return RedirectResponse(url=f"/_gateway/admin?msg={quote(ok_msg)}", status_code=303)
    finally:
        conn.close()


@app.post("/_gateway/admin/users/{uid}/toggle")
async def admin_toggle_user(uid: int, request: Request):
    data = await read_input_dict(request)
    conn = get_db()
    try:
        admin, deny = require_admin(request, conn)
        if deny:
            return deny
        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor=admin, detail=f"toggle uid={uid}")
            return JSONResponse(status_code=403, content={"detail": "CSRF 校验失败"})
        if uid == admin["id"]:
            return RedirectResponse(
                url=f"/_gateway/admin?err={quote('不能禁用当前管理员自己')}", status_code=303
            )
        u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            return RedirectResponse(
                url=f"/_gateway/admin?err={quote('用户不存在')}", status_code=303
            )
        new_en = 0 if u["enabled"] else 1
        conn.execute("UPDATE users SET enabled=?, updated_at=? WHERE id=?", (new_en, int(time.time()), uid))
        if new_en == 0:
            conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        conn.commit()
        label = "已审核通过并启用" if new_en else "已禁用并强制下线"
        log_audit(
            conn,
            "admin_toggle_user",
            request,
            "success",
            actor=admin,
            target=u,
            detail=f"enabled={new_en}",
        )
        u_email = u["email"]
        return RedirectResponse(
            url=f"/_gateway/admin?msg={quote(f'{u_email} {label}')}", status_code=303
        )
    finally:
        conn.close()


@app.post("/_gateway/admin/users/{uid}/reset-password")
async def admin_reset_password(uid: int, request: Request):
    data = await read_input_dict(request)
    new_pw = data.get("new_password") or ""
    as_json = wants_json(request)
    conn = get_db()
    try:
        admin, deny = require_admin(request, conn)
        if deny:
            return deny
        cval, is_new, csrf_tok = prepare_csrf(request)
        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor=admin, detail=f"reset_pw uid={uid}")
            return JSONResponse(status_code=403, content={"detail": "CSRF 校验失败"})
        u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            if as_json:
                return JSONResponse(status_code=404, content={"detail": "用户不存在"})
            return RedirectResponse(
                url=f"/_gateway/admin?err={quote('用户不存在')}", status_code=303
            )
        errs = validate_password_policy(new_pw, username=u["username"], email=u["email"])
        if errs:
            msg = "；".join(errs)
            if as_json:
                return JSONResponse(status_code=400, content={"detail": msg, "errors": errs})
            return HTMLResponse(render_admin_html(conn, admin, csrf_tok, error=msg), status_code=400)
        must_chg = 0 if uid == admin["id"] else 1
        conn.execute(
            "UPDATE users SET password_hash=?, must_change_password=?, updated_at=? WHERE id=?",
            (ph.hash(new_pw), must_chg, int(time.time()), uid),
        )
        conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        conn.commit()
        log_audit(
            conn,
            "admin_reset_password",
            request,
            "success",
            actor=admin,
            target=u,
            detail=f"must_change_password={must_chg}",
        )
        u_email = u["email"]
        if as_json:
            return {"status": "password_reset", "email": u_email, "must_change_password": bool(must_chg)}
        return RedirectResponse(
            url=f"/_gateway/admin?msg={quote(f'已重置 {u_email} 的密码（下次登录将强制改密）')}",
            status_code=303,
        )
    finally:
        conn.close()


@app.post("/_gateway/admin/users/{uid}/reset-totp")
async def admin_reset_totp(uid: int, request: Request):
    data = await read_input_dict(request)
    conn = get_db()
    try:
        admin, deny = require_admin(request, conn)
        if deny:
            return deny
        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor=admin, detail=f"reset_totp uid={uid}")
            return JSONResponse(status_code=403, content={"detail": "CSRF 校验失败"})
        u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            return RedirectResponse(
                url=f"/_gateway/admin?err={quote('用户不存在')}", status_code=303
            )
        new_secret = pyotp.random_base32()
        conn.execute(
            "UPDATE users SET totp_secret=?, totp_bound=0, last_totp_step=0, updated_at=? WHERE id=?",
            (new_secret, int(time.time()), uid),
        )
        conn.execute("DELETE FROM sessions WHERE user_id=?", (uid,))
        conn.commit()
        log_audit(conn, "admin_reset_totp", request, "success", actor=admin, target=u)
        u_email = u["email"]
        ok_msg = f"已重置 {u_email} 的 TOTP，下次登录需重新扫码绑定"
        return RedirectResponse(url=f"/_gateway/admin?msg={quote(ok_msg)}", status_code=303)
    finally:
        conn.close()


@app.post("/_gateway/admin/users/{uid}/unlock")
async def admin_unlock_user(uid: int, request: Request):
    data = await read_input_dict(request)
    conn = get_db()
    try:
        admin, deny = require_admin(request, conn)
        if deny:
            return deny
        if not verify_csrf(request, data):
            log_audit(conn, "csrf_rejected", request, "denied", actor=admin, detail=f"unlock uid={uid}")
            return JSONResponse(status_code=403, content={"detail": "CSRF 校验失败"})
        u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        if not u:
            return RedirectResponse(
                url=f"/_gateway/admin?err={quote('用户不存在')}", status_code=303
            )
        conn.execute("DELETE FROM rate_limits WHERE key LIKE ? OR key LIKE ?", (f"%:{u['email']}", f"%:{uid}"))
        conn.commit()
        log_audit(conn, "admin_unlock_user", request, "success", actor=admin, target=u)
        u_email = u["email"]
        return RedirectResponse(
            url=f"/_gateway/admin?msg={quote(f'已解除 {u_email} 的认证锁定')}", status_code=303
        )
    finally:
        conn.close()
