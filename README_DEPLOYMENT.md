# Travel Agent 部署指南

本指南帮助你将 Travel Agent 项目部署到生产环境，让其他用户可以使用。

## 目录

1. [准备工作](#准备工作)
2. [配置 Supabase 数据库](#配置-supabase-数据库)
3. [配置 MCP 服务](#配置-mcp-服务)
4. [配置 LLM API](#配置-llm-api)
5. [本地运行](#本地运行)
6. [云平台部署](#云平台部署)
7. [常见问题](#常见问题)

---

## 准备工作

### 1. 克隆项目

```bash
git clone <your-repo-url>
cd travel_agent_with_personailty
```

### 2. 创建环境配置文件

```bash
cp .env.example .env
```

**重要：** 不要将 `.env` 文件提交到 Git！它包含敏感的 API 密钥。

---

## 配置 Supabase 数据库

Supabase 提供免费的 PostgreSQL 云数据库，适合本项目使用。

### 1. 创建 Supabase 项目

1. 访问 [https://supabase.com](https://supabase.com) 并注册/登录
2. 点击 **New Project** 创建新项目
3. 填写项目名称和数据库密码
4. 选择离你用户最近的区域
5. 等待项目创建完成（约 1-2 分钟）

### 2. 获取数据库连接字符串

1. 进入项目后，点击左侧 **Project Settings** (齿轮图标)
2. 选择 **Database** 标签
3. 在 **Connection string** 部分，选择 **URI** 格式
4. 复制 **Connection pooling** 的连接字符串（端口 6543）

连接字符串格式：
```
postgresql://postgres.[project-ref]:[password]@aws-0-[region].pooler.supabase.com:6543/postgres
```

### 3. 配置 .env 文件

将连接字符串粘贴到 `.env` 文件的 `DATABASE_URL`：

```env
DATABASE_URL=postgresql://postgres.xxxxx:your-password@aws-0-ap-southeast.pooler.supabase.com:6543/postgres
```

**注意：** 如果遇到连接问题，也可以使用 **Direct connection**（端口 5432），但 pooler 连接更适合高并发场景。

---

## 配置 MCP 服务

本项目使用三个 MCP (Model Context Protocol) 服务：

### 1. 12306 火车票 MCP (必须)

这是查询火车票信息的核心服务，需要在 ModelScope 平台启动。

**步骤：**

1. 访问 [https://modelscope.cn/studios/iic/12306-mcp](https://modelscope.cn/studios/iic/12306-mcp)
2. 登录 ModelScope 账号（可使用阿里云账号）
3. 点击 **启动服务** 或 **运行**
4. 等待服务启动完成（约 30 秒）
5. 复制显示的 **SSE URL**

URL 格式类似：
```
https://mcp.api-inference.modelscope.net/[instance-id]/sse
```

配置 `.env`：
```env
MCP_RAIL_URL=https://mcp.api-inference.modelscope.net/xxxxx/sse
```

**注意：** 这个 URL 是临时的，每次重启服务会变化。如果部署到生产环境，建议：
- 保持 ModelScope 服务持续运行
- 或者部署自己的 12306 MCP 服务实例

### 2. 高德地图 MCP (可选，用于位置信息)

1. 访问 [https://lbs.amap.com](https://lbs.amap.com) 注册账号
2. 创建应用，获取 **Web 服务 API Key**
3. 配置 `.env`：

```env
MCP_GAODE_KEY=your_amap_api_key
```

### 3. 智谱搜索 MCP (可选，用于网络搜索)

1. 访问 [https://open.bigmodel.cn](https://open.bigmodel.cn) 注册账号
2. 获取 API Key
3. 配置 `.env`：

```env
MCP_ZHIPU_AUTH=your_api_key
```

---

## 配置 LLM API

项目支持多个 LLM 提供商，至少需要配置一个：

### DeepSeek (推荐，性价比高)

```env
DEEPSEEK_API_KEY=your_deepseek_api_key
DEEPSEEK_BASE_URL=https://api.deepseek.com
```

获取 API Key: [https://platform.deepseek.com](https://platform.deepseek.com)

### OpenAI (或兼容服务)

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=https://api.openai.com/v1
```

### 阿里 Qwen

```env
QWEN_API_KEY=your_qwen_api_key
QWEN_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
```

### 智谱 GLM

```env
GLMASR_API_KEY=your_glm_api_key
```

---

## 本地运行

### 1. 安装依赖

**后端：**
```bash
pip install -r requirements.txt
```

**前端：**
```bash
cd frontend
npm install
```

### 2. 启动服务

**后端：**
```bash
python api_server.py
```
默认运行在 `http://localhost:8888`

**前端：**
```bash
cd frontend
npm run dev
```
默认运行在 `http://localhost:3000`

### 3. 访问应用

打开浏览器访问 `http://localhost:3000`

---

## 云平台部署

### 方案 1: Railway + Vercel

**后端 (Railway):**

1. 访问 [https://railway.app](https://railway.app) 注册
2. 创建新项目，选择 **Deploy from GitHub repo**
3. 配置环境变量（从 `.env` 复制）
4. Railway 会自动检测 Python 项目并部署

**前端 (Vercel):**

1. 访问 [https://vercel.com](https://vercel.com) 注册
2. 导入 GitHub 仓库
3. Root Directory 设置为 `frontend`
4. 配置环境变量 `VITE_API_URL=https://your-railway-app.railway.app`

### 方案 2: Render (前后端一体)

1. 访问 [https://render.com](https://render.com) 注册
2. 创建 **Web Service**
3. 连接 GitHub 仓库
4. 配置：
   - Build Command: `pip install -r requirements.txt && cd frontend && npm install && npm run build`
   - Start Command: `python api_server.py`
5. 添加环境变量

### 方案 3: 阿里云/腾讯云服务器

1. 购买云服务器（最低配置即可）
2. 安装 Python 3.10+ 和 Node.js
3. 使用 systemd 或 supervisor 保持服务运行
4. 配置 Nginx 反向代理

---

## 常见问题

### Q: 数据库连接失败

检查以下几点：
1. DATABASE_URL 是否正确复制
2. Supabase 项目是否正常运行
3. 尝试使用 Direct connection (端口 5432) 而非 Pooler

### Q: 12306 MCP 服务无法连接

1. 确认 ModelScope 服务已启动
2. 复制最新的 SSE URL（每次重启会变化）
3. 检查网络是否能访问 ModelScope

### Q: CORS 错误

配置 `.env` 的 `CORS_ORIGINS`：
```env
CORS_ORIGINS=https://your-frontend-domain.com,https://another-domain.com
```

多个域名用逗号分隔。

### Q: 前端 API 请求失败

如果前后端分开部署，需要配置前端的环境变量：
```env
VITE_API_URL=https://your-backend-url.com
```

并修改 `frontend/src/App.jsx` 中的 API 地址。

---

## 安全提醒

1. **不要提交 `.env` 文件** 到 Git 或公开仓库
2. 定期更换 API 密钥
3. 生产环境使用强密码
4. 限制 CORS 允许的域名
5. 考虑添加用户认证和访问限制

---

## 获取帮助

如有问题，请：
1. 查看项目 [GitHub Issues](https://github.com/langchain-ai/new-langgraph-project/issues)
2. 参考 [LangGraph 文档](https://langchain-ai.github.io/langgraph/)
3. 参考 [Supabase 文档](https://supabase.com/docs)