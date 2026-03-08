"""测试城市 Location ID 映射函数"""
import sys
sys.path.insert(0, 'src')

from agent.city_location_map import get_location_id

# 测试几个城市
test_cities = ["北京", "成都", "上海", "广州市", "深圳市", "未知城市"]

print("测试城市 Location ID 映射：")
print("=" * 60)
for city in test_cities:
    location_id = get_location_id(city)
    print(f"{city:15} -> {location_id or '未找到'}")








