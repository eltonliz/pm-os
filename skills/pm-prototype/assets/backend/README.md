# POM — 新项目后端模板

## 本地开发

```bash
cd backend
python -m venv venv
# Windows:
venv\Scripts\activate
# macOS / Linux:
source venv/bin/activate

pip install -r requirements.txt
python main.py
```

## 访问地址

- API 根: http://localhost:3000/api/
- API 文档: http://localhost:3000/docs
- 健康检查: http://localhost:3000/api/health

## 扩展业务路由

编辑 `main.py`，在"业务路由"区域添加新的 API 端点：

```python
@app.get("/api/products")
async def list_products():
    return {"items": []}
```

## 切换数据库

本模板默认不绑定数据库。如需使用 SQLite / PostgreSQL / MySQL:

```bash
pip install sqlalchemy
```

然后参考 `backend-sim-standards.yml` 规范实现数据模型。
