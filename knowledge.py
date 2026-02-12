"""
FastGPT 知识库检索客户端
直接调用 searchTest API，返回原始检索结果
"""
import httpx
import config


async def search(
    dataset_id: str,
    query: str,
    limit: int = None,
    similarity: float = None,
) -> list[dict]:
    """
    调用 FastGPT 知识库搜索接口
    返回: [{q, a, score, sourceName, id}, ...]
    """
    limit = limit or config.KB_SEARCH_LIMIT
    similarity = similarity or config.KB_SEARCH_SIMILARITY

    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            f"{config.FASTGPT_BASE_URL}/api/core/dataset/searchTest",
            headers={
                "Authorization": f"Bearer {config.FASTGPT_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "datasetId": dataset_id,
                "text": query,
                "limit": limit,
                "similarity": similarity,
                "searchMode": config.KB_SEARCH_MODE,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        items = data.get("data", {}).get("list", [])

    results = []
    for item in items:
        scores = item.get("score", [])
        score_val = scores[0]["value"] if scores else 0.0
        results.append({
            "id": item.get("id", ""),
            "q": item.get("q", ""),
            "a": item.get("a", ""),
            "score": score_val,
            "source": item.get("sourceName", ""),
        })
    return results


async def search_product_params(product_line: str, query: str) -> list[dict]:
    """按产品线搜索技术参数库"""
    kb_config = config.KNOWLEDGE_BASES.get(product_line, {})
    dataset_id = kb_config.get("技术参数")
    if not dataset_id:
        return []
    return await search(dataset_id, query)


async def search_for_comparison(product_line: str, models: list[str]) -> dict[str, list[dict]]:
    """
    型号对比查询：分别搜索每个型号，返回 {型号: [结果]}
    """
    results = {}
    for model_name in models:
        items = await search_product_params(product_line, model_name)
        results[model_name] = items
    return results
