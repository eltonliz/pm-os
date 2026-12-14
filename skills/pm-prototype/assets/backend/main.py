"""
PM-OS 2.1 — 仿真原型后端模板 (FastAPI)
---------------------------------------------
特性:
  1. 端口默认 3000 (可通过 PORT 环境变量覆盖)
  2. SQLite 数据库 (新项目可改 PostgreSQL/MySQL)
  3. 健康检查 /api/health
  4. CORS 跨域配置

本地开发:
  cd backend && python -m venv venv
  venv\\Scripts\\activate  # Windows
  source venv/bin/activate  # macOS/Linux
  pip install -r requirements.txt
  python main.py
"""
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

# ============================================
# 配置
# ============================================
PORT = int(os.environ.get("PORT", "3000"))
BACKEND_KEY = os.environ.get("BACKEND_KEY", "pm-os-prototype")

app = FastAPI(
    title="{PROJECT_NAME} Backend",
    description="POM 新项目后端模板",
    version="1.0.0",
)

# ============================================
# CORS (允许前端跨域访问)
# ============================================
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],  # 仅本地原型；部署时改为具体域名
    allow_methods=["*"],
    allow_headers=["*"],
)

# ============================================
# 健康检查
# ============================================
@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "service": BACKEND_KEY,
        "port": PORT,
    }

# ============================================
# 业务路由 (开发时在此扩展)
# ============================================
@app.get("/api/")
async def api_root():
    return {
        "message": "POM Backend Template",
        "docs_url": "/docs",
        "endpoints": ["/api/health"],
    }


# ============================================
# 启动
# ============================================
if __name__ == "__main__":
    import uvicorn
    print(f"=== {BACKEND_KEY} Backend (POM Template) ===")
    print(f"Port: {PORT}")
    print(f"Docs: http://localhost:{PORT}/docs")
    uvicorn.run(app, host=os.environ.get("HOST", "127.0.0.1"), port=PORT)
