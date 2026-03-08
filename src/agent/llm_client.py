from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx
from dotenv import load_dotenv


logger = logging.getLogger(__name__)


load_dotenv()


class DeepseekConfigurationError(RuntimeError):
    """Raised when Deepseek credentials are missing."""


class KimiConfigurationError(RuntimeError):
    """Raised when Kimi credentials are missing."""


@dataclass(slots=True)
class DeepseekResponse:
    """Container for Deepseek responses."""

    content: str
    raw: Dict[str, Any]


@dataclass(slots=True)
class KimiResponse:
    """Container for Kimi responses."""

    content: str
    raw: Dict[str, Any]


class DeepseekChatClient:
    """Minimal async client for Deepseek Chat completions."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 45.0,
    ) -> None:
        self._api_key = api_key or os.getenv("DEEPSEEK_API_KEY")
        self._base_url = (base_url or os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/v1")).rstrip("/")
        self._model = model or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self._timeout = httpx.Timeout(timeout)

        if not self._api_key:
            raise DeepseekConfigurationError("Missing DEEPSEEK_API_KEY in environment.")

    @property
    def _chat_endpoint(self) -> str:
        if self._base_url.endswith("/chat/completions"):
            return self._base_url
        return f"{self._base_url}/chat/completions"

    async def generate(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 1024,
        response_format: Dict[str, Any] | None = None,
        extra_params: Dict[str, Any] | None = None,
    ) -> DeepseekResponse:
        """Call Deepseek chat completion endpoint asynchronously."""

        payload: Dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if response_format:
            payload["response_format"] = response_format
        if extra_params:
            payload.update(extra_params)

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            response = await client.post(self._chat_endpoint, headers=headers, json=payload)
            
            # 特殊处理 402 Payment Required 错误
            if response.status_code == 402:
                error_msg = (
                    "DeepSeek API 返回 402 错误（需要付费）。"
                    "请检查您的 API 密钥是否有效，或账户余额是否充足。"
                )
                raise DeepseekConfigurationError(error_msg)
            
            response.raise_for_status()
            data = response.json()

        choice = data["choices"][0]
        content = choice["message"]["content"].strip()
        
        # 检查是否因为 max_tokens 限制而被截断
        finish_reason = choice.get("finish_reason", "")
        if finish_reason == "length":
            # 如果是因为长度限制被截断，在内容末尾添加提示
            content += "\n\n[注意：内容因长度限制被截断，可能不完整]"
        
        return DeepseekResponse(content=content, raw=data)

    async def generate_json(
        self,
        messages: List[Dict[str, str]],
        schema_name: str,
        schema: Dict[str, Any],
        *,
        temperature: float = 0.2,
        max_tokens: int = 800,
    ) -> Dict[str, Any]:
        """Ask Deepseek to return JSON that conforms to a schema."""

        response_format = {
            "type": "json_schema",
            "json_schema": {
                "name": schema_name,
                "schema": schema,
            },
        }

        try:
            response = await self.generate(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
            )
        except httpx.HTTPStatusError as exc:
            if exc.response is None or exc.response.status_code != 400:
                raise

            schema_hint = json.dumps(schema, ensure_ascii=False, indent=2)
            fallback_messages = messages + [
                {
                    "role": "system",
                    "content": (
                        "请严格输出一个 JSON 对象，字段必须符合以下模式，不要添加其他说明：\n"
                        f"{schema_hint}"
                    ),
                }
            ]
            response = await self.generate(
                fallback_messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )

        return self._safe_json_loads(response.content)

    @staticmethod
    def _safe_json_loads(raw: str) -> Dict[str, Any]:
        """Attempt to parse JSON, falling back to extracting best-effort payload."""

        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            trimmed = DeepseekChatClient._extract_json_substring(raw)
            if not trimmed:
                raise
            return json.loads(trimmed)

    @staticmethod
    def _extract_json_substring(raw: str) -> str | None:
        """Return first balanced JSON object found in string."""

        stack: list[int] = []
        start = -1
        for idx, ch in enumerate(raw):
            if ch == "{":
                if not stack:
                    start = idx
                stack.append(idx)
            elif ch == "}":
                if stack:
                    stack.pop()
                    if not stack and start != -1:
                        return raw[start : idx + 1]
        return None


class KimiChatClient:
    """Minimal async client for Kimi Chat completions via DashScope API."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 300.0,  # 增加到 300 秒，因为 Kimi thinking 模型生成时间较长
    ) -> None:
        self._api_key = api_key or os.getenv("DASHSCOPE_API_KEY")
        self._base_url = (
            base_url or os.getenv("KIMI_API_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1")
        ).rstrip("/")
        self._model = model or os.getenv("KIMI_MODEL", "kimi-k2-thinking")
        self._timeout = httpx.Timeout(timeout)

        if not self._api_key:
            raise KimiConfigurationError("Missing DASHSCOPE_API_KEY in environment.")

    @property
    def _chat_endpoint(self) -> str:
        if self._base_url.endswith("/chat/completions"):
            return self._base_url
        return f"{self._base_url}/chat/completions"

    async def generate(
        self,
        messages: List[Dict[str, str]],
        *,
        temperature: float = 0.4,
        max_tokens: int = 1024,
        response_format: Dict[str, Any] | None = None,
        extra_params: Dict[str, Any] | None = None,
        stream: bool = True,  # Kimi thinking 模型默认使用流式响应
    ) -> KimiResponse:
        """Call Kimi chat completion endpoint asynchronously."""

        payload: Dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if response_format:
            payload["response_format"] = response_format
        if extra_params:
            payload.update(extra_params)

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        async with httpx.AsyncClient(timeout=self._timeout) as client:
            if stream:
                # 流式响应处理
                content = ""
                reasoning_content = ""
                is_answering = False
                full_data = {"choices": [{"message": {"content": ""}, "finish_reason": ""}]}
                
                async with client.stream("POST", self._chat_endpoint, headers=headers, json=payload) as response:
                    # 特殊处理 402 Payment Required 错误
                    if response.status_code == 402:
                        error_msg = (
                            "Kimi API 返回 402 错误（需要付费）。"
                            "请检查您的 API 密钥是否有效，或账户余额是否充足。"
                        )
                        raise KimiConfigurationError(error_msg)
                    
                    response.raise_for_status()
                    
                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        
                        # 处理 SSE 格式：移除 "data: " 前缀
                        if line.startswith("data: "):
                            line = line[6:].strip()
                        elif line.startswith("data:"):
                            line = line[5:].strip()
                        
                        # 检查是否结束
                        if line == "[DONE]" or line.strip() == "[DONE]":
                            break
                        
                        # 跳过空行
                        if not line:
                            continue
                        
                        try:
                            chunk_data = json.loads(line)
                            if "choices" in chunk_data and len(chunk_data["choices"]) > 0:
                                choice = chunk_data["choices"][0]
                                delta = choice.get("delta", {})
                                
                                # 处理思考内容（reasoning_content）
                                if "reasoning_content" in delta and delta["reasoning_content"]:
                                    if not is_answering:
                                        reasoning_content += delta["reasoning_content"]
                                
                                # 处理实际回复内容（content）
                                if "content" in delta and delta["content"]:
                                    if not is_answering:
                                        is_answering = True
                                    content += delta["content"]
                                
                                # 更新 finish_reason
                                if "finish_reason" in choice and choice["finish_reason"]:
                                    full_data["choices"][0]["finish_reason"] = choice["finish_reason"]
                        except json.JSONDecodeError as e:
                            # 记录无法解析的行，但不中断流程
                            logger.debug(f"无法解析 SSE 行: {line[:100]}, 错误: {e}")
                            continue
                        except Exception as e:
                            # 记录其他错误，但不中断流程
                            logger.warning(f"处理 SSE 数据时出错: {e}, 行: {line[:100]}")
                            continue
                
                # 清理内容
                content = content.strip()
                finish_reason = full_data["choices"][0].get("finish_reason", "")
                
                # 检查是否因为 max_tokens 限制而被截断
                if finish_reason == "length":
                    content += "\n\n[注意：内容因长度限制被截断，可能不完整]"
                
                full_data["choices"][0]["message"]["content"] = content
                return KimiResponse(content=content, raw=full_data)
            else:
                # 非流式响应处理（原有逻辑）
                response = await client.post(self._chat_endpoint, headers=headers, json=payload)
                
                # 特殊处理 402 Payment Required 错误
                if response.status_code == 402:
                    error_msg = (
                        "Kimi API 返回 402 错误（需要付费）。"
                        "请检查您的 API 密钥是否有效，或账户余额是否充足。"
                    )
                    raise KimiConfigurationError(error_msg)
                
                response.raise_for_status()
                data = response.json()

                choice = data["choices"][0]
                content = choice["message"]["content"].strip()
                
                # 检查是否因为 max_tokens 限制而被截断
                finish_reason = choice.get("finish_reason", "")
                if finish_reason == "length":
                    # 如果是因为长度限制被截断，在内容末尾添加提示
                    content += "\n\n[注意：内容因长度限制被截断，可能不完整]"
                
                return KimiResponse(content=content, raw=data)

