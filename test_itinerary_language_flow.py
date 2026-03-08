"""测试行程单语言流程，验证 craft_itinerary 和 evaluate_itinerary 节点的输出差异。

这个测试用于验证：
1. craft_itinerary 节点返回的临时行程单内容
2. evaluate_itinerary 节点返回的最终行程单内容
3. 两者是否一致，以及语言是否正确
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

from agent.graph import State, Context, graph, _set_thread_local_context


async def test_itinerary_language_flow():
    """测试完整的行程单生成流程，检查每个节点的输出"""
    
    print("=" * 80)
    print("测试：行程单语言流程验证")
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

### 苏州到北京
- G102次：14:00发车，18:30抵达，二等座 553元
- G104次：15:00发车，19:30抵达，二等座 553元
        """,
        city_recommendations="""
## 苏州城市体验推荐

### 景点推荐
1. **拙政园**：中国四大名园之一，门票80元，开放时间7:30-17:30
2. **留园**：苏州古典园林，门票55元，开放时间7:30-17:30
3. **虎丘**：吴中第一名胜，门票80元，开放时间7:30-18:00
        """,
        route_notes="""
## 路线规划

### 往返交通
- 北京南站 → 苏州北站：高铁约4.5小时
- 建议选择G101次（08:00发车），抵达后可安排下午行程
        """,
        weather_info="""
### 苏州天气信息（参考日期：2026-01-01）

**未来3天天气预报：**

**2026-01-01**
- 天气：白天多云 / 夜间晴
- 温度：2~8°C
- 穿衣建议：长袖+薄外套或毛衣、长裤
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
    
    print("开始执行完整的 graph 流程...")
    print("-" * 80)
    
    # 设置线程本地存储的 context（作为 fallback）
    _set_thread_local_context(context)
    
    # 用于记录每个节点的输出
    node_outputs = {}
    craft_itinerary_output = None
    evaluate_itinerary_output = None
    final_state = None
    
    try:
        # 使用 astream 逐步获取每个节点的输出
        async for state_update in graph.astream(state, config={"configurable": context}):
            if isinstance(state_update, dict):
                for node_name, node_state in state_update.items():
                    if isinstance(node_state, dict):
                        # 记录每个节点的输出
                        node_outputs[node_name] = node_state
                        
                        # 特别关注 craft_itinerary 和 evaluate_itinerary 节点
                        if node_name == "craft_itinerary":
                            craft_itinerary_output = node_state
                            print(f"\n✅ {node_name} 节点完成")
                            print(f"   - 返回的 itinerary 长度: {len(node_state.get('itinerary', ''))}")
                            print(f"   - generated_itineraries 数量: {len(node_state.get('generated_itineraries', []))}")
                            
                            # 检查 generated_itineraries 中的内容
                            if node_state.get('generated_itineraries'):
                                for i, itin in enumerate(node_state.get('generated_itineraries', []), 1):
                                    model = itin.get('model', 'unknown')
                                    content = itin.get('content', '')
                                    chinese_chars = sum(1 for char in content if '\u4e00' <= char <= '\u9fff')
                                    english_words = sum(1 for word in content.split() if word.isalpha() and all(ord(c) < 128 for c in word))
                                    print(f"   - 行程单 {i} ({model}): {len(content)} 字符, {chinese_chars} 中文字符, {english_words} 英文单词")
                        
                        elif node_name == "evaluate_itinerary":
                            evaluate_itinerary_output = node_state
                            print(f"\n✅ {node_name} 节点完成")
                            print(f"   - 返回的 itinerary 长度: {len(node_state.get('itinerary', ''))}")
                            print(f"   - 是否有 evaluation: {bool(node_state.get('evaluation'))}")
                        
                        # 保存最终状态
                        if node_name not in ["route_conversation", "parse_trip_request"]:
                            final_state = node_state
        
        print("\n" + "=" * 80)
        print("流程执行完成，开始分析...")
        print("=" * 80)
        
        # 分析 craft_itinerary 节点的输出
        print("\n【分析 1】craft_itinerary 节点的输出")
        print("-" * 80)
        if craft_itinerary_output:
            craft_itinerary_content = craft_itinerary_output.get('itinerary', '')
            craft_generated = craft_itinerary_output.get('generated_itineraries', [])
            
            print(f"返回的 itinerary 内容（前200字符）:")
            print(craft_itinerary_content[:200] + "..." if len(craft_itinerary_content) > 200 else craft_itinerary_content)
            
            # 语言分析
            chinese_chars_craft = sum(1 for char in craft_itinerary_content if '\u4e00' <= char <= '\u9fff')
            english_words_craft = sum(1 for word in craft_itinerary_content.split() if word.isalpha() and all(ord(c) < 128 for c in word))
            
            print(f"\n语言统计:")
            print(f"  - 中文字符数: {chinese_chars_craft}")
            print(f"  - 英文单词数: {english_words_craft}")
            
            # 检查关键词
            english_keywords = ["itinerary", "overview", "day", "morning", "afternoon", "evening", "attraction", "hotel"]
            chinese_keywords = ["行程", "概览", "上午", "下午", "晚上", "景点", "酒店"]
            
            found_english = [kw for kw in english_keywords if kw.lower() in craft_itinerary_content.lower()]
            found_chinese = [kw for kw in chinese_keywords if kw in craft_itinerary_content]
            
            print(f"  - 发现的英文关键词: {found_english}")
            print(f"  - 发现的中文关键词: {found_chinese}")
            
            if chinese_chars_craft > 50 and len(found_chinese) > 5:
                print(f"\n❌ craft_itinerary 返回的行程单主要是中文！")
            elif english_words_craft > 50 and len(found_english) > 5:
                print(f"\n✅ craft_itinerary 返回的行程单是英文！")
            else:
                print(f"\n⚠️  craft_itinerary 返回的行程单语言不明确")
            
            # 如果有多个生成的行程单，分析每个
            if len(craft_generated) > 1:
                print(f"\n检测到 {len(craft_generated)} 个生成的行程单:")
                for i, itin in enumerate(craft_generated, 1):
                    model = itin.get('model', 'unknown')
                    content = itin.get('content', '')
                    chinese_chars = sum(1 for char in content if '\u4e00' <= char <= '\u9fff')
                    english_words = sum(1 for word in content.split() if word.isalpha() and all(ord(c) < 128 for c in word))
                    
                    english_keywords_found = [kw for kw in english_keywords if kw.lower() in content.lower()]
                    chinese_keywords_found = [kw for kw in chinese_keywords if kw in content]
                    
                    print(f"\n  行程单 {i} ({model}):")
                    print(f"    - 长度: {len(content)} 字符")
                    print(f"    - 中文字符: {chinese_chars}")
                    print(f"    - 英文单词: {english_words}")
                    print(f"    - 英文关键词: {english_keywords_found}")
                    print(f"    - 中文关键词: {chinese_keywords_found}")
                    
                    if chinese_chars > 50:
                        print(f"    - ❌ 主要是中文")
                    elif english_words > 50:
                        print(f"    - ✅ 是英文")
                    else:
                        print(f"    - ⚠️  语言不明确")
                    
                    # 检查是否是 craft_itinerary 返回的那个
                    if content == craft_itinerary_content:
                        print(f"    - ⭐ 这是 craft_itinerary 返回的临时行程单")
        else:
            print("❌ 未找到 craft_itinerary 节点的输出")
        
        # 分析 evaluate_itinerary 节点的输出
        print("\n【分析 2】evaluate_itinerary 节点的输出")
        print("-" * 80)
        if evaluate_itinerary_output:
            eval_itinerary_content = evaluate_itinerary_output.get('itinerary', '')
            
            print(f"返回的 itinerary 内容（前200字符）:")
            print(eval_itinerary_content[:200] + "..." if len(eval_itinerary_content) > 200 else eval_itinerary_content)
            
            # 语言分析
            chinese_chars_eval = sum(1 for char in eval_itinerary_content if '\u4e00' <= char <= '\u9fff')
            english_words_eval = sum(1 for word in eval_itinerary_content.split() if word.isalpha() and all(ord(c) < 128 for c in word))
            
            print(f"\n语言统计:")
            print(f"  - 中文字符数: {chinese_chars_eval}")
            print(f"  - 英文单词数: {english_words_eval}")
            
            # 检查关键词
            english_keywords = ["itinerary", "overview", "day", "morning", "afternoon", "evening", "attraction", "hotel"]
            chinese_keywords = ["行程", "概览", "上午", "下午", "晚上", "景点", "酒店"]
            
            found_english = [kw for kw in english_keywords if kw.lower() in eval_itinerary_content.lower()]
            found_chinese = [kw for kw in chinese_keywords if kw in eval_itinerary_content]
            
            print(f"  - 发现的英文关键词: {found_english}")
            print(f"  - 发现的中文关键词: {found_chinese}")
            
            if chinese_chars_eval > 50 and len(found_chinese) > 5:
                print(f"\n❌ evaluate_itinerary 返回的行程单主要是中文！")
            elif english_words_eval > 50 and len(found_english) > 5:
                print(f"\n✅ evaluate_itinerary 返回的行程单是英文！")
            else:
                print(f"\n⚠️  evaluate_itinerary 返回的行程单语言不明确")
        else:
            print("❌ 未找到 evaluate_itinerary 节点的输出")
        
        # 对比两个节点的输出
        print("\n【分析 3】对比 craft_itinerary 和 evaluate_itinerary 的输出")
        print("-" * 80)
        if craft_itinerary_output and evaluate_itinerary_output:
            craft_content = craft_itinerary_output.get('itinerary', '')
            eval_content = evaluate_itinerary_output.get('itinerary', '')
            
            if craft_content == eval_content:
                print("✅ 两个节点返回的 itinerary 内容完全相同")
            else:
                print("❌ 两个节点返回的 itinerary 内容不同！")
                print(f"   - craft_itinerary 长度: {len(craft_content)}")
                print(f"   - evaluate_itinerary 长度: {len(eval_content)}")
                
                # 检查是否是前缀关系
                if craft_content in eval_content:
                    print("   - evaluate_itinerary 包含 craft_itinerary 的内容（可能是扩展）")
                elif eval_content in craft_content:
                    print("   - craft_itinerary 包含 evaluate_itinerary 的内容（可能是截断）")
                else:
                    print("   - 两个内容完全不同")
                
                # 显示差异的前100个字符
                print(f"\n   craft_itinerary 开头: {craft_content[:100]}...")
                print(f"   evaluate_itinerary 开头: {eval_content[:100]}...")
        else:
            print("⚠️  无法对比：缺少某个节点的输出")
        
        # 检查最终状态
        print("\n【分析 4】最终状态")
        print("-" * 80)
        if final_state:
            final_itinerary = final_state.get('itinerary', '')
            print(f"最终 itinerary 长度: {len(final_itinerary)}")
            
            if craft_itinerary_output:
                craft_content = craft_itinerary_output.get('itinerary', '')
                if final_itinerary == craft_content:
                    print("✅ 最终状态与 craft_itinerary 的输出一致")
                elif final_itinerary == evaluate_itinerary_output.get('itinerary', '') if evaluate_itinerary_output else '':
                    print("✅ 最终状态与 evaluate_itinerary 的输出一致")
                else:
                    print("⚠️  最终状态与两个节点的输出都不完全一致")
        
        # 保存详细结果
        output_file = project_root / "test_itinerary_language_flow_output.json"
        output_data = {
            "context": {
                "preferred_language": context.get("preferred_language"),
            },
            "craft_itinerary": {
                "itinerary_length": len(craft_itinerary_output.get('itinerary', '')) if craft_itinerary_output else 0,
                "itinerary_preview": craft_itinerary_output.get('itinerary', '')[:500] if craft_itinerary_output else '',
                "generated_itineraries_count": len(craft_itinerary_output.get('generated_itineraries', [])) if craft_itinerary_output else 0,
                "generated_itineraries": [
                    {
                        "model": itin.get('model'),
                        "content_length": len(itin.get('content', '')),
                        "content_preview": itin.get('content', '')[:500],
                    }
                    for itin in craft_itinerary_output.get('generated_itineraries', [])
                ] if craft_itinerary_output else [],
            },
            "evaluate_itinerary": {
                "itinerary_length": len(evaluate_itinerary_output.get('itinerary', '')) if evaluate_itinerary_output else 0,
                "itinerary_preview": evaluate_itinerary_output.get('itinerary', '')[:500] if evaluate_itinerary_output else '',
            },
            "comparison": {
                "are_identical": craft_itinerary_output.get('itinerary', '') == evaluate_itinerary_output.get('itinerary', '') if (craft_itinerary_output and evaluate_itinerary_output) else False,
            }
        }
        
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(output_data, f, ensure_ascii=False, indent=2)
        
        print(f"\n详细结果已保存到: {output_file}")
        
    except Exception as e:
        print(f"\n❌ 测试失败：{e}")
        import traceback
        traceback.print_exc()
        return
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(test_itinerary_language_flow())

