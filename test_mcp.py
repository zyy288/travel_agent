"""Test script to check 12306 MCP server connection."""
import asyncio
import httpx
from agent.tools.tool import MCP_SERVERS, call_mcp_tool, MCPToolError

async def test_rail_mcp():
    """Test the 12306 MCP server connection."""
    print("Testing 12306 MCP server...")
    print(f"URL: {MCP_SERVERS['rail'].url}")
    print(f"Transport: {MCP_SERVERS['rail'].transport}")
    
    # Test basic connection
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            # Try the base URL
            response = await client.get(MCP_SERVERS['rail'].url)
            print(f"Base URL Status: {response.status_code}")
            print(f"Content-Type: {response.headers.get('content-type', 'N/A')}")
    except Exception as e:
        print(f"Base URL test failed: {e}")
    
    # Try with /sse suffix
    try:
        sse_url = MCP_SERVERS['rail'].url + "/sse"
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(sse_url)
            print(f"\nSSE URL Status: {response.status_code}")
            print(f"Content-Type: {response.headers.get('content-type', 'N/A')}")
    except Exception as e:
        print(f"SSE URL test failed: {e}")
    
    # Try actual MCP call
    print("\nTrying actual MCP tool call...")
    try:
        response = await call_mcp_tool("rail", arguments={
            "from_city": "北京",
            "to_city": "上海",
            "date": "2025-12-10"
        })
        print(f"Success! Response: {response.text[:200] if response.text else 'No text'}")
    except MCPToolError as e:
        print(f"MCP Tool Error: {e}")
    except Exception as e:
        print(f"Unexpected error: {type(e).__name__}: {e}")

if __name__ == "__main__":
    asyncio.run(test_rail_mcp())




















