"""快速验证 LangGraph context 传递问题"""

import asyncio
import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
project_root = Path(__file__).parent
src_path = project_root / "src"
if str(src_path) not in sys.path:
    sys.path.insert(0, str(src_path))

from agent.graph import State, Context, graph


async def verify_context():
    """验证 context 是否正确传递到节点"""
    
    print("=" * 80)
    print("验证 LangGraph Context 传递")
    print("=" * 80)
    
    # 创建简单的 State
    state = State(
        user_request="测试",
        conversation_round=0,
        trip_preferences={
            "origin_city": "北京",
            "destination_city": "苏州",
        },
        ticket_notes="测试数据",
        city_recommendations="测试数据",
        route_notes="测试数据",
        weather_info="测试数据",
    )
    
    # 创建 Context，设置语言为英文
    context: Context = {
        "preferred_language": "en",
        "deep_thinking": False,
        "itinerary_detail_level": "medium",
    }
    
    print(f"\n传入的 context: {context}")
    print(f"preferred_language: {context.get('preferred_language')}")
    print("\n开始执行 graph...")
    print("-" * 80)
    
    # 执行 graph，只运行到 craft_itinerary 节点
    try:
        async for state_update in graph.astream(state, config={"configurable": context}):
            if isinstance(state_update, dict):
                for node_name, node_state in state_update.items():
                    if node_name == "craft_itinerary":
                        print(f"\n✅ 到达 craft_itinerary 节点")
                        print(f"   查看上面的 [DEBUG] 输出，确认 runtime.context 的值")
                        # 提前退出，不需要完整执行
                        return
    except Exception as e:
        print(f"\n❌ 执行出错: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(verify_context())








