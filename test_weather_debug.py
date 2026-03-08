"""测试和风天气 API 连接，诊断 404 错误问题。"""
import asyncio
import httpx
import json
import os

# 配置信息
API_KEY = os.getenv("QWEATHER_API_KEY", "85557db373c04fbba836ed84c25d2404")
API_HOST = os.getenv("QWEATHER_API_HOST", "m346h34npt.re.qweatherapi.com")

async def test_city_lookup(city_name: str):
    """测试城市查询 API"""
    print("=" * 80)
    print(f"测试 1: 城市查询 API - 查询城市: {city_name}")
    print("=" * 80)
    
    # 测试不同的 API 路径
    test_urls = [
        f"https://{API_HOST}/v2/city/lookup",
        f"https://{API_HOST}/v3/city/lookup",
        f"https://{API_HOST}/v2/city/search",
    ]
    
    params = {
        "location": city_name,
        "key": API_KEY,
        "adm": "CN",
        "lang": "zh"
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        for url in test_urls:
            print(f"\n尝试 URL: {url}")
            try:
                response = await client.get(url, params=params)
                print(f"  状态码: {response.status_code}")
                print(f"  响应头 Content-Type: {response.headers.get('Content-Type', 'N/A')}")
                
                if response.status_code == 200:
                    try:
                        data = response.json()
                        print(f"  API 业务代码: {data.get('code', 'N/A')}")
                        print(f"  API 消息: {data.get('message', 'N/A')}")
                        if data.get('location'):
                            print(f"  找到 {len(data['location'])} 个城市")
                            if len(data['location']) > 0:
                                first_city = data['location'][0]
                                print(f"  第一个城市: {first_city.get('name', 'N/A')}, ID: {first_city.get('id', 'N/A')}")
                                return first_city.get('id')
                    except json.JSONDecodeError:
                        print(f"  响应不是 JSON: {response.text[:200]}")
                else:
                    print(f"  响应内容: {response.text[:200]}")
            except Exception as e:
                print(f"  错误: {e}")
    
    return None

async def test_weather_with_location_id(location_id: str):
    """测试使用已知 location ID 查询天气"""
    print("\n" + "=" * 80)
    print(f"测试 2: 天气查询 API - 使用 Location ID: {location_id}")
    print("=" * 80)
    
    weather_url = f"https://{API_HOST}/v7/weather/7d"
    params = {
        "location": location_id,
        "key": API_KEY,
        "lang": "zh",
        "unit": "m"
    }
    
    print(f"请求 URL: {weather_url}")
    print(f"请求参数: {json.dumps(params, ensure_ascii=False, indent=2)}")
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        try:
            response = await client.get(weather_url, params=params)
            print(f"\n状态码: {response.status_code}")
            print(f"响应头: {dict(response.headers)}")
            
            if response.status_code == 200:
                try:
                    data = response.json()
                    print(f"API 业务代码: {data.get('code', 'N/A')}")
                    print(f"API 消息: {data.get('message', 'N/A')}")
                    
                    if data.get('code') == '200' and data.get('daily'):
                        print(f"✅ 成功获取天气数据！")
                        print(f"预报天数: {len(data['daily'])}")
                        return True
                    else:
                        print(f"❌ API 返回错误: {data}")
                except json.JSONDecodeError:
                    print(f"❌ 响应不是 JSON: {response.text[:500]}")
            else:
                print(f"❌ HTTP 错误: {response.status_code}")
                print(f"响应内容: {response.text[:500]}")
        except Exception as e:
            print(f"❌ 请求异常: {e}")
            import traceback
            traceback.print_exc()
    
    return False

async def test_direct_city_name(city_name: str):
    """测试直接使用城市名称查询天气（不先获取 location ID）"""
    print("\n" + "=" * 80)
    print(f"测试 3: 直接使用城市名称查询天气 - {city_name}")
    print("=" * 80)
    
    # 测试不同的 API 版本
    test_urls = [
        f"https://{API_HOST}/v7/weather/7d",
    ]
    
    params = {
        "location": city_name,  # 直接使用城市名称
        "key": API_KEY,
        "lang": "zh",
        "unit": "m"
    }
    
    async with httpx.AsyncClient(timeout=30.0) as client:
        for url in test_urls:
            print(f"\n尝试 URL: {url}")
            print(f"参数: location={city_name}")
            try:
                response = await client.get(url, params=params)
                print(f"状态码: {response.status_code}")
                
                if response.status_code == 200:
                    try:
                        data = response.json()
                        print(f"API 业务代码: {data.get('code', 'N/A')}")
                        print(f"API 消息: {data.get('message', 'N/A')}")
                        if data.get('code') == '200':
                            print(f"✅ 成功！")
                            return True
                    except json.JSONDecodeError:
                        print(f"响应: {response.text[:200]}")
                else:
                    print(f"响应: {response.text[:200]}")
            except Exception as e:
                print(f"错误: {e}")
    
    return False

async def main():
    """主测试函数"""
    print("和风天气 API 诊断测试")
    print(f"API Key (前8位): {API_KEY[:8]}...")
    print(f"API Host: {API_HOST}")
    
    # 测试城市：北京
    test_city = "北京"
    
    # 测试 1: 尝试获取城市 ID
    location_id = await test_city_lookup(test_city)
    
    # 测试 2: 如果获取到 location ID，测试天气查询
    if location_id:
        await test_weather_with_location_id(location_id)
    else:
        # 如果获取不到，尝试使用已知的北京 location ID
        print("\n使用已知的北京 Location ID: 101010100")
        await test_weather_with_location_id("101010100")
    
    # 测试 3: 直接使用城市名称
    await test_direct_city_name(test_city)
    
    print("\n" + "=" * 80)
    print("测试完成")
    print("=" * 80)

if __name__ == "__main__":
    asyncio.run(main())








