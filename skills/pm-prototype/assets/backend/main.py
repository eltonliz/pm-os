"""
PM-OS 3.0 — 高保真仿真原型后端模板 (FastAPI + SQLite)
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

import os
import sqlite3
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, Optional, Set

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

PORT = int(os.environ.get("PORT", "3000"))
PROJECT_NAME = os.environ.get("PROJECT_NAME", "PM-OS Prototype")
BACKEND_KEY = os.environ.get("BACKEND_KEY", "pm-os-local")
DB_PATH = Path(os.environ.get("DB_PATH", Path(__file__).resolve().parent / "prototype.db"))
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
    conn.execute("PRAGMA journal_mode=WAL;")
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
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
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
    owner_id: str = Field(default="demo_user")


class ItemUpdate(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    note: Optional[str] = None
    version: Optional[int] = None


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db(reset=False)
    yield


app = FastAPI(
    title=f"{PROJECT_NAME} Backend",
    description="PM-OS 3.0 仿真原型后端模板（FastAPI + SQLite）",
    version="3.0.0",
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
        "version": "3.0.0",
        "port": PORT,
        "db_path": str(DB_PATH),
    }


@app.get("/api/")
def api_root():
    return {
        "message": f"{PROJECT_NAME} Backend (PM-OS 3.0)",
        "docs_url": "/docs",
        "endpoints": ["/api/health", "/api/items", "/api/reset"],
    }


@app.get("/api/items")
def list_items():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM demo_items ORDER BY id DESC").fetchall()
        return {"items": [dict(r) for r in rows]}


@app.post("/api/items", status_code=201)
def create_item(payload: ItemCreate, idempotency_key: Optional[str] = Header(default=None, alias="Idempotency-Key")):
    if payload.status not in ALLOWED_TRANSITIONS:
        raise HTTPException(status_code=422, detail=f"非法初始状态: {payload.status}")

    with get_conn() as conn:
        if idempotency_key:
            existing = conn.execute(
                "SELECT item_id FROM idempotency_records WHERE idem_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing:
                row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (existing["item_id"],)).fetchone()
                if row:
                    return dict(row)

        cur = conn.execute(
            "INSERT INTO demo_items (title, status, note, owner_id) VALUES (?, ?, ?, ?)",
            (payload.title, payload.status, payload.note, payload.owner_id),
        )
        new_id = cur.lastrowid
        if idempotency_key and new_id is not None:
            try:
                conn.execute(
                    "INSERT INTO idempotency_records (idem_key, item_id) VALUES (?, ?)",
                    (idempotency_key, new_id),
                )
            except sqlite3.IntegrityError:
                conn.execute("DELETE FROM demo_items WHERE id = ?", (new_id,))
                existing = conn.execute(
                    "SELECT item_id FROM idempotency_records WHERE idem_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing:
                    row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (existing["item_id"],)).fetchone()
                    if row:
                        return dict(row)
                raise HTTPException(status_code=409, detail="重复的 Idempotency-Key 并发请求")
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (new_id,)).fetchone()
        return dict(row)


@app.patch("/api/items/{item_id}")
def update_item(item_id: int, payload: ItemUpdate):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")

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
):
    """兼容 Spec 编译 OpenAPI 路径的状态机转换端点（先查幂等，再强制校验数据库真实状态与乐观锁）。"""
    body = payload or {}
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")
        if idempotency_key:
            existing = conn.execute(
                "SELECT item_id FROM idempotency_records WHERE idem_key = ?",
                (idempotency_key,),
            ).fetchone()
            if existing:
                return dict(row)
        req_ver = body.get("version")
        if req_ver is not None and req_ver != row["version"]:
            raise HTTPException(status_code=409, detail="数据已被并发修改，请刷新后重试")
        actual_status = row["status"]
        req_from = body.get("from")
        if req_from is not None and req_from != actual_status:
            raise HTTPException(
                status_code=409,
                detail=f"状态机拦截：{entity_slug}#{item_id} 当前真实状态为 {actual_status}，与声明前置状态 {req_from} 不一致",
            )
        allowed = ALLOWED_TRANSITIONS.get(actual_status, set())
        if target_status not in allowed:
            raise HTTPException(
                status_code=409,
                detail=f"状态机拦截：不允许 {entity_slug}#{item_id} 从 {actual_status} 跳转至 {target_status}",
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
        if idempotency_key:
            try:
                conn.execute(
                    "INSERT INTO idempotency_records (idem_key, item_id) VALUES (?, ?)",
                    (idempotency_key, item_id),
                )
            except sqlite3.IntegrityError:
                pass
        updated = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        return dict(updated)


@app.post("/api/reset")
def reset_demo_data():
    init_db(reset=True)
    return {"status": "reset", "seed_count": len(SEED_ITEMS)}


if __name__ == "__main__":
    import uvicorn

    init_db(reset=False)
    print(f"=== {PROJECT_NAME} Backend (PM-OS 3.0) ===")
    print(f"Port: {PORT} | SQLite: {DB_PATH}")
    print(f"Docs: http://localhost:{PORT}/docs")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
