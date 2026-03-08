# LangGraph Context 传递问题修复指南

## 问题确认

**核心问题**：LangGraph 可能没有正确传递 `runtime.context`，导致 `ctx.get("preferred_language", "zh")` 返回默认值 `"zh"`，即使设置了 `preferred_language: "en"`。

## 验证步骤

### 1. 运行测试查看调试输出

运行 `test_itinerary_language_flow.py`，查看调试输出：

```bash
python test_itinerary_language_flow.py
```

**关键检查点**：
- 查找 `[DEBUG] craft_itinerary: runtime.context=...` 输出
- 查找 `[DEBUG] craft_itinerary: preferred_language=...` 输出

**预期结果**：
- ✅ 如果看到 `runtime.context={'preferred_language': 'en', ...}` 和 `preferred_language=en`，说明 context 传递正常
- ❌ 如果看到 `runtime.context={}` 或 `preferred_language=zh`，说明 context 没有正确传递

### 2. 快速验证脚本

也可以运行简化的验证脚本：

```bash
python verify_context.py
```

## 如果确认是 Context 传递问题

### 修复方案 1：检查 LangGraph 版本和配置

确保使用正确版本的 LangGraph，并且 graph 定义正确：

```python
graph = (
    StateGraph(State, context_schema=Context)  # 确保有 context_schema
    # ...
)
```

### 修复方案 2：添加 Fallback 机制（临时方案）

如果 LangGraph 确实无法正确传递 context，可以添加 fallback 机制，从 config 中直接获取：

```python
async def craft_itinerary(state: State, runtime: Runtime[Context]) -> Dict[str, Any]:
    # 尝试从 runtime.context 获取
    ctx = runtime.context or {}
    language = ctx.get("preferred_language")
    
    # 如果 runtime.context 为空，尝试从 runtime.config 获取（fallback）
    if not language:
        config = getattr(runtime, 'config', None)
        if config and 'configurable' in config:
            language = config['configurable'].get('preferred_language', 'zh')
        else:
            language = 'zh'
    
    is_english = language.lower().startswith("en")
    # ...
```

### 修复方案 3：通过 State 传递（不推荐，但可行）

如果 context 传递确实有问题，可以考虑将 `preferred_language` 存储在 State 中：

1. 在 State 中添加 `preferred_language` 字段
2. 在第一个节点中从 context 读取并设置到 state
3. 后续节点从 state 中读取

## 下一步

1. **先运行测试**：运行 `test_itinerary_language_flow.py` 查看调试输出
2. **确认问题**：根据调试输出确认是否是 context 传递问题
3. **应用修复**：如果是，根据上述方案进行修复








