"""
PM-OS 3.8 — 高保真仿真原型后端模板 (FastAPI + SQLite)
---------------------------------------------
特性:
  1. 端口默认 3000 (可通过 PORT 环境变量覆盖)
  2. 内置标准库 sqlite3 持久化数据库（WAL 模式 + 并发锁超时），支持一键重置种子数据（含自增主键重置）
  3. 状态机合法迁移守卫（409 Conflict）、乐观锁 version 校验与 Idempotency-Key 幂等防重放
  4. 健康检查 /api/health 与示例业务 CRUD (/api/items, /api/reset)
  5. CORS 跨域配置

本地开发:
  cd backend && python3 -m venv venv
  source venv/bin/activate  # macOS/Linux (Windows: venv\\Scripts\\activate)
  pip install -r requirements.txt
  python3 main.py
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Set

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

PORT = int(os.environ.get("PORT", "3000"))
PROJECT_NAME = os.environ.get("PROJECT_NAME", "PM-OS Prototype")
BACKEND_KEY = os.environ.get("BACKEND_KEY", "pm-os-local")
DB_PATH = Path(os.environ.get("DB_PATH", Path(__file__).resolve().parent / "prototype.db"))
DEFAULT_USER_ID = os.environ.get("DEFAULT_USER_ID", "demo_user")
def _discover_entity_slugs() -> Set[str]:
    slugs = {
        s.strip().lower()
        for s in os.environ.get(
            "ENTITY_SLUGS", "items,item,orders,order,demo_item,demo_items,demo-item,demo-items"
        ).split(",")
        if s.strip()
    }
    base_dir = Path(__file__).resolve().parent
    for cand_root in (base_dir.parent, base_dir.parent.parent):
        prd_dir = cand_root / "docs" / "02-prd"
        if prd_dir.is_dir():
            for sp in prd_dir.glob("*.spec.y*ml"):
                try:
                    txt = sp.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                for m in re.finditer(r"(?m)^\s*-\s*id\s*:\s*['\"]?(ENT_[A-Za-z0-9_-]+)['\"]?", txt):
                    slug = m.group(1).removeprefix("ENT_").lower().replace("_", "-")
                    if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", slug):
                        slugs.add(slug)
        oa = cand_root / "docs" / "06-handoff" / "openapi.yaml"
        if oa.is_file():
            try:
                txt = oa.read_text(encoding="utf-8", errors="ignore")
                for m in re.finditer(r"/api/v1/([a-z0-9][a-z0-9_-]{0,63})(?:/|\b)", txt):
                    slugs.add(m.group(1))
            except OSError:
                pass
    return slugs


ALLOWED_ENTITY_SLUGS = _discover_entity_slugs()
CORS_ORIGINS = [
    o.strip()
    for o in os.environ.get(
        "CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000",
    ).split(",")
    if o.strip()
]

# 默认演示状态机合法迁移表（生成具体项目时应替换为 Spec 编译的状态机 Guard）
ALLOWED_TRANSITIONS: Dict[str, Set[str]] = {
    "pending": {"active", "cancelled"},
    "active": {"completed", "cancelled"},
    "completed": set(),
    "cancelled": set(),
}

SEED_ITEMS = [
    ("示例单据 #1001", "pending", "待审核的初始演示记录", "demo_user"),
    ("示例单据 #1002", "pending", "高优先级加急审批单据", "demo_user"),
    ("示例单据 #1003", "active", "已生效的正常业务记录", "demo_user"),
    ("示例单据 #1004", "active", "执行中的常规处理记录", "ops_admin"),
    ("示例单据 #1005", "completed", "已完成的闭环业务记录", "demo_user"),
    ("示例单据 #1006", "cancelled", "已取消的终态留档记录", "ops_admin"),
]


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(reset: bool = False) -> None:
    with get_conn() as conn:
        if not reset:
            conn.execute("PRAGMA journal_mode=WAL;")  # 仅首次建表/初始化阶段设置一次，避免每次重置争抢排他锁
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS demo_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                note TEXT DEFAULT '',
                owner_id TEXT NOT NULL DEFAULT 'demo_user',
                version INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS idempotency_records (
                idem_key TEXT PRIMARY KEY,
                item_id INTEGER NOT NULL,
                endpoint TEXT NOT NULL DEFAULT '',
                entity_slug TEXT NOT NULL DEFAULT '',
                params_hash TEXT NOT NULL DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        idem_cols = {row[1] for row in conn.execute("PRAGMA table_info(idempotency_records)").fetchall()}
        for col in ("endpoint", "entity_slug", "params_hash"):
            if col not in idem_cols:
                conn.execute(f"ALTER TABLE idempotency_records ADD COLUMN {col} TEXT NOT NULL DEFAULT ''")
        if reset:
            conn.execute("DELETE FROM demo_items")
            conn.execute("DELETE FROM idempotency_records")
            try:
                conn.execute("DELETE FROM sqlite_sequence WHERE name = 'demo_items'")
            except sqlite3.OperationalError:
                pass
        count = conn.execute("SELECT COUNT(*) FROM demo_items").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO demo_items (title, status, note, owner_id) VALUES (?, ?, ?, ?)",
                SEED_ITEMS,
            )


class ItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    status: str = Field(default="pending")
    note: str = Field(default="")
    owner_id: Optional[str] = None


class ItemUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    status: Optional[str] = None
    note: Optional[str] = None
    version: Optional[int] = None


def _actor(x_user_id: Optional[str]) -> str:
    return str(x_user_id or DEFAULT_USER_ID).strip() or DEFAULT_USER_ID


def _clean_idem_key(raw: Optional[str]) -> Optional[str]:
    cleaned = str(raw or "").strip()
    return cleaned or None


def _validate_entity_slug(entity_slug: str) -> str:
    slug = str(entity_slug or "").strip().lower()
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", slug) or slug not in ALLOWED_ENTITY_SLUGS:
        raise HTTPException(status_code=404, detail=f"未知的实体标识：{entity_slug}")
    return slug


def _payload_dict(payload: Any) -> Dict[str, Any]:
    if hasattr(payload, "model_dump"):
        return payload.model_dump()
    if hasattr(payload, "dict"):
        return payload.dict()
    return dict(payload or {})


def _params_hash(params: Any) -> str:
    canonical = json.dumps(params, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _idem_record(
    conn: sqlite3.Connection,
    idem_key: str,
    endpoint: str,
    entity_slug: str,
    params_hash: str,
):
    row = conn.execute("SELECT * FROM idempotency_records WHERE idem_key = ?", (idem_key,)).fetchone()
    if row is None:
        return None
    # Legacy rows (empty context) are accepted as same-key replay only; new rows bind endpoint/entity/params.
    if row["endpoint"] and (
        row["endpoint"] != endpoint
        or row["entity_slug"] != entity_slug
        or row["params_hash"] != params_hash
    ):
        raise HTTPException(
            status_code=409,
            detail="Idempotency-Key 已绑定到其他端点/实体/参数；同一 Key 不得复用或篡改请求体",
        )
    return row


def _insert_idem(
    conn: sqlite3.Connection,
    idem_key: str,
    item_id: int,
    endpoint: str,
    entity_slug: str,
    params_hash: str,
) -> None:
    conn.execute(
        "INSERT INTO idempotency_records (idem_key, item_id, endpoint, entity_slug, params_hash) VALUES (?, ?, ?, ?, ?)",
        (idem_key, item_id, endpoint, entity_slug, params_hash),
    )


def _assert_owner(row: sqlite3.Row, actor: str) -> None:
    if str(row["owner_id"]) != actor:
        raise HTTPException(status_code=403, detail="无权访问或操作他人负责的业务记录（IDOR 防护）")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(reset=False)
    yield


app = FastAPI(
    title=f"{PROJECT_NAME} Backend",
    description="PM-OS 3.8 仿真原型后端模板（FastAPI + SQLite）",
    version="3.8.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": BACKEND_KEY,
        "version": "3.8.0",
        "port": PORT,
        "db_path": str(DB_PATH),
    }


@app.get("/api/")
def api_root():
    return {
        "message": f"{PROJECT_NAME} Backend (PM-OS 3.8)",
        "docs_url": "/docs",
        "endpoints": ["/api/health", "/api/items", "/api/v1/{entity_slug}/{item_id}", "/api/reset"],
    }


@app.get("/api/items")
def list_items(x_user_id: Optional[str] = Header(default=None, alias="X-User-Id")):
    actor = _actor(x_user_id)
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT * FROM demo_items WHERE owner_id = ? ORDER BY id DESC",
            (actor,),
        ).fetchall()
        return {"items": [dict(r) for r in rows]}


@app.get("/api/items/{item_id}")
def get_item(item_id: int, x_user_id: Optional[str] = Header(default=None, alias="X-User-Id")):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")
        _assert_owner(row, _actor(x_user_id))
        return dict(row)


@app.get("/api/v1/{entity_slug}/{item_id}")
def get_entity_item(
    entity_slug: str,
    item_id: int,
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    _validate_entity_slug(entity_slug)
    return get_item(item_id, x_user_id=x_user_id)


@app.post("/api/v1/{entity_slug}", status_code=201)
def create_entity_item(
    entity_slug: str,
    payload: ItemCreate,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    _validate_entity_slug(entity_slug)
    return _create_item_for_entity(
        payload,
        entity_slug=entity_slug,
        endpoint=f"POST /api/v1/{entity_slug}",
        idempotency_key=idempotency_key,
        x_user_id=x_user_id,
    )


@app.post("/api/items", status_code=201)
def create_item(
    payload: ItemCreate,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    return _create_item_for_entity(
        payload,
        entity_slug="items",
        endpoint="POST /api/items",
        idempotency_key=idempotency_key,
        x_user_id=x_user_id,
    )


def _create_item_for_entity(
    payload: ItemCreate,
    entity_slug: str,
    endpoint: str,
    idempotency_key: Optional[str] = None,
    x_user_id: Optional[str] = None,
):
    actor = _actor(x_user_id)
    idem_key = _clean_idem_key(idempotency_key)
    requested_owner = str(payload.owner_id or "").strip()
    if requested_owner and requested_owner != actor:
        raise HTTPException(status_code=403, detail="不得以其他用户身份创建业务记录（owner_id 越权）")
    if payload.status not in ALLOWED_TRANSITIONS:
        raise HTTPException(status_code=422, detail=f"非法初始状态: {payload.status}")

    normalized_payload = _payload_dict(payload)
    normalized_payload["owner_id"] = actor
    params_hash = _params_hash(normalized_payload)

    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        if idem_key:
            existing = _idem_record(conn, idem_key, endpoint, entity_slug, params_hash)
            if existing:
                row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (existing["item_id"],)).fetchone()
                if row:
                    _assert_owner(row, actor)
                    return dict(row)
                raise HTTPException(status_code=409, detail="幂等记录关联的业务记录不存在")
            try:
                # 先占位插入幂等键，再建业务记录，最后回填 item_id；整段位于同一写事务。
                _insert_idem(conn, idem_key, 0, endpoint, entity_slug, params_hash)
            except sqlite3.IntegrityError:
                raise HTTPException(status_code=409, detail="重复的 Idempotency-Key 并发请求")

        cur = conn.execute(
            "INSERT INTO demo_items (title, status, note, owner_id) VALUES (?, ?, ?, ?)",
            (payload.title, payload.status, payload.note, actor),
        )
        new_id = cur.lastrowid
        if idem_key and new_id is not None:
            conn.execute("UPDATE idempotency_records SET item_id = ? WHERE idem_key = ?", (new_id, idem_key))
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (new_id,)).fetchone()
        return dict(row)


@app.patch("/api/items/{item_id}")
def update_item(
    item_id: int,
    payload: ItemUpdate,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    actor = _actor(x_user_id)
    idem_key = _clean_idem_key(idempotency_key)
    endpoint = f"PATCH /api/items/{item_id}"
    entity_slug = "items"
    params_hash = _params_hash(_payload_dict(payload))
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")
        _assert_owner(row, actor)

        if idem_key:
            existing = _idem_record(conn, idem_key, endpoint, entity_slug, params_hash)
            if existing:
                prior = conn.execute("SELECT * FROM demo_items WHERE id = ?", (existing["item_id"],)).fetchone()
                if prior:
                    _assert_owner(prior, actor)
                    return dict(prior)
                raise HTTPException(status_code=409, detail="幂等记录关联的业务记录不存在")
            try:
                # 先插幂等占位记录，再执行状态/版本更新；异常时同一事务回滚。
                _insert_idem(conn, idem_key, item_id, endpoint, entity_slug, params_hash)
            except sqlite3.IntegrityError:
                raise HTTPException(status_code=409, detail="重复的 Idempotency-Key 并发请求")

        if payload.version is not None and payload.version != row["version"]:
            raise HTTPException(status_code=409, detail="数据已被并发修改，请刷新后重试")

        current_status = row["status"]
        target_status = payload.status if payload.status is not None else current_status
        if payload.status is not None and target_status != current_status:
            allowed = ALLOWED_TRANSITIONS.get(current_status, set())
            if target_status not in allowed:
                raise HTTPException(
                    status_code=409,
                    detail=f"状态机拦截：不允许从 {current_status} 跳转至 {target_status}",
                )

        title = payload.title if payload.title is not None else row["title"]
        note = payload.note if payload.note is not None else row["note"]
        if payload.version is not None:
            cur = conn.execute(
                "UPDATE demo_items SET title = ?, status = ?, note = ?, version = version + 1 WHERE id = ? AND version = ?",
                (title, target_status, note, item_id, payload.version),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=409, detail="数据已被并发修改，请刷新后重试")
        else:
            conn.execute(
                "UPDATE demo_items SET title = ?, status = ?, note = ?, version = version + 1 WHERE id = ?",
                (title, target_status, note, item_id),
            )
        updated = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        return dict(updated)


@app.post("/api/v1/{entity_slug}/{item_id}/transitions/{target_status}")
def transition_item(
    entity_slug: str,
    item_id: int,
    target_status: str,
    payload: Optional[Dict[str, Any]] = None,
    idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key"),
    x_user_id: Optional[str] = Header(default=None, alias="X-User-Id"),
):
    """兼容 Spec 编译 OpenAPI 路径的状态机转换端点（先查幂等，再强制校验数据库真实状态与乐观锁）。"""
    slug = _validate_entity_slug(entity_slug)
    actor = _actor(x_user_id)
    idem_key = _clean_idem_key(idempotency_key)
    body = payload or {}
    endpoint = f"POST /api/v1/{slug}/{item_id}/transitions/{target_status}"
    params_hash = _params_hash({"target_status": target_status, "body": body})
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")
        _assert_owner(row, actor)
        if idem_key:
            existing = _idem_record(conn, idem_key, endpoint, slug, params_hash)
            if existing:
                prior = conn.execute("SELECT * FROM demo_items WHERE id = ?", (existing["item_id"],)).fetchone()
                if prior:
                    _assert_owner(prior, actor)
                    return dict(prior)
                raise HTTPException(status_code=409, detail="幂等记录关联的业务记录不存在")
            try:
                # 状态更新前先占位插入幂等记录，防止并发重复推进；更新失败随事务整体回滚。
                _insert_idem(conn, idem_key, item_id, endpoint, slug, params_hash)
            except sqlite3.IntegrityError:
                raise HTTPException(status_code=409, detail="重复的 Idempotency-Key 并发请求")
        req_ver = body.get("version")
        if req_ver is not None and req_ver != row["version"]:
            raise HTTPException(status_code=409, detail="数据已被并发修改，请刷新后重试")
        actual_status = row["status"]
        req_from = body.get("from")
        if req_from is not None and req_from != actual_status:
            raise HTTPException(
                status_code=409,
                detail=f"状态机拦截：{slug}#{item_id} 当前真实状态为 {actual_status}，与声明前置状态 {req_from} 不一致",
            )
        allowed = ALLOWED_TRANSITIONS.get(actual_status, set())
        if target_status not in allowed:
            raise HTTPException(
                status_code=409,
                detail=f"状态机拦截：不允许 {slug}#{item_id} 从 {actual_status} 跳转至 {target_status}",
            )
        if req_ver is not None:
            cur = conn.execute(
                "UPDATE demo_items SET status = ?, version = version + 1 WHERE id = ? AND version = ?",
                (target_status, item_id, req_ver),
            )
            if cur.rowcount == 0:
                raise HTTPException(status_code=409, detail="数据已被并发修改，请刷新后重试")
        else:
            conn.execute(
                "UPDATE demo_items SET status = ?, version = version + 1 WHERE id = ?",
                (target_status, item_id),
            )
        updated = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        return dict(updated)


@app.post("/api/reset")
def reset_demo_data(
    request: Request,
    x_role: Optional[str] = Header(default=None, alias="X-Role"),
    x_admin_token: Optional[str] = Header(default=None, alias="X-Admin-Token"),
):
    if os.environ.get("PM_OS_ALLOW_RESET", "") != "1" and os.environ.get("PM_OS_ALLOW_UNSAFE_RESET", "") != "1":
        raise HTTPException(
            status_code=403,
            detail="演示数据重置默认关闭；请在服务端显式设置环境变量 PM_OS_ALLOW_RESET=1 后再调用",
        )
    expected_token = os.environ.get("PM_OS_ADMIN_TOKEN", "").strip()
    if expected_token:
        if not x_admin_token or not hmac.compare_digest(x_admin_token.strip(), expected_token):
            raise HTTPException(status_code=403, detail="管理密钥无效，拒绝重置演示数据")
    else:
        client_host = request.client.host if request.client else ""
        if client_host not in ("127.0.0.1", "::1", "localhost", "testclient"):
            raise HTTPException(status_code=403, detail="未配置 PM_OS_ADMIN_TOKEN 时仅允许本机回环调用重置接口")
        if str(x_role or "").strip().upper() != "ROLE_ADMIN":
            raise HTTPException(status_code=403, detail="重置演示数据仅限管理员操作（需 X-Role: ROLE_ADMIN）")
    init_db(reset=True)
    return {"status": "reset", "seed_count": len(SEED_ITEMS)}


if __name__ == "__main__":
    import uvicorn

    init_db(reset=False)
    print(f"=== {PROJECT_NAME} Backend (PM-OS 3.8) ===")
    print(f"Port: {PORT} | SQLite: {DB_PATH}")
    print(f"Docs: http://localhost:{PORT}/docs")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
