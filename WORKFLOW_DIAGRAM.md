# 旅行代理工作流程图与节点说明

## 整体工作流程图

```mermaid
graph TD
    Start([用户请求]) --> Route[route_conversation<br/>路由对话意图]
    
    Route -->|第一轮/需要查询| Parse[parse_trip_request<br/>解析行程需求]
    Route -->|简单询问| Followup[handle_followup<br/>处理后续询问]
    Route -->|超过轮次| End1([结束])
    
    Parse --> Ticket[query_train_tickets<br/>查询火车票]
    Ticket --> City[fetch_city_recommendations<br/>获取城市推荐]
    City --> RoutePlan[plan_routes<br/>规划路线]
    RoutePlan --> Weather[query_weather<br/>查询天气]
    Weather --> Craft[craft_itinerary<br/>生成行程单]
    Craft --> Evaluate[evaluate_itinerary<br/>评估行程质量]
    Evaluate --> End2([结束])
    
    Followup --> End3([结束])
    
    style Start fill:#e1f5ff
    style End1 fill:#ffe1e1
    style End2 fill:#ffe1e1
    style End3 fill:#ffe1e1
    style Route fill:#fff4e1
    style Parse fill:#e1ffe1
    style Ticket fill:#f0e1ff
    style City fill:#f0e1ff
    style RoutePlan fill:#f0e1ff
    style Weather fill:#f0e1ff
    style Craft fill:#e1ffe1
    style Evaluate fill:#ffe1f0
    style Followup fill:#e1ffe1
```

## 详细节点说明

### 1. route_conversation（路由对话意图判断）

**功能**：
- 判断用户意图：是需要重新查询工具（改日期/目的地），还是简单询问
- 管理对话轮次（最多3轮）
- 更新对话历史

**是否调用LLM**：✅ **是**（规则优先，LLM作为后备）

**LLM的作用**：
- 当规则无法判断时，使用DeepSeek分析用户意图
- 判断用户意图类型：`query`（需要重新查询）、`modify`（修改偏好）、`ask`（简单询问）
- 使用JSON schema返回结构化结果

**调用的MCP**：❌ **无**

**实现方式**：
1. 首先使用关键词规则快速判断（修改关键词、查询关键词、询问关键词）
2. 规则无法判断时，调用DeepSeek LLM分析意图
3. 根据意图设置 `needs_requery` 标志

---

### 2. parse_trip_request（解析行程需求）

**功能**：
- 从用户的自然语言请求中提取结构化的行程偏好
- 支持多轮对话，合并已有偏好和新增信息
- 提取关键信息：出发地、目的地、日期、天数、兴趣、预算等

**是否调用LLM**：✅ **是**

**LLM的作用**：
- 使用DeepSeek从自然语言中提取结构化数据
- 使用JSON schema确保返回格式统一
- 多轮对话时，智能合并已有偏好和新需求，保留关键字段

**调用的MCP**：❌ **无**

**实现方式**：
1. 构建包含对话历史的消息
2. 调用DeepSeek的 `generate_json` 方法，传入结构化schema
3. 如果是多轮对话，尝试更新已有偏好（只更新用户明确提到的字段）
4. 如果LLM失败，使用规则提取作为后备方案

---

### 3. query_train_tickets（查询火车票）

**功能**：
- 查询出发地到目的地的高铁/动车/普通列车班次
- 获取车次、时间、票价等信息

**是否调用LLM**：❌ **否**

**LLM的作用**：❌ **无**

**调用的MCP**：✅ **是** - `rail` (12306-mcp)

**实现方式**：
1. 从 `trip_preferences` 中提取出发地、目的地、日期
2. 调用MCP工具 `call_mcp_tool("rail", arguments={...})`
3. 将MCP返回的文本结果存储到 `ticket_notes`

**MCP详情**：
- **服务器**：`rail` (12306-mcp)
- **URL**：`https://mcp.api-inference.modelscope.net/cee40cd06c7d49/sse`
- **工具名**：默认工具（自动选择）
- **参数**：`from_city`、`to_city`、`date`、`query`

---

### 4. fetch_city_recommendations（获取城市推荐）

**功能**：
- 获取目的地的景点、酒店、餐厅推荐
- 将搜索结果解析成结构化的三个表格（酒店表、景点表、餐厅表）
- 支持深度思考模式（完整搜索）和快速模式（截断搜索结果）

**是否调用LLM**：✅ **是**

**LLM的作用**：
- 使用DeepSeek将搜索结果文本解析成结构化表格
- 提取酒店、景点、餐厅的详细信息（名称、地址、价格、评分等）
- 使用JSON schema确保输出格式统一

**调用的MCP**：✅ **是** - `zhipu` (智谱搜索)

**实现方式**：
1. 构建搜索查询（包含目的地、天数、兴趣点）
2. 调用MCP工具 `call_mcp_tool("zhipu", arguments={...})`
3. 如果不启用深度思考，截断搜索结果（避免处理时间过长）
4. 使用DeepSeek的 `generate_json` 解析搜索结果为结构化表格
5. 将表格格式化为可读文本，同时保留结构化数据供后续使用

**MCP详情**：
- **服务器**：`zhipu` (智谱搜索)
- **URL**：`https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization=...`
- **工具名**：默认工具（自动选择）
- **参数**：`search_query`、`query`

---

### 5. plan_routes（规划路线）

**功能**：
- 规划出发地到目的地的交通路线
- 提供市内路线建议和交通方式

**是否调用LLM**：✅ **是**（作为后备方案）

**LLM的作用**：
- 当高德MCP失败时，使用DeepSeek生成基础路线建议
- 作为fallback机制，确保即使MCP失败也能返回路线信息

**调用的MCP**：✅ **是** - `gaode` (高德地图)

**实现方式**：
1. 使用高德地理编码API获取出发地和目的地的经纬度
2. 调用高德路线规划MCP工具
3. 如果MCP失败，使用DeepSeek生成基础路线建议（fallback）

**MCP详情**：
- **服务器**：`gaode` (高德地图)
- **URL**：`https://mcp.amap.com/sse?key=...`
- **工具名**：`maps_direction_transit_integrated`（路线规划）、`maps_geo`（地理编码）
- **参数**：`origin`（经纬度）、`destination`（经纬度）、`city`、`cityd`

---

### 6. query_weather（查询天气）

**功能**：
- 查询目的地的未来7天天气预报
- 提供温度、天气状况、风向风力、降水量等信息
- 根据天气情况提供穿衣建议

**是否调用LLM**：❌ **否**

**LLM的作用**：❌ **无**

**调用的MCP**：❌ **无**（直接调用和风天气API）

**实现方式**：
1. 使用城市名称到Location ID的映射表获取和风天气Location ID
2. 直接调用和风天气API获取7天天气预报
3. 解析天气数据并格式化输出
4. 根据温度范围自动生成穿衣建议（规则实现）

**API详情**：
- **服务**：和风天气API
- **端点**：`https://{api_host}/v7/weather/7d`
- **参数**：`location`（Location ID）、`key`（API密钥）、`lang`（语言）、`unit`（单位）

---

### 7. craft_itinerary（生成行程单）

**功能**：
- 整合所有收集到的信息（票务、推荐、路线、天气）生成完整行程单
- 支持中文和英文两种语言
- 使用DeepSeek和Kimi并行生成两份行程单，后续通过评分选择最优的
- 支持修改已有行程（多轮对话）

**是否调用LLM**：✅ **是**

**LLM的作用**：
- 使用DeepSeek和Kimi并行生成行程单（两份）
- 如果语言是英文，先生成中文行程单，然后使用DeepSeek翻译成英文
- 整合所有信息，生成结构化的Markdown格式行程单

**调用的MCP**：❌ **无**

**实现方式**：
1. 截断各部分信息，避免输入过长导致超时
2. 构建包含所有信息的提示词
3. 并行调用DeepSeek和Kimi生成两份行程单
4. 如果是英文模式，翻译行程单
5. 保存所有生成的行程单到 `generated_itineraries`，供后续评分使用

**LLM详情**：
- **DeepSeek**：主要生成模型
- **Kimi**：并行生成模型（使用kimi-k2-thinking模型，支持流式响应）
- **翻译**：使用DeepSeek进行中文到英文的翻译

---

### 8. evaluate_itinerary（评估行程质量）

**功能**：
- 对生成的行程单进行质量评分（0-100分）
- 如果有多个行程单，对每个都进行评分，选择得分更高的
- 保存评分结果和行程单对比到本地文件

**是否调用LLM**：✅ **是**

**LLM的作用**：
- 使用Qwen模型对行程单进行专业评分
- 评估7个维度：信息准确性、行文流畅度、预算控制、个性化需求、备选方案、景点细节、行文结构
- 每个维度包含多个子要点，模型判断每个子要点是否满足要求
- 支持中英文两种语言的评分

**调用的MCP**：❌ **无**

**实现方式**：
1. 检测行程单的实际语言（自动检测）
2. 提取用户需求信息（用于验证个性化需求是否满足）
3. 构建详细的评分提示词（包含所有评分维度和标准）
4. 调用Qwen模型进行评分
5. 如果有多个行程单，并行对每个进行评分
6. 选择得分最高的行程单作为最终结果
7. 保存评分结果和行程单对比到本地文件（JSON和TXT格式）

**LLM详情**：
- **模型**：Qwen Plus（通过DashScope API）
- **评分维度**：
  - 1.1 信息准确性（13.333分，3个子要点）
  - 1.3 行文流畅度（13.333分，3个子要点）
  - 1.4 成本预算控制（13.333分，3个子要点）
  - 2.1 个性化需求（15分，4个子要点）
  - 2.2 备选方案（15分，3个子要点）
  - 2.3 景点细节（15分，3个子要点）
  - 2.4 行文结构（15分，4个子要点）

---

### 9. handle_followup（处理后续询问）

**功能**：
- 处理用户对已有行程的简单询问
- 优先从结构化表格中查找信息（快速响应）
- 如果表格中没有，可以调用搜索获取新信息
- 基于已有信息生成友好的回复

**是否调用LLM**：✅ **是**

**LLM的作用**：
- 使用DeepSeek从结构化表格中查找匹配的信息
- 分析用户查询意图（酒店、景点、餐厅还是全部）
- 基于找到的信息或搜索到的信息生成自然语言回复

**调用的MCP**：✅ **是**（可选）- `zhipu` (智谱搜索)

**实现方式**：
1. 优先从结构化表格（hotels_table、attractions_table、restaurants_table）中查找
2. 使用DeepSeek分析用户查询意图，提取关键词
3. 在对应表格中搜索匹配项
4. 如果表格中没有且用户要求搜索新信息，调用智谱搜索MCP
5. 使用DeepSeek基于找到的信息生成回复

**MCP详情**（可选调用）：
- **服务器**：`zhipu` (智谱搜索)
- **触发条件**：表格中没有找到信息，且用户明确要求搜索

---

## 辅助功能说明

### 图片搜索功能（API层面）

**功能**：
- 从行程单中提取景点信息
- 使用Serper API搜索景点图片
- 将图片插入到行程单中

**是否调用LLM**：✅ **是**

**LLM的作用**：
- 从行程单中提取主要景点、地标、酒店、餐厅的名称
- 为每个地点生成适合搜索图片的英文关键词
- 将图片智能插入到行程单中对应位置

**调用的MCP**：❌ **无**（直接调用Serper API）

**实现方式**：
1. 使用DeepSeek提取景点信息（JSON schema）
2. 调用Serper API搜索图片（每个景点最多5张）
3. 使用DeepSeek将图片插入到行程单中（Markdown格式）

---

## 数据流转说明

### State（状态）结构

```python
State:
  - user_request: 用户原始请求
  - trip_preferences: 结构化行程偏好
  - ticket_notes: 火车票信息
  - city_recommendations: 城市推荐文本
  - route_notes: 路线规划信息
  - weather_info: 天气信息
  - itinerary: 最终行程单
  - hotels_table: 结构化酒店表格
  - attractions_table: 结构化景点表格
  - restaurants_table: 结构化餐厅表格
  - evaluation: 评分结果
  - conversation_history: 对话历史
  - conversation_round: 对话轮次
  - generated_itineraries: 所有生成的行程单（用于评分选择）
```

### Context（运行时上下文）结构

```python
Context:
  - default_departure_city: 默认出发城市
  - preferred_language: 偏好语言（zh/en）
  - llm_model: LLM模型选择
  - itinerary_detail_level: 行程详细程度（low/medium/high）
  - deep_thinking: 是否启用深度思考模式
```

---

## MCP服务器汇总

| MCP服务器 | 用途 | 调用的工具 | 使用节点 |
|---------|------|-----------|---------|
| **rail** (12306-mcp) | 查询火车票 | 默认工具 | `query_train_tickets` |
| **zhipu** (智谱搜索) | 搜索城市推荐信息 | 默认工具 | `fetch_city_recommendations`、`handle_followup` |
| **gaode** (高德地图) | 路线规划、地理编码 | `maps_direction_transit_integrated`、`maps_geo` | `plan_routes` |

---

## LLM使用汇总

| LLM模型 | 用途 | 调用节点 | 主要功能 |
|---------|------|---------|---------|
| **DeepSeek** | 主要生成模型 | `parse_trip_request`、`fetch_city_recommendations`、`craft_itinerary`、`handle_followup` | 解析需求、提取结构化数据、生成行程单、翻译、回复询问 |
| **Kimi** | 并行生成模型 | `craft_itinerary` | 并行生成行程单（与DeepSeek对比选择最优） |
| **Qwen Plus** | 评分模型 | `evaluate_itinerary` | 评估行程质量，给出专业评分 |

---

## 工作流特性

1. **多轮对话支持**：最多支持3轮对话，保留对话历史和状态
2. **并行生成**：使用DeepSeek和Kimi并行生成两份行程单，选择最优的
3. **智能路由**：根据用户意图自动路由到不同处理流程
4. **结构化数据**：使用表格存储搜索结果，提高后续查找效率
5. **深度思考模式**：可选的完整搜索模式，提供更详细的信息
6. **多语言支持**：支持中文和英文两种语言的行程生成
7. **质量评估**：自动对生成的行程单进行专业评分
8. **容错机制**：多个节点都有fallback方案，确保即使MCP失败也能继续工作

---

## 流程时序图

```mermaid
sequenceDiagram
    participant User as 用户
    participant API as API服务器
    participant Graph as 工作流图
    participant LLM as LLM模型
    participant MCP as MCP工具
    
    User->>API: 提交旅行需求
    API->>Graph: 启动工作流
    
    Graph->>Graph: route_conversation (路由)
    Graph->>LLM: 解析行程需求
    LLM-->>Graph: 结构化偏好
    
    Graph->>MCP: 查询火车票 (rail)
    MCP-->>Graph: 票务信息
    
    Graph->>MCP: 搜索城市推荐 (zhipu)
    MCP-->>Graph: 搜索结果
    Graph->>LLM: 解析为结构化表格
    LLM-->>Graph: 酒店/景点/餐厅表格
    
    Graph->>MCP: 规划路线 (gaode)
    MCP-->>Graph: 路线信息
    
    Graph->>API: 查询天气 (和风天气API)
    API-->>Graph: 天气信息
    
    Graph->>LLM: 生成行程单 (DeepSeek + Kimi并行)
    LLM-->>Graph: 两份行程单
    
    Graph->>LLM: 评估行程质量 (Qwen)
    LLM-->>Graph: 评分结果
    
    Graph->>API: 返回最终结果
    API-->>User: 返回行程单和评分
```

---

## 总结

这是一个基于LangGraph构建的智能旅行规划系统，核心特点：

1. **多模型协同**：DeepSeek、Kimi、Qwen三个模型各司其职
2. **MCP工具集成**：集成12306、智谱搜索、高德地图三个MCP服务
3. **结构化数据**：使用表格存储中间结果，提高效率
4. **质量保证**：自动评分机制确保输出质量
5. **用户体验**：支持多轮对话、多语言、快速响应



