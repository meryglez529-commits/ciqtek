#!/usr/bin/env python3
"""
验证当前代码是否按新架构运行：
路由只做 留资检查 + 竞品/故障硬规则，其余返回 unified；
非竞品/故障/留资的句子不应得到 business_inquiry / product_param 等旧意图。
"""
import asyncio
import sys
from pathlib import Path

# 项目根目录
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import router


async def main():
    errors = []

    # 1. 这些句子在新架构下必须返回 unified（非留资、非竞品、非故障）
    should_be_unified = [
        "我想咨询下电镜相关的产品",
        "我想看一下SEM5000X",
        "你好",
        "SEM5000X 分辨率多少",
        "推荐一下做锂电的仪器",
        "公司地址在哪",
    ]
    for msg in should_be_unified:
        r = await router.route(msg, [], None)
        if r.intent != router.INTENT_UNIFIED:
            errors.append(f"预期 unified，得到 {r.intent}: 「{msg}」")

    # 2. 竞品关键词 → 必须 competitor
    r_comp = await router.route("你们电镜和蔡司比怎么样", [], None)
    if r_comp.intent != router.INTENT_COMPETITOR:
        errors.append(f"预期 competitor，得到 {r_comp.intent}")

    # 3. 故障关键词 → 必须 fault_repair
    r_fault = await router.route("设备坏了能修吗", [], None)
    if r_fault.intent != router.INTENT_FAULT_REPAIR:
        errors.append(f"预期 fault_repair，得到 {r_fault.intent}")

    # 4. 留资回复（需要 session 且 lead_prompted，此处无 session 故不测 provide_contact）

    if errors:
        for e in errors:
            print("FAIL:", e)
        sys.exit(1)
    print("OK: 路由按新架构执行（非竞品/故障 → unified）")
    return 0


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
