# 修复评测结果键名兼容性问题

## 问题描述

在 `src/agent/graph.py` 的 `evaluate_itinerary` 函数中，代码使用中文键名（如 `"总分"`、`"满分"`、`"得分"`）来读取评测结果。但英文评测返回的键名是英文的（如 `"totalScore"`、`"maxScore"`、`"score"`），导致在工作流中英文评测显示0分。

## 需要修复的位置

在 `src/agent/graph.py` 中需要修复以下位置：

### 1. 添加辅助函数（在文件开头，在 `evaluate_itinerary` 函数之前）

```python
def _get_evaluation_score(evaluation: Dict[str, Any], key_type: str = "total") -> float:
    """
    兼容中英文评测结果的键名，获取评分值。
    
    Args:
        evaluation: 评测结果字典
        key_type: 键名类型，可选值：
            - "total": 总分
            - "max": 满分
            - "score": 得分（用于详情中的得分）
    
    Returns:
        评分值，如果找不到则返回0.0（total/max）或默认值
    """
    if key_type == "total":
        return evaluation.get("totalScore") or evaluation.get("总分", 0.0)
    elif key_type == "max":
        return evaluation.get("maxScore") or evaluation.get("满分", 100.0)
    elif key_type == "score":
        return evaluation.get("score") or evaluation.get("得分", 0.0)
    else:
        return 0.0
```

### 2. 修复位置1：第2131行附近（显示评分结果）

**原代码：**
```python
total_score = evaluation.get("总分", 0.0)
max_score = evaluation.get("满分", 100.0)
```

**修改为：**
```python
total_score = _get_evaluation_score(evaluation, "total")
max_score = _get_evaluation_score(evaluation, "max")
```

### 3. 修复位置2：第2150行附近（各要点得分详情）

**原代码：**
```python
total = score_data.get("总分", 0.0)
```

**修改为：**
```python
total = score_data.get("totalScore") or score_data.get("总分", 0.0)
```

### 4. 修复位置3：第2158行附近（选择最佳行程单）

**原代码：**
```python
key=lambda x: x["evaluation"].get("总分", 0.0)
```

**修改为：**
```python
key=lambda x: _get_evaluation_score(x["evaluation"], "total")
```

### 5. 修复位置4：第2210-2211行附近（保存评分结果到JSON）

**原代码：**
```python
"总分": evaluation.get("总分", 0.0),
"满分": evaluation.get("满分", 100.0),
```

**修改为：**
```python
"总分": _get_evaluation_score(evaluation, "total"),
"满分": _get_evaluation_score(evaluation, "max"),
```

### 6. 修复位置5：第2218行附近（最终选择得分）

**原代码：**
```python
"得分": best_evaluation.get("总分", 0.0),
```

**修改为：**
```python
"得分": _get_evaluation_score(best_evaluation, "total"),
```

### 7. 修复位置6：第2141-2142行附近（评分详情显示）

**原代码：**
```python
score = detail.get("得分", 0.0)
max_item_score = detail.get("满分", 10.0)
```

**修改为：**
```python
score = _get_evaluation_score(detail, "score")
max_item_score = _get_evaluation_score(detail, "max")
```

### 8. 修复位置7：第2250-2251行附近（保存文本报告时的得分）

**原代码：**
```python
score = detail.get("得分", 0.0)
max_score = detail.get("满分", 10.0)
```

**修改为：**
```python
score = _get_evaluation_score(detail, "score")
max_score = _get_evaluation_score(detail, "max")
```

### 9. 修复位置8：第2304行附近（日志输出）

**原代码：**
```python
logger.info(f"行程质量评分完成，总分：{evaluation_result.get('总分', 0)}/100")
```

**修改为：**
```python
total = _get_evaluation_score(evaluation_result, "total")
logger.info(f"行程质量评分完成，总分：{total}/100")
```

## 验证方法

运行测试脚本验证修复：
```bash
python test_evaluator_in_workflow.py
```

这个脚本会：
1. 测试英文评测返回的键名
2. 测试中文评测返回的键名
3. 模拟 graph.py 中的代码逻辑
4. 显示问题所在和正确的处理方式

## 注意事项

- 辅助函数 `_get_evaluation_score` 应该放在 `evaluate_itinerary` 函数之前
- 确保所有使用 `"总分"`、`"满分"`、`"得分"` 的地方都被修复
- 修复后建议运行完整的测试流程验证功能正常








