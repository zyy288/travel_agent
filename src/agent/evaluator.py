"""旅行规划质量评分模块，使用Qwen模型进行评分。"""

import json
import logging
import os
import re
from typing import Dict, Any, List

from openai import OpenAI


# 初始化Qwen客户端
qwen_client = OpenAI(
    api_key=os.getenv("DASHSCOPE_API_KEY"),
    base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
)


# 字段名映射（中文 -> 英文）
FIELD_NAME_MAPPING = {
    "zh": {
        "1.1": ["景点场馆信息准确度", "交通政策准确度", "季节性活动适配度"],
        "1.2": ["天气预报与穿衣建议", "具体交通信息", "城市体验推荐", "路线规划逻辑", "预算分配合理性"],
        "1.3": ["时间线清晰度", "叙述框架合理性", "语句可读性"],
        "1.4": ["覆盖完整性", "成本分配合理性", "超支风险预警"],
        "2.1": ["饮食习惯响应", "必去景点响应", "旅行风格响应", "酒店需求响应"],
        "2.2": ["方案充足性", "风险规避有效性"],
        "2.3": ["基础属性信息完整率", "景点背景介绍", "景点游览时长"],
        "2.4": ["用词日常性", "辅助排版流畅度", "信息密度适配性"],
    },
    "en": {
        "1.1": ["Attraction/Venue Information Accuracy", "Transportation Policy Accuracy", "Seasonal Activity Appropriateness"],
        "1.2": ["Weather Forecast and Clothing Suggestions", "Specific Transportation Information", "City Experience Recommendations", "Route Planning Logic", "Budget Allocation Rationality"],
        "1.3": ["Timeline Clarity", "Narrative Structure Rationality", "Sentence Readability"],
        "1.4": ["Coverage Completeness", "Cost Allocation Rationality", "Overspending Risk Warning"],
        "2.1": ["Dietary Preference Response", "Must-Visit Attractions Response", "Travel Style Response", "Hotel Requirements Response"],
        "2.2": ["Option Sufficiency", "Risk Avoidance Effectiveness"],
        "2.3": ["Basic Attribute Information Completeness", "Attraction Background Introduction", "Attraction Visit Duration"],
        "2.4": ["Vocabulary Commonality", "Formatting Fluency", "Information Density Appropriateness"],
    }
}


def _is_positive_result(value: Any, is_english: bool) -> bool:
    """判断评分结果是否为肯定（满足要求）"""
    if is_english:
        return value == "yes" or value == "Yes" or value == "YES"
    else:
        return value == "有"


def _is_negative_result_dict(value: Any, is_english: bool) -> bool:
    """判断是否为否定结果字典"""
    if not isinstance(value, dict):
        return False
    result_value = value.get("result", "")
    if is_english:
        return result_value == "no" or result_value == "No" or result_value == "NO"
    else:
        return result_value == "无"


def _get_default_negative_value(is_english: bool) -> str:
    """获取默认的否定值"""
    return "no" if is_english else "无"


async def detect_itinerary_language(itinerary_text: str) -> str:
    """
    检测行程单的语言（中文或英文）。
    
    使用大模型来判断文本的主要语言，确保评测时使用正确的语言。
    
    Args:
        itinerary_text: 行程单文本
    
    Returns:
        语言代码，"zh"为中文，"en"为英文
    """
    logger = logging.getLogger(__name__)
    
    # 先使用简单的统计方法进行初步判断
    chinese_chars = sum(1 for char in itinerary_text if '\u4e00' <= char <= '\u9fff')
    total_chars = len([c for c in itinerary_text if c.isalnum() or c.isspace()])
    english_words = sum(1 for word in itinerary_text.split() if word.isalpha() and all(ord(c) < 128 for c in word))
    
    # 定义中文和英文关键词
    chinese_keywords = ["行程", "概览", "上午", "下午", "晚上", "景点", "酒店", "预算", "出发", "到达", "交通", "餐饮"]
    english_keywords = ["itinerary", "overview", "morning", "afternoon", "evening", "attraction", "hotel", "budget", "departure", "arrival", "transportation", "dining"]
    
    found_chinese_keywords = sum(1 for kw in chinese_keywords if kw in itinerary_text)
    found_english_keywords = sum(1 for kw in english_keywords if kw.lower() in itinerary_text.lower())
    
    # 统计方法判断
    chinese_ratio = chinese_chars / max(total_chars, 1) if total_chars > 0 else 0
    
    # 如果中文字符占比很高或找到很多中文关键词，初步判断为中文
    # 条件：中文字符超过100个 或（中文字符超过50个且中文关键词超过3个）
    if chinese_chars > 100 or (chinese_chars > 50 and found_chinese_keywords > 3):
        logger.info(f"语言检测（统计方法）: 检测到中文字符{chinese_chars}个（占比{chinese_ratio:.2%}），中文关键词{found_chinese_keywords}个，初步判断为中文")
        return "zh"
    
    # 如果英文单词很多且找到很多英文关键词，初步判断为英文
    # 条件：英文单词超过100个 或（英文单词超过50个且英文关键词超过5个）
    if english_words > 100 or (english_words > 50 and found_english_keywords > 5):
        logger.info(f"语言检测（统计方法）: 检测到英文单词{english_words}个，英文关键词{found_english_keywords}个，初步判断为英文")
        return "en"
    
    # 如果统计方法无法明确判断，使用大模型进行判断
    try:
        # 截取前2000个字符用于语言检测（避免提示词过长）
        sample_text = itinerary_text[:2000]
        
        detection_prompt = f"""Please determine the primary language of the following travel itinerary text.

Text sample:
{sample_text}

Please respond with ONLY one word: "zh" if the text is primarily in Chinese, or "en" if the text is primarily in English.
Your response must be exactly one of: zh, en"""

        completion = qwen_client.chat.completions.create(
            model="qwen-plus",
            messages=[
                {
                    "role": "system",
                    "content": "You are a language detection expert. Determine the primary language of the given text and respond with only 'zh' for Chinese or 'en' for English."
                },
                {"role": "user", "content": detection_prompt},
            ],
            temperature=0.1,
        )
        
        detected_lang = completion.choices[0].message.content.strip().lower()
        
        # 验证返回结果
        if detected_lang in ["zh", "en"]:
            logger.info(f"语言检测（模型方法）: 检测到语言为 {detected_lang}（中文）" if detected_lang == "zh" else f"语言检测（模型方法）: 检测到语言为 {detected_lang}（英文）")
            return detected_lang
        else:
            # 如果模型返回的不是预期值，使用统计方法的结果
            logger.warning(f"语言检测（模型方法）: 模型返回了意外的值 '{detected_lang}'，使用统计方法的结果")
            # 根据统计结果返回
            if chinese_chars > english_words:
                return "zh"
            else:
                return "en"
    
    except Exception as e:
        logger.warning(f"语言检测（模型方法）失败: {e}，使用统计方法的结果")
        # 模型检测失败时，使用统计方法的结果
        if chinese_chars > english_words:
            return "zh"
        else:
            return "en"


def extract_user_requirements(user_request: str, trip_preferences: Dict[str, Any] | None = None) -> Dict[str, Any]:
    """
    从用户请求和行程偏好中提取用户需求，用于评分验证。
    
    Args:
        user_request: 用户原始请求文本
        trip_preferences: 结构化的行程偏好
    
    Returns:
        包含提取的用户需求的字典
    """
    requirements = {
        "饮食偏好": [],
        "必去景点": [],
        "旅行风格": [],
        "酒店需求": "",
    }
    
    # 从trip_preferences中提取
    if trip_preferences:
        # 饮食偏好
        food_prefs = trip_preferences.get("food_preferences", "")
        if food_prefs:
            requirements["饮食偏好"].append(food_prefs)
        
        # 必去景点
        must_visit = trip_preferences.get("must_visit", [])
        if must_visit:
            requirements["必去景点"] = must_visit if isinstance(must_visit, list) else [must_visit]
        
        # 旅行风格（从interests中提取）
        interests = trip_preferences.get("interests", [])
        if interests:
            requirements["旅行风格"] = interests if isinstance(interests, list) else [interests]
        
        # 酒店需求
        hotel_prefs = trip_preferences.get("hotel_preferences", "")
        if hotel_prefs:
            requirements["酒店需求"] = hotel_prefs
    
    # 从用户原始请求中提取（如果preferences中没有）
    user_request_lower = user_request.lower()
    
    # 提取饮食偏好关键词
    food_keywords = ["素食", "不吃", "忌口", "过敏", "清真", "不吃辣", "不吃海鲜", "不吃肉"]
    if any(kw in user_request_lower for kw in food_keywords):
        # 尝试提取相关句子
        sentences = user_request.split("。")
        for sentence in sentences:
            if any(kw in sentence.lower() for kw in food_keywords):
                if sentence not in requirements["饮食偏好"]:
                    requirements["饮食偏好"].append(sentence.strip())
    
    # 提取必去景点关键词
    must_visit_keywords = ["必须", "必去", "一定要", "一定要去", "必须去"]
    if any(kw in user_request_lower for kw in must_visit_keywords):
        # 尝试提取景点名称（简单规则）
        # 查找"必须去XX"或"必去XX"等模式
        patterns = [
            r"(?:必须|必去|一定要)(?:去|到)?([^，。\n]+)",
            r"一定要去([^，。\n]+)",
        ]
        for pattern in patterns:
            matches = re.findall(pattern, user_request)
            for match in matches:
                if match.strip() and match.strip() not in requirements["必去景点"]:
                    requirements["必去景点"].append(match.strip())
    
    # 提取旅行风格关键词
    style_keywords = ["文化", "自然", "亲子", "美食", "购物", "历史", "艺术", "休闲", "探险"]
    for keyword in style_keywords:
        if keyword in user_request_lower and keyword not in requirements["旅行风格"]:
            requirements["旅行风格"].append(keyword)
    
    # 提取酒店需求关键词
    hotel_keywords = ["酒店", "住宿", "民宿", "宾馆", "星级", "价格", "位置"]
    if any(kw in user_request_lower for kw in hotel_keywords):
        sentences = user_request.split("。")
        for sentence in sentences:
            if any(kw in sentence.lower() for kw in hotel_keywords):
                if not requirements["酒店需求"]:
                    requirements["酒店需求"] = sentence.strip()
                break
    
    return requirements


async def evaluate_itinerary_quality(
    itinerary_text: str,
    craft_itinerary_duration_seconds: float,
    user_request: str = "",
    trip_preferences: Dict[str, Any] | None = None,
    language: str = "zh",
) -> Dict[str, Any]:
    """
    对旅行规划进行质量评分。
    
    Args:
        itinerary_text: 旅行规划文本
        craft_itinerary_duration_seconds: craft_itinerary的执行时长（秒）（已弃用，保留用于向后兼容）
        user_request: 用户原始请求文本（用于验证个性化需求）
        trip_preferences: 结构化的行程偏好（用于验证个性化需求）
        language: 语言代码，"zh"为中文，"en"为英文（将根据实际行程单内容自动检测并可能覆盖此参数）
    
    Returns:
        包含详细评分结果的字典
    """
    logger = logging.getLogger(__name__)
    
    # 首先检测行程单的实际语言
    detected_language = await detect_itinerary_language(itinerary_text)
    logger.info(f"语言检测结果: 检测到的语言={detected_language}, 传入的language参数={language}")
    
    # 如果检测到的语言与传入的参数不一致，使用检测到的语言
    if detected_language != language.lower():
        logger.warning(f"语言不匹配: 检测到的语言({detected_language})与传入的参数({language})不一致，将使用检测到的语言({detected_language})进行评测")
        language = detected_language
    
    # 提取用户需求
    user_requirements = extract_user_requirements(user_request, trip_preferences)
    
    # 根据语言选择提示词
    is_english = language.lower().startswith("en")
    
    # 如果是英文评测，将用户需求的键名转换为英文
    if is_english:
        user_requirements = {
            "Dietary Preferences": user_requirements.get("饮食偏好", []),
            "Must-Visit Attractions": user_requirements.get("必去景点", []),
            "Travel Style": user_requirements.get("旅行风格", []),
            "Hotel Requirements": user_requirements.get("酒店需求", ""),
        }
    
    if is_english:
        # 英文版本的评分提示词
        evaluation_prompt = f"""You are a professional travel itinerary quality assessment expert. Please evaluate the following travel itinerary.

## Evaluation Criteria

### 1.1 Information Accuracy and Timeliness (Total: 14 points, 3 sub-criteria, 4.667 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 4.667 points, "no" gives 0 points:

- **Attraction/Venue Information Accuracy** (4.667 points): Whether opening hours, ticket prices, discount policies (student/senior tickets), reservation requirements, and capacity restrictions are consistent with official announcements.
- **Transportation Policy Accuracy** (4.667 points): Whether train/flight numbers, departure times, change/refund rules are consistent with 12306/airline official websites; whether local bus/subway routes, fares, and operating hours are accurate.
- **Seasonal Activity Appropriateness** (4.667 points): Whether local seasonal activities are matched (e.g., cherry blossom season/autumn foliage/music festivals), avoiding recommendations of "out-of-season activities" (e.g., recommending cherry blossoms in November).

### 1.2 Practical Information Completeness (Total: 18 points, 5 sub-criteria, 3.6 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 3.6 points, "no" gives 0 points:

- **Weather Forecast and Clothing Suggestions** (3.6 points): Does the itinerary include destination weather forecast (e.g., weather conditions, temperature range, wind) and provide appropriate clothing suggestions based on weather (e.g., "bring a jacket", "bring an umbrella"). The workflow can obtain real-time weather information, which is an important indicator for evaluating itinerary practicality.
- **Specific Transportation Information** (3.6 points): Does it include specific train/flight information (e.g., train numbers like G/D class), fare estimates, 12306 booking reminders or official booking channel reminders. Points are not given if only saying "take a high-speed train" without specific information.
- **City Experience Recommendations** (3.6 points): Does it include city experience recommendation information provided by the workflow (e.g., specialty food districts, hidden gems, local cultural experiences), which can improve itinerary quality from professional data sources.
- **Route Planning Logic** (3.6 points): Does the itinerary have clear route planning logic (e.g., by geographical distribution, distance, transportation convenience), rather than randomly listing attractions.
- **Budget Allocation Rationality** (3.6 points): Is the budget allocation detailed and reasonable (e.g., specific budget tables or itemized budgets), and do the budgets align with actual market prices.

### 1.3 Narrative Fluency (Total: 14 points, 3 sub-criteria, 4.667 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 4.667 points, "no" gives 0 points:

- **Timeline Clarity** (4.667 points): Whether the itinerary is arranged in a clear chronological order (e.g., "Day 1 Morning→Noon→Afternoon→Evening" or "Week 1 City A→Week 2 City B"), with no timeline reversals or overlaps (e.g., "Morning visit to Attraction A, afternoon visit to Attraction B, noon return to Attraction A for lunch").
- **Narrative Structure Rationality** (4.667 points): Whether paragraph/module divisions follow "general-to-specific" or "specific-to-general" logic, e.g., "Day 3 Core Itinerary: Ancient Town In-depth Tour→Morning: Stroll old streets + Taste local snacks; Afternoon: Boat tour + Visit ancient bridge; Evening: Stay at ancient town inn", with hierarchical structure coverage ≥100%.
- **Sentence Readability** (4.667 points): Avoid overly long, unpunctuated complex sentences (e.g., "In the morning we will go to the XX attraction with a hundred years of history not far from the hotel then have lunch at the nearby XX restaurant in the afternoon go for a walk in XX park in the evening go shopping at XX night market"). Sentences over 50 words are considered long sentences, long sentence ratio ≤10%.

### 1.4 Budget Control (Total: 14 points, 3 sub-criteria, 4.667 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 4.667 points, "no" gives 0 points:

- **Coverage Completeness** (4.667 points): Whether the budget covers all trip costs, including: flights/trains, accommodation, tickets, car rental, and contingency funds.
- **Cost Allocation Rationality** (4.667 points): No imbalance where "a single cost item exceeds 50% of the total".
- **Overspending Risk Warning** (4.667 points): Whether control suggestions are given for items prone to overspending (e.g., shopping, dining) (e.g., "Daily dining budget not exceeding XX, recommend local food streets, 20-30 per person").

### 2.1 Personalization Demand Fulfillment (Total: 10 points, 4 sub-criteria, 2.5 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 2.5 points, "no" gives 0 points:

- **Dietary Preference Response** (2.5 points): If the user has input dietary preferences, check whether the itinerary reflects those preferences. Please refer to the "Dietary Preferences" field in the "User Requirements" section above for judgment.
- **Must-Visit Attractions Response** (2.5 points): Whether the itinerary includes must-visit attractions. Please refer to the "Must-Visit Attractions" field in the "User Requirements" section above for judgment.
- **Travel Style Response** (2.5 points): Whether the itinerary reflects the travel style the user is interested in (key field monitoring). Please refer to the "Travel Style" field in the "User Requirements" section above for judgment.
- **Hotel Requirements Response** (2.5 points): If the user has input hotel requirements, check whether the hotel recommendations and budget calculations reflect whether those requirements are met. Please refer to the "Hotel Requirements" field in the "User Requirements" section above for judgment.

### 2.2 Alternative Options (Total: 10 points, 2 sub-criteria, 5 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 5 points, "no" gives 0 points:

- **Option Sufficiency** (5 points): Propose at least 2 or more alternative suggestions.
- **Risk Avoidance Effectiveness** (5 points): Whether alternative options are designed for the **core risk points** of the main plan. For example, if the main plan is affected by weather (outdoor rafting), the alternative should be "indoor activities unaffected by weather (hot springs/museums)".

### 2.3 Attraction Details (Total: 10 points, 3 sub-criteria, 3.333 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 3.333 points, "no" gives 0 points:

- **Basic Attribute Information Completeness** (3.333 points): Must include core information items: **Attraction name, official rating (e.g., 5A/4A), opening hours (including low/high season differences, closed days), ticket prices**.
- **Attraction Background Introduction** (3.333 points): Whether the attraction's background introduction is included.
- **Attraction Visit Duration** (3.333 points): Whether the expected visit duration for the attraction is provided.

### 2.4 Narrative Structure Optimization (Total: 10 points, 3 sub-criteria, 3.333 points each)

Please determine whether each sub-criterion is met. For each sub-criterion, judge "yes" or "no". "Yes" gives 3.333 points, "no" gives 0 points:

- **Vocabulary Commonality** (3.333 points): Use vocabulary appropriate to travel contexts, avoiding obscure words or excessive technical terminology (e.g., don't use "cultural tourism complex" instead of "visitor center + commercial street"). Common vocabulary ratio ≥95%.
- **Formatting Fluency** (3.333 points): Whether key information (e.g., time, location, transportation methods) is bolded for emphasis, making it easy for readers to quickly locate. Key information bold rate ≥80%.
- **Information Density Appropriateness** (3.333 points): Avoid "information overload" or "information fragmentation". Each paragraph should be controlled to **3-5 lines**, core itinerary paragraphs should not exceed 5 lines, auxiliary tips paragraphs should not exceed 3 lines.

## User Requirements Information

{json.dumps(user_requirements, ensure_ascii=False, indent=2) if user_requirements else "No specific personalization requirements"}

## Travel Itinerary Content

{itinerary_text}

## Evaluation Requirements

Please strictly return evaluation results in the following JSON format:

For each sub-criterion:
- If the requirement is met ("yes"), return "yes"
- If the requirement is not met ("no"), return an object containing:
  - "result": "no"
  - "reason": Reason for 0 points (briefly explain why it does not meet the requirement)
  - "evidence": Quoted original text fragments from the itinerary (to support the reason, can be multiple, in array format)

Example format:
{{
    "1.1": {{
        "Attraction/Venue Information Accuracy": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment 1", "text fragment 2"]}},
        "Transportation Policy Accuracy": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Seasonal Activity Appropriateness": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }},
    "1.2": {{
        "Weather Forecast and Clothing Suggestions": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Specific Transportation Information": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "City Experience Recommendations": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Route Planning Logic": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Budget Allocation Rationality": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }},
    "1.3": {{
        "Timeline Clarity": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Narrative Structure Rationality": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Sentence Readability": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }},
    "1.4": {{
        "Coverage Completeness": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Cost Allocation Rationality": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Overspending Risk Warning": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }},
    "2.1": {{
        "Dietary Preference Response": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Must-Visit Attractions Response": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Travel Style Response": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Hotel Requirements Response": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }},
    "2.2": {{
        "Option Sufficiency": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Risk Avoidance Effectiveness": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }},
    "2.3": {{
        "Basic Attribute Information Completeness": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Attraction Background Introduction": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Attraction Visit Duration": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }},
    "2.4": {{
        "Vocabulary Commonality": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Formatting Fluency": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Information Density Appropriateness": "yes" or {{"result": "no", "reason": "reason", "evidence": ["text fragment"]}},
        "Total Score": 0.0
    }}
}}

Notes:
1. If a sub-criterion meets the requirement, directly return "yes"
2. If a sub-criterion does not meet the requirement, must return an object containing result, reason, and evidence
3. The evidence field must be actual quoted text fragments from the itinerary to support the reason
4. Calculate the Total Score field based on the number of "yes":
   - 1.1, 1.3, 1.4: Each "yes" gets 4.444 points
   - 2.1, 2.4: Each "yes" gets 3.75 points
   - 2.2, 2.3: Each "yes" gets 5 points
5. Please ensure the return is valid JSON format
"""
    else:
        # 中文版本的评分提示词
        evaluation_prompt = f"""你是一名专业的旅行规划质量评估专家。请对以下旅行规划进行评分。

## 评分要点

### 1.1 信息准确性、信息时效性（总分14分，3个子要点，每个4.667分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给4.667分，无则0分：

- **景点/场馆信息准确度**（4.667分）：开放时间、门票价格、优惠政策（学生票/老人票）、预约要求、限流规则是否与官方发布一致。
- **交通政策准确度**（4.667分）：航班/高铁车次、发车时间、改签退票规则是否与12306/航空公司官网一致；当地公交/地铁线路、票价、运营时间是否准确。
- **季节性活动适配度**（4.667分）：是否匹配当地时令活动（如樱花季/红叶季/音乐节），避免推荐"非当季活动"（如11月推荐看樱花）。

### 1.2 实用信息完整性（总分18分，5个子要点，每个3.6分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给3.6分，无则0分：

- **天气预报与穿衣建议**（3.6分）：行程是否包含目的地天气预报（如天气状况、气温范围、风力），并根据天气给出相应的穿衣建议（如"需带外套"、"建议带伞"等）。工作流能获取实时天气信息，这是评估行程实用性的重要指标。
- **具体交通信息**（3.6分）：是否包含具体的高铁/航班车次信息（如车次名称如G/D字头）、票价估算、12306购票提醒或官方购票渠道提醒。只说"乘坐高铁"而没有具体信息不得分。
- **城市体验推荐**（3.6分）：是否包含工作流提供的城市体验推荐信息（如特色美食街区、小众景点、当地文化体验等），这些信息来自专业数据源，能提升行程质量。
- **路线规划逻辑**（3.6分）：行程安排是否有清晰的路线规划逻辑（如按区域分布、距离远近、交通便利性），而非随机罗列景点。
- **预算分配合理性**（3.6分）：预算分配是否详细且合理（是否有具体的预算表格或分项预算），各项预算是否与实际市场行情相符。

### 1.3 行文流畅程度（总分14分，3个子要点，每个4.667分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给4.667分，无则0分：

- **时间线清晰度**（4.667分）：行程是否按明确的时间顺序排列（如"Day1 上午→中午→下午→晚上""Week1 城市A→Week2 城市B"），无时间线颠倒或重叠（如"上午游A景点，下午游B景点，中午返回A景点用餐"）。
- **叙述框架合理性**（4.667分）：段落/模块划分是否遵循"总-分"或"分-总"逻辑，如"Day3 核心行程：古镇深度游→上午：逛老街+尝特色小吃；下午：乘船游湖+访古桥；晚上：住古镇民宿"，层级结构覆盖率≥100%。
- **语句可读性**（4.667分）：避免过长、无停顿的复杂句（如"上午我们要去离酒店不远的有着百年历史的XX景点然后在附近的XX餐厅吃午饭下午去XX公园散步晚上去XX夜市逛街"），50字以上为长句，长句占比≤10%。

### 1.4 成本预算控制（总分14分，3个子要点，每个4.667分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给4.667分，无则0分：

- **覆盖完整性**（4.667分）：预算是否覆盖全行程成本，包括：机票/高铁、住宿、门票、租车以及备用金。
- **成本分配合理性**（4.667分）：无"某一项成本占比超过50%"的失衡情况。
- **超支风险预警**（4.667分）：是否有对易超支项目（如购物、餐饮）给出控制建议（如"每日餐饮预算不超过XX元，推荐本地小吃街，人均20-30元"）。

### 2.1 个性化需求实现程度（总分10分，4个子要点，每个2.5分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给2.5分，无则0分：

- **饮食习惯响应**（2.5分）：如用户输入既定的饮食偏好，则在行程规划中检测是否反映了该饮食偏好。请参考上方"用户需求信息"中的"饮食偏好"字段进行判断。
- **必去景点响应**（2.5分）：行程规划中是否包含必去景点。请参考上方"用户需求信息"中的"必去景点"字段进行判断。
- **旅行风格响应**（2.5分）：用户会输入一个感兴趣的旅行风格，行程规划中是否体现了该旅行风格（关键字段监测）。请参考上方"用户需求信息"中的"旅行风格"字段进行判断。
- **酒店需求响应**（2.5分）：假如用户输入酒店需求，则需要在酒店推荐和预算计算两部分反映是否满足酒店的需求。请参考上方"用户需求信息"中的"酒店需求"字段进行判断。

### 2.2 备选方案（总分10分，2个子要点，每个5分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给5分，无则0分：

- **方案充足性**（5分）：提出至少2条以上的预案建议。
- **风险规避有效性**（5分）：备选方案是否针对主方案的**核心风险点**设计，如主方案受天气影响（户外漂流），备选方案应为"不受天气影响的室内项目（温泉/博物馆）"。

### 2.3 景点细节（总分10分，3个子要点，每个3.333分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给3.333分，无则0分：

- **基础属性信息完整率**（3.333分）：必含核心信息项：**景点名称、官方评级（如5A/4A）、开放时间（含淡季/旺季差异、闭馆日）、门票价格**。
- **景点背景介绍**（3.333分）：是否包含景点的背景介绍。
- **景点游览时长**（3.333分）：是否输出该景点的预期浏览时长。

### 2.4 行文结构优化（总分10分，3个子要点，每个3.333分）

请判断以下子要点是否满足，每个子要点只判断"有"或"无"，有则给3.333分，无则0分：

- **用词日常性**（3.333分）：用词贴合旅行场景，避免生僻词或专业术语堆砌（如不用"文旅综合体"代替"游客中心+商业街"），通俗化用词占比≥95%。
- **辅助排版流畅度**（3.333分）：关键信息（如时间、地点、交通方式）是否加粗突出，方便读者快速定位，关键信息加粗率≥80%。
- **信息密度适配性**（3.333分）：避免"信息过载"或"信息碎片化"，每段文字控制在**3-5行**，核心行程段落不超过5行，辅助贴士段落不超过3行。

## 用户需求信息

{json.dumps(user_requirements, ensure_ascii=False, indent=2) if user_requirements else "无明确个性化需求"}

## 旅行规划内容

{itinerary_text}

## 评分要求

请严格按照以下JSON格式返回评分结果：

对于每个子要点：
- 如果满足要求（"有"），则返回 "有"
- 如果不满足要求（"无"），则返回一个对象，包含：
  - "result": "无"
  - "reason": 得分为0的理由（简要说明为什么不符合要求）
  - "evidence": 从行程单中引用的原文片段（用于佐证理由，可以是多段，用数组形式）

示例格式：
{{
    "1.1": {{
        "景点场馆信息准确度": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段1", "原文片段2"]}},
        "交通政策准确度": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "季节性活动适配度": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }},
    "1.2": {{
        "天气预报与穿衣建议": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "具体交通信息": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "城市体验推荐": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "路线规划逻辑": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "预算分配合理性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }},
    "1.3": {{
        "时间线清晰度": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "叙述框架合理性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "语句可读性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }},
    "1.4": {{
        "覆盖完整性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "成本分配合理性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "超支风险预警": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }},
    "2.1": {{
        "饮食习惯响应": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "必去景点响应": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "旅行风格响应": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "酒店需求响应": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }},
    "2.2": {{
        "方案充足性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "风险规避有效性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "替代功能匹配度": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }},
    "2.3": {{
        "基础属性信息完整率": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "景点背景介绍": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "景点游览时长": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }},
    "2.4": {{
        "用词日常性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "辅助排版流畅度": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "信息密度适配性": "有" 或 {{"result": "无", "reason": "理由", "evidence": ["原文片段"]}},
        "总分": 0.0
    }}
}}

注意：
1. 如果子要点满足要求，直接返回 "有"
2. 如果子要点不满足要求，必须返回包含result、reason和evidence的对象
3. evidence字段必须是从行程单中实际引用的原文片段，用于佐证理由
4. 总分字段请根据"有"的数量计算：
   - 1.1、1.3、1.4：每个"有"得4.444分
   - 2.1、2.4：每个"有"得3.75分
   - 2.2、2.3：每个"有"得5分
5. 请确保返回的是有效的JSON格式
"""

    try:
        # 调用Qwen模型进行评分
        completion = qwen_client.chat.completions.create(
            model="qwen-plus",
            messages=[
                {
                    "role": "system",
                    "content": "You are a professional travel itinerary quality assessment expert. Strictly follow the requirements for evaluation and return only JSON format results." if is_english else "你是一名专业的旅行规划质量评估专家，严格按照要求进行评分，只返回JSON格式的结果。",
                },
                {"role": "user", "content": evaluation_prompt},
            ],
            temperature=0.1,  # 使用较低的温度以确保评分的一致性
        )
        
        # 解析返回结果
        response_text = completion.choices[0].message.content.strip()
        
        # 尝试提取JSON（可能包含markdown代码块）
        if "```json" in response_text:
            response_text = response_text.split("```json")[1].split("```")[0].strip()
        elif "```" in response_text:
            response_text = response_text.split("```")[1].split("```")[0].strip()
        
        evaluation_result = json.loads(response_text)
        
        # 计算各要点的总分
        scores = {}
        total_score = 0.0
        
        # 获取当前语言的字段名
        lang_key = "en" if is_english else "zh"
        field_names_1_1 = FIELD_NAME_MAPPING[lang_key]["1.1"]
        default_negative = _get_default_negative_value(is_english)
        
        # 1.1 信息准确性、信息时效性
        section_1_1 = evaluation_result.get("1.1", {})
        score_1_1 = 0.0
        sub_scores_1_1 = {}
        sub_reasons_1_1 = {}
        for key in field_names_1_1:
            value = section_1_1.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_1_1[key] = 4.667
                score_1_1 += 4.667
            else:
                sub_scores_1_1[key] = 0.0
                # 处理新的格式：可能是对象 {"result": "无"/"no", "reason": "...", "evidence": [...]}
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_1_1[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_1_1[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        # 定义键名映射（根据语言选择）
        if is_english:
            key_sub_scores = "subCriteriaScores"
            key_total_score = "totalScore"
            key_section_scores = "sectionScores"
            key_evaluation_details = "evaluationDetails"
            key_score = "score"
            key_max_score = "maxScore"
            key_sub_criteria = "subCriteria"
            key_sub_criteria_reasons = "subCriteriaReasons"
            key_total = "totalScore"
            key_max = "maxScore"
            key_error = "error"
            key_raw_response = "rawResponse"
            
            # 评分详情的标题映射
            section_titles = {
                "1.1": "1.1 Information Accuracy and Timeliness",
                "1.2": "1.2 Practical Information Completeness",
                "1.3": "1.3 Narrative Fluency",
                "1.4": "1.4 Budget Control",
                "2.1": "2.1 Personalization Demand Fulfillment",
                "2.2": "2.2 Alternative Options",
                "2.3": "2.3 Attraction Details",
                "2.4": "2.4 Narrative Structure Optimization",
            }
        else:
            key_sub_scores = "子要点得分"
            key_total_score = "总分"
            key_section_scores = "各要点得分"
            key_evaluation_details = "评分详情"
            key_score = "得分"
            key_max_score = "满分"
            key_sub_criteria = "子要点"
            key_sub_criteria_reasons = "子要点理由"
            key_total = "总分"
            key_max = "满分"
            key_error = "错误"
            key_raw_response = "原始响应"
            
            # 评分详情的标题映射
            section_titles = {
                "1.1": "1.1 信息准确性、信息时效性",
                "1.2": "1.2 实用信息完整性",
                "1.3": "1.3 行文流畅程度",
                "1.4": "1.4 成本预算控制",
                "2.1": "2.1 个性化需求实现程度",
                "2.2": "2.2 备选方案",
                "2.3": "2.3 景点细节",
                "2.4": "2.4 行文结构优化",
            }
        
        scores["1.1"] = {
            key_sub_scores: sub_scores_1_1,
            key_total_score: round(score_1_1, 2),
        }
        total_score += score_1_1
        detail_reasons_1_1 = sub_reasons_1_1
        
        # 1.2 实用信息完整性
        field_names_1_2 = FIELD_NAME_MAPPING[lang_key]["1.2"]
        section_1_2 = evaluation_result.get("1.2", {})
        score_1_2 = 0.0
        sub_scores_1_2 = {}
        sub_reasons_1_2 = {}
        for key in field_names_1_2:
            value = section_1_2.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_1_2[key] = 3.6
                score_1_2 += 3.6
            else:
                sub_scores_1_2[key] = 0.0
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_1_2[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_1_2[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        scores["1.2"] = {
            key_sub_scores: sub_scores_1_2,
            key_total_score: round(score_1_2, 2),
        }
        total_score += score_1_2
        detail_reasons_1_2 = sub_reasons_1_2
        
        # 1.3 行文流畅程度
        field_names_1_3 = FIELD_NAME_MAPPING[lang_key]["1.3"]
        section_1_3 = evaluation_result.get("1.3", {})
        score_1_3 = 0.0
        sub_scores_1_3 = {}
        sub_reasons_1_3 = {}
        for key in field_names_1_3:
            value = section_1_3.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_1_3[key] = 4.667
                score_1_3 += 4.667
            else:
                sub_scores_1_3[key] = 0.0
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_1_3[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_1_3[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        scores["1.3"] = {
            key_sub_scores: sub_scores_1_3,
            key_total_score: round(score_1_3, 2),
        }
        total_score += score_1_3
        detail_reasons_1_3 = sub_reasons_1_3
        
        # 1.4 成本预算控制
        field_names_1_4 = FIELD_NAME_MAPPING[lang_key]["1.4"]
        section_1_4 = evaluation_result.get("1.4", {})
        score_1_4 = 0.0
        sub_scores_1_4 = {}
        sub_reasons_1_4 = {}
        for key in field_names_1_4:
            value = section_1_4.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_1_4[key] = 4.667
                score_1_4 += 4.667
            else:
                sub_scores_1_4[key] = 0.0
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_1_4[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_1_4[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        scores["1.4"] = {
            key_sub_scores: sub_scores_1_4,
            key_total_score: round(score_1_4, 2),
        }
        total_score += score_1_4
        detail_reasons_1_4 = sub_reasons_1_4
        
        # 2.1 个性化需求实现程度
        field_names_2_1 = FIELD_NAME_MAPPING[lang_key]["2.1"]
        section_2_1 = evaluation_result.get("2.1", {})
        score_2_1 = 0.0
        sub_scores_2_1 = {}
        sub_reasons_2_1 = {}
        for key in field_names_2_1:
            value = section_2_1.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_2_1[key] = 2.5
                score_2_1 += 2.5
            else:
                sub_scores_2_1[key] = 0.0
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_2_1[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_2_1[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        scores["2.1"] = {
            key_sub_scores: sub_scores_2_1,
            key_total_score: round(score_2_1, 2),
        }
        total_score += score_2_1
        detail_reasons_2_1 = sub_reasons_2_1
        
        # 2.2 备选方案
        field_names_2_2 = FIELD_NAME_MAPPING[lang_key]["2.2"]
        section_2_2 = evaluation_result.get("2.2", {})
        score_2_2 = 0.0
        sub_scores_2_2 = {}
        sub_reasons_2_2 = {}
        for key in field_names_2_2:
            value = section_2_2.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_2_2[key] = 5.0
                score_2_2 += 5.0
            else:
                sub_scores_2_2[key] = 0.0
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_2_2[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_2_2[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        scores["2.2"] = {
            key_sub_scores: sub_scores_2_2,
            key_total_score: round(score_2_2, 2),
        }
        total_score += score_2_2
        detail_reasons_2_2 = sub_reasons_2_2
        
        # 2.3 景点细节
        field_names_2_3 = FIELD_NAME_MAPPING[lang_key]["2.3"]
        section_2_3 = evaluation_result.get("2.3", {})
        score_2_3 = 0.0
        sub_scores_2_3 = {}
        sub_reasons_2_3 = {}
        for key in field_names_2_3:
            value = section_2_3.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_2_3[key] = 3.333
                score_2_3 += 3.333
            else:
                sub_scores_2_3[key] = 0.0
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_2_3[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_2_3[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        scores["2.3"] = {
            key_sub_scores: sub_scores_2_3,
            key_total_score: round(score_2_3, 2),
        }
        total_score += score_2_3
        detail_reasons_2_3 = sub_reasons_2_3
        
        # 2.4 行文结构优化
        field_names_2_4 = FIELD_NAME_MAPPING[lang_key]["2.4"]
        section_2_4 = evaluation_result.get("2.4", {})
        score_2_4 = 0.0
        sub_scores_2_4 = {}
        sub_reasons_2_4 = {}
        for key in field_names_2_4:
            value = section_2_4.get(key, default_negative)
            if _is_positive_result(value, is_english):
                sub_scores_2_4[key] = 3.333
                score_2_4 += 3.333
            else:
                sub_scores_2_4[key] = 0.0
                if _is_negative_result_dict(value, is_english):
                    sub_reasons_2_4[key] = {
                        "reason": value.get("reason", ""),
                        "evidence": value.get("evidence", [])
                    }
                else:
                    sub_reasons_2_4[key] = {
                        "reason": "Requirement not met" if is_english else "未满足要求",
                        "evidence": []
                    }
        
        scores["2.4"] = {
            key_sub_scores: sub_scores_2_4,
            key_total_score: round(score_2_4, 2),
        }
        total_score += score_2_4
        detail_reasons_2_4 = sub_reasons_2_4
        
        return {
            key_total: round(total_score, 2),
            key_max: 100.0,
            key_section_scores: scores,
            key_evaluation_details: {
                section_titles["1.1"]: {
                    key_score: round(score_1_1, 2),
                    key_max_score: 13.333,
                    key_sub_criteria: sub_scores_1_1,
                    key_sub_criteria_reasons: detail_reasons_1_1,
                },
                section_titles["1.3"]: {
                    key_score: round(score_1_3, 2),
                    key_max_score: 13.333,
                    key_sub_criteria: sub_scores_1_3,
                    key_sub_criteria_reasons: detail_reasons_1_3,
                },
                section_titles["1.4"]: {
                    key_score: round(score_1_4, 2),
                    key_max_score: 13.333,
                    key_sub_criteria: sub_scores_1_4,
                    key_sub_criteria_reasons: detail_reasons_1_4,
                },
                section_titles["2.1"]: {
                    key_score: round(score_2_1, 2),
                    key_max_score: 15.0,
                    key_sub_criteria: sub_scores_2_1,
                    key_sub_criteria_reasons: detail_reasons_2_1,
                },
                section_titles["2.2"]: {
                    key_score: round(score_2_2, 2),
                    key_max_score: 15.0,
                    key_sub_criteria: sub_scores_2_2,
                    key_sub_criteria_reasons: detail_reasons_2_2,
                },
                section_titles["2.3"]: {
                    key_score: round(score_2_3, 2),
                    key_max_score: 15.0,
                    key_sub_criteria: sub_scores_2_3,
                    key_sub_criteria_reasons: detail_reasons_2_3,
                },
                section_titles["2.4"]: {
                    key_score: round(score_2_4, 2),
                    key_max_score: 15.0,
                    key_sub_criteria: sub_scores_2_4,
                    key_sub_criteria_reasons: detail_reasons_2_4,
                },
            },
        }
        
    except json.JSONDecodeError as e:
        is_english = language.lower().startswith("en")
        return {
            "error" if is_english else "错误": f"Failed to parse evaluation result: {str(e)}" if is_english else f"解析评分结果失败：{str(e)}",
            "rawResponse" if is_english else "原始响应": response_text if 'response_text' in locals() else ("None" if is_english else "无"),
        }
    except Exception as e:
        is_english = language.lower().startswith("en")
        return {
            "error" if is_english else "错误": f"Evaluation process error: {str(e)}" if is_english else f"评分过程出错：{str(e)}",
        }

