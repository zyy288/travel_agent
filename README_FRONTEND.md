# Travel Agent - FastAPI + React 前端方案

这是一个高性能的前端解决方案，使用 FastAPI 作为后端 API 服务器，React + Vite 作为前端框架。

## 为什么选择这个方案？

- ✅ **性能优秀**：FastAPI 异步处理，不会阻塞
- ✅ **流式更新**：支持 Server-Sent Events (SSE)，实时显示进度
- ✅ **美观现代**：React 组件化，UI 可定制
- ✅ **易于部署**：前后端分离，可以独立部署

## 安装和运行

### 1. 安装后端依赖

```bash
pip install fastapi uvicorn[standard] pydantic
```

或者使用 requirements.txt：

```bash
pip install -r requirements.txt
```

### 2. 启动后端服务器

```bash
python api_server.py
```

后端将在 `http://localhost:8000` 运行。

### 3. 安装前端依赖

```bash
cd frontend
npm install
```

### 4. 启动前端开发服务器

```bash
npm run dev
```

前端将在 `http://localhost:3000` 运行。

## 项目结构

```
travel_agent/
├── api_server.py          # FastAPI 后端服务器
├── frontend/              # React 前端
│   ├── src/
│   │   ├── components/   # React 组件
│   │   │   ├── TravelForm.jsx
│   │   │   ├── ResultsPage.jsx
│   │   │   └── ItineraryPage.jsx
│   │   ├── App.jsx       # 主应用组件
│   │   └── main.jsx      # 入口文件
│   ├── package.json
│   └── vite.config.js
└── requirements.txt
```

## API 端点

### POST /api/travel

创建旅行计划（流式响应）

**请求体：**
```json
{
  "origin_city": "北京",
  "destination_city": "上海",
  "start_date": "2025-12-10",
  "end_date": "2025-12-15",
  "days": "5",
  "people": "2",
  "budget": "5000元",
  "food_preferences": "川菜",
  "hotel_preferences": "四星级",
  "must_visit": "天安门",
  "interests": "文化",
  "deep_thinking": false
}
```

**响应：** Server-Sent Events (SSE) 流

### POST /api/followup

处理后续对话（流式响应）

**请求体：**
```json
{
  "user_request": "我想改成5天行程",
  "deep_thinking": false
}
```

## 功能特性

1. **流式更新**：实时显示每个节点的处理进度
2. **深度思考模式**：可选择是否启用完整搜索
3. **响应式设计**：支持移动端和桌面端
4. **美观的 UI**：现代化的渐变设计和动画效果

## 与 Streamlit 版本的对比

| 特性 | Streamlit | FastAPI + React |
|------|-----------|-----------------|
| 性能 | 阻塞，较慢 | 异步，快速 |
| UI 定制 | 有限 | 完全可定制 |
| 流式更新 | 困难 | 原生支持 |
| 部署 | 简单 | 需要前后端分离 |
| 学习曲线 | 低 | 中等 |

## 生产环境部署

### 后端部署

使用 Gunicorn + Uvicorn：

```bash
gunicorn api_server:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

### 前端部署

构建生产版本：

```bash
cd frontend
npm run build
```

部署到 Nginx 或其他静态文件服务器。

## 故障排除

### CORS 错误

如果遇到 CORS 错误，检查 `api_server.py` 中的 CORS 配置：

```python
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],  # 生产环境改为实际域名
    ...
)
```

### 端口冲突

- 后端默认端口：8000
- 前端默认端口：3000

可以在 `vite.config.js` 和 `api_server.py` 中修改端口。

## 下一步

- [ ] 添加用户认证
- [ ] 添加历史记录功能
- [ ] 优化移动端体验
- [ ] 添加更多动画效果
- [ ] 实现离线支持




















