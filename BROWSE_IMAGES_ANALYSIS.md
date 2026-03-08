# "浏览图片"功能代码分析与技术说明

## 功能概述

"浏览图片"功能允许用户为生成的行程单添加相关图片。功能包括：
1. 从行程单中提取景点信息
2. 搜索景点相关的图片URL
3. 将图片插入到行程单的对应位置

---

## 代码位置

### 后端代码
- **主入口**：`api_server.py` - `/api/images` 端点（第720行）
- **提取景点**：`api_server.py` - `extract_attractions_from_itinerary()` 函数（第246行）
- **搜索图片**：`api_server.py` - `search_image_url()` 函数（第298行）
- **图片搜索API**：`src/agent/tools/tool.py` - `search_images_with_serper()` 函数（第228行）
- **插入图片**：`api_server.py` - `insert_images_into_itinerary()` 函数（第628行）
- **图片代理**：`api_server.py` - `/api/image-proxy` 端点（第773行）

### 前端代码
- **组件**：`frontend/src/components/ItineraryPage.jsx`
- **处理函数**：`handleLoadImages()` 函数（第494行）
- **图片显示组件**：`ImageComponent` 组件（第6行）

---

## 技术实现分析

### 1. 提取景点信息 - ✅ 使用 LLM

**函数**：`extract_attractions_from_itinerary()`

**实现方式**：
```python
# 使用 DeepSeek LLM 提取景点信息
result = await llm_client.generate_json(
    messages,
    schema_name="extract_attractions",
    schema=schema,
    max_tokens=1000,
)
```

**LLM的作用**：
- 从行程单文本中识别和提取主要景点、地标、酒店、餐厅的名称
- 为每个地点生成适合搜索图片的英文关键词
- 使用JSON schema确保输出格式统一

**LLM模型**：DeepSeek（通过 `llm_client`）

**输入**：行程单文本（最多3000字符）+ 目的地城市

**输出**：结构化数据（JSON格式）
```json
{
  "attractions": [
    {
      "name": "景点名称",
      "search_keywords": "English keywords for image search"
    }
  ]
}
```

---

### 2. 搜索图片 - ❌ 不使用 MCP，使用 Serper API（直接HTTP调用）

**函数**：`search_image_url()` → `search_images_with_serper()`

**实现方式**：
```python
# 直接调用 Serper API（不是MCP）
async with httpx.AsyncClient(timeout=30.0) as client:
    response = await client.post(
        SERPER_API_URL,  # "https://google.serper.dev/images"
        headers=headers,
        json=payload,
    )
```

**技术栈**：
- **API服务**：Serper API（Google图片搜索API的封装）
- **调用方式**：直接HTTP POST请求（使用 `httpx` 库）
- **不是MCP**：这是一个标准的REST API调用，不是MCP协议

**API详情**：
- **URL**：`https://google.serper.dev/images`
- **认证方式**：API Key（通过 `X-API-KEY` header）
- **请求参数**：
  ```json
  {
    "q": "destination attraction_name search_keywords",
    "num": 5  // 最多返回5个结果
  }
  ```

**返回数据**：
```json
{
  "images": [
    {
      "imageUrl": "https://...",
      "link": "https://...",
      "title": "图片标题"
    }
  ]
}
```

---

### 3. 插入图片到行程单 - ✅ 使用 LLM

**函数**：`insert_images_into_itinerary()`

**实现方式**：
```python
# 使用 DeepSeek LLM 智能插入图片
result = await llm_client.generate_json(
    messages,
    schema_name="insert_images",
    schema=schema,
    max_tokens=4000,
)
```

**LLM的作用**：
- 理解行程单的结构和内容
- 将图片智能插入到对应景点名称或描述之后
- 使用Markdown图片语法：`![景点名称](图片URL)`
- 保持原有Markdown格式和结构不变

**LLM模型**：DeepSeek（通过 `llm_client`）

**Fallback机制**：
- 如果LLM失败，使用规则匹配方式插入（`_simple_insert_images()`函数）
- 规则匹配会查找景点名称的多种模式（`## 名称`、`### 名称`、`**名称**`等）

---

### 4. 图片代理 - ❌ 不使用 LLM，不使用 MCP

**端点**：`/api/image-proxy`

**功能**：
- 解决CORS（跨域资源共享）问题
- 添加完整的浏览器请求头，绕过反爬虫机制
- 代理外部图片URL，确保前端可以正常加载图片

**实现方式**：
- 使用 `httpx` 库代理请求
- 添加浏览器请求头（User-Agent、Referer、Accept等）
- 返回图片二进制内容

**不使用LLM**：这是一个简单的HTTP代理功能

**不使用MCP**：直接HTTP请求代理

---

## 完整流程

```mermaid
sequenceDiagram
    participant Frontend as 前端
    participant API as API服务器
    participant LLM as DeepSeek LLM
    participant Serper as Serper API
    
    Frontend->>API: POST /api/images<br/>{itinerary, destination}
    
    API->>LLM: 提取景点信息<br/>(extract_attractions)
    LLM-->>API: 返回景点列表<br/>(name, search_keywords)
    
    loop 每个景点（最多10个）
        API->>Serper: POST /images<br/>搜索图片
        Serper-->>API: 返回图片URL列表
        API->>API: 选择第一个有效URL
    end
    
    API->>LLM: 插入图片到行程单<br/>(insert_images)
    LLM-->>API: 返回带图片的行程单<br/>(Markdown格式)
    
    API-->>Frontend: 返回图片列表和<br/>带图片的行程单
    
    Note over Frontend: 前端显示图片，<br/>使用 /api/image-proxy 代理加载
```

---

## 技术总结

| 步骤 | 使用的技术 | 是否使用LLM | 是否使用MCP | 说明 |
|------|----------|-----------|-----------|------|
| **提取景点信息** | DeepSeek LLM | ✅ **是** | ❌ 否 | 使用LLM从行程单中提取景点和生成搜索关键词 |
| **搜索图片** | Serper API | ❌ 否 | ❌ **否** | 直接HTTP调用Serper API，不是MCP协议 |
| **插入图片** | DeepSeek LLM | ✅ **是** | ❌ 否 | 使用LLM智能将图片插入到行程单对应位置 |
| **图片代理** | HTTP代理 | ❌ 否 | ❌ **否** | 简单的HTTP代理，解决CORS问题 |

---

## 关键发现

### ✅ 使用 LLM 的部分：
1. **提取景点信息** - 使用DeepSeek从文本中提取结构化数据
2. **插入图片** - 使用DeepSeek智能匹配图片和景点位置

### ❌ 不使用 MCP 的部分：
1. **图片搜索** - 使用Serper API（标准REST API，不是MCP协议）
2. **图片代理** - 直接HTTP代理

### 🔍 为什么图片搜索不使用MCP？

从代码可以看出，图片搜索功能使用的是 **Serper API**，这是一个标准的REST API服务，而不是MCP（Model Context Protocol）协议。

**MCP的特点**：
- 使用SSE（Server-Sent Events）或标准输入输出进行通信
- 需要MCP客户端库（如 `mcp.client.session`）
- 支持工具发现和调用

**Serper API的特点**：
- 标准REST API（HTTP POST）
- 直接使用 `httpx` 库调用
- 无需MCP客户端

因此，**"浏览图片"功能主要依赖LLM（DeepSeek），图片搜索使用的是标准REST API（Serper），而不是MCP协议**。

---

## 代码引用

### 1. 提取景点信息（使用LLM）

```246:295:api_server.py
async def extract_attractions_from_itinerary(itinerary: str, destination: str) -> List[Dict[str, str]]:
    """从行程单中提取景点信息，用于搜索图片"""
    schema = {
        "type": "object",
        "properties": {
            "attractions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "景点名称"},
                        "search_keywords": {"type": "string", "description": "用于搜索图片的关键词（英文）"},
                    },
                    "required": ["name", "search_keywords"],
                },
            },
        },
        "required": ["attractions"],
    }
    
    messages = [
        {
            "role": "system",
            "content": (
                "你是信息提取专家。从行程单中提取主要景点、地标、酒店、餐厅的名称，"
                "并为每个地点生成适合搜索图片的英文关键词。"
                "只提取重要的、有代表性的地点，每个地点提取一个即可。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"请从以下{destination}的行程单中提取主要景点和地点：\n\n"
                f"{itinerary[:3000]}\n\n"
                "为每个地点生成适合搜索图片的英文关键词。"
            ),
        },
    ]
    
    try:
        result = await llm_client.generate_json(
            messages,
            schema_name="extract_attractions",
            schema=schema,
            max_tokens=1000,
        )
        return result.get("attractions", [])
    except Exception as e:
        print(f"提取景点失败: {e}")
        return []
```

### 2. 搜索图片（使用Serper API，不是MCP）

```228:273:src/agent/tools/tool.py
async def search_images_with_serper(
    query: str,
    num_results: int = 10,
) -> list[Dict[str, Any]]:
    """
    使用 Serper API 搜索图片
    
    Args:
        query: 搜索查询字符串
        num_results: 返回的图片数量（最多10个）
    
    Returns:
        图片信息列表，每个包含 title, link, imageUrl 等字段
    """
    if not SERPER_API_KEY:
        raise ValueError("SERPER_API_KEY 未配置")
    
    headers = {
        "X-API-KEY": SERPER_API_KEY,
        "Content-Type": "application/json",
    }
    
    payload = {
        "q": query,
        "num": min(num_results, 10),  # Serper 最多返回10个结果
    }
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                SERPER_API_URL,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
            
            # 提取图片信息
            images = result.get("images", [])
            return images
    except httpx.HTTPStatusError as e:
        logger.error(f"Serper API 请求失败: {e.response.status_code} - {e.response.text}")
        raise
    except Exception as e:
        logger.error(f"Serper 图片搜索失败: {e}")
        raise
```

### 3. 插入图片（使用LLM）

```628:689:api_server.py
async def insert_images_into_itinerary(itinerary: str, images: List[Dict[str, str]]) -> str:
    """将图片插入到行程单中对应的景点位置"""
    if not images:
        return itinerary
    
    # 构建图片映射：景点名称 -> 图片URL
    image_map = {}
    for img in images:
        name = img.get("name", "")
        url = img.get("url", "")
        if name and url:
            image_map[name] = url
    
    # 使用 LLM 将图片插入到行程单中
    schema = {
        "type": "object",
        "properties": {
            "itinerary_with_images": {
                "type": "string",
                "description": "插入图片后的完整行程单Markdown内容。在每个景点名称附近插入图片，使用Markdown图片语法：![景点名称](图片URL)。图片应该紧跟在景点名称或描述之后。",
            },
        },
        "required": ["itinerary_with_images"],
    }
    
    # 构建图片信息文本
    images_info = "\n".join([
        f"- {img['name']}: {img['url']}" for img in images
    ])
    
    messages = [
        {
            "role": "system",
            "content": (
                "你是Markdown编辑专家。将图片插入到行程单中对应的景点位置。"
                "在每个景点名称或描述之后，使用Markdown图片语法插入对应的图片。"
                "图片应该紧跟在景点名称或描述之后，让图片和文字匹配。"
                "保持原有的Markdown格式和结构不变。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"原始行程单：\n{itinerary}\n\n"
                f"需要插入的图片（景点名称 -> 图片URL）：\n{images_info}\n\n"
                "请将每张图片插入到对应景点名称或描述之后，使用格式：![景点名称](图片URL)"
            ),
        },
    ]
    
    try:
        result = await llm_client.generate_json(
            messages,
            schema_name="insert_images",
            schema=schema,
            max_tokens=4000,
        )
        return result.get("itinerary_with_images", itinerary)
    except Exception as e:
        print(f"插入图片失败: {e}")
        # 如果LLM失败，使用简单匹配方式插入
        return _simple_insert_images(itinerary, image_map)
```

---

## 结论

**"浏览图片"功能的技术实现：**

1. ✅ **主要使用 LLM（DeepSeek）**：
   - 提取景点信息（结构化数据提取）
   - 插入图片到行程单（智能匹配和插入）

2. ❌ **不使用 MCP**：
   - 图片搜索使用的是 **Serper API**（标准REST API）
   - 直接使用 `httpx` 进行HTTP调用，不是MCP协议

3. 🔧 **辅助功能**：
   - 图片代理（HTTP代理，解决CORS问题）
   - Fallback机制（LLM失败时使用规则匹配）

因此，**"浏览图片"功能主要依赖LLM的能力，图片搜索使用的是标准REST API而非MCP协议**。



