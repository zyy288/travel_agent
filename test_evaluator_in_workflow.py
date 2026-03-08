"""测试在langgraph工作流中evaluate_itinerary的评分结果处理问题

这个测试用于验证为什么evaluate_itinerary在工作流中返回0分，
但在单独测试时能正常工作。
"""

import asyncio
import json
import sys
from pathlib import Path
from typing import Dict, Any

# 添加 src 目录到 Python 路径
project_root = Path(__file__).parent
src_path = project_root / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

from agent.evaluator import evaluate_itinerary_quality


async def test_evaluation_result_keys():
    """测试评测函数返回的键名"""
    
    # 模拟一个简单的英文行程单
    english_itinerary = """
# Suzhou 3-Day Itinerary (January 1 - 3, 2026)

## Overview
*   **Travel Dates**: January 1 - 3, 2026
*   **Travelers**: 2 persons
*   **Origin/Destination**: Beijing -> Suzhou
*   **Total Budget**: 5000 RMB

## Day 1
Morning: Visit Humble Administrator's Garden
Afternoon: Visit Suzhou Museum
Evening: Dinner at Guanqian Street

## Day 2
Morning: Visit Lingering Garden
Afternoon: Visit Tiger Hill
Evening: Walk along Shantang Street

## Day 3
Morning: Visit Zhouzhuang Water Town
Afternoon: Return to Beijing
"""
    
    user_request = "从北京到苏州旅游，时间为2026年1月1日到1月3日，2人预算5000"
    trip_preferences = {
        "origin_city": "北京",
        "destination_city": "苏州",
        "start_date": "2026-01-01",
        "end_date": "2026-01-03",
        "days": "3",
        "people": "2人",
        "budget": "5000元",
    }
    
    print("=" * 80)
    print("测试：evaluate_itinerary_quality 返回的键名")
    print("=" * 80)
    
    # 测试英文评测
    print("\n【测试1】英文评测（language='en'）")
    print("-" * 80)
    result_en = await evaluate_itinerary_quality(
        itinerary_text=english_itinerary,
        craft_itinerary_duration_seconds=100.0,
        user_request=user_request,
        trip_preferences=trip_preferences,
        language="en",
    )
    
    print(f"\n返回结果的所有键名: {list(result_en.keys())}")
    print(f"\n是否包含 'totalScore': {'totalScore' in result_en}")
    print(f"是否包含 '总分': {'总分' in result_en}")
    
    if "totalScore" in result_en:
        print(f"✅ 找到 'totalScore': {result_en['totalScore']}")
    elif "总分" in result_en:
        print(f"⚠️  找到 '总分'（但预期应该是 'totalScore'）: {result_en['总分']}")
    else:
        print(f"❌ 未找到 'totalScore' 或 '总分'")
        print(f"结果内容: {json.dumps(result_en, ensure_ascii=False, indent=2)[:500]}")
    
    # 测试中文评测
    print("\n【测试2】中文评测（language='zh'）")
    print("-" * 80)
    chinese_itinerary = """
# 苏州3日游行程

## 概览
*   **出行日期**：2026年1月1日-3日
*   **出行人数**：2人
*   **出发地/目的地**：北京 -> 苏州
*   **总预算**：5000元

## 第一天
上午：游览拙政园
下午：参观苏州博物馆
晚上：在观前街用餐

## 第二天
上午：游览留园
下午：参观虎丘
晚上：漫步山塘街

## 第三天
上午：游览周庄水乡
下午：返回北京
"""
    
    result_zh = await evaluate_itinerary_quality(
        itinerary_text=chinese_itinerary,
        craft_itinerary_duration_seconds=100.0,
        user_request=user_request,
        trip_preferences=trip_preferences,
        language="zh",
    )
    
    print(f"\n返回结果的所有键名: {list(result_zh.keys())}")
    print(f"\n是否包含 'totalScore': {'totalScore' in result_zh}")
    print(f"是否包含 '总分': {'总分' in result_zh}")
    
    if "总分" in result_zh:
        print(f"✅ 找到 '总分': {result_zh['总分']}")
    elif "totalScore" in result_zh:
        print(f"⚠️  找到 'totalScore'（但预期应该是 '总分'）: {result_zh['totalScore']}")
    else:
        print(f"❌ 未找到 'totalScore' 或 '总分'")
    
    # 模拟graph.py中的代码逻辑
    print("\n" + "=" * 80)
    print("模拟 graph.py 中的代码逻辑")
    print("=" * 80)
    
    print("\n【模拟代码1】英文评测结果处理")
    print("-" * 80)
    print("代码: total_score = evaluation.get('总分', 0.0)")
    simulated_score_en = result_en.get("总分", 0.0)
    print(f"结果: {simulated_score_en}")
    if simulated_score_en == 0.0:
        print("❌ 问题：英文评测返回 'totalScore'，但代码查找 '总分'，导致返回0.0！")
    
    print("\n【模拟代码2】中文评测结果处理")
    print("-" * 80)
    print("代码: total_score = evaluation.get('总分', 0.0)")
    simulated_score_zh = result_zh.get("总分", 0.0)
    print(f"结果: {simulated_score_zh}")
    if simulated_score_zh > 0.0:
        print("✅ 中文评测正常（因为中文评测返回 '总分'）")
    
    # 正确的处理方式
    print("\n" + "=" * 80)
    print("正确的处理方式")
    print("=" * 80)
    
    def get_total_score(evaluation: Dict[str, Any]) -> float:
        """正确获取总分的方法（支持中英文）"""
        # 先尝试英文键名
        if "totalScore" in evaluation:
            return evaluation["totalScore"]
        # 再尝试中文键名
        elif "总分" in evaluation:
            return evaluation["总分"]
        else:
            return 0.0
    
    print("\n【正确方式】使用兼容中英文的获取方法")
    print("-" * 80)
    correct_score_en = get_total_score(result_en)
    correct_score_zh = get_total_score(result_zh)
    print(f"英文评测总分: {correct_score_en}")
    print(f"中文评测总分: {correct_score_zh}")
    
    # 保存详细结果
    output_file = project_root / "test_evaluator_in_workflow_results.json"
    output_data = {
        "english_evaluation_keys": list(result_en.keys()),
        "chinese_evaluation_keys": list(result_zh.keys()),
        "english_score_using_wrong_key": simulated_score_en,
        "english_score_using_correct_method": correct_score_en,
        "chinese_score": correct_score_zh,
        "english_evaluation_sample": {k: v for k, v in list(result_en.items())[:3]},
        "chinese_evaluation_sample": {k: v for k, v in list(result_zh.items())[:3]},
    }
    
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ 详细结果已保存到: {output_file}")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_evaluation_result_keys())








