"""批量对比 Deepseek 与 Kimi 在相同行程需求下的行程质量得分分布。

运行方式（在项目根目录）：

    python model_score_distribution_test.py

前置条件：
- 已在环境变量中配置好：
  - DEEPSEEK_API_KEY（Deepseek）
  - DASHSCOPE_API_KEY（Kimi + Qwen 评分）
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Dict, List

import matplotlib.pyplot as plt

from api_server import format_user_request
from src.agent.evaluator import evaluate_itinerary_quality
from src.agent.graph import Context, State, graph


def _get_total_score(evaluation: Dict) -> float:
    """兼容中英文键名，从评分结果中读取总分。"""
    if not isinstance(evaluation, dict):
        return 0.0
    # 中文 "总分" 或英文 "totalScore"
    return float(evaluation.get("总分") or evaluation.get("totalScore") or 0.0)


async def run_single_trial(
    trial_index: int,
    form_data: Dict,
    preferred_language: str = "zh",
    deep_thinking: bool = False,
) -> Dict[str, float]:
    """执行一次试验：通过完整工作流生成行程，并分别提取 Deepseek 与 Kimi 的得分。

    注意：这里不直接把提示词喂给模型，而是严格走 `graph` 预定义的节点流程：
    - `parse_trip_request` 提取偏好
    - `query_train_tickets` / `fetch_city_recommendations` / `plan_routes` / `query_weather`
    - `craft_itinerary` 内部并行调用 Deepseek 和 Kimi 生成行程单
    - 最后我们基于 `generated_itineraries` 重新调用统一评分器打分
    """

    print(f"\n===== 开始第 {trial_index + 1} 次试验 =====")

    # 1. 构造与前端一致的 user_request 文本
    user_request = format_user_request(form_data, preferred_language=preferred_language)

    # 2. 构造 Context，并调用 LangGraph 工作流（非流式）
    context = Context(
        deep_thinking=deep_thinking,
        preferred_language=preferred_language,
    )

    initial_state = State(
        user_request=user_request,
        conversation_round=0,
    )

    start_time = time.time()
    result_state = await graph.ainvoke(
        initial_state,
        config={"configurable": context},
    )
    total_duration = time.time() - start_time

    # 3. 从最终状态中拿到两份行程单（由 craft_itinerary 生成）
    generated_itineraries = result_state.get("generated_itineraries") or []
    if not generated_itineraries:
        raise RuntimeError("本次工作流未生成任何行程单（generated_itineraries 为空）")

    # 按模型名聚合，确保拿到 Deepseek 和 Kimi 各一份
    by_model: Dict[str, Dict] = {}
    for item in generated_itineraries:
        model_name = item.get("model")
        if not model_name or model_name in by_model:
            continue
        by_model[model_name] = item

    if "deepseek" not in by_model or "kimi" not in by_model:
        raise RuntimeError(f"期望同时包含 deepseek 与 kimi 的行程单，但得到: {list(by_model.keys())}")

    # 4. 使用统一的 Qwen 评分器对两份行程单分别打分
    trip_preferences = result_state.get("trip_preferences") or {}

    deepseek_item = by_model["deepseek"]
    kimi_item = by_model["kimi"]

    deepseek_eval, kimi_eval = await asyncio.gather(
        evaluate_itinerary_quality(
            itinerary_text=deepseek_item["content"],
            craft_itinerary_duration_seconds=float(deepseek_item.get("duration_seconds") or total_duration),
            user_request=user_request,
            trip_preferences=trip_preferences,
            language=preferred_language,
        ),
        evaluate_itinerary_quality(
            itinerary_text=kimi_item["content"],
            craft_itinerary_duration_seconds=float(kimi_item.get("duration_seconds") or total_duration),
            user_request=user_request,
            trip_preferences=trip_preferences,
            language=preferred_language,
        ),
    )

    deepseek_score = _get_total_score(deepseek_eval)
    kimi_score = _get_total_score(kimi_eval)

    print(f"Deepseek 得分: {deepseek_score:.2f}")
    print(f"Kimi     得分: {kimi_score:.2f}")

    return {
        "deepseek": deepseek_score,
        "kimi": kimi_score,
    }


async def main(
    num_trials: int = 20,
) -> None:
    """主流程：在固定需求下，通过完整工作流跑 num_trials 次，并画出 Deepseek / Kimi 得分分布图。"""

    # 固定表单数据（与前端 TravelRequest 保持一致字段）
    form_data: Dict[str, str] = {
        "origin_city": "北京",
        "destination_city": "上海",
        "start_date": "2026-03-10",
        "end_date": "2026-03-14",
        "days": "4",  # 前端是“停留 N 天”，这里按 4 天处理
        "people": "2",
        "budget": "10000",
        "hotel_preferences": "尽量连锁酒店",
        "food_preferences": "漂亮饭",
        "must_visit": "外滩",
        "interests": "网红打卡，情侣同行",
    }
    preferred_language = "zh"
    deep_thinking = False

    deepseek_scores: List[float] = []
    kimi_scores: List[float] = []

    for i in range(num_trials):
        result = await run_single_trial(
            trial_index=i,
            form_data=form_data,
            preferred_language=preferred_language,
            deep_thinking=deep_thinking,
        )
        deepseek_scores.append(result["deepseek"])
        kimi_scores.append(result["kimi"])

    print("\n===== 所有试验完成 =====")
    print("Deepseek 得分列表：", deepseek_scores)
    print("Kimi     得分列表：", kimi_scores)

    # 保存原始数据到 JSON，方便后续分析
    output_dir = Path("model_score_analysis")
    output_dir.mkdir(exist_ok=True)
    data_path = output_dir / "deepseek_kimi_scores.json"
    with data_path.open("w", encoding="utf-8") as f:
        json.dump(
            {
                "num_trials": num_trials,
                "preferred_language": preferred_language,
                "deep_thinking": deep_thinking,
                "deepseek_scores": deepseek_scores,
                "kimi_scores": kimi_scores,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    print(f"✓ 评分数据已保存到: {data_path.resolve()}")

    # 绘制分布图（直方图 + 箱线图）
    plt.figure(figsize=(10, 5))

    # 1) 直方图对比
    plt.subplot(1, 2, 1)
    bins = 10
    plt.hist(deepseek_scores, bins=bins, alpha=0.6, label="Deepseek", color="#1f77b4")
    plt.hist(kimi_scores, bins=bins, alpha=0.6, label="Kimi", color="#ff7f0e")
    plt.xlabel("评分")
    plt.ylabel("频数")
    plt.title("Deepseek vs Kimi 评分直方图")
    plt.legend()

    # 2) 箱线图对比
    plt.subplot(1, 2, 2)
    plt.boxplot(
        [deepseek_scores, kimi_scores],
        labels=["Deepseek", "Kimi"],
        patch_artist=True,
        boxprops=dict(facecolor="#1f77b4", alpha=0.5),
    )
    plt.ylabel("评分")
    plt.title("Deepseek vs Kimi 评分箱线图")

    plt.tight_layout()
    fig_path = output_dir / "deepseek_kimi_score_distribution.png"
    plt.savefig(fig_path, dpi=150)
    print(f"✓ 评分分布图已保存到: {fig_path.resolve()}")


if __name__ == "__main__":
    asyncio.run(main())


