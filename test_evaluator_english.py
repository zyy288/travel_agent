"""测试英文行程单评分系统

从对比报告中提取行程单内容，测试英文评分系统是否正常工作。
"""

import asyncio
import json
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Tuple

# 添加 src 目录到 Python 路径
project_root = Path(__file__).parent
src_path = project_root / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

from agent.evaluator import evaluate_itinerary_quality, detect_itinerary_language


def extract_itineraries_from_json(json_file_path: str) -> Dict[str, str]:
    """
    从对比报告JSON文件中提取两个行程单的内容。
    
    Args:
        json_file_path: JSON文件路径
    
    Returns:
        包含两个行程单内容的字典，键为模型名称（"deepseek"或"kimi"），值为行程单内容
    """
    with open(json_file_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    
    itineraries = {}
    
    # 从JSON中提取行程单
    comparison_list = data.get("行程单对比", [])
    for item in comparison_list:
        model = item.get("模型", "").lower()
        content = item.get("行程单内容", "")
        if model and content:
            itineraries[model] = content
            print(f"✅ 从JSON提取到 {model.upper()} 行程单，长度: {len(content)} 字符")
            print(f"   前100字符: {content[:100]}...")
    
    return itineraries


def extract_itineraries_from_txt(txt_file_path: str) -> Dict[str, str]:
    """
    从对比报告txt文件中提取两个行程单的内容。
    
    Args:
        txt_file_path: txt文件路径
    
    Returns:
        包含两个行程单内容的字典，键为模型名称（"deepseek"或"kimi"），值为行程单内容
    """
    with open(txt_file_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    itineraries = {}
    
    # 使用正则表达式提取行程单1（DEEPSEEK）
    # 查找"【行程单 1】DEEPSEEK"之后的内容，直到"行程单内容:"，然后提取后续内容
    pattern1 = r"【行程单 1】DEEPSEEK[\s\S]*?行程单内容:\s*--------------------------------------------------------------------------------\s*([\s\S]*?)(?:--------------------------------------------------------------------------------\s*【行程单 2】|--------------------------------------------------------------------------------\s*$)"
    match1 = re.search(pattern1, content)
    if match1:
        itinerary1 = match1.group(1).strip()
        itineraries["deepseek"] = itinerary1
        print(f"✅ 提取到 DEEPSEEK 行程单，长度: {len(itinerary1)} 字符")
        print(f"   前100字符: {itinerary1[:100]}...")
    else:
        print("❌ 未找到 DEEPSEEK 行程单")
        # 尝试更宽松的匹配
        pattern1_alt = r"【行程单 1】DEEPSEEK[\s\S]*?行程单内容:[\s\S]*?--------------------------------------------------------------------------------\s*([\s\S]*?)(?:--------------------------------------------------------------------------------[\s\S]*?【行程单 2】|--------------------------------------------------------------------------------[\s\S]*?$)"
        match1_alt = re.search(pattern1_alt, content)
        if match1_alt:
            itinerary1 = match1_alt.group(1).strip()
            itineraries["deepseek"] = itinerary1
            print(f"✅ 使用备用方法提取到 DEEPSEEK 行程单，长度: {len(itinerary1)} 字符")
    
    # 使用正则表达式提取行程单2（KIMI）
    pattern2 = r"【行程单 2】KIMI[\s\S]*?行程单内容:\s*--------------------------------------------------------------------------------\s*([\s\S]*?)(?:--------------------------------------------------------------------------------|$)"
    match2 = re.search(pattern2, content)
    if match2:
        itinerary2 = match2.group(1).strip()
        itineraries["kimi"] = itinerary2
        print(f"✅ 提取到 KIMI 行程单，长度: {len(itinerary2)} 字符")
        print(f"   前100字符: {itinerary2[:100]}...")
    else:
        print("❌ 未找到 KIMI 行程单")
    
    return itineraries


def extract_user_request_and_preferences(txt_file_path: str) -> Tuple[str, Dict[str, Any]]:
    """
    从txt文件中提取用户请求和行程偏好。
    
    Args:
        txt_file_path: txt文件路径
    
    Returns:
        (用户请求, 行程偏好字典)
    """
    with open(txt_file_path, "r", encoding="utf-8") as f:
        content = f.read()
    
    # 提取用户请求
    user_request_match = re.search(r"用户请求:\s*(.+)", content)
    user_request = user_request_match.group(1).strip() if user_request_match else "从北京到苏州旅游，时间为2026年1月1日到1月3日，2人预算5000"
    
    # 从用户请求中提取行程偏好
    trip_preferences = {
        "origin_city": "北京",
        "destination_city": "苏州",
        "start_date": "2026-01-01",
        "end_date": "2026-01-03",
        "days": "3",
        "people": "2人",
        "budget": "5000元",
    }
    
    return user_request, trip_preferences


async def test_single_itinerary(
    itinerary_text: str,
    model_name: str,
    user_request: str,
    trip_preferences: Dict[str, Any],
    language: str = "en"
) -> Dict[str, Any]:
    """
    测试单个行程单的评分。
    
    Args:
        itinerary_text: 行程单文本
        model_name: 模型名称
        user_request: 用户请求
        trip_preferences: 行程偏好
        language: 语言代码
    
    Returns:
        测试结果字典
    """
    print(f"\n{'=' * 80}")
    print(f"测试 {model_name.upper()} 行程单")
    print(f"{'=' * 80}")
    
    # 1. 先进行语言检测
    print("\n【步骤 1】语言检测")
    print("-" * 80)
    try:
        detected_language = await detect_itinerary_language(itinerary_text)
        print(f"✅ 检测到的语言: {detected_language}")
        print(f"   预期语言: {language}")
        if detected_language != language.lower():
            print(f"⚠️  警告: 检测到的语言与预期不一致！")
            language = detected_language  # 使用检测到的语言
    except Exception as e:
        print(f"❌ 语言检测失败: {e}")
        detected_language = language
    
    # 2. 进行评分
    print(f"\n【步骤 2】执行评分（使用语言: {language}）")
    print("-" * 80)
    
    try:
        evaluation_result = await evaluate_itinerary_quality(
            itinerary_text=itinerary_text,
            craft_itinerary_duration_seconds=100.0,  # 模拟执行时间
            user_request=user_request,
            trip_preferences=trip_preferences,
            language=language,
        )
        
        # 3. 输出评分结果
        print(f"\n【步骤 3】评分结果")
        print("-" * 80)
        
        # 检查是否有错误
        if "error" in evaluation_result or "错误" in evaluation_result:
            error_msg = evaluation_result.get("error") or evaluation_result.get("错误")
            print(f"❌ 评分过程出错: {error_msg}")
            if "rawResponse" in evaluation_result or "原始响应" in evaluation_result:
                raw_response = evaluation_result.get("rawResponse") or evaluation_result.get("原始响应")
                print(f"\n原始响应:\n{raw_response[:500]}...")
            return {
                "model": model_name,
                "success": False,
                "error": error_msg,
                "detected_language": detected_language,
            }
        
        # 提取总分
        total_score = evaluation_result.get("totalScore") or evaluation_result.get("总分", 0.0)
        max_score = evaluation_result.get("maxScore") or evaluation_result.get("满分", 100.0)
        
        print(f"✅ 评分成功！")
        print(f"   总分: {total_score} / {max_score}")
        
        # 输出各部分的得分
        section_scores = evaluation_result.get("sectionScores") or evaluation_result.get("各要点得分", {})
        print(f"\n各部分得分:")
        for section_key, section_data in section_scores.items():
            section_total = section_data.get("totalScore") or section_data.get("总分", 0.0)
            print(f"   {section_key}: {section_total}")
        
        # 输出详细信息（如果有）
        if "evaluationDetails" in evaluation_result or "评分详情" in evaluation_result:
            details = evaluation_result.get("evaluationDetails") or evaluation_result.get("评分详情", {})
            print(f"\n评分详情:")
            for detail_key, detail_data in list(details.items())[:3]:  # 只显示前3个
                score = detail_data.get("score") or detail_data.get("得分", 0.0)
                max_detail_score = detail_data.get("maxScore") or detail_data.get("满分", 0.0)
                print(f"   {detail_key}: {score} / {max_detail_score}")
        
        return {
            "model": model_name,
            "success": True,
            "total_score": total_score,
            "max_score": max_score,
            "detected_language": detected_language,
            "evaluation_result": evaluation_result,
        }
    
    except Exception as e:
        print(f"❌ 评分过程异常: {e}")
        import traceback
        traceback.print_exc()
        return {
            "model": model_name,
            "success": False,
            "error": str(e),
            "detected_language": detected_language,
        }


async def main():
    """主测试函数"""
    print("=" * 80)
    print("英文行程单评分系统测试")
    print("=" * 80)
    
    # 读取对比报告文件
    txt_file_path = project_root / "itinerary_comparisons" / "itinerary_comparison_20251229_155003.txt"
    
    if not txt_file_path.exists():
        print(f"❌ 文件不存在: {txt_file_path}")
        return
    
    # 首先尝试从JSON文件提取（更可靠）
    json_file_path = project_root / "itinerary_comparisons" / "itinerary_comparison_20251229_155003.json"
    
    if json_file_path.exists():
        print(f"\n优先从JSON文件读取: {json_file_path}")
        print("-" * 80)
        itineraries = extract_itineraries_from_json(str(json_file_path))
    else:
        print(f"\nJSON文件不存在，从TXT文件读取: {txt_file_path}")
        print("-" * 80)
        # 提取行程单内容
        itineraries = extract_itineraries_from_txt(str(txt_file_path))
    
    if not itineraries:
        print("❌ 未能提取到任何行程单内容")
        return
    
    # 提取用户请求和偏好
    user_request, trip_preferences = extract_user_request_and_preferences(str(txt_file_path))
    print(f"\n用户请求: {user_request}")
    print(f"行程偏好: {trip_preferences}")
    
    # 测试每个行程单
    results = []
    
    for model_name, itinerary_text in itineraries.items():
        result = await test_single_itinerary(
            itinerary_text=itinerary_text,
            model_name=model_name,
            user_request=user_request,
            trip_preferences=trip_preferences,
            language="en"  # 预期是英文
        )
        results.append(result)
    
    # 输出总结
    print(f"\n{'=' * 80}")
    print("测试总结")
    print(f"{'=' * 80}")
    
    for result in results:
        model = result["model"]
        success = result["success"]
        detected_lang = result.get("detected_language", "unknown")
        
        if success:
            total_score = result.get("total_score", 0.0)
            print(f"\n✅ {model.upper()}: 评分成功")
            print(f"   检测到的语言: {detected_lang}")
            print(f"   总分: {total_score} / {result.get('max_score', 100.0)}")
        else:
            error = result.get("error", "未知错误")
            print(f"\n❌ {model.upper()}: 评分失败")
            print(f"   检测到的语言: {detected_lang}")
            print(f"   错误信息: {error}")
    
    # 保存详细结果到JSON文件
    output_file = project_root / "test_evaluator_english_results.json"
    output_data = {
        "test_time": datetime.now().isoformat(),
        "source_file": str(txt_file_path),
        "user_request": user_request,
        "trip_preferences": trip_preferences,
        "results": results,
    }
    
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)
    
    print(f"\n✅ 详细结果已保存到: {output_file}")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())

