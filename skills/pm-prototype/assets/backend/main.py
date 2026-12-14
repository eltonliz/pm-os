"""
PM-OS 3.0 — 高保真仿真原型后端模板 (FastAPI + SQLite)
---------------------------------------------
特性:
  1. 端口默认 3000 (可通过 PORT 环境变量覆盖)
  2. 内置标准库 sqlite3 持久化数据库（零额外 DB 依赖），支持一键重置种子数据
  3. 健康检查 /api/health 与示例业务 CRUD (/api/items, /api/reset)
  4. CORS 跨域配置

本地开发:
  cd backend && python3 -m venv venv
  source venv/bin/activate  # macOS/Linux (Windows: venv\\Scripts\\activate)
  pip install -r requirements.txt
  python3 main.py
"""
from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

PORT = int(os.environ.get("PORT", "3000"))
PROJECT_NAME = os.environ.get("PROJECT_NAME", "PM-OS Prototype")
BACKEND_KEY = os.environ.get("BACKEND_KEY", "pm-os-local")
DB_PATH = Path(os.environ.get("DB_PATH", Path(__file__).resolve().parent / "prototype.db"))

SEED_ITEMS = [
    ("示例单据 #1001", "pending", "待审核的初始演示记录"),
    ("示例单据 #1002", "active", "已生效的正常业务记录"),
    ("示例单据 #1003", "completed", "已完成的闭环业务记录"),
]


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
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
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        if reset:
            conn.execute("DELETE FROM demo_items")
        count = conn.execute("SELECT COUNT(*) FROM demo_items").fetchone()[0]
        if count == 0:
            conn.executemany(
                "INSERT INTO demo_items (title, status, note) VALUES (?, ?, ?)",
                SEED_ITEMS,
            )


class ItemCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    status: str = Field(default="pending")
    note: str = Field(default="")


class ItemUpdate(BaseModel):
    title: Optional[str] = None
    status: Optional[str] = None
    note: Optional[str] = None


app = FastAPI(
    title=f"{PROJECT_NAME} Backend",
    description="PM-OS 3.0 仿真原型后端模板（FastAPI + SQLite）",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    init_db(reset=False)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": BACKEND_KEY,
        "port": PORT,
        "db_path": str(DB_PATH),
    }


@app.get("/api/")
async def api_root():
    return {
        "message": f"{PROJECT_NAME} Backend (PM-OS 3.0)",
        "docs_url": "/docs",
        "endpoints": ["/api/health", "/api/items", "/api/reset"],
    }


@app.get("/api/items")
async def list_items():
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM demo_items ORDER BY id DESC").fetchall()
        return {"items": [dict(r) for r in rows]}


@app.post("/api/items", status_code=201)
async def create_item(payload: ItemCreate):
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO demo_items (title, status, note) VALUES (?, ?, ?)",
            (payload.title, payload.status, payload.note),
        )
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (cur.lastrowid,)).fetchone()
        return dict(row)


@app.patch("/api/items/{item_id}")
async def update_item(item_id: int, payload: ItemUpdate):
    with get_conn() as conn:
        row = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="记录不存在")
        title = payload.title if payload.title is not None else row["title"]
        status = payload.status if payload.status is not None else row["status"]
        note = payload.note if payload.note is not None else row["note"]
        conn.execute(
            "UPDATE demo_items SET title = ?, status = ?, note = ? WHERE id = ?",
            (title, status, note, item_id),
        )
        updated = conn.execute("SELECT * FROM demo_items WHERE id = ?", (item_id,)).fetchone()
        return dict(updated)


@app.post("/api/reset")
async def reset_demo_data():
    init_db(reset=True)
    return {"status": "reset", "seed_count": len(SEED_ITEMS)}


if __name__ == "__main__":
    import uvicorn

    init_db(reset=False)
    print(f"=== {PROJECT_NAME} Backend (PM-OS 3.0) ===")
    print(f"Port: {PORT} | SQLite: {DB_PATH}")
    print(f"Docs: http://localhost:{PORT}/docs")
    uvicorn.run(app, host="0.0.0.0", port=PORT)
