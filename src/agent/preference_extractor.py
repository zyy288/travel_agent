"""用户偏好提取器 - 使用 LLM 从行程数据中提取结构化偏好"""

import json
import logging
from typing import Any, Dict, Optional

from .llm_client import DeepseekChatClient, DeepseekConfigurationError, KimiChatClient, KimiConfigurationError
from .graph import _get_kimi_client

logger = logging.getLogger(__name__)

# 偏好提取的 Prompt 模板
PREFERENCE_EXTRACTION_PROMPT = """你是一个旅行偏好分析专家。请根据以下用户行程信息，提取用户的旅行偏好。

## 输入信息

### 用户原始需求（重点关注）：
{user_requirements}

### 生成的行程：
{itinerary}

## 任务

请从以上信息中提取结构化的用户偏好，重点关注用户明确提到的偏好。返回JSON格式（不要包含其他内容，只返回JSON）：

```json
{{
    "attractions_preferences": {{
        "types": ["景点类型，如文化、自然、历史、亲子等"],
        "tags": ["兴趣标签，如历史古迹、博物馆、自然风光、美食等"],
        "preferred_time": "游览时长偏好，如半天、一天"
    }},
    "accommodation_preferences": {{
        "stars": "酒店星级偏好",
        "location": "位置偏好，如市中心、景区周边、交通便利",
        "price_range": "价格区间，如500-1000元/晚",
        "brand": "酒店品牌偏好，如全季、如家、希尔顿等（如果用户明确提到）",
        "requirements": "其他住宿要求，如含早餐、有停车场等"
    }},
    "transportation_preferences": {{
        "preferred_mode": "交通方式偏好，如高铁、飞机、自驾",
        "flexibility": "灵活程度，如固定行程、灵活安排"
    }},
    "dining_preferences": {{
        "cuisines": ["菜系偏好，如本帮菜、川菜、粤菜"],
        "food_types": ["食材或菜品偏好，如海鲜、火锅、烧烤、素食等"],
        "price_range": "人均价格，如50-100元、100-200元",
        "style": "用餐风格，如特色小吃、正餐、路边摊"
    }},
    "budget_preferences": {{
        "total_budget": "总预算范围",
        "per_person": "人均预算"
    }},
    "travel_style": "旅行风格，如休闲、紧凑、文化探索、自然观光、亲子游"
}}
```

请确保：
1. 只返回JSON，不要有其他文字说明
2. 优先从"用户原始需求"中提取明确提到的偏好（如全季酒店、海鲜等）
3. 如果用户明确提到了具体的酒店品牌、菜系、食材等，请务必提取并保存
4. 如果某些信息无法从输入中推断，请使用空数组或空字符串""
5. 对于用户明确提到的偏好（如"我要住全季酒店"、"我喜欢吃海鲜"），即使行程中没有体现，也要提取出来"""

# 格式化偏好为 prompt 的函数
def _format_preferences_for_prompt(trip_preferences: Dict[str, Any]) -> str:
    """将用户原始需求格式化为可读文本"""
    lines = []
    if not trip_preferences:
        return "未提供具体需求"

    if trip_preferences.get("destination_city"):
        lines.append(f"目的地: {trip_preferences['destination_city']}")
    if trip_preferences.get("origin_city"):
        lines.append(f"出发地: {trip_preferences['origin_city']}")
    if trip_preferences.get("days"):
        lines.append(f"天数: {trip_preferences['days']}")
    if trip_preferences.get("people"):
        lines.append(f"人数: {trip_preferences['people']}")
    if trip_preferences.get("budget"):
        lines.append(f"预算: {trip_preferences['budget']}")
    if trip_preferences.get("interests"):
        interests = trip_preferences['interests']
        if isinstance(interests, list):
            lines.append(f"兴趣: {', '.join(interests)}")
        else:
            lines.append(f"兴趣: {interests}")
    # 关键：确保酒店和餐饮偏好被正确提取
    if trip_preferences.get("hotel_preferences"):
        lines.append(f"酒店偏好: {trip_preferences['hotel_preferences']}")
    if trip_preferences.get("food_preferences"):
        lines.append(f"餐饮偏好: {trip_preferences['food_preferences']}")
    if trip_preferences.get("must_visit"):
        lines.append(f"必去景点: {trip_preferences['must_visit']}")

    return "\n".join(lines) if lines else "未提供具体需求"


async def extract_preferences(
    trip_preferences: Optional[Dict[str, Any]],
    itinerary: Optional[str],
    use_kimi: bool = True
) -> Optional[Dict[str, Any]]:
    """
    使用 LLM 从行程数据中提取用户偏好

    Args:
        trip_preferences: 用户原始需求
        itinerary: 生成的行程
        use_kimi: 是否优先使用 Kimi

    Returns:
        结构化的偏好字典，提取失败返回 None
    """
    if not itinerary:
        logger.warning("No itinerary provided, skipping preference extraction")
        return None

    # 格式化输入
    user_requirements = _format_preferences_for_prompt(trip_preferences or {})

    # 构建消息
    messages = [
        {
            "role": "system",
            "content": "你是一个专业的旅行偏好分析助手，擅长从行程中分析用户的旅行偏好和习惯。"
        },
        {
            "role": "user",
            "content": PREFERENCE_EXTRACTION_PROMPT.format(
                user_requirements=user_requirements,
                itinerary=itinerary[:3000] if itinerary else ""  # 限制长度避免超出token限制
            )
        }
    ]

    # 尝试使用 Kimi（如果可用且启用）
    if use_kimi:
        kimi_client = _get_kimi_client()
        if kimi_client:
            try:
                logger.info("使用 Kimi 提取用户偏好...")
                response = await kimi_client.generate(
                    messages,
                    temperature=0.3,
                    max_tokens=2048
                )
                return _parse_preferences_response(response.content)
            except Exception as e:
                logger.warning(f"Kimi 偏好提取失败: {e}，尝试使用 Deepseek")

    # 回退到 Deepseek
    try:
        logger.info("使用 Deepseek 提取用户偏好...")
        deepseek_client = DeepseekChatClient(timeout=60.0)
        response = await deepseek_client.generate(
            messages,
            temperature=0.3,
            max_tokens=2048
        )
        return _parse_preferences_response(response.content)
    except DeepseekConfigurationError as e:
        logger.error(f"Deepseek 配置错误: {e}")
        return None
    except Exception as e:
        logger.error(f"偏好提取失败: {e}")
        return None


def _parse_preferences_response(content: str) -> Optional[Dict[str, Any]]:
    """解析 LLM 返回的偏好JSON"""
    try:
        # 尝试提取 JSON 部分
        content = content.strip()

        # 检查是否包含 JSON 代码块
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1].split("```")[0]

        # 解析 JSON
        preferences = json.loads(content.strip())

        # 验证必要字段
        required_fields = [
            "attractions_preferences",
            "accommodation_preferences",
            "transportation_preferences",
            "dining_preferences",
            "budget_preferences",
            "travel_style"
        ]

        for field in required_fields:
            if field not in preferences:
                preferences[field] = {}

        logger.info("用户偏好提取成功")
        return preferences

    except json.JSONDecodeError as e:
        logger.error(f"偏好JSON解析失败: {e}, content: {content[:200]}")
        return None
    except Exception as e:
        logger.error(f"偏好解析失败: {e}")
        return None


def format_preferences_for_prompt(preferences: Optional[Dict[str, Any]]) -> str:
    """
    将保存的偏好格式化为 prompt 的一部分，供生成行程时使用

    Args:
        preferences: 用户偏好字典

    Returns:
        格式化的偏好描述文本
    """
    if not preferences:
        return ""

    lines = ["## 用户历史偏好（仅供参考，可根据当前需求调整）"]

    # 旅行风格
    if preferences.get("travel_style"):
        lines.append(f"- 旅行风格: {preferences['travel_style']}")

    # 景点偏好
    attractions = preferences.get("attractions_preferences", {})
    if attractions.get("types"):
        lines.append(f"- 偏好景点类型: {', '.join(attractions['types'])}")
    if attractions.get("tags"):
        lines.append(f"- 兴趣标签: {', '.join(attractions['tags'])}")

    # 住宿偏好
    accommodation = preferences.get("accommodation_preferences", {})
    if accommodation.get("stars"):
        lines.append(f"- 住宿星级: {accommodation['stars']}")
    if accommodation.get("brand"):
        lines.append(f"- 酒店品牌: {accommodation['brand']}")
    if accommodation.get("location"):
        lines.append(f"- 住宿位置: {accommodation['location']}")
    if accommodation.get("price_range"):
        lines.append(f"- 住宿价格: {accommodation['price_range']}/晚")
    if accommodation.get("requirements"):
        lines.append(f"- 住宿要求: {accommodation['requirements']}")

    # 交通偏好
    transport = preferences.get("transportation_preferences", {})
    if transport.get("preferred_mode"):
        lines.append(f"- 交通方式: {transport['preferred_mode']}")

    # 餐饮偏好
    dining = preferences.get("dining_preferences", {})
    if dining.get("cuisines"):
        lines.append(f"- 菜系偏好: {', '.join(dining['cuisines'])}")
    if dining.get("food_types"):
        lines.append(f"- 饮食偏好: {', '.join(dining['food_types'])}")
    if dining.get("style"):
        lines.append(f"- 用餐风格: {dining['style']}")
    if dining.get("price_range"):
        lines.append(f"- 人均消费: {dining['price_range']}")

    # 预算偏好
    budget = preferences.get("budget_preferences", {})
    if budget.get("total_budget"):
        lines.append(f"- 总预算: {budget['total_budget']}")
    if budget.get("per_person"):
        lines.append(f"- 人均预算: {budget['per_person']}/人")

    return "\n".join(lines)