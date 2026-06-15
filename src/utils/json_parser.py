"""稳健的 JSON 解析工具 — 处理 LLM 输出的各种格式"""
import json
import re
from typing import Any


def _json_default(o: Any):
    """json.dumps 的兜底编码器 — 处理 Pydantic 模型及其它非原生类型。

    LangGraph 以 Pydantic AgentState 作为状态模式，节点返回的 dict 在传给下游节点前
    会被 Pydantic 重新校验、强制转换回类型化对象（如 requirements_spec 会从 dict
    变回 RequirementsSpec 实例）。因此对这些字段调用 json.dumps 会抛
    "Object of type X is not JSON serializable"。此编码器统一兜底。
    """
    if hasattr(o, "model_dump"):
        return o.model_dump()
    if hasattr(o, "dict") and callable(getattr(o, "dict")):
        try:
            return o.dict()
        except Exception:
            pass
    return str(o)


def safe_json_dumps(obj: Any, max_len: int | None = None, **kwargs) -> str:
    """安全序列化任意对象为 JSON 字符串（支持 Pydantic 模型、嵌套对象）。

    - 自动用 _json_default 兜底，避免 Pydantic 对象导致崩溃
    - 默认 ensure_ascii=False
    - max_len 可选截断
    """
    kwargs.setdefault("ensure_ascii", False)
    kwargs.setdefault("default", _json_default)
    text = json.dumps(obj, **kwargs)
    if max_len is not None:
        return text[:max_len]
    return text


def safe_parse_json(content: str) -> dict | None:
    """从 LLM 输出中稳健提取 JSON 对象

    尝试策略：
    1. 直接解析
    2. 提取 ```json ... ``` 代码块
    3. 提取 ``` ... ``` 代码块
    4. 查找第一个 { 和最后一个 } 之间的内容
    5. 清理转义字符后重试
    """
    if not content or not content.strip():
        return None

    content = content.strip()

    # 策略 1: 直接解析
    try:
        return json.loads(content)
    except json.JSONDecodeError:
        pass

    # 策略 2: 提取 ```json ... ```
    match = re.search(r'```json\s*\n?(.*?)\n?```', content, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 策略 3: 提取 ``` ... ```
    match = re.search(r'```\s*\n?(.*?)\n?```', content, re.DOTALL)
    if match:
        try:
            return json.loads(match.group(1).strip())
        except json.JSONDecodeError:
            pass

    # 策略 4: 查找第一个 { 和最后一个 }
    first_brace = content.find('{')
    last_brace = content.rfind('}')
    if first_brace != -1 and last_brace > first_brace:
        try:
            return json.loads(content[first_brace:last_brace + 1])
        except json.JSONDecodeError:
            pass

    # 策略 5: 清理转义字符后重试
    cleaned = content.replace('\\n', '\n').replace('\\"', '"').replace('\\\\', '\\')
    if cleaned != content:
        try:
            return json.loads(cleaned)
        except json.JSONDecodeError:
            pass
        # 再次尝试提取 { ... }
        first_brace = cleaned.find('{')
        last_brace = cleaned.rfind('}')
        if first_brace != -1 and last_brace > first_brace:
            try:
                return json.loads(cleaned[first_brace:last_brace + 1])
            except json.JSONDecodeError:
                pass

    return None
