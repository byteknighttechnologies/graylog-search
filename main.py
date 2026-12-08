import os
import sqlite3
import hashlib
import secrets
import ipaddress
import httpx
from fastapi import FastAPI, Query, HTTPException, Request, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel

app = FastAPI(title="CSR Log Search")

SECRET_KEY = os.getenv("SECRET_KEY", "change-me-in-production-secret")
app.add_middleware(SessionMiddleware, secret_key=SECRET_KEY, max_age=86400 * 7)

GRAYLOG_URL = os.getenv("GRAYLOG_URL", "").rstrip("/")
GRAYLOG_TOKEN = os.getenv("GRAYLOG_TOKEN", "")
GRAYLOG_STREAM_ID = os.getenv("GRAYLOG_STREAM_ID", "").strip()
GRAYLOG_INDEX = os.getenv("GRAYLOG_INDEX", "").strip()

ADMIN_USER = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS = os.getenv("ADMIN_PASS", "admin123")
DEFAULT_SUSPENDED_POOL = os.getenv("DEFAULT_SUSPENDED_POOL", "10.250.0.0/16")

DB_PATH = "/app/data/users.db"
os.makedirs("/app/data", exist_ok=True)

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def hash_password(password: str, salt: str = None) -> str:
    if not salt:
        salt = secrets.token_hex(16)
    pw_hash = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 100_000).hex()
    return f"{salt}${pw_hash}"

def verify_password(password: str, stored: str) -> bool:
    try:
        salt, _ = stored.split("$", 1)
        return secrets.compare_digest(hash_password(password, salt), stored)
    except ValueError:
        return False

def normalize_cidrs(raw: str) -> str:
    parts = [p.strip() for p in raw.split(",") if p.strip()]
    if not parts:
        raise ValueError("At least one valid IPv4 CIDR block is required (e.g. 10.250.0.0/16)")
    normalized = []
    for part in parts:
        net = ipaddress.ip_network(part, strict=False)
        if net.version != 4:
            raise ValueError(f"Only IPv4 CIDR blocks are supported: {part}")
        normalized.append(str(net))
    return ", ".join(normalized)

def init_db():
    conn = get_db()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin INTEGER NOT NULL DEFAULT 0
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)
    cur = conn.execute("SELECT id FROM users WHERE username = ?", (ADMIN_USER,))
    if not cur.fetchone():
        conn.execute(
            "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, 1)",
            (ADMIN_USER, hash_password(ADMIN_PASS))
        )
    cur_pool = conn.execute("SELECT value FROM settings WHERE key = 'suspended_pool'")
    if not cur_pool.fetchone():
        conn.execute(
            "INSERT INTO settings (key, value) VALUES ('suspended_pool', ?)",
            (normalize_cidrs(DEFAULT_SUSPENDED_POOL),)
        )
    conn.commit()
    conn.close()

init_db()

def get_current_user(request: Request):
    user = request.session.get("user")
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    return user

def require_admin(user: dict = Depends(get_current_user)):
    if not user.get("is_admin"):
        raise HTTPException(status_code=403, detail="Admin privileges required")
    return user

class LoginRequest(BaseModel):
    username: str
    password: str

class CreateUserRequest(BaseModel):
    username: str
    password: str
    is_admin: bool = False

class SuspendedPoolRequest(BaseModel):
    suspended_pool: str

@app.get("/")
def serve_ui():
    return FileResponse("static/index.html")

@app.get("/api/me")
def whoami(request: Request):
    user = request.session.get("user")
    if not user:
        return JSONResponse(status_code=401, content={"authenticated": False})
    return {"authenticated": True, "user": user}

@app.post("/api/login")
def login(payload: LoginRequest, request: Request):
    conn = get_db()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (payload.username.strip(),)).fetchone()
    conn.close()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid username or password")
    user_data = {"id": row["id"], "username": row["username"], "is_admin": bool(row["is_admin"])}
    request.session["user"] = user_data
    return {"status": "ok", "user": user_data}

@app.post("/api/logout")
def logout(request: Request):
    request.session.clear()
    return {"status": "ok"}

@app.get("/api/settings/suspended-pool")
def get_suspended_pool(_: dict = Depends(get_current_user)):
    conn = get_db()
    row = conn.execute("SELECT value FROM settings WHERE key = 'suspended_pool'").fetchone()
    conn.close()
    pool = row["value"] if row else DEFAULT_SUSPENDED_POOL
    return {"suspended_pool": pool}

@app.put("/api/settings/suspended-pool")
def update_suspended_pool(payload: SuspendedPoolRequest, _: dict = Depends(require_admin)):
    try:
        cleaned = normalize_cidrs(payload.suspended_pool)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid CIDR format: {exc}")
    conn = get_db()
    conn.execute(
        "INSERT INTO settings (key, value) VALUES ('suspended_pool', ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (cleaned,)
    )
    conn.commit()
    conn.close()
    return {"status": "updated", "suspended_pool": cleaned}

@app.get("/api/users")
def list_users(_: dict = Depends(require_admin)):
    conn = get_db()
    rows = conn.execute("SELECT id, username, is_admin FROM users ORDER BY username").fetchall()
    conn.close()
    return [{"id": r["id"], "username": r["username"], "is_admin": bool(r["is_admin"])} for r in rows]

@app.post("/api/users")
def create_user(payload: CreateUserRequest, _: dict = Depends(require_admin)):
    uname = payload.username.strip()
    if len(uname) < 2 or len(payload.password) < 4:
        raise HTTPException(status_code=400, detail="Username (min 2 chars) and password (min 4 chars) required")
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (username, password_hash, is_admin) VALUES (?, ?, ?)",
            (uname, hash_password(payload.password), 1 if payload.is_admin else 0)
        )
        conn.commit()
    except sqlite3.IntegrityError:
        conn.close()
        raise HTTPException(status_code=400, detail="Username already exists")
    conn.close()
    return {"status": "created"}

@app.delete("/api/users/{user_id}")
def delete_user(user_id: int, current: dict = Depends(require_admin)):
    if user_id == current["id"]:
        raise HTTPException(status_code=400, detail="Cannot delete your own active account")
    conn = get_db()
    conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted"}

def format_gl_ts(dt_str: str) -> str:
    clean = dt_str.strip().replace("T", " ")
    if len(clean) == 16:
        clean += ":00.000"
    elif len(clean) == 19:
        clean += ".000"
    return clean

async def query_graylog(client: httpx.AsyncClient, message: str, ts_from: str, ts_to: str, limit: int, offset: int):
    if not GRAYLOG_URL or not GRAYLOG_TOKEN:
        raise HTTPException(status_code=500, detail="Graylog credentials not configured")

    msg_clean = message.strip().replace('"', '\\"')
    if not msg_clean:
        raise HTTPException(status_code=400, detail="Message search value is required")

    start_gl = format_gl_ts(ts_from)
    end_gl = format_gl_ts(ts_to)

    effective_query = f'message: "{msg_clean}" AND timestamp:["{start_gl}" TO "{end_gl}"]'
    if GRAYLOG_INDEX:
        effective_query = f'({effective_query}) AND _index:{GRAYLOG_INDEX}'

    iso_from = start_gl.replace(" ", "T") + "Z"
    iso_to = end_gl.replace(" ", "T") + "Z"

    params = {
        "query": effective_query,
        "from": iso_from,
        "to": iso_to,
        "limit": limit,
        "offset": offset,
        "sort": "timestamp:desc",
    }

    if GRAYLOG_STREAM_ID:
        params["filter"] = f"streams:{GRAYLOG_STREAM_ID}"

    headers = {
        "Accept": "application/json",
        "X-Requested-By": "csr-log-gui",
    }

    resp = await client.get(
        f"{GRAYLOG_URL}/api/search/universal/absolute",
        params=params,
        auth=(GRAYLOG_TOKEN, "token"),
        headers=headers,
    )

    if resp.status_code != 200:
        raise HTTPException(status_code=resp.status_code, detail=resp.text)

    data = resp.json()
    messages = [
        {
            "timestamp": m["message"].get("timestamp"),
            "message": m["message"].get("message", ""),
        }
        for m in data.get("messages", [])
    ]
    return effective_query, data.get("total_results", 0), messages

@app.get("/api/search")
async def search_logs(
    message: str = Query(..., description="Value to search in message field"),
    ts_from: str = Query(..., description="Start timestamp"),
    ts_to: str = Query(..., description="End timestamp"),
    limit: int = Query(200, ge=1, le=500),
    offset: int = Query(0, ge=0),
    _: dict = Depends(get_current_user),
):
    async with httpx.AsyncClient(timeout=15.0) as client:
        effective_query, total_results, messages = await query_graylog(client, message, ts_from, ts_to, limit, offset)

    return {
        "query_executed": effective_query,
        "total_results": total_results,
        "offset": offset,
        "limit": limit,
        "messages": messages,
    }

@app.get("/api/export")
async def export_all_logs(
    message: str = Query(..., description="Value to search in message field"),
    ts_from: str = Query(..., description="Start timestamp"),
    ts_to: str = Query(..., description="End timestamp"),
    max_records: int = Query(10000, ge=1, le=10000),
    _: dict = Depends(get_current_user),
):
    all_messages = []
    batch_size = 500
    offset = 0
    effective_query = ""
    total_results = 0

    async with httpx.AsyncClient(timeout=20.0) as client:
        while offset < max_records:
            limit = min(batch_size, max_records - offset)
            effective_query, total_results, batch = await query_graylog(client, message, ts_from, ts_to, limit, offset)
            all_messages.extend(batch)
            offset += len(batch)
            if not batch or offset >= total_results:
                break

    return {
        "query_executed": effective_query,
        "total_results": total_results,
        "fetched_count": len(all_messages),
        "messages": all_messages,
    }

app.mount("/static", StaticFiles(directory="static"), name="static")
