"""
Template config for local development.
Copy to config.py and fill with real values.
"""

# ============================================================
# FastGPT configuration
# ============================================================
FASTGPT_BASE_URL = "http://your-fastgpt-host:3000"
FASTGPT_API_KEY = "your-fastgpt-api-key"

# Knowledge base ID mapping
KNOWLEDGE_BASES = {
    "电镜": {
        "技术参数": "your-dataset-id",
    },
}

# Retrieval parameters
KB_SEARCH_SIMILARITY = 0.5
KB_SEARCH_LIMIT = 5
KB_SEARCH_MODE = "embedding"

# ============================================================
# Qwen configuration
# ============================================================
QWEN_API_KEY = "your-qwen-api-key"
QWEN_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
QWEN_MODEL_FAST = "qwen-turbo"
QWEN_MODEL_MAIN = "qwen-plus"

# ============================================================
# Lead capture configuration
# ============================================================
LEAD_GUIDE_AFTER_TURNS = 3
SALES_PHONE = "400-0606-976"

# ============================================================
# Service configuration
# ============================================================
SERVER_HOST = "0.0.0.0"
SERVER_PORT = 8000
