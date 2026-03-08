from __future__ import annotations

import importlib
import json
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator, Dict, Optional

try:
    _session_module = importlib.import_module("mcp.client.session")
    _sse_module = importlib.import_module("mcp.client.sse")
    _types_module = importlib.import_module("mcp.types")
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "mcp client dependencies are missing. Install `modelcontextprotocol` extras first."
    ) from exc

import asyncio
import httpx
from dotenv import load_dotenv

load_dotenv()

ClientSession = _session_module.ClientSession
sse_client = _sse_module.sse_client
CallToolResult = _types_module.CallToolResult
ContentBlock = _types_module.ContentBlock
TextContent = _types_module.TextContent


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class MCPServerConfig:
    """Configuration for an MCP server endpoint."""

    name: str
    url: str
    transport: str = "sse"
    default_tool: str | None = None
    headers: dict[str, str] | None = None


@dataclass(slots=True)
class MCPToolResponse:
    """Normalized result for downstream consumption."""

    text: str | None
    structured: dict[str, Any] | None
    raw: CallToolResult | None = None


class MCPToolError(RuntimeError):
    """Wrapper for MCP invocation failures."""


MCP_SERVERS: dict[str, MCPServerConfig] = {
    "gaode": MCPServerConfig(
        name="gaode",
        url="https://mcp.amap.com/sse?key=0f063faeab51c6f5ca4d24cf0a43f837",
    ),
    "rail": MCPServerConfig(
        name="12306-mcp",
        url="https://mcp.api-inference.modelscope.net/4d3d5409654041/sse",
    ),
    "zhipu": MCPServerConfig(
        name="zhipu-web-search-sse",
        url="https://open.bigmodel.cn/api/mcp/web_search/sse?Authorization=593eba5eb0d543caa91d367e63000240.c0K0oITbivtvmcSV",
    ),
}


@asynccontextmanager
async def _connect(server: MCPServerConfig, timeout: float = 30.0) -> AsyncIterator[ClientSession]:
    """Create an initialized MCP client session with timeout and error handling."""

    if server.transport != "sse":
        raise MCPToolError(f"Unsupported transport: {server.transport}")

    try:
        # sse_client 期望接收数字类型的 timeout，内部会创建 httpx.Timeout
        # 不要传递 httpx.Timeout 对象，直接传递数字
        async with sse_client(server.url, headers=server.headers, timeout=timeout) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                yield session
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
        error_msg = f"无法连接到 MCP 服务器 {server.name} ({server.url}): {str(exc)}"
        logger.error(error_msg)
        raise MCPToolError(error_msg) from exc
    except Exception as exc:
        error_msg = f"MCP 服务器 {server.name} 连接失败: {str(exc)}"
        logger.error(error_msg, exc_info=True)
        raise MCPToolError(error_msg) from exc


async def call_mcp_tool(
    server_key: str,
    *,
    tool_name: str | None = None,
    arguments: Dict[str, Any] | None = None,
    max_retries: int = 2,
    timeout: float = 30.0,
) -> MCPToolResponse:
    """
    Invoke a tool exposed by an MCP server and normalize the response.
    
    Args:
        server_key: MCP 服务器键名
        tool_name: 工具名称（可选）
        arguments: 工具参数
        max_retries: 最大重试次数（默认2次）
        timeout: 连接超时时间（秒，默认30秒）
    """

    if server_key not in MCP_SERVERS:
        raise MCPToolError(f"Unknown server key: {server_key}")

    server = MCP_SERVERS[server_key]
    last_exception = None
    
    # 重试机制
    for attempt in range(max_retries + 1):
        try:
            async with _connect(server, timeout=timeout) as session:
                resolved_tool = tool_name or server.default_tool
                if not resolved_tool:
                    tool_list = await session.list_tools()
                    if not tool_list.tools:
                        raise MCPToolError(f"No tools available on server {server.name}")
                    resolved_tool = tool_list.tools[0].name

                try:
                    result = await session.call_tool(resolved_tool, arguments=arguments or {})
                except Exception as exc:
                    logger.warning(
                        "Error calling MCP tool %s on %s (attempt %d/%d): %s",
                        resolved_tool,
                        server.name,
                        attempt + 1,
                        max_retries + 1,
                        str(exc)
                    )
                    if attempt < max_retries:
                        # 如果不是最后一次尝试，继续重试
                        last_exception = exc
                        await asyncio.sleep(1.0 * (attempt + 1))  # 指数退避
                        continue
                    raise MCPToolError(f"调用工具 {resolved_tool} 失败: {str(exc)}") from exc

                text_output = _render_content(result.content)
                structured = result.structuredContent
                return MCPToolResponse(text=text_output, structured=structured, raw=result)
                
        except MCPToolError:
            # MCPToolError 直接抛出，不重试
            raise
        except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout) as exc:
            last_exception = exc
            if attempt < max_retries:
                logger.warning(
                    "连接 MCP 服务器 %s 失败 (尝试 %d/%d): %s，将在 %d 秒后重试",
                    server.name,
                    attempt + 1,
                    max_retries + 1,
                    str(exc),
                    1 * (attempt + 1)
                )
                await asyncio.sleep(1.0 * (attempt + 1))  # 指数退避
                continue
            else:
                error_msg = (
                    f"无法连接到 MCP 服务器 {server.name} ({server.url})。"
                    f"可能是网络问题、服务器不可用或代理配置问题。"
                    f"错误详情: {str(exc)}"
                )
                logger.error(error_msg)
                raise MCPToolError(error_msg) from exc
        except Exception as exc:
            last_exception = exc
            if attempt < max_retries:
                logger.warning(
                    "MCP 服务器 %s 调用失败 (尝试 %d/%d): %s，将在 %d 秒后重试",
                    server.name,
                    attempt + 1,
                    max_retries + 1,
                    str(exc),
                    1 * (attempt + 1)
                )
                await asyncio.sleep(1.0 * (attempt + 1))  # 指数退避
                continue
            else:
                logger.exception("Failed to connect to MCP server %s after %d attempts", server.name, max_retries + 1)
                raise MCPToolError(f"MCP 服务器 {server.name} 连接失败: {str(exc)}") from exc
    
    # 如果所有重试都失败了
    if last_exception:
        raise MCPToolError(f"MCP 服务器 {server.name} 连接失败（已重试 {max_retries} 次）: {str(last_exception)}") from last_exception
    else:
        raise MCPToolError(f"MCP 服务器 {server.name} 连接失败")


def _render_content(content: list[ContentBlock]) -> str | None:
    """Convert heterogeneous content blocks into a newline-joined string."""

    rendered: list[str] = []
    for block in content:
        if isinstance(block, TextContent):
            rendered.append(block.text.strip())
            continue

        data = block.model_dump(mode="json", exclude_none=True)
        rendered.append(json.dumps(data, ensure_ascii=False))

    if not rendered:
        return None
    return "\n".join(rendered).strip()


# Serper API 配置
SERPER_API_KEY = os.getenv("SERPER_API_KEY", "4d95a69ab85b8634fface7a162c2409ee6a336e0")
SERPER_API_URL = "https://google.serper.dev/images"


async def search_images_with_serper(
    query: str,
    num_results: int = 10,
) -> list[Dict[str, Any]]:
    """
    使用 Serper API 搜索图片
    
    Args:
        query: 搜索查询字符串
        num_results: 返回的图片数量（最多10个）
    
    Returns:
        图片信息列表，每个包含 title, link, imageUrl 等字段
    """
    if not SERPER_API_KEY:
        raise ValueError("SERPER_API_KEY 未配置")
    
    headers = {
        "X-API-KEY": SERPER_API_KEY,
        "Content-Type": "application/json",
    }
    
    payload = {
        "q": query,
        "num": min(num_results, 10),  # Serper 最多返回10个结果
    }
    
    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                SERPER_API_URL,
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            result = response.json()
            
            # 提取图片信息
            images = result.get("images", [])
            return images
    except httpx.HTTPStatusError as e:
        logger.error(f"Serper API 请求失败: {e.response.status_code} - {e.response.text}")
        raise
    except Exception as e:
        logger.error(f"Serper 图片搜索失败: {e}")
        raise