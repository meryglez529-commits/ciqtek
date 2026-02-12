# CIQTEK Chatbot

国仪量子智能客服原型项目（FastAPI + SSE + 规则路由 + Embedding 匹配 + LLM 兜底）。

## 功能概览

- 多轮会话问答（SSE 流式返回）
- 意图识别：留资识别 -> 硬规则 -> 规则路由 -> Embedding 匹配 -> LLM 兜底
- 知识检索：FastGPT 数据集检索
- 留资策略：按意图与轮次触发 soft/strong/human_handoff
- 问题日志：JSONL 记录线上问句用于后续样本迭代

## 项目结构

- `server.py`：服务入口、API 路由、意图分发
- `router.py`：意图识别与路由策略
- `knowledge.py`：FastGPT 检索客户端
- `llm_client.py`：通义千问调用封装
- `session_manager.py`：会话状态管理
- `lead_strategy.py`：留资策略与信息抽取
- `question_analytics.py`：问句日志记录
- `tests/`：路由、匹配器、分析流程测试
- `static/`：前端静态页面

## 环境要求

- Python 3.10+（建议 3.12）
- 可访问 FastGPT 与通义千问 API 的网络环境

## 快速启动

1. 克隆仓库

```bash
git clone https://github.com/meryglez529-commits/ciqtek-chatbot.git
cd ciqtek-chatbot
```

2. 创建虚拟环境并安装依赖

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

3. 配置参数

```bash
cp config.example.py config.py
```

编辑 `config.py`，至少填好：

- `FASTGPT_BASE_URL`
- `FASTGPT_API_KEY`
- `KNOWLEDGE_BASES`
- `QWEN_API_KEY`

4. 启动服务

```bash
python server.py
```

默认地址：`http://127.0.0.1:8000`

## 运行测试

```bash
pytest -q
```

只跑路由相关用例：

```bash
pytest -q tests/test_embedding_router_pipeline.py tests/test_real_world_boundary_cases.py
```

## 评估脚本与报告

- 测试集：`CIQTEK_Chatbot_Test_Cases_500.csv`
- 近期回归报告输出目录：`reports/`

如需基于线上问句生成意图刷新报告：

```bash
python scripts/generate_intent_refresh_report.py
```

## 常见问题

- 端口占用：使用其他端口启动
  - `python -m uvicorn server:app --host 0.0.0.0 --port 8001`
- 返回“暂时没有收录”：
  - 优先检查 `KNOWLEDGE_BASES` 数据集映射和知识库内容覆盖
- GitHub 推送失败（HTTPS）：
  - 使用 Personal Access Token 作为密码

## 安全说明

- 仓库已忽略本地敏感配置：`config.py`、`.env`、`.venv/`
- 请勿提交真实 API Key 或生产凭据

