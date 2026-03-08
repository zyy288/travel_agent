"""工具脚本：从和风天气官方中国城市列表生成 Location ID 映射。

由于当前环境无法直接访问互联网，本脚本的核心逻辑已经实现完毕，
但实际运行时需要在有网络的环境下执行，才能下载最新的城市列表。

使用说明（在项目根目录执行）::

    python -m agent.update_city_location_map

脚本会尝试从和风官方地址下载 ``china-city-list.json``，
解析后生成 ``src/agent/generated_city_location_map.py``，
其中包含全国市级以上城市的 ``CITY_LOCATION_MAP`` 映射。
"""

from __future__ import annotations

import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, List


HEWEATHER_CITY_LIST_JSON = "http://files.heweather.com/china-city-list.json"


def _download_city_list(url: str = HEWEATHER_CITY_LIST_JSON) -> List[Dict[str, Any]]:
    """下载和风天气中国城市列表 JSON。

    返回值的结构取决于官方文件格式。根据公开示例，通常为::

        [
            {
                "id": "101270401",
                "cityEn": "Mianyang",
                "cityZh": "绵阳",
                "provinceEn": "Sichuan",
                "provinceZh": "四川",
                "countryCode": "CN",
                "lon": "104.73",
                "lat": "31.47",
            },
            ...
        ]
    """

    print(f"正在下载和风中国城市列表: {url}")
    with urllib.request.urlopen(url, timeout=30) as resp:  # type: ignore[call-arg]
        data = resp.read().decode("utf-8")

    try:
        return json.loads(data)
    except json.JSONDecodeError:
        # 某些历史版本文件可能是以每行一个 JSON 的形式存在
        lines = [line.strip() for line in data.splitlines() if line.strip()]
        return [json.loads(line) for line in lines]


def _build_city_location_map(records: List[Dict[str, Any]]) -> Dict[str, str]:
    """从官方记录构建 {城市中文名: Location ID} 映射。

    只保留市级及以上（即城市本身），不过官方列表通常已经是市级粒度。
    """

    city_map: Dict[str, str] = {}

    for item in records:
        # 尽量兼容不同字段命名
        location_id = (
            item.get("id")
            or item.get("locationId")
            or item.get("location_id")
        )
        city_zh = (
            item.get("cityZh")
            or item.get("name")
            or item.get("name_zh")
        )

        if not location_id or not city_zh:
            continue

        # 去掉“市”等后缀，兼容输入
        clean_name = (
            str(city_zh)
            .replace("市", "")
            .replace("地区", "")
            .replace("盟", "")
        )

        city_map[clean_name] = str(location_id)

    return city_map


def _write_generated_module(city_map: Dict[str, str]) -> Path:
    """将生成的映射写入 Python 模块，供运行时直接导入使用。"""

    target_path = Path(__file__).with_name("generated_city_location_map.py")

    # 为了可读性，按城市名称排序
    items = sorted(city_map.items(), key=lambda kv: kv[0])

    lines: List[str] = []
    lines.append('"""自动生成的城市到 Location ID 映射。')
    lines.append("")
    lines.append("注意：本文件由 `agent.update_city_location_map` 自动生成，请勿手动编辑。")
    lines.append('"""')
    lines.append("")
    lines.append("from __future__ import annotations")
    lines.append("")
    lines.append("# 全国市级以上城市的和风天气 Location ID 映射")
    lines.append("CITY_LOCATION_MAP: dict[str, str] = {")

    for name, loc_id in items:
        # 使用 repr 以便正确处理中文和转义
        lines.append(f"    {name!r}: {loc_id!r},")

    lines.append("}")
    lines.append("")

    content = "\n".join(lines) + "\n"
    target_path.write_text(content, encoding="utf-8")

    return target_path


def main() -> None:
    """命令行入口：下载城市列表并生成映射模块。"""

    try:
        records = _download_city_list()
    except Exception as exc:  # noqa: BLE001
        print(f"下载城市列表失败：{exc}", file=sys.stderr)
        sys.exit(1)

    city_map = _build_city_location_map(records)

    if not city_map:
        print("未能从城市列表中构建任何映射，请检查源数据格式。", file=sys.stderr)
        sys.exit(1)

    out_path = _write_generated_module(city_map)
    print(f"已生成城市映射模块：{out_path}")
    print("下次运行服务时将自动使用完整城市映射（包括绵阳等所有市级城市）。")


if __name__ == "__main__":
    # 允许直接 `python src/agent/update_city_location_map.py` 运行
    # 也支持 `python -m agent.update_city_location_map` 方式
    main()



