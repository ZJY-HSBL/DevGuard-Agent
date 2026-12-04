# 部署与运行

## 本地运行（默认单用户开发模式）

### 1. 后端依赖
```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install --trusted-host mirrors.tencent.com -e ".[dev]"
```

### 2. Docker 测试运行时
```bash
# 若官方源不可达，使用加速器
docker pull docker.m.daocloud.io/library/python:3.11-slim
docker tag docker.m.daocloud.io/library/python:3.11-slim python:3.11-slim
docker build -f docker/Dockerfile.test -t devguard-test-runtime:0.1.0 .
.venv/bin/devguard doctor   # 检查镜像/环境
```

### 3. 初始化与演示
```bash
.venv/bin/devguard init
.venv/bin/devguard repo import examples/buggy_projects/calculator --name calc
.venv/bin/devguard task run <repo-id> --goal "检查边界条件缺陷"
```

### 4. API
```bash
.venv/bin/uvicorn app.main:app --port 8000
curl http://localhost:8000/api/v1/health
```

### 5. 测试
```bash
.venv/bin/python -m pytest tests/ -q
```

## 环境变量

见 `.env.example`。密钥只从环境变量读取，不入库、不硬编码。

| 变量 | 说明 | 默认 |
|---|---|---|
| `LLM_PROVIDER` | `scripted` / `openai_compatible` | `scripted` |
| `LLM_API_KEY` | 真实模型密钥 | 空 |
| `LLM_BASE_URL` | OpenAI 兼容 Base URL | 空 |
| `LLM_MODEL` | 模型名 | gpt-4o-mini |
| `EMBEDDING_ENABLED` | 是否启用向量检索 | false |
| `SANDBOX_IMAGE` | 测试运行时镜像 | devguard-test-runtime:0.1.0 |

## 离线演示

无 API Key 时可运行项目自身测试与明确标注的 mock 演示。真实模式缺少 API Key 时明确提示，不静默切换。

## Docker Compose

`compose.yaml`（规划中）：主控服务与目标代码执行环境必须隔离；不向 Web 服务暴露 Docker Socket。
