"""测试英文语言模式下行程单生成功能。

模拟用户选择英文语言，从北京到苏州旅游的场景。
"""

import asyncio
import json
import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
project_root = Path(__file__).parent
src_path = project_root / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

from agent.graph import State, Context, craft_itinerary
from typing import Any


async def test_english_itinerary():
    """测试英文语言模式下的行程单生成"""
    
    print("=" * 80)
    print("测试：英文语言模式下的行程单生成")
    print("=" * 80)
    print("\n测试场景：")
    print("- 出发地：北京")
    print("- 目的地：苏州")
    print("- 出发日期：2026-01-01")
    print("- 返回日期：2026-01-03")
    print("- 人数：2人")
    print("- 预算：5000元")
    print("- 语言：英文")
    print("\n" + "=" * 80 + "\n")
    
    # 创建 State 对象，模拟已经完成前面步骤的状态
    # 注意：这里我们直接设置必要的数据，跳过前面的节点
    state = State(
        user_request="从北京到苏州旅游，时间为2026年1月1日到1月3日，2人预算5000",
        conversation_round=0,
        trip_preferences={
            "origin_city": "北京",
            "destination_city": "苏州",
            "start_date": "2026-01-01",
            "end_date": "2026-01-03",
            "days": "3天",
            "people": "2人",
            "budget": "5000元",
        },
        # 模拟已经获取的数据（这些通常是中文的）
        ticket_notes="""
## 火车票参考信息

### 北京到苏州
- G101次：08:00发车，12:30抵达，二等座 553元
- G103次：09:00发车，13:30抵达，二等座 553元
- G105次：10:00发车，14:30抵达，二等座 553元

### 苏州到北京
- G102次：14:00发车，18:30抵达，二等座 553元
- G104次：15:00发车，19:30抵达，二等座 553元
- G106次：16:00发车，20:30抵达，二等座 553元

建议提前在12306官网或APP预订。
        """,
        city_recommendations="""
## 苏州城市体验推荐

### 景点推荐
1. **拙政园**：中国四大名园之一，门票80元，开放时间7:30-17:30
2. **留园**：苏州古典园林，门票55元，开放时间7:30-17:30
3. **虎丘**：吴中第一名胜，门票80元，开放时间7:30-18:00
4. **苏州博物馆**：免费，需预约，开放时间9:00-17:00
5. **平江路**：历史文化街区，免费，全天开放

### 酒店推荐
1. **苏州古城区酒店**：约300-500元/晚，位置便利
2. **观前街附近酒店**：约250-400元/晚，购物方便
3. **金鸡湖附近酒店**：约400-600元/晚，现代化设施

### 美食推荐
1. **苏帮菜**：人均80-150元，推荐松鹤楼、得月楼
2. **苏州小吃**：人均30-60元，推荐观前街、平江路
3. **阳澄湖大闸蟹**：季节性，人均200-400元
        """,
        route_notes="""
## 路线规划

### 往返交通
- 北京南站 → 苏州北站：高铁约4.5小时
- 建议选择G101次（08:00发车），抵达后可安排下午行程

### 市内交通
- 地铁：苏州地铁1、2、4号线覆盖主要景点
- 公交：票价2元，可使用支付宝/微信支付
- 出租车：起步价10元，建议使用网约车

### 推荐路线
Day 1: 拙政园 → 苏州博物馆 → 平江路
Day 2: 留园 → 虎丘 → 观前街
Day 3: 金鸡湖 → 返程
        """,
        weather_info="""
### 苏州天气信息（参考日期：2026-01-01）

**未来3天天气预报：**

**2026-01-01**
- 天气：白天多云 / 夜间晴
- 温度：2~8°C
- 风向风力：东北风 3级
- 穿衣建议：长袖+薄外套或毛衣、长裤

**2026-01-02**
- 天气：白天晴 / 夜间多云
- 温度：3~10°C
- 风向风力：东南风 2级
- 穿衣建议：长袖+薄外套或毛衣、长裤

**2026-01-03**
- 天气：白天多云 / 夜间晴
- 温度：4~11°C
- 风向风力：南风 2级
- 穿衣建议：长袖+薄外套或毛衣、长裤

*数据更新时间：2025-12-26 10:00*
        """,
        conversation_history=[],
        errors=[],
    )
    
    # 创建 Context，设置语言为英文
    context: Context = {
        "preferred_language": "en",
        "deep_thinking": False,
        "itinerary_detail_level": "medium",
    }
    
    # 创建 Mock Runtime 对象
    # 注意：craft_itinerary 函数需要 runtime.context，我们创建一个简单的 mock
    class MockRuntime:
        def __init__(self, context: Context):
            self.context = context
    
    runtime = MockRuntime(context)
    
    print("开始生成行程单...")
    print("-" * 80)
    
    try:
        # 调用 craft_itinerary 函数
        result = await craft_itinerary(state, runtime)
        
        print("\n生成完成！")
        print("=" * 80)
        print("\n生成的行程单内容：")
        print("-" * 80)
        itinerary = result.get("itinerary", "")
        print(itinerary)
        print("-" * 80)
        
        # 分析行程单语言
        print("\n语言分析：")
        print("-" * 80)
        
        # 检查是否包含中文
        chinese_chars = sum(1 for char in itinerary if '\u4e00' <= char <= '\u9fff')
        english_words = sum(1 for word in itinerary.split() if word.isalpha() and all(ord(c) < 128 for c in word))
        
        print(f"中文字符数量: {chinese_chars}")
        print(f"英文单词数量: {english_words}")
        
        # 检查关键英文词汇
        english_keywords = [
            "itinerary", "overview", "day", "morning", "afternoon", "evening",
            "attraction", "hotel", "restaurant", "budget", "transportation",
            "departure", "destination", "schedule", "recommendation"
        ]
        found_keywords = [kw for kw in english_keywords if kw.lower() in itinerary.lower()]
        
        # 检查关键中文词汇
        chinese_keywords = [
            "行程", "概览", "上午", "下午", "晚上", "景点", "酒店", "餐厅",
            "预算", "交通", "出发", "目的地", "安排", "推荐"
        ]
        found_chinese_keywords = [kw for kw in chinese_keywords if kw in itinerary]
        
        print(f"\n发现的英文关键词: {found_keywords}")
        print(f"发现的中文关键词: {found_chinese_keywords}")
        
        # 判断语言
        if chinese_chars > 50 and len(found_chinese_keywords) > 5:
            print("\n❌ 问题：行程单主要是中文！")
            print("   虽然设置了 preferred_language='en'，但生成的行程单仍然是中文。")
        elif english_words > 50 and len(found_keywords) > 5:
            print("\n✅ 成功：行程单是英文！")
        else:
            print("\n⚠️  警告：行程单语言不明确，可能是混合语言或翻译失败。")
        
        # 检查是否有翻译步骤的日志
        print("\n" + "=" * 80)
        print("\n调试信息：")
        print("-" * 80)
        print(f"Context 中的 preferred_language: {context.get('preferred_language')}")
        print(f"生成的行程单长度: {len(itinerary)} 字符")
        print(f"是否包含翻译标记: {'翻译' in itinerary or 'translate' in itinerary.lower()}")
        
        # 检查 generated_itineraries
        if "generated_itineraries" in result:
            print(f"\n生成的行程单数量: {len(result['generated_itineraries'])}")
            for i, itin in enumerate(result.get("generated_itineraries", []), 1):
                model = itin.get("model", "unknown")
                content = itin.get("content", "")
                chinese_in_content = sum(1 for char in content if '\u4e00' <= char <= '\u9fff')
                print(f"  行程单 {i} ({model}): {len(content)} 字符, {chinese_in_content} 个中文字符")
        
        # 保存结果到文件
        output_file = project_root / "test_english_itinerary_output.txt"
        with open(output_file, "w", encoding="utf-8") as f:
            f.write("=" * 80 + "\n")
            f.write("英文语言模式测试结果\n")
            f.write("=" * 80 + "\n\n")
            f.write(f"Context preferred_language: {context.get('preferred_language')}\n")
            f.write(f"中文字符数量: {chinese_chars}\n")
            f.write(f"英文单词数量: {english_words}\n")
            f.write(f"发现的英文关键词: {found_keywords}\n")
            f.write(f"发现的中文关键词: {found_chinese_keywords}\n")
            f.write("\n" + "=" * 80 + "\n")
            f.write("生成的行程单内容：\n")
            f.write("=" * 80 + "\n\n")
            f.write(itinerary)
        
        print(f"\n结果已保存到: {output_file}")
        
    except Exception as e:
        print(f"\n❌ 测试失败：{e}")
        import traceback
        traceback.print_exc()
        return
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_english_itinerary())

