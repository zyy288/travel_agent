"""展示如何在实际使用中集成旅行规划质量评分功能。"""

import asyncio
import time
import json
from src.agent.evaluator import evaluate_itinerary_quality


async def craft_itinerary_with_evaluation(itinerary_text: str) -> dict:
    """
    生成旅行规划并进行质量评分。
    
    这是一个示例函数，展示如何在实际的craft_itinerary函数中集成评分功能。
    在实际使用中，您需要：
    1. 在craft_itinerary函数开始时记录开始时间
    2. 在craft_itinerary函数结束时记录结束时间
    3. 计算执行时长（毫秒）
    4. 调用evaluate_itinerary_quality进行评分
    
    Args:
        itinerary_text: 旅行规划文本
    
    Returns:
        包含行程和评分结果的字典
    """
    
    # 模拟craft_itinerary的执行过程
    # 在实际使用中，这里应该是真正的craft_itinerary函数调用
    
    # 记录开始时间
    start_time = time.time()
    
    # 模拟生成行程的过程（实际中这里是真正的LLM调用）
    await asyncio.sleep(0.1)  # 模拟处理时间
    
    # 记录结束时间
    end_time = time.time()
    
    # 计算执行时长（秒）
    duration_seconds = end_time - start_time
    
    # 进行质量评分
    evaluation_result = await evaluate_itinerary_quality(
        itinerary_text=itinerary_text,
        craft_itinerary_duration_seconds=duration_seconds,
    )
    
    return {
        "itinerary": itinerary_text,
        "evaluation": evaluation_result,
        "duration_seconds": duration_seconds,
    }


async def example_usage():
    """使用示例。"""
    
    # 示例旅行规划
    sample_itinerary = """
# 上海2日游行程规划

## 行程概览
- 出发城市：北京
- 目的地：上海
- 出行日期：2024-04-10
- 停留天数：2天

## Day 1 - 经典景点

### 上午（9:00-12:00）
- 从北京南站乘坐G1次高铁（08:00发车，12:30抵达上海虹桥站）
- 抵达后前往酒店办理入住（推荐：外滩附近酒店，约500元/晚）

### 下午（14:00-17:00）
- 游览外滩（免费，开放时间：全天）
- 参观东方明珠（门票：180元，学生票：90元，开放时间：8:00-21:30）

### 晚上（18:00-21:00）
- 在南京路步行街品尝上海小吃（人均消费：60-100元）
- 推荐：南翔馒头店（人均：50-80元）

## Day 2 - 文化体验

### 上午（9:00-12:00）
- 游览豫园（门票：40元，开放时间：8:30-17:30）
- 注意：4月为春季，可欣赏春景

### 下午（14:00-17:00）
- 参观上海博物馆（免费，需预约，开放时间：9:00-17:00）
- 游览田子坊（免费，开放时间：全天）

### 晚上（18:00-21:00）
- 在新天地体验夜生活（人均消费：150-300元）
- 前往上海虹桥站乘坐G2次高铁返程（19:30发车，23:50抵达北京南站）

## 预算明细

### 交通费用
- 往返高铁：二等座 553元 × 2 = 1106元

### 住宿费用
- 酒店：500元/晚 × 1晚 = 500元

### 门票费用
- 东方明珠：180元
- 豫园：40元
- 总计：220元

### 餐饮费用
- 每日餐饮预算：120元/天 × 2天 = 240元
- 推荐本地小吃街，人均30-50元可控制成本

### 其他费用
- 市内交通（地铁/公交）：30元
- 购物备用金：300元
- 应急备用金：200元

### 总预算
- 总计：2596元
- 建议准备：2800元（含备用金）

## 注意事项
1. 所有景点需提前预约，建议提前3-7天预约
2. 4月为春季，注意天气变化
3. 控制购物和餐饮预算，避免超支
4. 建议购买上海交通卡，方便乘坐公共交通
"""
    
    print("开始生成旅行规划并进行质量评分...")
    print("=" * 60)
    
    # 执行生成和评分
    result = await craft_itinerary_with_evaluation(sample_itinerary)
    
    # 打印结果
    print("\n旅行规划：")
    print(result["itinerary"][:200] + "...")
    print("\n执行时长：", f"{result['duration_seconds']:.2f} 秒")
    print("\n质量评分结果：")
    print(json.dumps(result["evaluation"], ensure_ascii=False, indent=2))
    print("=" * 60)


if __name__ == "__main__":
    asyncio.run(example_usage())

