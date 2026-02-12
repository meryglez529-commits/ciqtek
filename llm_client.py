"""
通义千问 LLM 客户端
支持流式和非流式调用
"""
import json
from typing import AsyncGenerator
import httpx
import config


async def chat_completion(
    messages: list[dict],
    model: str = None,
    temperature: float = 0.3,
    max_tokens: int = 2000,
    stream: bool = False,
) -> str | AsyncGenerator[str, None]:
    """
    调用通义千问 API
    stream=False: 返回完整回复字符串
    stream=True: 返回异步生成器，逐 chunk 产出文本
    """
    model = model or config.QWEN_MODEL_MAIN
    
    if stream:
        return _stream_completion(messages, model, temperature, max_tokens)
    else:
        return await _sync_completion(messages, model, temperature, max_tokens)


async def _sync_completion(
    messages: list[dict],
    model: str,
    temperature: float,
    max_tokens: int,
) -> str:
    """非流式调用，返回完整文本"""
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"{config.QWEN_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {config.QWEN_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": False,
            },
        )
        resp.raise_for_status()
        data = resp.json()
        return data["choices"][0]["message"]["content"]


async def _stream_completion(
    messages: list[dict],
    model: str,
    temperature: float,
    max_tokens: int,
) -> AsyncGenerator[str, None]:
    """流式调用，逐 chunk 产出文本"""
    async with httpx.AsyncClient(timeout=60) as client:
        async with client.stream(
            "POST",
            f"{config.QWEN_BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {config.QWEN_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "messages": messages,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "stream": True,
            },
        ) as resp:
            resp.raise_for_status()
            async for line in resp.aiter_lines():
                if not line.startswith("data: "):
                    continue
                payload = line[6:]
                if payload.strip() == "[DONE]":
                    break
                try:
                    chunk = json.loads(payload)
                    delta = chunk["choices"][0].get("delta", {})
                    content = delta.get("content", "")
                    if content:
                        yield content
                except (json.JSONDecodeError, KeyError, IndexError):
                    continue


async def classify(prompt: str, categories: list[str]) -> str:
    """
    快速分类调用（用 turbo 模型）
    返回匹配的分类名
    """
    messages = [
        {"role": "system", "content": "你是一个意图分类器。只输出分类结果，不输出其他内容。"},
        {"role": "user", "content": prompt},
    ]
    result = await chat_completion(
        messages,
        model=config.QWEN_MODEL_FAST,
        temperature=0.1,
        max_tokens=50,
        stream=False,
    )
    result = result.strip()
    # 尝试精确匹配
    for cat in categories:
        if cat in result:
            return cat
    # 兜底返回第一个
    return categories[0] if categories else result
