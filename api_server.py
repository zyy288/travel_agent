"""FastAPI backend server for Travel Agent application."""

import asyncio
import json
import os
import hashlib
import io
import re
from datetime import datetime
from typing import Any, Dict, Optional, List
from pathlib import Path
from urllib.parse import quote
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
import markdown2
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import sys
import httpx

# 添加 src 目录到 Python 路径
project_root = Path(__file__).parent
src_path = project_root / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

from agent.graph import State, Context, graph, _set_thread_local_context
from agent.llm_client import DeepseekChatClient
from agent.session_manager import get_session_manager
from agent.preference_manager import get_preference_manager
from agent.preference_extractor import extract_preferences, format_preferences_for_prompt
from agent.auth_manager import get_auth_manager

app = FastAPI(title="Travel Agent API", version="1.0.0")

# 配置 CORS，从环境变量读取允许的域名
cors_origins = os.getenv("CORS_ORIGINS", "http://localhost:3000")
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins.split(","),  # 支持多个域名，用逗号分隔
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 创建图片存储目录
IMAGES_DIR = project_root / "static" / "images"
IMAGES_DIR.mkdir(parents=True, exist_ok=True)

# 挂载静态文件服务
static_dir = project_root / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# 初始化 LLM 客户端
llm_client = DeepseekChatClient(timeout=120.0)


class TravelRequest(BaseModel):
    """旅行请求模型"""
    session_id: Optional[str] = None  # 会话ID
    user_id: Optional[str] = None  # 用户ID（登录用户）
    origin_city: str
    destination_city: str
    start_date: str
    end_date: str
    days: str
    people: str
    budget: str
    food_preferences: Optional[str] = None
    hotel_preferences: Optional[str] = None
    must_visit: Optional[str] = None
    interests: Optional[str] = None
    deep_thinking: bool = False
    preferred_language: str = "zh"  # 语言偏好，"zh"为中文，"en"为英文


class FollowupRequest(BaseModel):
    """后续对话请求模型"""
    session_id: Optional[str] = None  # 会话ID
    user_id: Optional[str] = None  # 用户ID（登录用户）
    user_request: str
    deep_thinking: bool = False
    preferred_language: Optional[str] = "zh"  # 语言偏好
    previous_state: Optional[Dict[str, Any]] = None  # 保留兼容性


class ImageRequest(BaseModel):
    """图片请求模型"""
    itinerary: str  # 行程单内容
    destination: str  # 目的地城市


class ExportRequest(BaseModel):
    """导出行程单请求（适用于 Markdown / HTML）。"""

    itinerary: str
    origin_city: Optional[str] = None
    destination: Optional[str] = None
    start_date: Optional[str] = None
    end_date: Optional[str] = None
    days: Optional[str] = None
    budget: Optional[str] = None
    filename: Optional[str] = None


def format_user_request(form_data: Dict[str, Any], preferred_language: str = "zh") -> str:
    """将表单数据格式化为用户请求文本"""
    parts = []
    is_english = preferred_language.lower().startswith("en")
    
    if form_data.get("origin_city"):
        if is_english:
            parts.append(f"Depart from {form_data['origin_city']}")
        else:
            parts.append(f"从{form_data['origin_city']}出发")
    if form_data.get("destination_city"):
        if is_english:
            parts.append(f"Travel to {form_data['destination_city']}")
        else:
            parts.append(f"到{form_data['destination_city']}")
    if form_data.get("start_date"):
        if is_english:
            parts.append(f"Departure date: {form_data['start_date']}")
        else:
            parts.append(f"出发时间：{form_data['start_date']}")
    if form_data.get("end_date"):
        if is_english:
            parts.append(f"Return date: {form_data['end_date']}")
        else:
            parts.append(f"返程时间：{form_data['end_date']}")
    if form_data.get("days"):
        if is_english:
            parts.append(f"Stay for {form_data['days']} days")
        else:
            parts.append(f"停留{form_data['days']}天")
    if form_data.get("people"):
        if is_english:
            parts.append(f"{form_data['people']} people")
        else:
            parts.append(f"{form_data['people']}人")
    if form_data.get("budget"):
        if is_english:
            parts.append(f"Budget: {form_data['budget']}")
        else:
            parts.append(f"预算：{form_data['budget']}")
    if form_data.get("food_preferences"):
        if is_english:
            parts.append(f"Food preferences: {form_data['food_preferences']}")
        else:
            parts.append(f"食物偏好：{form_data['food_preferences']}")
    if form_data.get("hotel_preferences"):
        if is_english:
            parts.append(f"Hotel preferences: {form_data['hotel_preferences']}")
        else:
            parts.append(f"酒店偏好：{form_data['hotel_preferences']}")
    if form_data.get("must_visit"):
        if is_english:
            parts.append(f"Must-visit attractions: {form_data['must_visit']}")
        else:
            parts.append(f"必须去的景点：{form_data['must_visit']}")
    if form_data.get("interests"):
        if is_english:
            parts.append(f"Interests: {form_data['interests']}")
        else:
            parts.append(f"感兴趣领域：{form_data['interests']}")
    
    separator = ", " if is_english else "，"
    return separator.join(parts)


async def run_agent_streaming(user_request: str, deep_thinking: bool = False, previous_state: Optional[Dict[str, Any]] = None, context: Optional[Context] = None, session_id: Optional[str] = None, user_id: Optional[str] = None):
    """运行 agent 并流式返回结果

    Args:
        user_request: 用户请求
        deep_thinking: 是否启用深度思考
        previous_state: 之前的状态（用于多轮对话）
        context: Context对象（包含语言偏好等配置）
        session_id: 会话ID，用于保存状态到会话管理器
        user_id: 用户ID（登录用户），用于保存偏好
    """
    try:
        # 如果是多轮对话，从之前的状态恢复
        if previous_state:
            initial_state = State(
                user_request=user_request,
                conversation_round=previous_state.get("conversation_round", 0) + 1,
                trip_preferences=previous_state.get("trip_preferences"),
                ticket_notes=previous_state.get("ticket_notes"),
                city_recommendations=previous_state.get("city_recommendations"),
                route_notes=previous_state.get("route_notes"),
                itinerary=previous_state.get("itinerary"),
                hotels_table=previous_state.get("hotels_table", []),
                attractions_table=previous_state.get("attractions_table", []),
                restaurants_table=previous_state.get("restaurants_table", []),
                conversation_history=previous_state.get("conversation_history", []),
            )
        else:
            initial_state = State(
                user_request=user_request,
                conversation_round=0,
            )
        
        # 如果没有提供context，创建默认的Context
        if context is None:
            context = Context(
                deep_thinking=deep_thinking,
            )
        else:
            # 确保deep_thinking被设置
            # Context是TypedDict，可以直接修改
            context["deep_thinking"] = deep_thinking
        
        # 设置线程本地存储的 context（作为 fallback）
        _set_thread_local_context(context)
        
        # 累积的最终状态
        accumulated_state = {}
        
        # 使用 astream 逐步获取每个节点的输出，传递 context
        async for state_update in graph.astream(initial_state, config={"configurable": context}):
            if isinstance(state_update, dict):
                for node_name, node_state in state_update.items():
                    if isinstance(node_state, dict):
                        accumulated_state.update(node_state)
                        
                        # 流式返回每个节点的更新
                        try:
                            yield f"data: {json.dumps({'node': node_name, 'data': node_state}, ensure_ascii=False)}\n\n"
                        except Exception as e:
                            # 如果序列化失败，跳过这个更新
                            print(f"序列化失败: {e}")
                            continue
        
        # 返回最终结果（如果本轮未更新某些字段，回退到初始状态，避免多轮对话丢失关键信息）
        final_result = {
            "trip_preferences": accumulated_state.get("trip_preferences", initial_state.trip_preferences),
            "ticket_notes": accumulated_state.get("ticket_notes", initial_state.ticket_notes),
            "city_recommendations": accumulated_state.get("city_recommendations", initial_state.city_recommendations),
            "route_notes": accumulated_state.get("route_notes", initial_state.route_notes),
            "itinerary": accumulated_state.get("itinerary", initial_state.itinerary),
            "hotels_table": accumulated_state.get("hotels_table", initial_state.hotels_table),
            "attractions_table": accumulated_state.get("attractions_table", initial_state.attractions_table),
            "restaurants_table": accumulated_state.get("restaurants_table", initial_state.restaurants_table),
            "errors": accumulated_state.get("errors", initial_state.errors),
            "conversation_round": accumulated_state.get("conversation_round", initial_state.conversation_round),
            "conversation_history": accumulated_state.get("conversation_history", initial_state.conversation_history),
            "evaluation": accumulated_state.get("evaluation", initial_state.evaluation),
        }

        # 如果有 session_id，保存状态到会话管理器
        if session_id:
            session_manager = get_session_manager()
            session_manager.update_session(session_id, final_result)
            # 追加用户消息到对话历史
            session_manager.append_conversation(session_id, "user", user_request)

            # 调试日志：显示提取偏好的条件检查
            has_itinerary = final_result.get("itinerary")
            conversation_round = final_result.get("conversation_round", 0)
            print(f"[DEBUG] 偏好提取检查: has_itinerary={bool(has_itinerary)}, conversation_round={conversation_round}, user_id={user_id}")

            # 提取并保存用户偏好（仅在登录用户且第一次生成完整行程后执行）
            # 检查：需要有行程内容、是第一轮或第二轮对话、且必须提供 user_id
            if user_id and has_itinerary and conversation_round <= 2:
                try:
                    # 获取偏好管理器
                    pref_manager = get_preference_manager()

                    # 检查是否已有偏好
                    existing_prefs = pref_manager.get_preferences(user_id=user_id)
                    if not existing_prefs:
                        # 调用 LLM 提取偏好
                        preferences = await extract_preferences(
                            trip_preferences=final_result.get("trip_preferences"),
                            itinerary=final_result.get("itinerary")
                        )
                        if preferences:
                            # 保存到数据库（只使用 user_id）
                            pref_manager.save_preferences(user_id=user_id, preferences=preferences)
                            print(f"用户偏好已保存: user_id={user_id}")
                            print(f"提取的偏好内容: {json.dumps(preferences, ensure_ascii=False, indent=2)}")
                            # 在结果中标记有偏好
                            final_result["has_preferences"] = True
                            final_result["extracted_preferences"] = preferences
                    else:
                        print(f"用户已有偏好记录，跳过提取: user_id={user_id}")
                        final_result["has_preferences"] = True
                except Exception as e:
                    print(f"偏好提取/保存失败: {e}")
                    # 不阻塞主流程，继续返回结果

        yield f"data: {json.dumps({'type': 'complete', 'result': final_result}, ensure_ascii=False)}\n\n"
    except Exception as e:
        # 返回错误信息
        yield f"data: {json.dumps({'type': 'error', 'message': str(e)}, ensure_ascii=False)}\n\n"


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


async def search_image_url(attraction_name: str, search_keywords: str, destination: str) -> Optional[Dict[str, str]]:
    """使用 Serper API 搜索图片，直接返回图片 URL（不下载）"""
    try:
        # 构建搜索查询
        search_query = f"{destination} {attraction_name} {search_keywords}"
        
        # 使用 Serper 搜索图片
        from agent.tools.tool import search_images_with_serper
        
        images = await search_images_with_serper(search_query, num_results=5)
        
        if not images:
            print(f"未找到图片: {attraction_name}")
            return None
        
        # 尝试找到第一个有效的图片 URL
        for image_info in images:
            image_url = image_info.get("imageUrl") or image_info.get("link")
            
            if not image_url:
                continue
            
            if not image_url.startswith(("http://", "https://")):
                continue
            
            # 返回图片信息（包含 URL 和标题）
            return {
                "url": image_url,
                "title": image_info.get("title", attraction_name),
                "name": attraction_name,
            }
        
        print(f"未找到有效的图片URL: {attraction_name}")
        return None
            
    except Exception as e:
        print(f"搜索图片失败: {e}")
        return None


def _sanitize_filename(name: str) -> str:
    """移除文件名中的非法字符，避免客户端保存失败。"""

    # 先移除文件系统非法字符，再将连续空白折叠为单个下划线
    cleaned = re.sub(r'[\\/:*?"<>|]+', "_", name).strip()
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned or "itinerary"


def _build_export_filename(request: ExportRequest) -> str:
    """生成导出文件名，包含出发/到达/天数/预算和时间戳。"""

    parts = []
    if request.origin_city:
        parts.append(request.origin_city)
    if request.destination:
        parts.append(request.destination)
    # 天数/晚数
    if request.days:
        day_text = str(request.days)
        try:
            d = int(float(str(request.days)))
            nights = max(d - 1, 0)
            day_text = f"{d}天{nights}晚"
        except Exception:
            pass
        if day_text.strip():
            parts.append(day_text)
    # 预算
    if request.budget:
        parts.append(request.budget)
    # 日期范围
    if request.start_date and request.end_date:
        parts.append(f"{request.start_date.replace('-', '')}-{request.end_date.replace('-', '')}")
    elif request.start_date:
        parts.append(request.start_date.replace("-", ""))
    elif request.end_date:
        parts.append(request.end_date.replace("-", ""))
    # 若行程正文有标题行，尝试取第一行文字作为补充
    if request.itinerary:
        first_line = request.itinerary.strip().splitlines()[0]
        first_line = re.sub(r"[#*>\-\s]+", "", first_line)  # 去掉常见 Markdown 标记
        if first_line:
            parts.append(first_line[:20])
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_name = "_".join(parts) if parts else "itinerary"
    filename = f"{base_name}_{timestamp}"
    return _sanitize_filename(filename)


def _ascii_filename(name: str) -> str:
    """将文件名转换为仅包含 ASCII 的安全形式，避免响应头编码错误。"""

    # 仅保留 ASCII 字母数字与常见符号，其他全部替换为下划线
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name)
    safe = re.sub(r"_+", "_", safe)
    safe = safe.strip("._") or "itinerary"
    return safe


def _get_chinese_font():
    """
    尝试在常见路径中注册中文字体，返回可用的字体名称。
    若未找到，则回退到 Helvetica（只能正确显示英文，会丢失中文）。
    """
    try:
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
    except ImportError:
        return "Helvetica"

    # Windows 常见中文字体路径（按优先级排序）
    candidates = [
        ("SimSun", r"C:\Windows\Fonts\simsun.ttc"),
        ("SimHei", r"C:\Windows\Fonts\simhei.ttf"),
        ("MSYH", r"C:\Windows\Fonts\msyh.ttc"),  # 微软雅黑
    ]

    for font_name, font_path in candidates:
        try:
            if os.path.exists(font_path):
                pdfmetrics.registerFont(TTFont(font_name, font_path))
                return font_name
        except Exception:
            continue

    return "Helvetica"


@app.get("/")
async def root():
    """根路径，返回 API 信息"""
    return {
        "message": "Travel Agent API",
        "version": "1.0.0",
        "endpoints": {
            "POST /api/travel": "生成旅行推荐（流式）",
            "POST /api/followup": "后续对话（流式）",
            "POST /api/images": "获取行程图片 URL",
            "GET /api/image-proxy": "图片代理端点（解决 CORS 问题）",
            "POST /api/export-itinerary": "导出行程单 Markdown 文件",
            "POST /api/export-itinerary-html": "导出行程单 HTML 文件",
        }
    }


# ==================== 认证接口 ====================

class AuthRequest(BaseModel):
    """认证请求模型"""
    username: str
    password: str


class AuthResponse(BaseModel):
    """认证响应模型"""
    success: bool
    message: str
    user_id: Optional[str] = None
    username: Optional[str] = None
    token: Optional[str] = None


@app.post("/api/auth/register", response_model=AuthResponse)
async def register(request: AuthRequest):
    """用户注册"""
    auth_manager = get_auth_manager()
    result = auth_manager.register(request.username, request.password)
    return AuthResponse(**result)


@app.post("/api/auth/login", response_model=AuthResponse)
async def login(request: AuthRequest):
    """用户登录"""
    auth_manager = get_auth_manager()
    result = auth_manager.login(request.username, request.password)
    return AuthResponse(**result)


@app.post("/api/auth/logout")
async def logout():
    """用户退出登录"""
    return {"success": True, "message": "已退出登录"}


@app.get("/api/auth/check")
async def check_auth(token: Optional[str] = None):
    """检查登录状态"""
    if not token:
        return {"authenticated": False}

    auth_manager = get_auth_manager()
    user_info = auth_manager.verify_token(token)

    if user_info:
        return {
            "authenticated": True,
            "user_id": user_info["user_id"],
            "username": user_info["username"]
        }
    return {"authenticated": False}


@app.get("/api/auth/preferences")
async def get_user_preferences(user_id: Optional[str] = None):
    """获取用户偏好（用于登录后加载表单）"""
    if not user_id:
        return {"success": False, "message": "未提供 user_id"}

    pref_manager = get_preference_manager()
    prefs = pref_manager.get_preferences(user_id=user_id)

    if prefs:
        return {"success": True, "preferences": prefs}
    return {"success": False, "message": "暂无偏好记录"}


@app.post("/api/travel")
async def create_travel_plan(request: TravelRequest):
    """创建旅行计划（流式响应）"""
    try:
        # 获取会话管理器
        session_manager = get_session_manager()

        # 处理 session_id
        session_id = request.session_id
        if not session_id:
            # 创建新会话
            session_id = session_manager.create_session()
            print(f"[DEBUG] 创建新会话: {session_id}")
        else:
            print(f"[DEBUG] 使用现有会话: {session_id}")

        print(f"[DEBUG] 请求数据: hotel_preferences={request.hotel_preferences}, food_preferences={request.food_preferences}")

        form_data = request.model_dump(exclude={"session_id"})
        preferred_language = request.preferred_language or "zh"
        user_request = format_user_request(form_data, preferred_language)
        deep_thinking = request.deep_thinking

        # 检查是否有历史偏好（只对登录用户），并在 user_request 中融入偏好信息
        user_preferences = None
        user_id = request.user_id
        if user_id:
            try:
                pref_manager = get_preference_manager()
                user_preferences = pref_manager.get_preferences(user_id=user_id)
                if user_preferences:
                    # 将偏好信息融入 user_request
                    prefs_text = format_preferences_for_prompt(user_preferences)
                    user_request = f"{user_request}\n\n{prefs_text}"
                    print(f"已加载用户偏好: user_id={user_id}")
                    print(f"偏好内容: {json.dumps(user_preferences, ensure_ascii=False, indent=2)}")
                    print(f"格式化后的偏好文本:\n{prefs_text}")
            except Exception as e:
                print(f"读取用户偏好失败: {e}")
                # 继续执行，不阻塞主流程

        # 创建包含语言偏好的Context
        context = Context(
            deep_thinking=deep_thinking,
            preferred_language=preferred_language,
            session_id=session_id,
        )

        # 在响应头中返回 session_id（如果新建）
        headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
            "X-Session-ID": session_id,
        }

        return StreamingResponse(
            run_agent_streaming(user_request, deep_thinking, None, context, session_id, request.user_id),
            media_type="text/event-stream",
            headers=headers,
        )
    except Exception as e:
        import traceback
        error_detail = f"{str(e)}\n{traceback.format_exc()}"
        print(f"Error in create_travel_plan: {error_detail}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/followup")
async def handle_followup(request: FollowupRequest):
    """处理后续对话（流式响应）"""
    try:
        session_manager = get_session_manager()

        # 优先使用 session_id 获取状态，否则回退到 previous_state
        previous_state = None
        session_id = request.session_id

        if session_id:
            previous_state = session_manager.get_previous_state(session_id)
        elif request.previous_state:
            # 兼容旧版前端
            previous_state = request.previous_state
            session_id = None

        preferred_language = request.preferred_language or "zh"
        context = Context(
            deep_thinking=request.deep_thinking,
            preferred_language=preferred_language,
            session_id=session_id,
        )

        headers = {
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        }
        if session_id:
            headers["X-Session-ID"] = session_id

        return StreamingResponse(
            run_agent_streaming(
                request.user_request,
                request.deep_thinking,
                previous_state,
                context,
                session_id,
                request.user_id
            ),
            media_type="text/event-stream",
            headers=headers,
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/export-itinerary")
async def export_itinerary(request: ExportRequest):
    """导出行程单为可下载的 Markdown 文件。"""

    if not request.itinerary or not request.itinerary.strip():
        raise HTTPException(status_code=400, detail="行程单内容为空，无法导出")

    filename_base = request.filename or _build_export_filename(request)
    filename = f"{filename_base}.md"
    encoded_filename = quote(filename)
    ascii_filename = _ascii_filename(filename)

    # 直接将 Markdown 内容写入内存缓冲
    buffer = io.BytesIO(request.itinerary.strip().encode("utf-8"))

    headers = {
        # 同时提供 ASCII 与 UTF-8 编码的文件名，兼容主流浏览器
        "Content-Disposition": (
            f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'
        ),
        "X-Filename": ascii_filename,
    }

    return StreamingResponse(
        buffer,
        media_type="text/markdown; charset=utf-8",
        headers=headers,
    )


@app.post("/api/export-itinerary-html")
async def export_itinerary_html(request: ExportRequest):
    """导出行程单为可下载的 HTML 文件。"""

    if not request.itinerary or not request.itinerary.strip():
        raise HTTPException(status_code=400, detail="行程单内容为空，无法导出")

    filename_base = request.filename or _build_export_filename(request)
    filename = f"{filename_base}.html"
    encoded_filename = quote(filename)
    ascii_filename = _ascii_filename(filename)

    markdown_text = request.itinerary.replace("\r\n", "\n")
    html_body = markdown2.markdown(
        markdown_text,
        extras=["tables", "break-on-newline"],
    )

    css = """
    body {
      font-family: "Microsoft YaHei", "SimSun", "SimHei", "PingFang SC", "Helvetica", sans-serif;
      font-size: 14px;
      line-height: 1.6;
      color: #222;
      padding: 24px;
      word-wrap: break-word;
      overflow-wrap: break-word;
    }
    h1, h2, h3, h4, h5, h6 { font-weight: 700; margin: 0.6em 0 0.4em; }
    h1 { font-size: 22px; }
    h2 { font-size: 20px; }
    h3 { font-size: 18px; }
    p { margin: 0.3em 0 0.8em; }
    strong, b { font-weight: 700; }
    em, i { font-style: italic; }
    ul, ol { margin: 0.3em 0 0.8em 1.2em; }
    li { margin: 0.15em 0; }
    table {
      width: 100%;
      border-collapse: collapse;
      margin: 0.8em 0;
      font-size: 13px;
    }
    th, td {
      border: 1px solid #ccc;
      padding: 6px 8px;
      vertical-align: top;
    }
    th { background: #f5f5f5; font-weight: 700; }
    img {
      max-width: 100%;
      height: auto;
      display: block;
      margin: 0.6em 0;
    }
    code, pre {
      font-family: "JetBrains Mono", "Consolas", "Courier New", monospace;
      font-size: 12px;
      background: #f6f8fa;
    }
    pre { padding: 8px; overflow-x: auto; }
    blockquote {
      border-left: 3px solid #ddd;
      margin: 0.5em 0;
      padding-left: 10px;
      color: #555;
    }
    """

    full_html = f"""
    <html>
      <head>
        <meta charset="utf-8" />
        <style>{css}</style>
      </head>
      <body>{html_body}</body>
    </html>
    """

    buffer = io.BytesIO(full_html.encode("utf-8"))

    headers = {
        "Content-Disposition": (
            f'attachment; filename="{ascii_filename}"; filename*=UTF-8\'\'{encoded_filename}'
        ),
        "X-Filename": ascii_filename,
    }

    return StreamingResponse(
        buffer,
        media_type="text/html; charset=utf-8",
        headers=headers,
    )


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


def _simple_insert_images(itinerary: str, image_map: Dict[str, str]) -> str:
    """简单的图片插入方法：在景点名称后直接插入图片"""
    result = itinerary
    for name, url in image_map.items():
        # 查找景点名称在文本中的位置
        # 尝试多种匹配模式
        patterns = [
            f"## {name}",
            f"### {name}",
            f"**{name}**",
            f"{name}：",
            f"{name}:",
            f"{name}（",
            f"{name}(",
        ]
        
        for pattern in patterns:
            if pattern in result:
                # 在匹配位置后插入图片
                image_markdown = f"\n\n![{name}]({url})\n\n"
                # 检查是否已经插入过
                if image_markdown not in result:
                    result = result.replace(pattern, f"{pattern}{image_markdown}", 1)
                    break
    
    return result


@app.post("/api/images")
async def get_images(request: ImageRequest):
    """获取行程相关的图片 URL，并将图片插入到行程单中"""
    try:
        # 提取景点信息
        attractions = await extract_attractions_from_itinerary(
            request.itinerary,
            request.destination
        )
        
        if not attractions:
            return {
                "success": False,
                "message": "未能从行程单中提取到景点信息",
                "images": [],
                "itinerary_with_images": request.itinerary,
            }
        
        # 搜索图片 URL
        images = []
        for attraction in attractions[:10]:  # 最多处理10个景点
            name = attraction.get("name", "")
            keywords = attraction.get("search_keywords", name)
            
            image_info = await search_image_url(
                name,
                keywords,
                request.destination
            )
            
            if image_info:
                images.append({
                    "name": image_info["name"],
                    "url": image_info["url"],
                    "title": image_info.get("title", name),
                })
        
        # 将图片插入到行程单中
        itinerary_with_images = await insert_images_into_itinerary(
            request.itinerary,
            images
        )
        
        return {
            "success": True,
            "message": f"成功找到 {len(images)} 张图片并插入到行程单中",
            "images": images,
            "itinerary_with_images": itinerary_with_images,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/image-proxy")
async def proxy_image(url: str):
    """图片代理端点，用于解决 CORS 问题，添加完整的浏览器请求头以绕过反爬虫"""
    try:
        if not url.startswith(("http://", "https://")):
            raise HTTPException(status_code=400, detail="无效的图片URL")
        
        # 解析 URL 以获取域名和协议
        from urllib.parse import urlparse
        parsed_url = urlparse(url)
        domain = f"{parsed_url.scheme}://{parsed_url.netloc}"
        
        # 根据域名设置合适的 Referer
        referer = domain
        if "upload.wikimedia.org" in parsed_url.netloc:
            referer = "https://commons.wikimedia.org/"
        elif "wikimedia.org" in domain or "wikipedia.org" in domain:
            referer = "https://www.wikipedia.org/"
        else:
            referer = domain
        
        async with httpx.AsyncClient(timeout=30.0) as client:
            # 添加完整的浏览器请求头，模拟真实浏览器
            headers = {
                # 现代 Chrome 浏览器的 User-Agent
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                
                # Accept 头：指定接受的图片类型
                "Accept": "image/avif,image/webp,image/apng,image/svg+xml,image/*,*/*;q=0.8",
                
                # Accept-Language：浏览器语言偏好
                "Accept-Language": "en-US,en;q=0.9,zh-CN;q=0.8,zh;q=0.7",
                
                # Accept-Encoding：支持的压缩格式
                "Accept-Encoding": "gzip, deflate, br",
                
                # Referer：来源页面（重要，很多网站检查这个）
                "Referer": referer,
                
                # Connection：保持连接
                "Connection": "keep-alive",
                
                # Upgrade-Insecure-Requests：升级不安全请求
                "Upgrade-Insecure-Requests": "1",
                
                # Sec-Fetch 头：现代浏览器的安全策略
                "Sec-Fetch-Dest": "image",
                "Sec-Fetch-Mode": "no-cors",
                "Sec-Fetch-Site": "cross-site",
                
                # Cache-Control：缓存控制
                "Cache-Control": "no-cache",
                
                # DNT：Do Not Track
                "DNT": "1",
            }
            
            try:
                response = await client.get(url, headers=headers, follow_redirects=True)
                response.raise_for_status()
                
                # 返回图片内容
                from fastapi.responses import Response
                return Response(
                    content=response.content,
                    media_type=response.headers.get("content-type", "image/jpeg"),
                    headers={
                        "Cache-Control": "public, max-age=86400",  # 缓存1天
                        "Access-Control-Allow-Origin": "*",  # 允许跨域
                    }
                )
            except httpx.HTTPStatusError as e:
                # 如果第一次请求失败，尝试使用更简单的请求头（某些网站可能拒绝复杂的请求头）
                if e.response.status_code == 403:
                    print(f"第一次请求失败 (403)，尝试使用简化请求头: {url[:50]}...")
                    simple_headers = {
                        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                        "Referer": referer,
                        "Accept": "image/*,*/*;q=0.8",
                    }
                    retry_response = await client.get(url, headers=simple_headers, follow_redirects=True)
                    retry_response.raise_for_status()
                    
                    from fastapi.responses import Response
                    return Response(
                        content=retry_response.content,
                        media_type=retry_response.headers.get("content-type", "image/jpeg"),
                        headers={
                            "Cache-Control": "public, max-age=86400",
                            "Access-Control-Allow-Origin": "*",
                        }
                    )
                else:
                    raise
                    
    except httpx.HTTPStatusError as e:
        print(f"代理图片失败 (HTTP {e.response.status_code}): {url[:80]}...")
        raise HTTPException(
            status_code=e.response.status_code,
            detail=f"上游返回 HTTP {e.response.status_code}",
        )
    except httpx.RequestError as e:
        print(f"代理图片时网络错误: {e}")
        raise HTTPException(
            status_code=502,
            detail=f"上游连接失败: {e.__class__.__name__}",
        )
    except Exception as e:
        print(f"代理图片时出错: {e}")
        raise HTTPException(status_code=500, detail="代理图片失败：未知错误")


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("API_PORT", "8888"))
    uvicorn.run(app, host="0.0.0.0", port=port)
