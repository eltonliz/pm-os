# PM-OS 3.3 — 仿真原型后端模板（FastAPI + SQLite）

## 本地开发

```bash
cd backend
python3 -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
python3 main.py
```

## 访问地址

- API 根：`http://localhost:3000/api/`
- 交互文档：`http://localhost:3000/docs`
- 健康检查：`http://localhost:3000/api/health`
- 示例数据：`GET/POST /api/items`、`PATCH /api/items/{id}`、`POST /api/reset`

## 数据持久化

本模板内置 Python 标准库 `sqlite3`（默认生成同级 `prototype.db`，可通过 `DB_PATH` 环境变量覆盖），启动自动建表并写入演示种子数据，前端顶栏「重置数据」按钮可调用 `POST /api/reset` 一键恢复初始状态。

扩展复杂表结构与状态机校验请参考 `references/backend-sim-standards.yml`。
