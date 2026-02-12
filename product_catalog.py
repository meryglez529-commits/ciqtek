"""
产品目录（静态数据）
用于概览类问题和路由辅助
"""

# 电镜产品线
SEM_PRODUCTS = {
    "SEM5000X": {
        "name": "超高分辨场发射扫描电子显微镜 SEM5000X",
        "category": "场发射SEM",
        "positioning": "旗舰型，最高分辨率",
        "highlight": "分辨率≤0.6nm@15kV",
    },
    "SEM5000PRO": {
        "name": "场发射扫描电子显微镜 SEM5000Pro",
        "category": "场发射SEM",
        "positioning": "高端科研",
        "highlight": "场发射，高性能",
    },
    "SEM4000PRO": {
        "name": "场发射扫描电子显微镜 SEM4000Pro",
        "category": "场发射SEM",
        "positioning": "性价比之选",
        "highlight": "分辨率≤0.9nm@30kV",
    },
    "SEM4000X": {
        "name": "场发射扫描电子显微镜 SEM4000X",
        "category": "场发射SEM",
        "positioning": "通用场发射",
        "highlight": "场发射，通用型",
    },
    "SEM3300": {
        "name": "钨灯丝扫描电子显微镜 SEM3300",
        "category": "钨灯丝SEM",
        "positioning": "高端钨灯丝",
        "highlight": "钨灯丝旗舰",
    },
    "SEM3200": {
        "name": "钨灯丝扫描电子显微镜 SEM3200",
        "category": "钨灯丝SEM",
        "positioning": "经济型",
        "highlight": "高性价比",
    },
    "SEM2100": {
        "name": "钨灯丝扫描电子显微镜 SEM2100",
        "category": "钨灯丝SEM",
        "positioning": "入门型",
        "highlight": "教学科研入门",
    },
    "HEM6000": {
        "name": "高速扫描电子显微镜 HEM6000",
        "category": "特种SEM",
        "positioning": "高速成像",
        "highlight": "快速扫描",
    },
    "DB550": {
        "name": "聚焦离子束电子束双束显微镜 DB550",
        "category": "FIB-SEM",
        "positioning": "双束制样",
        "highlight": "FIB+SEM双束系统",
    },
    "DB560": {
        "name": "聚焦离子束电子束双束显微镜 DB560",
        "category": "FIB-SEM",
        "positioning": "高端双束",
        "highlight": "FIB+SEM双束系统",
    },
}


def get_product_overview(product_line: str = "电镜") -> str:
    """获取产品线概览文本"""
    if product_line != "电镜":
        return "该产品线的详细信息正在完善中。"

    lines = ["国仪量子电子显微镜产品线：\n"]

    # 按类别分组
    categories = {}
    for model_id, info in SEM_PRODUCTS.items():
        cat = info["category"]
        if cat not in categories:
            categories[cat] = []
        categories[cat].append((model_id, info))

    for cat, products in categories.items():
        lines.append(f"**{cat}：**")
        for model_id, info in products:
            lines.append(f"- {info['name']} — {info['highlight']}")
        lines.append("")

    return "\n".join(lines)
