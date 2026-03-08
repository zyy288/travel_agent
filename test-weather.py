import requests
import json
from datetime import datetime

# ============ 配置信息（请务必修改这里！）============
API_KEY = "85557db373c04fbba836ed84c25d2404"  # ！！！请替换成你从控制台复制的真实Key！！！
LOCATION_ID = "101010100"  # 北京的城市ID
API_HOST = "m346h34npt.re.qweatherapi.com"  # 你提供的专属API Host
# =============================================

# 使用你的专属Host构造完整的API URL
API_URL = f"https://{API_HOST}/v7/weather/7d"

def get_weather_forecast():
    """
    获取和风天气7天预报数据
    """
    params = {
        "location": LOCATION_ID,
        "key": API_KEY,
        "lang": "zh",  # 返回中文
        "unit": "m"    # 公制单位
    }
    
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    
    print("=" * 60)
    print("正在测试和风天气API连接...")
    print(f"请求地址: {API_URL}")
    print(f"使用的Location ID: {LOCATION_ID}")
    print(f"使用的API Key (前8位): {API_KEY[:8] if API_KEY != '你的API_KEY' else '未修改，请替换！'}...")
    print("-" * 60)
    
    try:
        # 发送请求
        response = requests.get(API_URL, params=params, headers=headers, timeout=15)
        
        # 打印详细的调试信息（非常重要）
        print(f"HTTP 状态码: {response.status_code}")
        print(f"响应内容类型: {response.headers.get('Content-Type', 'Unknown')}")
        
        # 尝试解析响应内容
        try:
            response_data = response.json()
            print("成功解析响应为JSON格式")
            
            # 打印API返回的业务状态信息
            if "code" in response_data:
                print(f"API业务代码: {response_data['code']}")
            if "message" in response_data:
                print(f"API消息: {response_data['message']}")
                
            print("-" * 60)
            
            # 根据状态码处理响应
            if response.status_code == 200 and response_data.get("code") == "200":
                print("✅ API请求成功！")
                return {"success": True, "data": response_data}
            else:
                print("❌ API请求失败")
                return {"success": False, "error": response_data}
                
        except json.JSONDecodeError:
            print("⚠️ 响应不是有效的JSON格式")
            print(f"响应文本（前500字符）: {response.text[:500]}...")
            return {"success": False, "error": "Invalid JSON response", "text": response.text[:500]}
            
    except requests.exceptions.Timeout:
        print("❌ 请求超时，请检查网络连接")
        return {"success": False, "error": "Request timeout"}
    except requests.exceptions.ConnectionError:
        print("❌ 连接错误，请检查网络或API Host地址")
        return {"success": False, "error": "Connection error"}
    except Exception as e:
        print(f"❌ 发生未知错误: {str(e)}")
        return {"success": False, "error": str(e)}

def display_weather_data(weather_data):
    """
    格式化显示天气预报信息
    """
    if not weather_data or "daily" not in weather_data:
        print("没有可显示的天气数据")
        return
    
    daily_forecasts = weather_data["daily"]
    
    print("\n" + "=" * 70)
    print(f"北京未来7天天气预报")
    if "updateTime" in weather_data:
        print(f"数据更新时间: {weather_data['updateTime']}")
    else:
        print(f"查询时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print("=" * 70)
    
    # 表头
    header_format = "{:<12} {:<6} {:<8} {:<10} {:<14} {:<10} {:<12}"
    print(header_format.format("日期", "星期", "白天", "夜间", "温度(℃)", "降水(mm)", "风向风力"))
    print("-" * 70)
    
    # 数据行
    for day in daily_forecasts:
        date_str = day["fxDate"]
        try:
            week_day = datetime.strptime(date_str, "%Y-%m-%d").strftime("%a")
        except:
            week_day = "N/A"
        
        day_weather = day.get("textDay", "N/A")
        night_weather = day.get("textNight", "N/A")
        temp_range = f"{day.get('tempMin', 'N/A')}~{day.get('tempMax', 'N/A')}"
        precip = day.get("precip", "0")
        wind_info = f"{day.get('windDirDay', 'N/A')}{day.get('windScaleDay', 'N/A')}级"
        
        print(header_format.format(
            date_str, week_day, day_weather, night_weather,
            temp_range, precip, wind_info
        ))
    
    print("=" * 70)
    
    # 显示最近3天的简要分析
    if len(daily_forecasts) >= 3:
        print("\n【最近3天天气概要】")
        day_names = ["今天", "明天", "后天"]
        for i in range(3):
            day = daily_forecasts[i]
            print(f"{day_names[i]}: {day['textDay']}，{day['tempMin']}~{day['tempMax']}℃，"
                  f"{day['windDirDay']}风{day['windScaleDay']}级")

def save_to_file(data, filename=None):
    """
    将数据保存到JSON文件
    """
    if not filename:
        filename = f"weather_data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    
    try:
        with open(filename, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"\n✅ 完整响应数据已保存到文件: {filename}")
        return True
    except Exception as e:
        print(f"\n❌ 保存文件失败: {str(e)}")
        return False

def main():
    """
    主函数
    """
    # 检查API Key是否已修改
    if API_KEY == "你的API_KEY":
        print("⚠️  警告：你还没有修改API_KEY！")
        print("请将代码第8行的 '你的API_KEY' 替换为从和风天气控制台获取的真实Key")
        return
    
    # 获取天气数据
    result = get_weather_forecast()
    
    # 处理结果
    if result["success"]:
        # 显示天气数据
        display_weather_data(result["data"])
        
        # 询问是否保存完整数据
        save_choice = input("\n是否保存完整的API响应数据到JSON文件？(y/n): ").strip().lower()
        if save_choice == 'y':
            save_to_file(result["data"])
    else:
        print(f"\n❌ 获取天气数据失败: {result.get('error', '未知错误')}")
        
        # 给出排查建议
        print("\n【故障排查建议】")
        print("1. 确认API_KEY完全正确（建议从控制台直接复制）")
        print("2. 登录控制台检查账户额度是否充足")
        print("3. 确认API Host配置正确，且当前IP有访问权限")
        print("4. 如果仍失败，请将上方所有调试信息提供给技术支持")

if __name__ == "__main__":
    main()