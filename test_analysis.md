# 测试差异分析：为什么 test_english_itinerary.py 能正常工作而 test_itinerary_language_flow.py 不能

## 关键差异

### 1. test_english_itinerary.py（能正常工作）
- **调用方式**：直接调用 `craft_itinerary(state, runtime)` 函数
- **Runtime 对象**：创建了一个 `MockRuntime` 对象，直接设置 `self.context = context`
- **Context 传递**：`runtime.context` 直接等于传入的 context 字典
- **执行路径**：绕过 LangGraph 的完整流程，直接执行 `craft_itinerary` 节点

```python
class MockRuntime:
    def __init__(self, context: Context):
        self.context = context

runtime = MockRuntime(context)
result = await craft_itinerary(state, runtime)
```

### 2. test_itinerary_language_flow.py（不能正常工作）
- **调用方式**：使用 `graph.astream(state, config={"configurable": context})` 执行完整的 graph
- **Runtime 对象**：由 LangGraph 自动创建和管理
- **Context 传递**：通过 `config={"configurable": context}` 传递，LangGraph 应该会自动填充到 `runtime.context`
- **执行路径**：经过完整的 graph 流程，包括 `route_conversation` → `parse_trip_request` → ... → `craft_itinerary` → `evaluate_itinerary`

```python
async for state_update in graph.astream(state, config={"configurable": context}):
    # ...
```

## 可能的问题原因

### 问题 1：LangGraph Context 传递机制
在 LangGraph 中，`config={"configurable": context}` 应该会自动填充到节点的 `runtime.context`。但是：
- 如果 LangGraph 的版本或配置有问题，context 可能没有正确传递
- `runtime.context` 可能是 `None` 或空字典，导致 `ctx.get("preferred_language", "zh")` 返回默认值 "zh"

### 问题 2：Context 在节点间丢失
虽然 LangGraph 应该保持 context 在节点间传递，但可能存在以下情况：
- 某些节点可能修改或重置了 context
- Context 可能在某个节点被意外清空

### 问题 3：执行路径差异
- `test_english_itinerary.py` 直接执行 `craft_itinerary`，不经过其他节点
- `test_itinerary_language_flow.py` 经过完整的 graph 流程，可能在某些节点中 context 被修改

## 验证方法

我已经在代码中添加了调试日志，可以验证：
1. `runtime.context` 在 `craft_itinerary` 节点中的实际值
2. `preferred_language` 是否正确获取

运行 `test_itinerary_language_flow.py` 时，应该能看到类似这样的输出：
```
[DEBUG] craft_itinerary: runtime.context={'preferred_language': 'en', ...}
[DEBUG] craft_itinerary: preferred_language=en, is_english=True
```

如果看到 `preferred_language=zh` 或 `runtime.context={}`，说明 context 没有正确传递。

## 解决方案

### 方案 1：确保 Context 正确传递（推荐）
检查 LangGraph 的 context 传递机制，确保 `config={"configurable": context}` 正确填充到 `runtime.context`。

### 方案 2：添加 Fallback 机制
如果 `runtime.context` 为空，尝试从其他地方获取 context（例如从 state 中保存）。

### 方案 3：直接验证
运行测试并查看调试输出，确认 context 是否正确传递。








