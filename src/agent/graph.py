"""Travel planning agent graph leveraging Deepseek LLM and MCP tool stack."""

from __future__ import annotations

import json
import logging
import os
import re
import threading
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List

import httpx

from langgraph.graph import StateGraph
from langgraph.runtime import Runtime
from typing_extensions import TypedDict

# 线程本地存储，用于保存 context（作为 fallback）
_thread_local_context = threading.local()

from agent.llm_client import DeepseekChatClient, DeepseekConfigurationError, KimiChatClient, KimiConfigurationError
from agent.tools.tool import MCPToolError, MCPToolResponse, call_mcp_tool
from agent.evaluator import evaluate_itinerary_quality
from agent.city_location_map import get_location_id


logger = logging.getLogger(__name__)


def _get_context_from_runtime(runtime: Runtime[Context]) -> Dict[str, Any]:
    """
    从 Runtime 对象中获取 context，支持多种 fallback 机制。
    
    LangGraph 应该通过 config={"configurable": context} 自动填充 runtime.context，
    但如果 runtime.context 为空，尝试从其他方式获取。
    """
    # 方法 1: 直接从 runtime.context 获取（标准方式）
    ctx = runtime.context
    if ctx:
        return ctx
    
    # 方法 2: 尝试从 runtime.config 获取（某些 LangGraph 版本可能存储在这里）
    config = getattr(runtime, 'config', None)
    if config and isinstance(config, dict):
        configurable = config.get('configurable', {})
        if configurable:
            logger.info(f"从 runtime.config 获取 context: {configurable}")
            return configurable
    
    # 方法 3: 尝试从 runtime 的其他属性获取
    # 检查是否有 _config 或其他私有属性
    for attr_name in ['_config', '_context', 'configurable']:
        attr_value = getattr(runtime, attr_name, None)
        if attr_value and isinstance(attr_value, dict):
            if 'preferred_language' in attr_value:
                logger.info(f"从 runtime.{attr_name} 获取 context: {attr_value}")
                return attr_value
            # 如果是嵌套的 configurable
            if 'configurable' in attr_value and isinstance(attr_value['configurable'], dict):
                logger.info(f"从 runtime.{attr_name}.configurable 获取 context: {attr_value['configurable']}")
                return attr_value['configurable']
    
    # 方法 4: 从线程本地存储获取（作为最后的 fallback）
    thread_ctx = getattr(_thread_local_context, 'context', None)
    if thread_ctx:
        logger.info(f"从线程本地存储获取 context: {thread_ctx}")
        return thread_ctx
    
    # 如果都获取不到，返回空字典
    logger.warning("无法从 runtime 获取 context，返回空字典")
    return {}


def _set_thread_local_context(context: Dict[str, Any]) -> None:
    """设置线程本地存储的 context（用于 fallback）"""
    _thread_local_context.context = context


def _get_evaluation_score(evaluation: Dict[str, Any], key_type: str = "total") -> float:
    """
    从evaluation字典中获取分数值，兼容中英文键名。
    
    Args:
        evaluation: 评分结果字典
        key_type: 键类型，"total"表示总分，"max"表示满分，"score"表示得分
        
    Returns:
        对应的分数值，如果找不到则返回默认值
    """
    if key_type == "total":
        # 总分：中文键名"总分"或英文键名"totalScore"
        return evaluation.get("总分") or evaluation.get("totalScore", 0.0)
    elif key_type == "max":
        # 满分：中文键名"满分"或英文键名"maxScore"
        return evaluation.get("满分") or evaluation.get("maxScore", 100.0)
    elif key_type == "score":
        # 得分：中文键名"得分"或英文键名"score"
        return evaluation.get("得分") or evaluation.get("score", 0.0)
    else:
        return 0.0


def _get_evaluation_details(evaluation: Dict[str, Any]) -> Dict[str, Any] | None:
    """
    从evaluation字典中获取评分详情，兼容中英文键名。
    
    Args:
        evaluation: 评分结果字典
        
    Returns:
        评分详情字典，如果不存在则返回None
    """
    # 检查中文键名"评分详情"或英文键名"evaluationDetails"
    return evaluation.get("评分详情") or evaluation.get("evaluationDetails")


def _get_detail_score(detail: Dict[str, Any], key_type: str = "score") -> float:
    """
    从评分详情项中获取分数值，兼容中英文键名。
    
    Args:
        detail: 评分详情项字典
        key_type: 键类型，"score"表示得分，"max"表示满分
        
    Returns:
        对应的分数值，如果找不到则返回默认值
    """
    if key_type == "score":
        # 得分：中文键名"得分"或英文键名"score"
        return detail.get("得分") or detail.get("score", 0.0)
    elif key_type == "max":
        # 满分：中文键名"满分"或英文键名"maxScore"
        return detail.get("满分") or detail.get("maxScore", 10.0)
    else:
        return 0.0


def _get_sub_criteria(detail: Dict[str, Any]) -> Dict[str, Any] | None:
    """
    从评分详情项中获取子要点，兼容中英文键名。
    
    Args:
        detail: 评分详情项字典
        
    Returns:
        子要点字典，如果不存在则返回None
    """
    # 检查中文键名"子要点"或英文键名"subCriteria"
    return detail.get("子要点") or detail.get("subCriteria")


class Context(TypedDict, total=False):
    """Configurable runtime parameters for the travel agent."""

    default_departure_city: str
    preferred_language: str
    llm_model: str
    itinerary_detail_level: str
    deep_thinking: bool  # 是否启用深度思考模式（完整搜索）
    session_id: str  # 会话ID，用于标识用户会话


@dataclass
class State:
    """State container shared across nodes."""

    user_request: str = ""
    trip_preferences: Dict[str, Any] | None = None
    ticket_notes: str | None = None
    city_recommendations: str | None = None
    route_notes: str | None = None
    weather_info: str | None = None  # 目的地天气信息
    itinerary: str | None = None
    errors: List[str] = field(default_factory=list)
    # 多轮对话支持
    conversation_history: List[Dict[str, str]] = field(default_factory=list)  # [{"role": "user/assistant", "content": "..."}]
    conversation_round: int = 0  # 当前对话轮次，从1开始
    needs_requery: bool = True  # 是否需要重新查询工具
    followup_response: str | None = None  # 后续轮次的简单回复
    # 结构化数据表格（用于快速查找，避免重复搜索）
    hotels_table: List[Dict[str, Any]] = field(default_factory=list)  # 酒店表格
    attractions_table: List[Dict[str, Any]] = field(default_factory=list)  # 景点表格
    restaurants_table: List[Dict[str, Any]] = field(default_factory=list)  # 餐厅表格
    evaluation: Dict[str, Any] | None = None  # 行程质量评分结果
    craft_itinerary_duration_seconds: float = 0.0  # craft_itinerary的执行时长（秒）
    generated_itineraries: List[Dict[str, Any]] = field(default_factory=list)  # 保存所有生成的行程单（用于后续打分和对比）


llm_client = DeepseekChatClient(timeout=120.0)  # 增加超时时间到120秒，避免生成长行程时超时

# Kimi 客户端（延迟初始化，如果没有 DASHSCOPE_API_KEY 则为 None）
_kimi_client: Optional["KimiChatClient"] = None


def _get_kimi_client() -> Optional["KimiChatClient"]:
    """获取 Kimi 客户端实例（延迟初始化）"""
    global _kimi_client
    if _kimi_client is None:
        try:
            _kimi_client = KimiChatClient(timeout=300.0)
        except KimiConfigurationError:
            logger.warning("Kimi 客户端初始化失败：缺少 DASHSCOPE_API_KEY，将跳过 Kimi 并行生成")
            _kimi_client = None
    return _kimi_client


def _append_error(state: State, message: str) -> Dict[str, Any]:
    logger.warning(message)
    return {"errors": [*state.errors, message]}


def _combine_text(response: MCPToolResponse) -> str | None:
    if response.text:
        return response.text
    if response.structured:
        return json.dumps(response.structured, ensure_ascii=False, indent=2)
    return None


async def parse_trip_request(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """Use Deepseek to extract structured trip preferences from the raw query."""

    if not state.user_request:
        return _append_error(state, "未收到用户的出行需求。")

    ctx = runtime.context or {}
    schema = {
        "type": "object",
        "properties": {
            "destination_city": {"type": "string", "description": "旅行目的地城市"},
            "origin_city": {"type": "string", "description": "出发城市"},
            "start_date": {"type": "string", "description": "出行开始日期，YYYY-MM-DD或相对描述"},
            "end_date": {"type": "string", "description": "返程日期或结束日期"},
            "days": {"type": "string", "description": "停留天数或时间范围"},
            "interests": {
                "type": "array",
                "items": {"type": "string"},
                "description": "关注的主题，如文化、自然、亲子、美食",
            },
            "hotel_preferences": {"type": "string"},
            "food_preferences": {"type": "string"},
            "budget_notes": {"type": "string"},
            "travel_companions": {"type": "string"},
            "must_visit": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["destination_city"],
        "additionalProperties": False,
    }

    helper_notes = []
    if ctx.get("default_departure_city"):
        helper_notes.append(f"若用户未说明出发城市，默认从{ctx['default_departure_city']}出发。")

    # 构建消息，包含对话历史（如果有）
    messages = [
        {
            "role": "system",
            "content": (
                "你是旅行需求分析助手，负责从对话中提取结构化信息。"
                "如果用户未提供具体值，请返回空字符串。"
                "如果是后续对话，请结合之前的对话历史理解用户的意图。"
            ),
        },
    ]
    
    # 添加对话历史（最多保留最近3轮）
    if state.conversation_history:
        # 只保留最近的对话历史，避免上下文过长
        recent_history = state.conversation_history[-6:]  # 最近3轮对话（每轮user+assistant）
        messages.extend(recent_history)
    
    # 添加当前请求
    messages.append({
        "role": "user",
        "content": f"{state.user_request}\n\n附加说明：{' '.join(helper_notes)}",
    })

    try:
        # 如果是后续轮次且有已有偏好，尝试合并更新
        if state.conversation_round > 1 and state.trip_preferences:
            # 先尝试更新已有偏好
            update_schema = {
                "type": "object",
                "properties": {
                    "update_fields": {
                        "type": "object",
                        "description": "需要更新的字段，只包含用户明确要求修改的字段",
                    },
                    "keep_existing": {
                        "type": "boolean",
                        "description": "是否保留现有偏好（除了明确修改的字段）",
                    },
                },
            }
            
            # 尝试解析更新
            try:
                update_result = await llm_client.generate_json(
                    messages + [{
                        "role": "system",
                        "content": "请分析用户是否要更新行程偏好。如果是，返回update_fields；如果不是，返回空对象。",
                    }],
                    schema_name="preference_update",
                    schema=update_schema,
                )
                
                if update_result.get("update_fields"):
                    # 合并更新
                    updated_prefs = dict(state.trip_preferences)
                    updated_prefs.update(update_result["update_fields"])
                    return {"trip_preferences": updated_prefs}
            except Exception:
                pass  # 如果更新解析失败，继续正常流程
        
        # 正常解析流程
        preferences = await llm_client.generate_json(
            messages,
            schema_name="travel_preferences",
            schema=schema,
        )
        
        # 如果是后续轮次，合并已有偏好（重要：保留原有信息，只更新用户明确提到的字段）
        if state.conversation_round > 1 and state.trip_preferences:
            merged_prefs = dict(state.trip_preferences)  # 先复制所有原有偏好
            
            # 关键字段列表：这些字段必须保留，除非用户明确要求修改
            critical_fields = ["destination_city", "origin_city", "start_date", "end_date", "days"]
            key_mapping = {
                "destination_city": ["目的地", "到达", "去", "到", "改成", "改为"],
                "origin_city": ["出发", "从", "改成", "改为"],
                "start_date": ["出发时间", "开始", "出发日期", "改成", "改为"],
                "end_date": ["返程", "结束", "返程日期", "改成", "改为"],
                "days": ["天数", "停留", "改成", "改为"],
            }
            
            # 只更新用户明确提到的字段
            for key, value in preferences.items():
                if value and value.strip():
                    # 验证关键字段的值是否合理（过滤掉明显错误的值）
                    if key in critical_fields:
                        # 检查值是否包含明显不合理的内容
                        invalid_patterns = ["行程", "里面", "待定", "未", "不", "None", "null", "空"]
                        if any(pattern in str(value) for pattern in invalid_patterns):
                            logger.warning(f"检测到不合理的 {key} 值: {value}，将保留原值")
                            continue  # 跳过这个更新，保留原值
                        
                        # 关键字段需要用户明确提到才更新，否则保留原值
                        should_update = any(kw in state.user_request for kw in key_mapping.get(key, []))
                    else:
                        should_update = True
                    
                    if should_update:
                        merged_prefs[key] = value
                    # 如果关键字段为空，确保保留原值（不更新）
                    elif key in critical_fields and not value.strip():
                        # 关键字段为空时，保持原值不变
                        pass
            
            # 确保关键字段始终有值（从原有偏好中保留）
            for critical_field in critical_fields:
                if critical_field not in merged_prefs or not merged_prefs.get(critical_field):
                    # 如果关键字段丢失，尝试从原有偏好恢复
                    if state.trip_preferences and state.trip_preferences.get(critical_field):
                        merged_prefs[critical_field] = state.trip_preferences[critical_field]
                        logger.warning(f"恢复关键字段 {critical_field} 的值: {merged_prefs[critical_field]}")
            
            preferences = merged_prefs
        
        return {"trip_preferences": preferences}
    except Exception as exc:  # pragma: no cover
        # 如果是多轮对话且有已有偏好，优先保留原有偏好
        if state.conversation_round > 1 and state.trip_preferences:
            logger.warning(f"解析行程偏好失败（多轮对话），保留原有偏好：{exc}")
            # 尝试从用户请求中提取部分更新信息
            fallback = _heuristic_preferences(
                state.user_request,
                default_origin=ctx.get("default_departure_city"),
            )
            if fallback:
                # 合并已有偏好和提取的信息
                merged = dict(state.trip_preferences)
                # 只更新非空字段
                for key, value in fallback.items():
                    if value and value.strip():
                        merged[key] = value
                warning = f"解析行程偏好失败：{exc}；已保留原有偏好并尝试更新。"
                return {
                    "trip_preferences": merged,
                    "errors": [*state.errors, warning],
                }
            else:
                # 如果无法提取新信息，直接返回原有偏好
                warning = f"解析行程偏好失败：{exc}；已保留原有偏好。"
                return {
                    "trip_preferences": state.trip_preferences,
                    "errors": [*state.errors, warning],
                }
        
        # 第一轮对话或没有已有偏好时，使用规则提取
        fallback = _heuristic_preferences(
            state.user_request,
            default_origin=ctx.get("default_departure_city"),
        )
        if fallback:
            warning = f"解析行程偏好失败：{exc}；已使用规则提取信息。"
            return {
                "trip_preferences": fallback,
                "errors": [*state.errors, warning],
            }
        return _append_error(state, f"解析行程偏好失败：{exc}")


def _heuristic_preferences(user_text: str, *, default_origin: str | None = None) -> Dict[str, Any]:
    """Best-effort extraction when LLM parsing fails."""

    prefs: Dict[str, Any] = {}
    if not user_text:
        return prefs

    city_pattern = r"[\u4e00-\u9fa5A-Za-z]+"
    origin_match = re.search(rf"(?:从|出发自)(?P<city>{city_pattern})", user_text)
    if origin_match:
        prefs["origin_city"] = origin_match.group("city")
    elif default_origin:
        prefs["origin_city"] = default_origin

    destination_match = re.search(rf"(?:到|去)(?P<city>{city_pattern})", user_text)
    if destination_match:
        prefs["destination_city"] = destination_match.group("city")

    date_match = re.search(r"(\d{1,2})(?:月|\.|/)(\d{1,2})", user_text)
    if date_match:
        year = date.today().year
        month, day = date_match.groups()
        prefs["start_date"] = f"{year}-{int(month):02d}-{int(day):02d}"

    days_match = re.search(r"(\d+)\s*天", user_text)
    if days_match:
        prefs["days"] = f"{int(days_match.group(1))}天"

    return prefs


async def query_train_tickets(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """Query 12306 MCP server for ticket availability."""

    prefs = dict(state.trip_preferences or {})
    ctx = runtime.context or {}

    origin = prefs.get("origin_city") or ctx.get("default_departure_city")
    destination = prefs.get("destination_city")
    start_date = prefs.get("start_date")

    # 如果是多轮对话且关键信息缺失，尝试从已有状态恢复
    if not all([origin, destination, start_date]) and state.conversation_round > 1:
        logger.warning(f"关键信息缺失，尝试恢复。origin={origin}, destination={destination}, start_date={start_date}")
        # 如果仍然缺失，返回错误但保留原有票务信息
        if not all([origin, destination, start_date]):
            if state.ticket_notes:
                logger.info("使用原有票务信息")
                return {"ticket_notes": state.ticket_notes}
            return _append_error(state, "无法查询火车票，缺少出发地/目的地或日期信息。请确保在修改行程时保留这些关键信息。")

    if not all([origin, destination, start_date]):
        return _append_error(state, "无法查询火车票，缺少出发地/目的地或日期信息。")

    arguments = {
        "query": f"查询{origin}到{destination}在{start_date}附近的高铁/动车/普通列车班次、时间与票价。",
        "from_city": origin,
        "to_city": destination,
        "date": start_date,
    }

    try:
        response = await call_mcp_tool("rail", arguments=arguments)
    except MCPToolError as exc:
        return _append_error(state, f"12306工具调用失败：{exc}")

    ticket_text = _combine_text(response)
    if ticket_text is None:
        ticket_text = "未获取到火车票结果。"

    prefs.setdefault("origin_city", origin)
    prefs.setdefault("start_date", start_date)

    return {"ticket_notes": ticket_text, "trip_preferences": prefs}


async def _parse_search_results_to_tables(
    search_text: str, 
    destination: str, 
    deep_thinking: bool = False
) -> Dict[str, List[Dict[str, Any]]]:
    """将搜索结果解析成结构化的三个表格：酒店、景点、餐厅。
    
    Args:
        search_text: 搜索结果文本
        destination: 目的地城市
        deep_thinking: 是否启用深度思考模式。如果False，会截断过长的搜索结果。
    """
    
    # 如果不启用深度思考，截断搜索结果以避免处理时间过长
    if not deep_thinking:
        max_search_length = 4000  # 非深度思考模式下限制搜索文本长度
        original_length = len(search_text)
        if original_length > max_search_length:
            # 保留开头和结尾，中间用省略号
            head = search_text[:max_search_length // 2]
            tail = search_text[-max_search_length // 2:]
            search_text = f"{head}\n\n[... 搜索结果过长，已截断以加快处理速度 ...]\n\n{tail}"
            logger.info(f"Search results truncated from {original_length} to ~{max_search_length} chars (deep_thinking=False)")
    
    schema = {
        "type": "object",
        "properties": {
            "hotels": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "酒店名称"},
                        "location": {"type": "string", "description": "地点/地址"},
                        "avg_price": {"type": "string", "description": "平均房价"},
                        "star_rating": {"type": "string", "description": "星级"},
                    },
                    "required": ["name", "location"],
                },
            },
            "attractions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "景点名称"},
                        "address": {"type": "string", "description": "地址"},
                        "opening_hours": {"type": "string", "description": "开放时间"},
                        "ticket_price": {"type": "string", "description": "门票价格"},
                        "tags": {"type": "array", "items": {"type": "string"}, "description": "景点特色标签"},
                        "recommended_duration": {"type": "string", "description": "推荐游玩时长"},
                        "recommendation_reason": {"type": "string", "description": "推荐理由"},
                    },
                    "required": ["name", "address"],
                },
            },
            "restaurants": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string", "description": "餐厅名称"},
                        "address": {"type": "string", "description": "地址"},
                        "avg_cost": {"type": "string", "description": "人均消费"},
                        "cuisine": {"type": "string", "description": "菜系"},
                        "recommendation_reason": {"type": "string", "description": "推荐理由"},
                    },
                    "required": ["name", "address"],
                },
            },
        },
        "required": ["hotels", "attractions", "restaurants"],
    }
    
    messages = [
        {
            "role": "system",
            "content": (
                f"你是信息提取专家。从搜索结果中提取{destination}的酒店、景点和餐厅信息，"
                "并整理成结构化数据。如果某些信息缺失，使用'未知'或空字符串填充。"
                "尽量提取所有提到的相关信息。"
            ),
        },
        {
            "role": "user",
            "content": (
                f"请从以下搜索结果中提取{destination}的酒店、景点和餐厅信息：\n\n"
                f"{search_text}\n\n"
                "请按照schema要求整理成三个表格。"
            ),
        },
    ]
    
    try:
        result = await llm_client.generate_json(
            messages,
            schema_name="city_recommendations_tables",
            schema=schema,
            max_tokens=2000,  # 增加 token 限制，确保能返回完整数据
        )
        
        # 验证返回结果
        if not isinstance(result, dict):
            logger.warning("LLM returned non-dict result: %s", type(result))
            return {"hotels": [], "attractions": [], "restaurants": []}
        
        return {
            "hotels": result.get("hotels", []) if isinstance(result.get("hotels"), list) else [],
            "attractions": result.get("attractions", []) if isinstance(result.get("attractions"), list) else [],
            "restaurants": result.get("restaurants", []) if isinstance(result.get("restaurants"), list) else [],
        }
    except json.JSONDecodeError as exc:
        logger.warning("Failed to parse JSON from LLM response: %s", exc)
        # 尝试从原始文本中提取信息
        return await _fallback_parse_tables(search_text, destination)
    except Exception as exc:
        logger.warning("Failed to parse search results to tables: %s", exc)
        # 尝试从原始文本中提取信息
        return await _fallback_parse_tables(search_text, destination)


async def _fallback_parse_tables(search_text: str, destination: str) -> Dict[str, List[Dict[str, Any]]]:
    """当 JSON 解析失败时，使用规则或简单提取作为后备方案。"""
    logger.info("Using fallback parsing for tables")
    
    # 简单的关键词匹配提取（作为最后的后备方案）
    hotels = []
    attractions = []
    restaurants = []
    
    # 尝试从文本中提取一些基本信息
    lines = search_text.split("\n")
    current_category = None
    
    for line in lines[:100]:  # 只处理前100行
        line_lower = line.lower()
        if any(kw in line_lower for kw in ["酒店", "住宿", "宾馆", "hotel"]):
            current_category = "hotel"
        elif any(kw in line_lower for kw in ["景点", "景区", "attraction", "景点"]):
            current_category = "attraction"
        elif any(kw in line_lower for kw in ["餐厅", "美食", "restaurant", "饭店"]):
            current_category = "restaurant"
        elif line.strip() and current_category:
            # 简单提取名称（假设是第一个非空词）
            name_match = re.search(r'[^\s，,。.]+', line)
            if name_match:
                name = name_match.group(0)
                if current_category == "hotel" and len(hotels) < 10:
                    hotels.append({"name": name, "location": "未知", "avg_price": "未知", "star_rating": "未知"})
                elif current_category == "attraction" and len(attractions) < 10:
                    attractions.append({
                        "name": name,
                        "address": "未知",
                        "opening_hours": "未知",
                        "ticket_price": "未知",
                        "tags": [],
                        "recommended_duration": "未知",
                        "recommendation_reason": "未知",
                    })
                elif current_category == "restaurant" and len(restaurants) < 10:
                    restaurants.append({
                        "name": name,
                        "address": "未知",
                        "avg_cost": "未知",
                        "cuisine": "未知",
                        "recommendation_reason": "未知",
                    })
    
    return {
        "hotels": hotels,
        "attractions": attractions,
        "restaurants": restaurants,
    }


async def _format_tables_to_text(tables: Dict[str, List[Dict[str, Any]]]) -> str:
    """将结构化表格格式化为可读文本。"""
    
    sections = []
    
    # 酒店表格
    if tables.get("hotels"):
        sections.append("## 酒店推荐")
        sections.append("| 名称 | 地点 | 平均房价 | 星级 |")
        sections.append("|------|------|----------|------|")
        for hotel in tables["hotels"][:10]:  # 最多显示10个
            name = hotel.get("name", "未知")
            location = hotel.get("location", "未知")
            price = hotel.get("avg_price", "未知")
            star = hotel.get("star_rating", "未知")
            sections.append(f"| {name} | {location} | {price} | {star} |")
    
    # 景点表格
    if tables.get("attractions"):
        sections.append("\n## 景点推荐")
        sections.append("| 名称 | 地址 | 开放时间 | 门票价格 | 特色标签 | 推荐游玩时长 | 推荐理由 |")
        sections.append("|------|------|----------|----------|----------|--------------|----------|")
        for attr in tables["attractions"][:10]:  # 最多显示10个
            name = attr.get("name", "未知")
            address = attr.get("address", "未知")
            hours = attr.get("opening_hours", "未知")
            price = attr.get("ticket_price", "未知")
            tags = ", ".join(attr.get("tags", [])) or "未知"
            duration = attr.get("recommended_duration", "未知")
            reason = attr.get("recommendation_reason", "未知")[:50]  # 限制长度
            sections.append(f"| {name} | {address} | {hours} | {price} | {tags} | {duration} | {reason} |")
    
    # 餐厅表格
    if tables.get("restaurants"):
        sections.append("\n## 餐厅推荐")
        sections.append("| 名称 | 地址 | 人均消费 | 菜系 | 推荐理由 |")
        sections.append("|------|------|----------|------|----------|")
        for rest in tables["restaurants"][:10]:  # 最多显示10个
            name = rest.get("name", "未知")
            address = rest.get("address", "未知")
            cost = rest.get("avg_cost", "未知")
            cuisine = rest.get("cuisine", "未知")
            reason = rest.get("recommendation_reason", "未知")[:50]  # 限制长度
            sections.append(f"| {name} | {address} | {cost} | {cuisine} | {reason} |")
    
    return "\n".join(sections) if sections else "暂无推荐信息"


async def _search_in_tables(
    query: str,
    tables: Dict[str, List[Dict[str, Any]]],
) -> Dict[str, Any] | None:
    """从结构化表格中查找匹配的信息。"""
    
    # 使用LLM判断查询意图和提取关键词
    intent_schema = {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": ["hotel", "attraction", "restaurant", "all", "none"],
                "description": "查询类别",
            },
            "keywords": {
                "type": "array",
                "items": {"type": "string"},
                "description": "搜索关键词",
            },
        },
        "required": ["category", "keywords"],
    }
    
    messages = [
        {
            "role": "system",
            "content": "分析用户查询意图，判断是查找酒店、景点、餐厅还是全部。",
        },
        {"role": "user", "content": f"用户查询：{query}"},
    ]
    
    try:
        intent_result = await llm_client.generate_json(
            messages,
            schema_name="search_intent",
            schema=intent_schema,
        )
        
        category = intent_result.get("category", "all")
        keywords = intent_result.get("keywords", [])
        
        if category == "none" or not keywords:
            return None
        
        # 在对应表格中搜索
        results = {"hotels": [], "attractions": [], "restaurants": []}
        
        if category in ["hotel", "all"]:
            for hotel in tables.get("hotels", []):
                hotel_text = json.dumps(hotel, ensure_ascii=False)
                if any(kw in hotel_text for kw in keywords):
                    results["hotels"].append(hotel)
        
        if category in ["attraction", "all"]:
            for attr in tables.get("attractions", []):
                attr_text = json.dumps(attr, ensure_ascii=False)
                if any(kw in attr_text for kw in keywords):
                    results["attractions"].append(attr)
        
        if category in ["restaurant", "all"]:
            for rest in tables.get("restaurants", []):
                rest_text = json.dumps(rest, ensure_ascii=False)
                if any(kw in rest_text for kw in keywords):
                    results["restaurants"].append(rest)
        
        # 如果找到结果，返回
        if any(results.values()):
            return results
        
        return None
    except Exception:
        # 如果解析失败，尝试简单关键词匹配
        query_lower = query.lower()
        results = {"hotels": [], "attractions": [], "restaurants": []}
        
        for hotel in tables.get("hotels", []):
            if any(kw in json.dumps(hotel, ensure_ascii=False).lower() for kw in query_lower.split()):
                results["hotels"].append(hotel)
        
        for attr in tables.get("attractions", []):
            if any(kw in json.dumps(attr, ensure_ascii=False).lower() for kw in query_lower.split()):
                results["attractions"].append(attr)
        
        for rest in tables.get("restaurants", []):
            if any(kw in json.dumps(rest, ensure_ascii=False).lower() for kw in query_lower.split()):
                results["restaurants"].append(rest)
        
        return results if any(results.values()) else None


async def fetch_city_recommendations(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """Use Zhipu search MCP to gather POI/hotel/food recommendations."""

    prefs = state.trip_preferences or {}
    destination = prefs.get("destination_city")
    
    # 如果是多轮对话且目的地缺失，尝试从已有状态恢复
    if not destination and state.conversation_round > 1:
        logger.warning(f"目的地缺失，尝试恢复。destination={destination}")
        # 如果仍然缺失，返回错误但保留原有推荐信息
        if not destination:
            if state.city_recommendations:
                logger.info("使用原有城市推荐信息")
                return {
                    "city_recommendations": state.city_recommendations,
                    "hotels_table": state.hotels_table,
                    "attractions_table": state.attractions_table,
                    "restaurants_table": state.restaurants_table,
                }
            return _append_error(state, "无法推荐城市体验信息，缺少目的地。请确保在修改行程时保留目的地信息。")
    
    if not destination:
        return _append_error(state, "无法推荐城市体验信息，缺少目的地。")

    ctx = runtime.context or {}
    deep_thinking = ctx.get("deep_thinking", False)  # 默认不启用深度思考

    days = prefs.get("days") or prefs.get("duration") or "2-3天"
    interests = ", ".join(prefs.get("interests", [])) or "热门景点、美食与住宿"

    query_text = (
        f"请以要点形式推荐{destination} {days}旅行的代表性景点、地标、酒店/民宿以及当地美食，"
        f"可重点包含：{interests}。"
        "请附上开放时间或适合游玩时段、交通提示与建议预算区间。"
    )

    arguments = {
        "search_query": query_text,
        "query": query_text,
    }

    try:
        response = await call_mcp_tool("zhipu", arguments=arguments)
        rec_text = _combine_text(response)
        if not rec_text or "搜索内容不能为空" in rec_text or "search_query cannot be empty" in rec_text.lower():
            raise MCPToolError(rec_text or "智谱搜索未返回内容")
        
        # 如果不启用深度思考，在搜索响应阶段就截断
        if not deep_thinking:
            max_response_length = 8000  # 非深度思考模式下限制响应长度
            original_length = len(rec_text)
            if original_length > max_response_length:
                # 保留开头和结尾
                head = rec_text[:max_response_length // 2]
                tail = rec_text[-max_response_length // 2:]
                rec_text = f"{head}\n\n[... 搜索结果过长，已截断以加快处理速度 ...]\n\n{tail}"
                logger.info(f"Search response truncated from {original_length} to ~{max_response_length} chars (deep_thinking=False)")
        
        # 将搜索结果解析成结构化表格
        tables = await _parse_search_results_to_tables(rec_text, destination, deep_thinking=deep_thinking)
        
        # 格式化表格为可读文本
        formatted_text = await _format_tables_to_text(tables)
        
        return {
            "city_recommendations": formatted_text,
            "hotels_table": tables["hotels"],
            "attractions_table": tables["attractions"],
            "restaurants_table": tables["restaurants"],
        }
    except MCPToolError as exc:
        fallback = await _fallback_city_recommendations(destination, days, interests, error=str(exc))
        warning = f"智谱搜索调用失败：{exc}"
        return {"city_recommendations": fallback, "errors": [*state.errors, warning]}


async def plan_routes(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """Call Gaode MCP for intra-city route suggestions."""

    prefs = state.trip_preferences or {}
    origin = prefs.get("origin_city")
    destination = prefs.get("destination_city")
    
    # 如果是多轮对话且关键信息缺失，尝试从已有状态恢复
    if not all([origin, destination]) and state.conversation_round > 1:
        logger.warning(f"关键信息缺失，尝试恢复。origin={origin}, destination={destination}")
        # 如果仍然缺失，返回错误但保留原有路线信息
        if not all([origin, destination]):
            if state.route_notes:
                logger.info("使用原有路线信息")
                return {"route_notes": state.route_notes}
            return _append_error(state, "路线规划失败：缺少出发地或目的地信息。请确保在修改行程时保留这些关键信息。")
    
    if not all([origin, destination]):
        return _append_error(state, "路线规划失败：缺少出发地或目的地信息。")

    start_date = prefs.get("start_date") or ""
    must_visit = ", ".join(prefs.get("must_visit", [])) or "经典景点"

    origin_geo = await _geocode_location(origin)
    destination_geo = await _geocode_location(destination)
    if not origin_geo or not destination_geo:
        fallback = await _fallback_route_plan(prefs, error="地理编码失败")
        warning = "高德路线工具调用失败：无法获取经纬度。"
        return {"route_notes": fallback, "errors": [*state.errors, warning]}

    arguments = {
        "origin": origin_geo["location"],
        "destination": destination_geo["location"],
        "city": origin_geo.get("city") or origin,
        "cityd": destination_geo.get("city") or destination,
    }

    query_summary = (
        f"为{origin}往返{destination}的旅程提供交通方式建议，并在{destination}市内安排覆盖{must_visit}的日程级路线，"
        f"结合公共交通/驾车/步行方案及所需时间。出发日期参考：{start_date}。"
    )

    try:
        response = await call_mcp_tool(
            "gaode",
            tool_name="maps_direction_transit_integrated",
            arguments=arguments,
        )
        route_text = _combine_text(response)
        if route_text:
            route_text = (
                f"{query_summary}\n\n### 高德路线规划\n{route_text}"
            )
        if not route_text or "INVALID_USER_KEY" in route_text or "API 调用失败" in route_text:
            raise MCPToolError(route_text or "高德未返回路线详情")
        return {"route_notes": route_text}
    except MCPToolError as exc:
        fallback = await _fallback_route_plan(prefs, error=str(exc))
        warning = f"高德路线工具调用失败：{exc}"
        return {"route_notes": fallback, "errors": [*state.errors, warning]}


def _get_clothing_recommendation(temp_min: int, temp_max: int, weather: str) -> str:
    """根据温度和天气情况提供穿衣推荐。"""
    avg_temp = (temp_min + temp_max) / 2
    
    recommendations = []
    
    # 根据平均温度推荐
    if avg_temp >= 28:
        recommendations.append("轻薄夏装（短袖、短裤、裙子）")
        recommendations.append("防晒用品（帽子、太阳镜、防晒霜）")
    elif avg_temp >= 23:
        recommendations.append("轻薄长袖或短袖")
        recommendations.append("薄外套或开衫（早晚温差大时使用）")
    elif avg_temp >= 18:
        recommendations.append("长袖T恤或薄毛衣")
        recommendations.append("薄外套或风衣")
    elif avg_temp >= 10:
        recommendations.append("长袖+薄外套或毛衣")
        recommendations.append("长裤")
    elif avg_temp >= 0:
        recommendations.append("厚外套或羽绒服")
        recommendations.append("保暖内衣")
        recommendations.append("围巾、手套")
    else:
        recommendations.append("厚羽绒服")
        recommendations.append("保暖内衣+毛衣")
        recommendations.append("帽子、围巾、手套、厚袜子")
    
    # 根据天气情况补充
    weather_lower = weather.lower()
    if "雨" in weather_lower or "雪" in weather_lower:
        recommendations.append("雨具（雨伞或雨衣）")
        recommendations.append("防滑鞋")
    if "风" in weather_lower:
        recommendations.append("防风外套")
    if "晴" in weather_lower or "多云" in weather_lower:
        if avg_temp >= 20:
            recommendations.append("防晒用品")
    
    return "、".join(recommendations)


async def query_weather(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """查询目的地的天气信息，使用和风天气 API。"""
    
    prefs = state.trip_preferences or {}
    destination = prefs.get("destination_city")
    start_date = prefs.get("start_date", "")
    
    if not destination:
        logger.warning("无法查询天气：缺少目的地信息")
        return {"weather_info": None}
    
    # 和风天气 API 配置
    api_key = os.getenv("QWEATHER_API_KEY", "85557db373c04fbba836ed84c25d2404")
    api_host = os.getenv("QWEATHER_API_HOST", "m346h34npt.re.qweatherapi.com")
    
    # 获取城市 Location ID（和风天气需要 Location ID 而不是城市名称）
    # 由于和风天气的城市查询 API 不可用，使用映射表获取 Location ID
    location_id = get_location_id(destination)
    
    if not location_id:
        logger.warning(f"无法找到 {destination} 对应的和风天气 Location ID，跳过天气查询")
        return {"weather_info": None}
    
    logger.info(f"使用 Location ID {location_id} 查询 {destination} 的天气")
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            
            # 获取7天天气预报
            weather_url = f"https://{api_host}/v7/weather/7d"
            weather_params = {
                "location": location_id,
                "key": api_key,
                "lang": "zh",
                "unit": "m"
            }
            
            weather_response = await client.get(weather_url, params=weather_params)
            weather_response.raise_for_status()
            weather_data = weather_response.json()
            
            if weather_response.status_code == 200 and weather_data.get("code") == "200":
                # 解析天气数据
                weather_info_parts = []
                weather_info_parts.append(f"### {destination} 天气信息（参考日期：{start_date}）")
                
                if "daily" in weather_data and len(weather_data["daily"]) > 0:
                    daily_forecasts = weather_data["daily"]
                    
                    # 显示未来7天的天气预报（根据行程天数调整）
                    days_to_show = min(7, len(daily_forecasts))
                    weather_info_parts.append(f"\n**未来{days_to_show}天天气预报：**\n")
                    
                    for i, day in enumerate(daily_forecasts[:days_to_show]):
                        date_str = day.get("fxDate", "")
                        day_weather = day.get("textDay", "未知")
                        night_weather = day.get("textNight", "未知")
                        temp_min = day.get("tempMin", "N/A")
                        temp_max = day.get("tempMax", "N/A")
                        wind_dir = day.get("windDirDay", "未知")
                        wind_scale = day.get("windScaleDay", "未知")
                        precip = day.get("precip", "0")
                        
                        # 获取穿衣推荐（使用当天的温度范围）
                        try:
                            temp_min_int = int(temp_min) if temp_min != "N/A" else 0
                            temp_max_int = int(temp_max) if temp_max != "N/A" else 0
                            clothing = _get_clothing_recommendation(temp_min_int, temp_max_int, day_weather)
                        except (ValueError, TypeError):
                            clothing = "请根据温度自行准备衣物"
                        
                        weather_info_parts.append(f"**{date_str}**")
                        weather_info_parts.append(f"- 天气：白天{day_weather} / 夜间{night_weather}")
                        weather_info_parts.append(f"- 温度：{temp_min}~{temp_max}°C")
                        weather_info_parts.append(f"- 风向风力：{wind_dir}风 {wind_scale}级")
                        if float(precip) > 0:
                            weather_info_parts.append(f"- 降水量：{precip}mm")
                        weather_info_parts.append(f"- 穿衣建议：{clothing}")
                        weather_info_parts.append("")  # 空行分隔
                    
                    # 添加数据更新时间
                    if "updateTime" in weather_data:
                        weather_info_parts.append(f"\n*数据更新时间：{weather_data['updateTime']}*")
                
                weather_summary = "\n".join(weather_info_parts)
                logger.info(f"成功查询 {destination} 的天气信息")
                return {"weather_info": weather_summary}
            else:
                error_msg = weather_data.get("message", "未知错误")
                logger.warning(f"和风天气 API 返回错误：{error_msg}")
                return {"weather_info": None}
                
    except httpx.HTTPStatusError as exc:
        logger.warning(f"和风天气 API HTTP 错误：{exc.response.status_code} - {exc.response.text}")
        return {"weather_info": None}
    except Exception as exc:
        logger.warning(f"查询天气时发生错误：{exc}", exc_info=True)
        return {"weather_info": None}


async def _fallback_route_plan(prefs: Dict[str, Any], *, error: str | None = None) -> str:
    """Use Deepseek to craft a basic route when Gaode MCP is unavailable."""

    origin = prefs.get("origin_city", "出发地未知")
    destination = prefs.get("destination_city", "目的地未知")
    days = prefs.get("days") or prefs.get("duration") or "2-3天"
    must_visit = ", ".join(prefs.get("must_visit", [])) or "必游景点"

    context = {
        "origin_city": origin,
        "destination_city": destination,
        "start_date": prefs.get("start_date", ""),
        "days": days,
        "must_visit": must_visit,
        "notes": prefs,
        "tool_error": error,
    }

    messages = [
        {
            "role": "system",
            "content": "你是旅行交通与路线规划专家，需提供结构化行程建议。",
        },
        {
            "role": "user",
            "content": (
                "高德路线服务暂不可用，请根据以下信息给出可执行的交通与市内动线建议：\n"
                f"{json.dumps(context, ensure_ascii=False, indent=2)}"
                "\n输出包含：往返交通方案、每日路线、时间/费用提示。"
            ),
        },
    ]

    try:
        response = await llm_client.generate(messages, max_tokens=800)
        return response.content
    except Exception:  # pragma: no cover
        logger.exception("Fallback route planning failed")
        return "路线规划服务暂不可用，请参考常见交通方式自行安排行程。"


async def _geocode_location(address: str, city_hint: str | None = None) -> Dict[str, Any] | None:
    """Resolve a textual地址 to经纬度 via Gaode geocode API."""

    arguments = {"address": address}
    if city_hint:
        arguments["city"] = city_hint

    try:
        response = await call_mcp_tool("gaode", tool_name="maps_geo", arguments=arguments)
    except MCPToolError:
        return None

    payload = response.structured
    if not payload and response.text:
        try:
            payload = json.loads(response.text)
        except json.JSONDecodeError:
            payload = None

    results: List[Dict[str, Any]] = []
    if isinstance(payload, dict):
        if isinstance(payload.get("results"), list):
            results = payload["results"]
        elif isinstance(payload.get("geocodes"), list):
            results = payload["geocodes"]

    if not results:
        return None

    record = results[0]
    location = record.get("location")
    if not location:
        return None

    return {
        "location": location,
        "city": record.get("city"),
        "adcode": record.get("adcode"),
    }


async def _fallback_city_recommendations(
    destination: str,
    days: str,
    interests: str,
    *,
    error: str | None = None,
) -> str:
    """Use Deepseek to create POI/hotel recommendations when Zhipu search fails."""

    prompt = (
        "智谱搜索接口暂不可用，请根据常识生成目的地参考信息。\n"
        f"目的地：{destination}\n"
        f"行程天数：{days}\n"
        f"关注主题：{interests}\n"
        f"工具错误：{error or '无'}\n"
        "请输出结构包含：景点推荐、住宿选择、美食清单、踩雷提示。"
    )

    messages = [
        {"role": "system", "content": "你是资深旅行顾问，擅长推荐景点/酒店/美食。"},
        {"role": "user", "content": prompt},
    ]

    try:
        response = await llm_client.generate(messages, max_tokens=900)
        return response.content
    except Exception:  # pragma: no cover
        logger.exception("Fallback city recommendation failed")
        return "暂无法抓取目的地资料，请稍后重试或参考热门旅游社区。"


def _fallback_itinerary(state: State, detail_hint: str, language: str = "zh") -> str:
    """Produce a lightweight itinerary when LLM generation fails."""
    
    is_english = language.lower().startswith("en")

    prefs = state.trip_preferences or {}
    title = prefs.get("destination_city") or ("Travel" if is_english else "旅行")
    
    if is_english:
        overview = [
            f"- Departure City: {prefs.get('origin_city', 'TBD')}",
            f"- Travel Date: {prefs.get('start_date', 'TBD')}",
            f"- Duration: {prefs.get('days') or prefs.get('duration') or 'TBD'}",
        ]
        ticket = state.ticket_notes or "No train ticket reference available. Please check 12306 for the latest schedules."
        city = state.city_recommendations or "No city experience recommendations available. Please refer to local popular attractions/hotels/food listings."
        route = state.route_notes or "No route information available. Please use Gaode/Baidu Maps for planning."
        
        detail_level_map = {"low": "low detail", "medium": "medium detail", "high": "high detail"}
        detail_text = detail_level_map.get(detail_hint.lower(), "medium detail")
        
        sections = [
            f"# {title} Itinerary Overview ({detail_text})",
            "## Key Points",
            "\n".join(overview),
            "## Transportation & Booking",
            ticket,
            "## City Experience Recommendations",
            city,
            "## Routes & Movement",
            route,
            "## Notes",
            "- The above content is automatically organized. Please reconfirm with the latest ticket information and local policies.\n"
            "- You can regenerate a detailed itinerary after the tools are restored.",
        ]
    else:
        overview = [
            f"- 出发城市：{prefs.get('origin_city', '待定')}",
            f"- 出行日期：{prefs.get('start_date', '待定')}",
            f"- 停留天数：{prefs.get('days') or prefs.get('duration') or '待定'}",
        ]
        ticket = state.ticket_notes or "暂无火车票参考，可在12306查询最新车次。"
        city = state.city_recommendations or "暂无城市体验推荐，可参考本地热门景点/酒店/美食榜单。"
        route = state.route_notes or "暂无路线信息，可借助高德/百度地图规划。"

        sections = [
            f"# {title} 行程概览（{detail_hint}）",
            "## 行前要点",
            "\n".join(overview),
            "## 交通与票务",
            ticket,
            "## 城市体验推荐",
            city,
            "## 路线与动线",
            route,
            "## 提示",
            "- 以上内容为自动整理，请结合最新票务与当地政策再确认。\n"
            "- 可在工具恢复后重新生成详细行程。",
        ]

    return "\n\n".join(sections)


def _truncate_text(text: str | None, max_length: int = 2000) -> str:
    """截断文本内容，避免输入过长导致超时。"""
    if not text:
        return "暂无"
    if len(text) <= max_length:
        return text
    # 保留开头和结尾，中间用省略号
    head = text[:max_length // 2]
    tail = text[-max_length // 2:]
    return f"{head}\n\n[... 内容过长，已截断 ...]\n\n{tail}"


async def route_conversation(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """判断用户意图，决定是否需要重新查询工具或直接回复。"""
    
    # 第一轮对话，总是需要查询
    if state.conversation_round == 0:
        return {
            "conversation_round": 1,
            "needs_requery": True,
            "followup_response": None,  # 明确设置为None
            "conversation_history": [{"role": "user", "content": state.user_request}],
        }
    
    # 超过3轮，不再继续
    if state.conversation_round >= 3:
        limit_message = "抱歉，为了确保服务质量，本次对话最多支持3轮。如需继续规划，请开始新的对话。"
        new_history = [
            *state.conversation_history,
            {"role": "user", "content": state.user_request},
            {"role": "assistant", "content": limit_message},
        ]
        return {
            "conversation_round": state.conversation_round + 1,
            "needs_requery": False,
            "followup_response": limit_message,
            "itinerary": limit_message,  # 确保用户能看到消息
            "conversation_history": new_history,
        }
    
    # 更新对话历史（先添加用户请求）
    new_history = list(state.conversation_history)
    new_history.append({"role": "user", "content": state.user_request})
    
    # 使用规则快速判断，避免LLM调用超时
    query_keywords = ["改", "换", "修改", "更新", "重新", "换一个", "改成", "改变", "变更", "调整"]
    modify_keywords = ["增加", "添加", "加入", "删除", "去掉", "移除", "替换", "改成", "改为"]
    ask_keywords = ["怎么样", "如何", "什么", "哪些", "推荐", "介绍", "说明", "解释", "？", "?"]
    
    user_request_lower = state.user_request.lower()
    
    # 如果包含修改关键词且已有行程，需要重新生成行程（但保留原有信息）
    if any(keyword in state.user_request for keyword in modify_keywords) and state.itinerary:
        logger.info("Detected modification intent based on keywords, will regenerate itinerary")
        return {
            "conversation_round": state.conversation_round + 1,
            "needs_requery": True,  # 需要重新查询，但会保留原有偏好和行程信息
            "followup_response": None,
            "conversation_history": new_history,
        }
    
    # 如果包含查询关键词，需要重新查询
    if any(keyword in state.user_request for keyword in query_keywords):
        logger.info("Detected query intent based on keywords")
        return {
            "conversation_round": state.conversation_round + 1,
            "needs_requery": True,
            "followup_response": None,
            "conversation_history": new_history,
        }
    
    # 如果只是询问类问题，不需要重新查询
    if any(keyword in user_request_lower for keyword in ask_keywords) and len(state.user_request) < 100:
        logger.info("Detected ask intent based on keywords")
        return {
            "conversation_round": state.conversation_round + 1,
            "needs_requery": False,
            "followup_response": None,
            "conversation_history": new_history,
        }
    
    # 如果规则无法判断，使用LLM（但设置更短的超时）
    ctx = runtime.context or {}
    intent_schema = {
        "type": "object",
        "properties": {
            "intent": {
                "type": "string",
                "enum": ["query", "modify", "ask"],
                "description": "用户意图：query-需要重新查询（如改日期/目的地），modify-修改偏好，ask-简单询问",
            },
        },
        "required": ["intent"],
    }
    
    # 构建上下文
    context_info = []
    if state.trip_preferences:
        context_info.append(f"当前行程偏好：{json.dumps(state.trip_preferences, ensure_ascii=False)}")
    if state.itinerary:
        context_info.append(f"已有行程：{state.itinerary[:300]}...")  # 减少长度
    
    ctx = runtime.context or {}
    language = ctx.get("preferred_language", "zh")
    
    if language.lower().startswith("en"):
        messages = [
            {
                "role": "system",
                "content": (
                    "You are a conversation intent analysis assistant. Based on the user's current question, quickly determine user intent:\n"
                    "- query: User requests a new query (e.g., changing destination, dates, or other key information)\n"
                    "- modify: User requests to modify preferences (e.g., adding points of interest, modifying budget, etc.)\n"
                    "- ask: User is only asking or confirming information (e.g., 'How is this itinerary?', 'What attractions are recommended?', etc.)"
                ),
            },
            {
                "role": "user",
                "content": f"Current Question: {state.user_request}",
            },
        ]
    else:
        messages = [
            {
                "role": "system",
                "content": (
                    "你是对话意图分析助手。根据用户当前问题，快速判断用户意图：\n"
                    "- query: 用户要求重新查询（如改变目的地、日期等关键信息）\n"
                    "- modify: 用户要求修改偏好（如增加兴趣点、修改预算等）\n"
                    "- ask: 用户只是询问或确认信息（如'这个行程怎么样'、'有什么景点推荐'等）"
                ),
            },
            {
                "role": "user",
                "content": f"当前问题：{state.user_request}",
            },
        ]
    
    try:
        # 使用LLM判断意图（使用更少的token，加快响应）
        intent_result = await llm_client.generate_json(
            messages,
            schema_name="conversation_intent",
            schema=intent_schema,
            temperature=0.2,
            max_tokens=100,  # 只需要返回intent，不需要太多token
        )
        
        intent = intent_result.get("intent", "ask")
        needs_requery = intent in ["query", "modify"]
        
        logger.info(f"LLM detected intent: {intent}, needs_requery: {needs_requery}")
        
        return {
            "conversation_round": state.conversation_round + 1,
            "needs_requery": needs_requery,
            "followup_response": None,
            "conversation_history": new_history,
        }
    except Exception as exc:
        logger.warning("Intent analysis failed: %s, using fallback logic", exc)
        # 默认判断：如果用户问题很短且不包含关键信息，可能是询问
        if len(state.user_request) < 50 and not any(
            keyword in state.user_request
            for keyword in query_keywords
        ):
            return {
                "conversation_round": state.conversation_round + 1,
                "needs_requery": False,
                "followup_response": None,
                "conversation_history": new_history,
            }
        # 否则需要重新查询
        return {
            "conversation_round": state.conversation_round + 1,
            "needs_requery": True,
            "followup_response": None,
            "conversation_history": new_history,
        }


async def handle_followup(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """处理后续轮次的简单询问，基于已有信息生成回复。优先从结构化表格查找。"""
    
    # 如果已经有followup_response（比如超过轮次限制），直接返回
    if state.followup_response:
        return {
            "itinerary": state.followup_response,
            "conversation_history": [
                *state.conversation_history,
                {"role": "assistant", "content": state.followup_response},
            ],
        }
    
    ctx = runtime.context or {}
    language = ctx.get("preferred_language", "zh")
    
    # 优先从结构化表格查找
    tables = {
        "hotels": state.hotels_table,
        "attractions": state.attractions_table,
        "restaurants": state.restaurants_table,
    }
    
    table_results = None
    if any(tables.values()):  # 如果有表格数据，先尝试查找
        table_results = await _search_in_tables(state.user_request, tables)
    
    # 如果从表格找到了结果，直接使用
    if table_results:
        formatted_results = await _format_tables_to_text(table_results)
        
        messages = [
            {
                "role": "system",
                "content": (
                    "你是专业的旅行规划助手。根据从结构化表格中找到的信息，"
                    "友好地回答用户的问题。保持语气自然、专业。"
                ),
            },
            {
                "role": "user",
                "content": (
                    f"用户问题：{state.user_request}\n\n"
                    f"从表格中找到的信息：\n{formatted_results}\n\n"
                    "请基于这些信息回答用户的问题。"
                ),
            },
        ]
        
        try:
            response = await llm_client.generate(messages, max_tokens=600)
            reply = response.content
            
            new_history = list(state.conversation_history)
            new_history.append({"role": "assistant", "content": reply})
            
            return {
                "followup_response": reply,
                "itinerary": reply,
                "conversation_history": new_history,
            }
        except Exception:
            pass  # 如果生成失败，继续下面的流程
    
    # 如果表格中没有找到，判断是否需要搜索
    # 检查用户是否明确要求搜索新信息
    search_keywords = ["搜索", "查找", "找", "推荐", "新的", "更多"]
    needs_search = any(kw in state.user_request for kw in search_keywords)
    
    if needs_search and state.trip_preferences:
        # 需要搜索新信息
        destination = state.trip_preferences.get("destination_city")
        if destination:
            try:
                # 获取深度思考配置
                deep_thinking = ctx.get("deep_thinking", False)
                
                # 进行针对性搜索
                search_query = f"{destination} {state.user_request}"
                arguments = {
                    "search_query": search_query,
                    "query": search_query,
                }
                
                response = await call_mcp_tool("zhipu", arguments=arguments)
                search_text = _combine_text(response)
                
                # 如果不启用深度思考，截断搜索结果
                if search_text and not deep_thinking:
                    max_response_length = 8000
                    if len(search_text) > max_response_length:
                        head = search_text[:max_response_length // 2]
                        tail = search_text[-max_response_length // 2:]
                        search_text = f"{head}\n\n[... 搜索结果过长，已截断以加快处理速度 ...]\n\n{tail}"
                        logger.info(f"Followup search response truncated (deep_thinking=False)")
                
                if search_text:
                    # 解析新搜索结果并更新表格
                    new_tables = await _parse_search_results_to_tables(search_text, destination, deep_thinking=deep_thinking)
                    
                    # 合并到现有表格（去重）
                    updated_tables = {
                        "hotels": list(state.hotels_table),
                        "attractions": list(state.attractions_table),
                        "restaurants": list(state.restaurants_table),
                    }
                    
                    # 合并新结果（简单去重：按名称）
                    existing_names = {
                        "hotels": {h.get("name") for h in updated_tables["hotels"]},
                        "attractions": {a.get("name") for a in updated_tables["attractions"]},
                        "restaurants": {r.get("name") for r in updated_tables["restaurants"]},
                    }
                    
                    for hotel in new_tables["hotels"]:
                        if hotel.get("name") not in existing_names["hotels"]:
                            updated_tables["hotels"].append(hotel)
                    
                    for attr in new_tables["attractions"]:
                        if attr.get("name") not in existing_names["attractions"]:
                            updated_tables["attractions"].append(attr)
                    
                    for rest in new_tables["restaurants"]:
                        if rest.get("name") not in existing_names["restaurants"]:
                            updated_tables["restaurants"].append(rest)
                    
                    # 格式化并生成回复
                    formatted_text = await _format_tables_to_text(updated_tables)
                    
                    messages = [
                        {
                            "role": "system",
                            "content": "你是专业的旅行规划助手。根据搜索到的新信息回答用户问题。",
                        },
                        {
                            "role": "user",
                            "content": (
                                f"用户问题：{state.user_request}\n\n"
                                f"搜索到的信息：\n{formatted_text}\n\n"
                                "请基于这些信息回答用户的问题。"
                            ),
                        },
                    ]
                    
                    response = await llm_client.generate(messages, max_tokens=600)
                    reply = response.content
                    
                    new_history = list(state.conversation_history)
                    new_history.append({"role": "assistant", "content": reply})
                    
                    return {
                        "followup_response": reply,
                        "itinerary": reply,
                        "conversation_history": new_history,
                        "hotels_table": updated_tables["hotels"],
                        "attractions_table": updated_tables["attractions"],
                        "restaurants_table": updated_tables["restaurants"],
                    }
            except Exception as exc:
                logger.warning("Targeted search failed: %s", exc)
                # 继续使用已有信息回复
    
    # 使用已有信息回复（表格中没有找到，且不需要搜索）
    context_parts = []
    if state.trip_preferences:
        if language.lower().startswith("en"):
            context_parts.append(f"Trip Preferences: {json.dumps(state.trip_preferences, ensure_ascii=False)}")
        else:
            context_parts.append(f"行程偏好：{json.dumps(state.trip_preferences, ensure_ascii=False)}")
    if state.ticket_notes:
        if language.lower().startswith("en"):
            context_parts.append(f"Train Ticket Information: {state.ticket_notes[:500]}")
        else:
            context_parts.append(f"火车票信息：{state.ticket_notes[:500]}")
    if state.city_recommendations:
        if language.lower().startswith("en"):
            context_parts.append(f"City Recommendations: {state.city_recommendations[:500]}")
        else:
            context_parts.append(f"城市推荐：{state.city_recommendations[:500]}")
    if state.itinerary:
        if language.lower().startswith("en"):
            context_parts.append(f"Existing Itinerary: {state.itinerary[:800]}")
        else:
            context_parts.append(f"已有行程：{state.itinerary[:800]}")
    
    if language.lower().startswith("en"):
        system_prompt = (
            "You are a professional travel planning assistant. Users are asking based on existing itinerary information. "
            "Please provide friendly and accurate replies based on the existing information. If information is insufficient, you can indicate so. "
            "Keep the tone natural and professional."
        )
    else:
        system_prompt = (
            "你是专业的旅行规划助手。用户基于已有行程信息进行询问，"
            "请根据已有信息给出友好、准确的回复。如果信息不足，可以说明。"
            "保持语气自然、专业。"
        )
    
    messages = [
        {"role": "system", "content": system_prompt},
    ]
    
    # 添加对话历史
    if state.conversation_history:
        messages.extend(state.conversation_history[-6:])
    
    if language.lower().startswith("en"):
        messages.append({
            "role": "user",
            "content": (
                f"User Question: {state.user_request}\n\n"
                f"Available Information:\n{chr(10).join(context_parts)}\n\n"
                "Please answer the user's question based on the above information."
            ),
        })
    else:
        messages.append({
            "role": "user",
            "content": (
                f"用户问题：{state.user_request}\n\n"
                f"已有信息：\n{chr(10).join(context_parts)}\n\n"
                "请基于以上信息回答用户的问题。"
            ),
        })
    
    try:
        response = await llm_client.generate(messages, max_tokens=800)
        reply = response.content
        
        # 更新对话历史
        new_history = list(state.conversation_history)
        new_history.append({"role": "assistant", "content": reply})
        
        return {
            "followup_response": reply,
            "itinerary": reply,  # 同时设置到itinerary，确保用户能看到回复
            "conversation_history": new_history,
        }
    except Exception as exc:
        logger.warning("Followup handling failed: %s", exc)
        fallback_reply = (
            "抱歉，我暂时无法回答这个问题。"
            "您可以尝试重新规划行程，或者提出更具体的问题。"
        )
        new_history = [
            *state.conversation_history,
            {"role": "assistant", "content": fallback_reply},
        ]
        return {
            "followup_response": fallback_reply,
            "itinerary": fallback_reply,  # 同时设置到itinerary
            "conversation_history": new_history,
        }


async def _translate_itinerary_to_english(chinese_itinerary: str) -> str:
    """将中文行程单翻译成英文"""
    if not chinese_itinerary or not chinese_itinerary.strip():
        logger.warning("翻译失败：行程单内容为空")
        return chinese_itinerary
    
    translate_messages = [
        {
            "role": "system",
            "content": (
                "You are a professional translator specializing in travel itineraries. "
                "Translate the following Chinese travel itinerary to English. "
                "**CRITICAL: You MUST output the entire itinerary in English only. All text, descriptions, and content must be in English.** "
                "Maintain the Markdown format, structure, and all details. "
                "Keep place names, attraction names, and proper nouns in their original form or use commonly accepted English names. "
                "Ensure the translation is natural, professional, and suitable for English-speaking travelers. "
                "Do not include any Chinese characters in your translation."
            ),
        },
        {
            "role": "user",
            "content": f"Please translate the following Chinese travel itinerary to English. **IMPORTANT: Output must be entirely in English, no Chinese characters allowed.**\n\n{chinese_itinerary}",
        },
    ]
    
    try:
        logger.info(f"开始翻译行程单，原始长度: {len(chinese_itinerary)} 字符")
        response = await llm_client.generate(translate_messages, max_tokens=4000)
        translated_content = response.content
        
        # 验证翻译结果
        chinese_chars = sum(1 for char in translated_content if '\u4e00' <= char <= '\u9fff')
        if chinese_chars > 50:
            logger.warning(f"翻译结果仍包含大量中文字符 ({chinese_chars} 个)，可能翻译失败，尝试重新翻译")
            # 如果翻译结果仍然主要是中文，可能是模型没有正确理解，尝试更明确的提示
            retry_messages = [
                {
                    "role": "system",
                    "content": (
                        "You are a professional translator. Your task is to translate Chinese text to English. "
                        "**STRICT REQUIREMENT: The output must contain ZERO Chinese characters. Every single word must be in English.** "
                        "If you see Chinese characters in the input, translate them to English. "
                        "Maintain Markdown formatting."
                    ),
                },
                {
                    "role": "user",
                    "content": f"Translate this Chinese travel itinerary to English. Output ONLY English text, NO Chinese characters:\n\n{chinese_itinerary[:2000]}",  # 截断以避免过长
                },
            ]
            retry_response = await llm_client.generate(retry_messages, max_tokens=4000)
            translated_content = retry_response.content
            chinese_chars_retry = sum(1 for char in translated_content if '\u4e00' <= char <= '\u9fff')
            if chinese_chars_retry > 50:
                logger.error(f"重试翻译后仍包含大量中文字符 ({chinese_chars_retry} 个)，翻译可能失败")
            else:
                logger.info(f"重试翻译成功，中文字符数: {chinese_chars_retry}")
        
        logger.info(f"翻译完成，结果长度: {len(translated_content)} 字符")
        
        # 最终验证：如果翻译后仍包含大量中文，抛出异常
        final_chinese_chars = sum(1 for char in translated_content if '\u4e00' <= char <= '\u9fff')
        if final_chinese_chars > 50:
            logger.error(f"翻译后仍包含大量中文字符 ({final_chinese_chars} 个)，翻译失败")
            raise ValueError(f"Translation failed: output still contains {final_chinese_chars} Chinese characters")
        
        return translated_content
    except Exception as exc:
        logger.error(f"翻译行程单失败: {exc}", exc_info=True)
        # 不再静默返回中文内容，而是抛出异常，让调用者处理
        raise


async def craft_itinerary(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """Summarize gathered information into a user-facing travel plan.
    使用 DeepSeek 和 Kimi 并行生成两份行程单，然后对两份行程单进行打分，选择得分更高的返回。
    如果语言是英文，会先生成中文行程单，然后翻译成英文。
    """

    import time
    import asyncio
    
    # 使用辅助函数获取 context（支持多种 fallback 机制）
    ctx = _get_context_from_runtime(runtime)
    language = ctx.get("preferred_language", "zh")
    is_english = language.lower().startswith("en")
    
    # 添加详细的调试日志
    logger.info(f"craft_itinerary: runtime.context={runtime.context}")
    logger.info(f"craft_itinerary: ctx={ctx}")
    logger.info(f"craft_itinerary: preferred_language={language}, is_english={is_english}")
    print(f"[DEBUG] craft_itinerary: runtime.context={runtime.context}")
    print(f"[DEBUG] craft_itinerary: 最终使用的 ctx={ctx}")
    print(f"[DEBUG] craft_itinerary: preferred_language={language}, is_english={is_english}")
    
    # 记录开始时间
    start_time = time.time()

    # 限制各部分的长度，避免输入过长导致超时
    ticket_notes = _truncate_text(state.ticket_notes, max_length=1500)
    city_recommendations = _truncate_text(state.city_recommendations, max_length=2000)
    route_notes = _truncate_text(state.route_notes, max_length=1500)
    weather_info = _truncate_text(state.weather_info, max_length=500)  # 天气信息较短

    # 判断是否是修改已有行程
    is_modification = state.conversation_round > 1 and state.itinerary
    
    if is_modification:
        # 修改模式：基于原有行程进行修改（英文模式下仍然使用中文标签，因为输入数据是中文）
        context_blocks = [
            "## 原有行程\n",
            _truncate_text(state.itinerary, max_length=2000),
            "\n\n## 用户修改需求\n",
            state.user_request,
            "\n\n## 当前行程偏好\n",
            json.dumps(state.trip_preferences or {}, ensure_ascii=False, indent=2),
            "\n\n## 火车票参考\n",
            ticket_notes,
            "\n\n## 城市体验推荐\n",
            city_recommendations,
            "\n\n## 路线规划\n",
            route_notes,
        ]
        
        # 如果有天气信息，添加到上下文中
        if weather_info:
            context_blocks.append("\n\n## 目的地天气信息\n")
            context_blocks.append(weather_info)
        
        # 统一使用中文提示（因为输入数据都是中文，后续会翻译）
        system_prompt = (
            "你是一名专业中文旅行规划师。用户要求修改已有行程。"
            "请基于原有行程进行修改，只更改用户明确要求修改的部分（如增加/删除/替换某些景点），"
            "保留其他所有内容（目的地、出发地、日期、整体结构等）。"
            "输出完整的修改后的 Markdown 行程单（中文），保持原有格式和风格。"
            "如果用户只是增加景点，请在原有行程基础上增加，不要删除其他内容。"
            "\n\n## 关键要求（必须严格遵守）："
            "\n\n### 1. 景点详细信息（来自城市推荐数据）："
            "\n- 必须包含景点的官方评级（如5A、4A景区）"
            "\n- 必须包含景点开放时间（含淡旺季差异、闭馆日）"
            "\n- 必须包含门票价格（原价、优惠票价格）"
            "\n- 必须包含游览建议时长"
            "\n- 必须包含景点背景介绍（历史、文化、建筑特色）"
            "\n\n### 2. 交通信息（来自火车票和路线规划数据）："
            "\n- 必须包含具体高铁/航班车次（如G101、D712等）"
            "\n- 必须包含发车/到达时间"
            "\n- 必须包含票价估算"
            "\n- 必须包含12306购票提醒"
            "\n- 必须包含市内交通方式（地铁线路、票价、运营时间）"
            "\n\n### 3. 天气信息（来自天气查询数据）："
            "\n- 在行程单开头显示天气信息摘要"
            "\n- 每日安排中给出穿衣建议"
            "\n- 根据天气调整景点推荐"
            "\n\n### 4. 预算要求："
            "\n- 预算必须覆盖：大交通、住宿、门票、餐饮、购物、备用金"
            "\n- 超支风险预警：给出具体金额控制建议"
            "\n\n注意：行程单中不需要包含图片，图片将通过单独的\"浏览图片\"功能提供。"
        )
    else:
        # 新建模式：生成全新行程（英文模式下仍然使用中文标签，因为输入数据是中文）
        context_blocks = [
            "## 用户需求\n",
            state.user_request,
            "\n\n## 结构化偏好\n",
            json.dumps(state.trip_preferences or {}, ensure_ascii=False, indent=2),
            "\n\n## 火车票参考\n",
            ticket_notes,
            "\n\n## 城市体验推荐\n",
            city_recommendations,
            "\n\n## 路线规划\n",
            route_notes,
        ]
        
        # 如果有天气信息，添加到上下文中
        if weather_info:
            context_blocks.append("\n\n## 目的地天气信息\n")
            context_blocks.append(weather_info)
        
        if is_english:
            # 英文模式下，先要求生成中文行程单（因为输入数据都是中文），后续会翻译
            system_prompt = (
                "你是一名专业中文旅行规划师，输出 Markdown 行程单（中文）。"
                "结构包含：概览、每日安排、交通与预订提醒、预算/备用方案。"
                "\n\n## 关键要求（必须严格遵守）："
                "\n\n### 1. 景点详细信息（来自城市推荐数据）："
                "\n- 必须包含景点的官方评级（如5A、4A景区）"
                "\n- 必须包含景点开放时间（含淡旺季差异、闭馆日）"
                "\n- 必须包含门票价格（原价、优惠票价格）"
                "\n- 必须包含游览建议时长"
                "\n- 必须包含景点背景介绍（历史、文化、建筑特色）"
                "\n\n### 2. 交通信息（来自火车票和路线规划数据）："
                "\n- 必须包含具体高铁/航班车次（如G101、D712等）"
                "\n- 必须包含发车/到达时间"
                "\n- 必须包含票价估算"
                "\n- 必须包含12306购票提醒"
                "\n- 必须包含市内交通方式（地铁线路、票价、运营时间）"
                "\n\n### 3. 天气信息（来自天气查询数据）："
                "\n- 在行程单开头显示天气信息摘要"
                "\n- 每日安排中给出穿衣建议"
                "\n- 根据天气调整景点推荐"
                "\n\n### 4. 预算要求："
                "\n- 预算必须覆盖：大交通、住宿、门票、餐饮、购物、备用金"
                "\n- 超支风险预警：给出具体金额控制建议"
                "\n\n保持语气自然，必要时列出清单。"
                "\n\n注意：行程单中不需要包含图片，图片将通过单独的\"浏览图片\"功能提供。"
            )
        else:
            system_prompt = (
                "你是一名专业中文旅行规划师，输出 Markdown 行程单。"
                "结构包含：概览、每日安排、交通与预订提醒、预算/备用方案。"
                "\n\n## 关键要求（必须严格遵守）："
                "\n\n### 1. 景点详细信息（来自城市推荐数据）："
                "\n- 必须包含景点的官方评级（如5A、4A景区）"
                "\n- 必须包含景点开放时间（含淡旺季差异、闭馆日）"
                "\n- 必须包含门票价格（原价、优惠票价格）"
                "\n- 必须包含游览建议时长"
                "\n- 必须包含景点背景介绍（历史、文化、建筑特色）"
                "\n\n### 2. 交通信息（来自火车票和路线规划数据）："
                "\n- 必须包含具体高铁/航班车次（如G101、D712等）"
                "\n- 必须包含发车/到达时间"
                "\n- 必须包含票价估算"
                "\n- 必须包含12306购票提醒"
                "\n- 必须包含市内交通方式（地铁线路、票价、运营时间）"
                "\n\n### 3. 天气信息（来自天气查询数据）："
                "\n- 在行程单开头显示天气信息摘要"
                "\n- 每日安排中给出穿衣建议"
                "\n- 根据天气调整景点推荐"
                "\n\n### 4. 预算要求："
                "\n- 预算必须覆盖：大交通、住宿、门票、餐饮、购物、备用金"
                "\n- 超支风险预警：给出具体金额控制建议"
                "\n\n保持语气自然，必要时列出清单。"
                "\n\n注意：行程单中不需要包含图片，图片将通过单独的\"浏览图片\"功能提供。"
            )

    detail_hint = ctx.get("itinerary_detail_level", "medium")
    
    if is_modification:
        # 统一使用中文提示（因为输入数据都是中文，后续会翻译）
        user_content = (
            f"请基于原有行程进行修改，只更改用户明确要求修改的部分：\n"
            f"{''.join(context_blocks)}"
        )
    else:
        weather_hint = ""
        if weather_info:
            weather_hint = (
                "\n\n## 特别注意（必须遵守）："
                "\n\n1. **景点详细信息**：城市推荐数据中包含了景点的官方评级、开放时间、门票价格、游览时长、背景介绍等信息，你必须在行程单中完整使用这些信息，不要省略。"
                "\n\n2. **交通信息**：火车票数据中包含了具体车次、发车时间、票价等信息，你必须使用这些具体信息，不要只是泛泛而谈。"
                "\n\n3. **天气信息**：已提供目的地天气信息，你必须在行程单中完整展示天气信息，包括每日天气预报和对应的穿衣建议。天气信息应该出现在概览部分和每日安排中。"
                "\n\n4. **预算信息**：预算必须覆盖大交通、住宿、门票、餐饮、购物、备用金，并给出超支风险预警。"
            )
        
        user_content = (
            f"根据以下资料生成{detail_hint}细节程度的行程：\n"
            f"{''.join(context_blocks)}{weather_hint}"
        )

    messages = [
        {"role": "system", "content": system_prompt},
        {
            "role": "user",
            "content": user_content,
        },
    ]

    # 根据 detail_hint 调整 token 数量
    token_limit = {
        "low": 2000,
        "medium": 3000,
        "high": 4000,
    }.get(detail_hint.lower(), 3000)

    async def generate_with_deepseek():
        """使用 DeepSeek 生成行程单（确保只调用一次）"""
        logger.info("开始调用 DeepSeek 生成行程单...")
        model_start_time = time.time()
        try:
            response = await llm_client.generate(messages, max_tokens=token_limit)
            itinerary_content = response.content
            model_end_time = time.time()
            model_duration = model_end_time - model_start_time
            logger.info(f"DeepSeek 行程单生成完成，耗时: {model_duration:.2f}秒")
            
            # 检查原始响应，看是否被截断
            finish_reason = response.raw.get("choices", [{}])[0].get("finish_reason", "")
            if finish_reason == "length":
                logger.warning("DeepSeek itinerary generation was truncated due to max_tokens limit")
                if not itinerary_content.endswith("[注意：内容因长度限制被截断，可能不完整]"):
                    itinerary_content += "\n\n[注意：行程内容较长，部分内容可能未完整显示。如需完整行程，请重新生成或减少输入信息量。]"
            
            # 如果语言是英文，翻译行程单
            if is_english:
                logger.info(f"DeepSeek: 检测到英文模式，开始翻译行程单（原始内容长度: {len(itinerary_content)}）")
                translate_start = time.time()
                original_content = itinerary_content
                try:
                    itinerary_content = await _translate_itinerary_to_english(itinerary_content)
                    translate_duration = time.time() - translate_start
                    
                    # 验证翻译结果
                    chinese_before = sum(1 for char in original_content if '\u4e00' <= char <= '\u9fff')
                    chinese_after = sum(1 for char in itinerary_content if '\u4e00' <= char <= '\u9fff')
                    english_words_after = sum(1 for word in itinerary_content.split() if word.isalpha() and all(ord(c) < 128 for c in word))
                    
                    logger.info(f"DeepSeek: 翻译完成，耗时: {translate_duration:.2f}秒")
                    logger.info(f"DeepSeek: 翻译前中文字符: {chinese_before}, 翻译后中文字符: {chinese_after}, 英文单词: {english_words_after}")
                    
                    if chinese_after > 50:
                        logger.warning(f"DeepSeek: 翻译后仍包含大量中文字符 ({chinese_after} 个)，翻译可能未完全成功，将重试翻译")
                        # 重试翻译
                        itinerary_content = await _translate_itinerary_to_english(original_content)
                        chinese_after_retry = sum(1 for char in itinerary_content if '\u4e00' <= char <= '\u9fff')
                        if chinese_after_retry > 50:
                            logger.error(f"DeepSeek: 重试翻译后仍包含大量中文字符 ({chinese_after_retry} 个)，翻译失败")
                            raise ValueError(f"Translation failed: still contains {chinese_after_retry} Chinese characters after retry")
                        else:
                            logger.info(f"DeepSeek: 重试翻译成功，中文字符数: {chinese_after_retry}")
                except Exception as translate_exc:
                    logger.error(f"DeepSeek: 翻译行程单时发生错误: {translate_exc}", exc_info=True)
                    raise ValueError(f"Failed to translate DeepSeek itinerary to English: {translate_exc}") from translate_exc
            else:
                logger.info(f"DeepSeek: 非英文模式，跳过翻译")
            
            return {"success": True, "content": itinerary_content, "model": "deepseek", "duration_seconds": model_duration}
        except Exception as exc:
            model_end_time = time.time()
            model_duration = model_end_time - model_start_time
            logger.warning("DeepSeek generation failed: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc), "model": "deepseek", "duration_seconds": model_duration}

    async def generate_with_kimi():
        """使用 Kimi 生成行程单（确保只调用一次）"""
        # 检查 Kimi 客户端是否可用
        kimi = _get_kimi_client()
        if kimi is None:
            logger.warning("Kimi 客户端不可用，跳过 Kimi 生成")
            return {"success": False, "error": "Kimi 客户端不可用", "model": "kimi", "duration_seconds": 0.0}

        logger.info("开始调用 Kimi 生成行程单...")
        model_start_time = time.time()
        try:
            response = await kimi.generate(messages, max_tokens=token_limit)
            itinerary_content = response.content
            model_end_time = time.time()
            model_duration = model_end_time - model_start_time
            logger.info(f"Kimi 行程单生成完成，耗时: {model_duration:.2f}秒")
            
            # 检查原始响应，看是否被截断
            finish_reason = response.raw.get("choices", [{}])[0].get("finish_reason", "")
            if finish_reason == "length":
                logger.warning("Kimi itinerary generation was truncated due to max_tokens limit")
                if not itinerary_content.endswith("[注意：内容因长度限制被截断，可能不完整]"):
                    itinerary_content += "\n\n[注意：行程内容较长，部分内容可能未完整显示。如需完整行程，请重新生成或减少输入信息量。]"
            
            # 如果语言是英文，翻译行程单
            if is_english:
                logger.info(f"Kimi: 检测到英文模式，开始翻译行程单（原始内容长度: {len(itinerary_content)}）")
                translate_start = time.time()
                original_content = itinerary_content
                try:
                    itinerary_content = await _translate_itinerary_to_english(itinerary_content)
                    translate_duration = time.time() - translate_start
                    
                    # 验证翻译结果
                    chinese_before = sum(1 for char in original_content if '\u4e00' <= char <= '\u9fff')
                    chinese_after = sum(1 for char in itinerary_content if '\u4e00' <= char <= '\u9fff')
                    english_words_after = sum(1 for word in itinerary_content.split() if word.isalpha() and all(ord(c) < 128 for c in word))
                    
                    logger.info(f"Kimi: 翻译完成，耗时: {translate_duration:.2f}秒")
                    logger.info(f"Kimi: 翻译前中文字符: {chinese_before}, 翻译后中文字符: {chinese_after}, 英文单词: {english_words_after}")
                    
                    if chinese_after > 50:
                        logger.warning(f"Kimi: 翻译后仍包含大量中文字符 ({chinese_after} 个)，翻译可能未完全成功，将重试翻译")
                        # 重试翻译
                        itinerary_content = await _translate_itinerary_to_english(original_content)
                        chinese_after_retry = sum(1 for char in itinerary_content if '\u4e00' <= char <= '\u9fff')
                        if chinese_after_retry > 50:
                            logger.error(f"Kimi: 重试翻译后仍包含大量中文字符 ({chinese_after_retry} 个)，翻译失败")
                            raise ValueError(f"Translation failed: still contains {chinese_after_retry} Chinese characters after retry")
                        else:
                            logger.info(f"Kimi: 重试翻译成功，中文字符数: {chinese_after_retry}")
                except Exception as translate_exc:
                    logger.error(f"Kimi: 翻译行程单时发生错误: {translate_exc}", exc_info=True)
                    raise ValueError(f"Failed to translate Kimi itinerary to English: {translate_exc}") from translate_exc
            else:
                logger.info(f"Kimi: 非英文模式，跳过翻译")
            
            return {"success": True, "content": itinerary_content, "model": "kimi", "duration_seconds": model_duration}
        except Exception as exc:
            model_end_time = time.time()
            model_duration = model_end_time - model_start_time
            logger.warning("Kimi generation failed: %s", exc, exc_info=True)
            return {"success": False, "error": str(exc), "model": "kimi", "duration_seconds": model_duration}

    try:
        # 并行调用两个模型生成行程单（确保只调用一次）
        logger.info("开始并行调用 DeepSeek 和 Kimi 生成行程单...")
        deepseek_result, kimi_result = await asyncio.gather(
            generate_with_deepseek(),
            generate_with_kimi(),
            return_exceptions=True
        )
        
        # 处理异常情况
        if isinstance(deepseek_result, Exception):
            deepseek_result = {"success": False, "error": str(deepseek_result), "model": "deepseek"}
        if isinstance(kimi_result, Exception):
            kimi_result = {"success": False, "error": str(kimi_result), "model": "kimi"}
        
        # 收集成功生成的行程单（使用字典去重，确保每个模型只出现一次）
        itineraries = []
        seen_models = set()
        
        for result in [deepseek_result, kimi_result]:
            model_name = result.get("model", "unknown")
            if result.get("success") and model_name not in seen_models:
                itineraries.append(result)
                seen_models.add(model_name)
                logger.info(f"{model_name} 行程单生成成功")
            elif not result.get("success"):
                logger.warning(f"{model_name} 行程单生成失败: {result.get('error', 'Unknown error')}")
        
        # 如果两个都失败了，使用 fallback
        if not itineraries:
            logger.error("DeepSeek 和 Kimi 都生成失败，使用 fallback")
            fallback = _fallback_itinerary(state, detail_hint, language)
            end_time = time.time()
            duration_seconds = end_time - start_time
            new_history = list(state.conversation_history)
            new_history.append({"role": "assistant", "content": fallback})
            return {
                "itinerary": fallback,
                "errors": [*state.errors, "DeepSeek 和 Kimi 都生成失败，已使用基础行程"],
                "conversation_history": new_history,
                "craft_itinerary_duration_seconds": duration_seconds,
            }
        
        # 如果只有一个成功，直接使用它
        if len(itineraries) == 1:
            logger.info(f"只有 {itineraries[0]['model']} 生成成功，直接使用")
            itinerary_content = itineraries[0]["content"]
            end_time = time.time()
            duration_seconds = end_time - start_time
            new_history = list(state.conversation_history)
            new_history.append({"role": "assistant", "content": itinerary_content})
            return {
                "itinerary": itinerary_content,
                "conversation_history": new_history,
                "craft_itinerary_duration_seconds": duration_seconds,
                "generated_itineraries": itineraries,  # 保存生成的行程单，供后续打分
            }
        
        # 两个都成功，保存两份行程单，让 evaluate_itinerary 节点进行打分和选择
        logger.info("两个模型都生成成功，将在 evaluate_itinerary 节点进行打分和选择")
        
        # 记录结束时间并计算执行时长
        end_time = time.time()
        duration_seconds = end_time - start_time
        
        # 暂时选择第一个行程单作为默认返回（evaluate_itinerary 会重新选择）
        default_itinerary = itineraries[0]
        new_history = list(state.conversation_history)
        new_history.append({"role": "assistant", "content": default_itinerary["content"]})
        
        return {
            "itinerary": default_itinerary["content"],  # 临时返回第一个，evaluate_itinerary 会重新选择
            "conversation_history": new_history,
            "craft_itinerary_duration_seconds": duration_seconds,
            "generated_itineraries": itineraries,  # 保存所有生成的行程单，供 evaluate_itinerary 使用
        }
        
    except Exception as exc:  # pragma: no cover
        logger.error("craft_itinerary 发生未预期的错误: %s", exc, exc_info=True)
        fallback = _fallback_itinerary(state, detail_hint, language)
        # 提供更详细的错误信息
        if "ReadTimeout" in str(exc) or "timeout" in str(exc).lower():
            error_msg = "请求超时，可能是网络延迟或内容过长。已生成基础行程，请稍后重试获取详细版本。"
        elif "402" in str(exc) or "Payment Required" in str(exc):
            error_msg = "API 返回 402 错误（需要付费）。已生成基础行程，请检查 API 配置后重试。"
        else:
            error_msg = str(exc).strip() or exc.__class__.__name__
        warning = f"行程生成失败：{error_msg}"
        logger.warning("craft_itinerary failed: %s", exc, exc_info=True)
        
        # 记录结束时间并计算执行时长
        end_time = time.time()
        duration_seconds = end_time - start_time
        
        # 更新对话历史
        new_history = list(state.conversation_history)
        new_history.append({"role": "assistant", "content": fallback})
        
        return {
            "itinerary": fallback,
            "errors": [*state.errors, warning],
            "conversation_history": new_history,
            "craft_itinerary_duration_seconds": duration_seconds,
        }


async def evaluate_itinerary(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    """对生成的旅行规划进行质量评分。如果有多个行程单，对它们都进行打分并选择最优的。"""
    
    import asyncio
    from datetime import datetime
    from pathlib import Path
    
    # 使用辅助函数获取 context（支持多种 fallback 机制）
    ctx = _get_context_from_runtime(runtime)
    language = ctx.get("preferred_language", "zh")
    
    # 添加详细的调试日志
    logger.info(f"evaluate_itinerary: runtime.context={runtime.context}")
    logger.info(f"evaluate_itinerary: ctx={ctx}")
    logger.info(f"evaluate_itinerary: preferred_language={language}")
    print(f"[DEBUG] evaluate_itinerary: runtime.context={runtime.context}")
    print(f"[DEBUG] evaluate_itinerary: 最终使用的 ctx={ctx}")
    print(f"[DEBUG] evaluate_itinerary: preferred_language={language}")
    
    if state.craft_itinerary_duration_seconds <= 0:
        logger.warning("无法评分：执行时长未记录")
        return {}
    
    # 检查是否有多个生成的行程单需要对比
    if state.generated_itineraries and len(state.generated_itineraries) > 1:
        logger.info(f"检测到 {len(state.generated_itineraries)} 份行程单，开始并行打分和对比...")
        
        # 并行对两份行程单进行打分
        async def evaluate_single_itinerary(itin):
            """对单个行程单进行打分"""
            try:
                # 使用每个模型自己的执行时间，如果没有则使用总时间作为回退
                model_duration = itin.get("duration_seconds")
                if model_duration is None or model_duration <= 0:
                    logger.warning(f"{itin['model']} 未记录单独的执行时间，使用总时间")
                    model_duration = state.craft_itinerary_duration_seconds
                
                eval_result = await evaluate_itinerary_quality(
                    itinerary_text=itin["content"],
                    craft_itinerary_duration_seconds=model_duration,
                    user_request=state.user_request,
                    trip_preferences=state.trip_preferences,
                    language=language,
                )
                return {
                    "itinerary": itin,
                    "evaluation": eval_result,
                }
            except Exception as exc:
                logger.warning(f"对 {itin['model']} 生成的行程单打分失败: %s", exc, exc_info=True)
                return {
                    "itinerary": itin,
                    "evaluation": {"totalScore": 0.0, "总分": 0.0},
                }
        
        # 并行执行所有打分任务
        evaluation_tasks = [evaluate_single_itinerary(itin) for itin in state.generated_itineraries]
        evaluation_results = await asyncio.gather(*evaluation_tasks, return_exceptions=True)
        
        # 处理异常情况
        final_evaluation_results = []
        for i, result in enumerate(evaluation_results):
            if isinstance(result, Exception):
                logger.warning(f"对 {state.generated_itineraries[i]['model']} 生成的行程单打分时发生异常: %s", result, exc_info=True)
                final_evaluation_results.append({
                    "itinerary": state.generated_itineraries[i],
                    "evaluation": {"totalScore": 0.0, "总分": 0.0},
                })
            else:
                final_evaluation_results.append(result)
        
        evaluation_results = final_evaluation_results
        
            # 在命令行输出两份行程单的详细分数
        print("\n" + "=" * 80)
        print("行程单评分结果")
        print("=" * 80)
        for i, result in enumerate(evaluation_results):
            model_name = result["itinerary"]["model"].upper()
            evaluation = result["evaluation"]
            total_score = _get_evaluation_score(evaluation, "total")
            max_score = _get_evaluation_score(evaluation, "max")
            
            print(f"\n【{model_name} 行程单评分】")
            print(f"总分: {total_score:.2f} / {max_score:.2f}")
            
            # 输出各要点得分
            details = _get_evaluation_details(evaluation)
            if details:
                for key, detail in details.items():
                    score = _get_detail_score(detail, "score")
                    max_item_score = _get_detail_score(detail, "max")
                    print(f"  {key}: {score:.2f} / {max_item_score:.2f}")
            
            # 输出各要点得分（如果有，兼容中英文键名）
            section_scores = evaluation.get("各要点得分") or evaluation.get("sectionScores")
            if section_scores:
                print("\n各要点得分详情:")
                for key, score_data in section_scores.items():
                    if isinstance(score_data, dict):
                        total = _get_evaluation_score(score_data, "total")
                        print(f"  {key}: {total:.2f}")
                    else:
                        print(f"  {key}: {float(score_data):.2f}")
        
        # 选择得分更高的行程单
        best_result = max(
            evaluation_results,
            key=lambda x: _get_evaluation_score(x["evaluation"], "total")
        )
        
        best_itinerary = best_result["itinerary"]
        best_evaluation = best_result["evaluation"]
        
        print(f"\n【最终选择】")
        print(f"选择模型: {best_itinerary['model'].upper()}")
        best_total = _get_evaluation_score(best_evaluation, "total")
        best_max = _get_evaluation_score(best_evaluation, "max")
        print(f"得分: {best_total:.2f} / {best_max:.2f}")
        print("=" * 80 + "\n")
        
        deepseek_score = _get_evaluation_score(evaluation_results[0]['evaluation'], "total") if len(evaluation_results) > 0 else 0.0
        kimi_score = _get_evaluation_score(evaluation_results[1]['evaluation'], "total") if len(evaluation_results) > 1 else 0.0
        best_score = _get_evaluation_score(best_evaluation, "total")
        logger.info(
            f"打分完成，DeepSeek 得分: {deepseek_score}, "
            f"Kimi 得分: {kimi_score}, "
            f"选择: {best_itinerary['model']} (得分: {best_score})"
        )
        
        # 保存两份行程单和评分细则到本地文件（已停用）
        """
        try:
            # 创建保存目录
            save_dir = Path("itinerary_comparisons")
            save_dir.mkdir(exist_ok=True)
            
            # 生成文件名（使用时间戳）
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"itinerary_comparison_{timestamp}.json"
            filepath = save_dir / filename
            
            # 准备保存的数据
            save_data = {
                "生成时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "用户请求": state.user_request,
                "行程偏好": state.trip_preferences,
                "生成时长（秒）": state.craft_itinerary_duration_seconds,
                "行程单对比": []
            }
            
            # 添加每份行程单的详细信息（使用集合去重，确保每个模型只保存一次）
            seen_models_in_save = set()
            for result in evaluation_results:
                model_name = result["itinerary"]["model"]
                if model_name in seen_models_in_save:
                    logger.warning(f"检测到重复的 {model_name} 行程单，已跳过")
                    continue
                
                itinerary_content = result["itinerary"]["content"]
                evaluation = result["evaluation"]
                
                save_data["行程单对比"].append({
                    "模型": model_name,
                    "行程单内容": itinerary_content,
                    "评分结果": evaluation,
                    "总分": _get_evaluation_score(evaluation, "total"),
                    "满分": _get_evaluation_score(evaluation, "max"),
                })
                seen_models_in_save.add(model_name)
            
            # 添加最终选择信息
            save_data["最终选择"] = {
                "模型": best_itinerary["model"],
                "得分": _get_evaluation_score(best_evaluation, "total"),
            }
            
            # 保存为 JSON 文件
            with open(filepath, "w", encoding="utf-8") as f:
                json.dump(save_data, f, ensure_ascii=False, indent=2)
            
            print(f"✓ 行程单对比结果已保存到: {filepath.absolute()}")
            logger.info(f"行程单对比结果已保存到: {filepath.absolute()}")
            
            # 同时保存为可读的文本文件
            text_filename = f"itinerary_comparison_{timestamp}.txt"
            text_filepath = save_dir / text_filename
            
            with open(text_filepath, "w", encoding="utf-8") as f:
                f.write("=" * 80 + "\n")
                f.write("行程单对比报告\n")
                f.write("=" * 80 + "\n\n")
                f.write(f"生成时间: {save_data['生成时间']}\n")
                f.write(f"用户请求: {save_data['用户请求']}\n")
                f.write(f"生成时长: {save_data['生成时长（秒）']:.2f} 秒\n\n")
                
                for i, comparison in enumerate(save_data["行程单对比"], 1):
                    f.write("\n" + "-" * 80 + "\n")
                    f.write(f"【行程单 {i}】{comparison['模型'].upper()}\n")
                    f.write("-" * 80 + "\n")
                    f.write(f"总分: {comparison['总分']:.2f} / {comparison['满分']:.2f}\n\n")
                    
                    # 写入评分详情（兼容中英文键名）
                    evaluation_result = comparison["评分结果"]
                    details = _get_evaluation_details(evaluation_result)
                    if details:
                        f.write("评分详情:\n")
                        for key, detail in details.items():
                            score = _get_detail_score(detail, "score")
                            max_score = _get_detail_score(detail, "max")
                            f.write(f"  {key}: {score:.2f} / {max_score:.2f}\n")
                            sub_criteria = _get_sub_criteria(detail)
                            if sub_criteria:
                                for sub_key, sub_score in sub_criteria.items():
                                    f.write(f"    - {sub_key}: {sub_score:.2f}\n")
                        f.write("\n")
                    
                    # 写入行程单内容
                    f.write("行程单内容:\n")
                    f.write("-" * 80 + "\n")
                    f.write(comparison["行程单内容"])
                    f.write("\n" + "-" * 80 + "\n\n")
                
                f.write("\n" + "=" * 80 + "\n")
                f.write(f"最终选择: {save_data['最终选择']['模型'].upper()}\n")
                f.write(f"得分: {save_data['最终选择']['得分']:.2f}\n")
                f.write("=" * 80 + "\n")
            
            print(f"✓ 行程单对比文本报告已保存到: {text_filepath.absolute()}")
            logger.info(f"行程单对比文本报告已保存到: {text_filepath.absolute()}")
            
        except Exception as save_exc:
            logger.warning(f"保存行程单对比结果时出错: {save_exc}", exc_info=True)
            print(f"⚠ 保存行程单对比结果时出错: {save_exc}")
        """
        
        # 更新行程单为得分更高的那个
        return {
            "itinerary": best_itinerary["content"],
            "evaluation": best_evaluation,
        }
    
    # 只有一个行程单或没有多个行程单的情况，直接对当前行程单打分
    if not state.itinerary:
        logger.warning("无法评分：行程内容为空")
        return {}
    
    try:
        # 如果只有一个生成的行程单，使用该模型自己的时间
        duration_to_use = state.craft_itinerary_duration_seconds
        if state.generated_itineraries and len(state.generated_itineraries) == 1:
            model_duration = state.generated_itineraries[0].get("duration_seconds")
            if model_duration is not None and model_duration > 0:
                duration_to_use = model_duration
                logger.info(f"使用 {state.generated_itineraries[0]['model']} 模型的单独执行时间: {duration_to_use:.2f}秒")
        
        evaluation_result = await evaluate_itinerary_quality(
            itinerary_text=state.itinerary,
            craft_itinerary_duration_seconds=duration_to_use,
            user_request=state.user_request,
            trip_preferences=state.trip_preferences,
            language=language,
        )
        
        total_score = _get_evaluation_score(evaluation_result, "total")
        logger.info(f"行程质量评分完成，总分：{total_score}/100")
        
        return {
            "evaluation": evaluation_result,
        }
    except Exception as exc:
        logger.warning(f"行程评分失败：{exc}", exc_info=True)
        return {
            "errors": [*state.errors, f"行程评分失败：{str(exc)}"],
        }


def should_requery(state: State) -> str:
    """判断是否需要重新查询工具。"""
    if state.followup_response:
        return "end"  # 有简单回复，直接结束
    if state.needs_requery:
        return "requery"  # 需要重新查询
    return "followup"  # 简单询问，直接回复


graph = (
    StateGraph(State, context_schema=Context)
    .add_node("route_conversation", route_conversation)
    .add_node("parse_trip_request", parse_trip_request)
    .add_node("query_train_tickets", query_train_tickets)
    .add_node("fetch_city_recommendations", fetch_city_recommendations)
    .add_node("plan_routes", plan_routes)
    .add_node("query_weather", query_weather)
    .add_node("craft_itinerary", craft_itinerary)
    .add_node("evaluate_itinerary", evaluate_itinerary)
    .add_node("handle_followup", handle_followup)
    # 入口：先路由判断
    .add_edge("__start__", "route_conversation")
    # 路由后判断
    .add_conditional_edges(
        "route_conversation",
        should_requery,
        {
            "requery": "parse_trip_request",  # 需要重新查询，走正常流程
            "followup": "handle_followup",  # 简单询问，直接回复
            "end": "__end__",  # 超过轮次限制，结束
        },
    )
    # 正常查询流程
    .add_edge("parse_trip_request", "query_train_tickets")
    .add_edge("query_train_tickets", "fetch_city_recommendations")
    .add_edge("fetch_city_recommendations", "plan_routes")
    .add_edge("plan_routes", "query_weather")
    .add_edge("query_weather", "craft_itinerary")
    .add_edge("craft_itinerary", "evaluate_itinerary")
    .add_edge("evaluate_itinerary", "__end__")
    # 简单回复流程
    .add_edge("handle_followup", "__end__")
    .compile(name="Travel Planner Agent")
)
