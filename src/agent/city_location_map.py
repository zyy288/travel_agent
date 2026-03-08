"""城市名称到和风天气 Location ID 的映射表。

本模块内置了一部分常见旅游城市的映射，同时**支持加载自动生成的全国城市映射**：

- 运行 ``python -m agent.update_city_location_map``（在项目根目录）
- 脚本会从和风官方城市列表生成 ``generated_city_location_map.CITY_LOCATION_MAP``
- 本模块会在导入时自动合并该映射，优先使用完整映射

这样可以保证包括“绵阳”在内的所有市级以上城市都能正确匹配到 Location ID。
"""

from __future__ import annotations

from typing import Dict

try:
    # 如果存在自动生成的完整映射，则优先导入
    from agent.generated_city_location_map import CITY_LOCATION_MAP as GENERATED_CITY_LOCATION_MAP
except Exception:  # noqa: BLE001
    GENERATED_CITY_LOCATION_MAP = {}  # type: ignore[assignment]
# 英文城市名到中文城市名的映射
ENGLISH_TO_CHINESE_CITY_MAP = {
    "beijing": "北京",
    "shanghai": "上海",
    "guangzhou": "广州",
    "shenzhen": "深圳",
    "hangzhou": "杭州",
    "chengdu": "成都",
    "chongqing": "重庆",
    "xian": "西安",
    "nanjing": "南京",
    "wuhan": "武汉",
    "tianjin": "天津",
    "suzhou": "苏州",
    "changsha": "长沙",
    "zhengzhou": "郑州",
    "jinan": "济南",
    "qingdao": "青岛",
    "dalian": "大连",
    "xiamen": "厦门",
    "kunming": "昆明",
    "harbin": "哈尔滨",
    "shenyang": "沈阳",
    "changchun": "长春",
    "shijiazhuang": "石家庄",
    "taiyuan": "太原",
    "hohhot": "呼和浩特",
    "huhehaote": "呼和浩特",
    "yinchuan": "银川",
    "xining": "西宁",
    "urumqi": "乌鲁木齐",
    "wulumuqi": "乌鲁木齐",
    "lasa": "拉萨",
    "haikou": "海口",
    "nanning": "南宁",
    "guiyang": "贵阳",
    "nanchang": "南昌",
    "fuzhou": "福州",
    "quanzhou": "泉州",
    "putian": "莆田",
    "sanming": "三明",
    "zhangzhou": "漳州",
    "nanping": "南平",
    "longyan": "龙岩",
    "ningde": "宁德",
    "hefei": "合肥",
    "ningbo": "宁波",
    "wuxi": "无锡",
    "foshan": "佛山",
    "dongguan": "东莞",
    "zhongshan": "中山",
    "zhuhai": "珠海",
    "sanya": "三亚",
    "guilin": "桂林",
    "lijiang": "丽江",
    "dali": "大理",
    "zhangjiajie": "张家界",
    "huangshan": "黄山",
    "jiuzhaigou": "九寨沟",
    "dunhuang": "敦煌",
    "linzhi": "林芝",
    "rikaze": "日喀则",
    "shigatse": "日喀则",
    "naqu": "那曲",
    "changdu": "昌都",
    "chamdo": "昌都",
    "shannan": "山南",
    "ali": "阿里",
}

# 主要城市的和风天气 Location ID 映射（内置基础版，供兜底使用）
BUILTIN_CITY_LOCATION_MAP: Dict[str, str] = {
    "北京": "101010100",
    "上海": "101020100",
    "广州": "101280101",
    "深圳": "101280601",
    "杭州": "101210101",
    "成都": "101270101",
    "重庆": "101040100",
    "西安": "101110101",
    "南京": "101190101",
    "武汉": "101200101",
    "天津": "101030100",
    "苏州": "101190401",
    "长沙": "101250101",
    "郑州": "101180101",
    "济南": "101120101",
    "青岛": "101120201",
    "大连": "101070201",
    "厦门": "101230201",
    "昆明": "101290101",
    "哈尔滨": "101050101",
    "沈阳": "101070101",
    "长春": "101060101",
    "石家庄": "101090101",
    "太原": "101100101",
    "呼和浩特": "101080101",
    "银川": "101170101",
    "西宁": "101150101",
    "乌鲁木齐": "101130101",
    "拉萨": "101140101",
    "海口": "101310101",
    "南宁": "101300101",
    "贵阳": "101260101",
    "南昌": "101240101",
    "福州": "101230101",
    "泉州": "101230501",
    "莆田": "101230401",
    "三明": "101230801",
    "漳州": "101230601",
    "南平": "101230901",
    "龙岩": "101230701",
    "宁德": "101230301",
    "合肥": "101220101",
    "宁波": "101210401",
    "无锡": "101190201",
    "佛山": "101280800",
    "东莞": "101281601",
    "中山": "101281701",
    "珠海": "101280701",
    "三亚": "101310201",
    "桂林": "101300501",
    "丽江": "101291401",
    "大理": "101290201",
    "张家界": "101251101",
    "黄山": "101221001",
    "九寨沟": "101271903",
    "敦煌": "101160801",
    "拉萨": "101140101",
    "林芝": "101140401",
    "日喀则": "101140201",
    "那曲": "101140601",
    "昌都": "101140501",
    "山南": "101140301",
    "阿里": "101140701",
}

# 最终对外暴露的映射：自动生成的完整映射（如有）覆盖内置基础映射
CITY_LOCATION_MAP: Dict[str, str] = {
    **BUILTIN_CITY_LOCATION_MAP,
    **GENERATED_CITY_LOCATION_MAP,
}


def get_location_id(city_name: str) -> str | None:
    """
    根据城市名称获取和风天气的 Location ID。
    
    Args:
        city_name: 城市名称（如"北京"、"上海"、"Suzhou"、"suzhou"等，支持中英文）
    
    Returns:
        和风天气 Location ID，如果找不到则返回 None
    """
    if not city_name:
        return None
    
    # 去除首尾空格并转换为小写用于匹配
    city_name = city_name.strip()
    city_name_lower = city_name.lower()
    
    # 首先尝试直接匹配（中文或英文）
    if city_name in CITY_LOCATION_MAP:
        return CITY_LOCATION_MAP[city_name]
    
    # 如果是英文城市名，先转换为中文
    chinese_city_name = None
    if city_name_lower in ENGLISH_TO_CHINESE_CITY_MAP:
        chinese_city_name = ENGLISH_TO_CHINESE_CITY_MAP[city_name_lower]
        # 转换后直接查找
        if chinese_city_name in CITY_LOCATION_MAP:
            return CITY_LOCATION_MAP[chinese_city_name]
    
    # 去除"市"、"省"、"县"、"区"等中文后缀后匹配
    city_clean = city_name.replace("市", "").replace("省", "").replace("县", "").replace("区", "").replace("自治区", "").replace("特别行政区", "").replace("自治州", "").replace("自治县", "")
    if city_clean and city_clean in CITY_LOCATION_MAP:
        return CITY_LOCATION_MAP[city_clean]
    
    # 如果转换后的中文城市名还有后缀，也尝试清理
    if chinese_city_name:
        chinese_city_clean = chinese_city_name.replace("市", "").replace("省", "").replace("县", "").replace("区", "")
        if chinese_city_clean and chinese_city_clean in CITY_LOCATION_MAP:
            return CITY_LOCATION_MAP[chinese_city_clean]
    
    # 尝试部分匹配（忽略大小写）
    for key, location_id in CITY_LOCATION_MAP.items():
        key_lower = key.lower()
        city_clean_lower = city_clean.lower() if city_clean else ""
        # 完全匹配（忽略大小写）
        if key_lower == city_name_lower or (city_clean_lower and key_lower == city_clean_lower):
            return location_id
        # 部分匹配：映射表城市名在输入中，或输入在映射表城市名中
        if key in city_name or city_name in key:
            return location_id
    
    # 最后尝试：如果输入是英文，尝试匹配英文映射表
    for eng_name, chn_name in ENGLISH_TO_CHINESE_CITY_MAP.items():
        if eng_name == city_name_lower or city_name_lower in eng_name or eng_name in city_name_lower:
            if chn_name in CITY_LOCATION_MAP:
                return CITY_LOCATION_MAP[chn_name]
    
    return None

