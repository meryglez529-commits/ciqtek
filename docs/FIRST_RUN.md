# First Run Guide (新手快速上手)

这份文档面向第一次接触项目的同学，按顺序执行即可。

## 1) 拉取代码

```bash
git clone https://github.com/meryglez529-commits/ciqtek-chatbot.git
cd ciqtek-chatbot
```

## 2) 创建 Python 环境

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 3) 配置本地参数

```bash
cp config.example.py config.py
```

打开 `config.py`，填入你自己的 API 配置：

- FastGPT 地址和 Key
- 知识库 datasetId 映射
- Qwen Key

## 4) 启动服务

```bash
python server.py
```

浏览器访问：`http://127.0.0.1:8000`

## 5) 验证是否启动成功

新开一个终端执行：

```bash
curl -i http://127.0.0.1:8000/
```

如果返回 `200`，说明服务正常。

## 6) 常用开发命令

运行全部测试：

```bash
pytest -q
```

仅运行路由测试：

```bash
pytest -q tests/test_embedding_router_pipeline.py tests/test_real_world_boundary_cases.py
```

## 7) 日常提交代码

```bash
git add .
git commit -m "your message"
git push
```

