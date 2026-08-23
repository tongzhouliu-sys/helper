# YUANYU (元域) 家庭协作沟通平台部署环境文档

本文档面向运维与系统管理人员，详述了 **家庭协作沟通平台（Household Collaboration Platform）** 的部署架构、系统依赖、环境搭建、变量配置、启动顺序及验证排障方法。本指南以全新 Linux 服务器（推荐使用 Ubuntu 22.04 LTS 或 Debian 12）为基准，确保可按步骤完成生产及预发环境的搭建。

---

## 1. 概述与部署架构

家庭协作沟通平台采用前后端分离架构，主要包含以下逻辑组件：
- **api (FastAPI)**：接收 WhatsApp Webhook 请求，处理控制台管理面 API，签发发送闸门 Token。
- **worker (arq)**：常驻消息 Stream 分发消费任务，处理大模型编排、ASR/TTS 语音处理、数据导入导出、日/周/月报汇总任务。
- **console (Next.js)**：管理端 SSR Web 应用（雇主工作台与雇员 PWA）。
- **litellm (LiteLLM Proxy)**：统一大模型网关，将业务层的逻辑模型（`gen-main`, `gen-light`, `embed`）路由到真实大模型服务商（如 Anthropic, bge-m3 等）。
- **Nginx**：边缘反向代理，处理子域名分发、跨域 CORS、以及长连接 SSE 缓冲与超时策略。

### 生产部署拓扑结构 (Aliyun Singapore)
在生产环境中，为保证系统的稳定性、高可用性及隐私合规（G4），推荐采用以下拓扑：
- **应用容器**：`api`、`worker`、`console`、`litellm` 和 `nginx` 运行在 ECS 上（推荐 2C4G 及以上规格）。
- **关系型数据库**：托管云数据库 PostgreSQL 16（RDS），需支持 `pgvector` 和 `pg_trgm` 插件。
- **持久化 Redis (Main)**：托管 Redis 缓存（推荐阿里云 Tair，1G 规格），用于任务队列、状态机及去重。
- **临时草稿 Redis (Draft)**：**必须本地容器部署且关闭持久化**（不可使用 RDS/Tair 等云托管实例），实现草稿数据“取消无痕，物理销毁”的隐私合规要求。
- **对象存储**：阿里云对象存储（OSS），用于存储导出的 PDF 报表与媒体文件。

---

## 2. 软件及组件依赖清单

以下为项目实际源码及配置文件中提取的依赖清单，部署时请严格对照版本，请勿随意替换。

### 2.1 基础软件与核心组件

| 组件名称 | 推荐版本 | 是否必选 | 用途说明 |
| :--- | :--- | :--- | :--- |
| **Linux OS** | Ubuntu 22.04 LTS / Debian 12 | 必选 | 基础服务器操作系统。 |
| **Docker Engine** | 24.0+ (含 Compose v2) | 必选 | 容器化部署与本地开发环境的管理基准。 |
| **Python** | 3.12 | 必选 | 后端服务运行时（API & Worker），使用 `uv` 统一管理。 |
| **uv** | 最新版 | 推荐 | Python 包与虚拟环境管理器，用于安装依赖和执行脚本。 |
| **Node.js** | 20 (LTS) | 必选 | 前端控制台运行与构建环境（Next.js 14）。 |
| **PostgreSQL** | 16 | 必选 | 核心存储。**必须安装 `pgvector` 与 `pg_trgm` 扩展**。字符集初始化必须为 `en_US.UTF-8`（pg_trgm 中文分词依赖此配置）。 |
| **Redis (Main)** | 7 | 必选 | arq 队列、会话状态机、去重。**必须开启 AOF 持久化**。 |
| **Redis (Draft)** | 7 | 必选 | 临时草稿数据存储。**必须关闭 AOF 与 RDB 持久化**（`--appendonly no --save ""`）。 |
| **LiteLLM Proxy** | main-latest | 必选 | 大模型网关。屏蔽底层供应商，接收 OpenAI 兼容协议并进行空间维度计费。 |
| **Nginx** | 1.27 | 必选 | 边缘代理与子域名路由。处理 Web 推送与 SSE 缓冲分流。 |

### 2.2 宿主机系统依赖库（若采用裸机/非 Docker 部署）
若在裸机上直接运行 `apps/worker` 进程，宿主机必须安装以下包以支持 **WeasyPrint** 渲染 PDF 及中文字体：
- **Pango/Cairo 系统库**：`libpango-1.0-0`, `libpangocairo-1.0-0`, `libcairo2`, `libgdk-pixbuf-2.0-0`, `libffi8`（WeasyPrint 运行时库）
- **中文字体包**：`fonts-noto-cjk`, `fonts-noto`（用于生成中文和双语 PDF，缺失会导致乱码或报错）

---

## 3. 部署环境搭建步骤（全新 Linux 服务端）

下面以一台全新的 Linux 服务器为例，说明基础环境搭建的正确顺序。

### 步骤 1：安装 Docker 与系统基础依赖
```bash
# 更新源并安装基础工具
sudo apt-get update && sudo apt-get install -y curl git make build-essential

# 安装 Docker Engine (请参考 Docker 官方脚本安装)
curl -fsSL https://get.docker.com -o get-docker.sh
sudo sh get-docker.sh
sudo usermod -aG docker $USER

# 安装 python 3.12 (如果是裸机运行需要)
sudo apt-get install -y python3.12 python3.12-venv python3.12-dev

# 安装 Astral uv 工具
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env
```

### 步骤 2：初始化 PostgreSQL 数据库
1. **安装带有 pgvector 的 PostgreSQL 16 数据库**（如果是本地容器测试，可使用官方 `pgvector/pgvector:pg16` 镜像）。
2. **非常重要**：初始化数据库实例时，确保 locale 设为 `en_US.UTF-8`：
   ```bash
   # 查看当前数据库系统的编码
   show lc_ctype; 
   # 必须确保为 en_US.UTF-8，否则 GIN trigram 索引对中文的分词查询将返回空集。
   ```
3. 在数据库中为应用程序创建库及用户：
   ```sql
   CREATE DATABASE household;
   CREATE USER household WITH PASSWORD 'your_secure_password';
   GRANT ALL PRIVILEGES ON DATABASE household TO household;
   ```

### 步骤 3：配置 Redis (Main) 与 Redis (Draft)
- **Redis Main (缓存/队列)**：
  启动命令或配置文件中必须设置：
  ```bash
  redis-server --appendonly yes
  ```
- **Redis Draft (草稿域，实现 G4 合规)**：
  启动命令或配置文件中**必须明确关闭持久化，禁止挂载数据卷**：
  ```bash
  redis-server --appendonly no --save ""
  ```

---

## 4. 环境变量配置指南 (`.env.prod`)

在生产环境中，创建并配置配置文件 `infra/compose/.env.prod`。请基于 `infra/compose/.env.prod.example` 复制并填写相关凭据：

```bash
# --- RDS (托管 PostgreSQL 16 + pgvector) ---
DATABASE_URL=postgresql+psycopg://household:your_secure_password@RDS_HOST:5432/household

# --- Tair (托管 Redis) 用于缓存与队列 ---
REDIS_MAIN_URL=redis://:your_redis_password@TAIR_HOST:6379/0

# --- 草稿域 Redis (本地独立容器，关闭持久化) ---
REDIS_DRAFT_URL=redis://redis-draft:6379/0

# --- WhatsApp Cloud API (Meta 平台开发者参数) ---
META_VERIFY_TOKEN=your_invented_verify_token    # Webhook 握手校验字，需要在 Meta 开发者后台相同设置
META_APP_SECRET=your_meta_app_secret            # 校验 X-Hub-Signature-256 签名
META_ACCESS_TOKEN=your_meta_access_token        # 发送出站 WhatsApp 消息的 Token
META_PHONE_NUMBER_ID=your_meta_phone_number_id  # 关联的 WhatsApp 电话号码 ID

# --- 发送闸门令牌密钥 (G6 安全防漏网) ---
CONFIRMATION_TOKEN_SECRET=your_secure_random_string # 用于对称签发与校验确认按钮 Token

# --- 媒体上传引用 HMAC 密钥 (V1.1 §4 语音/图片预签名) ---
MEDIA_HMAC_SECRET=your_secure_random_string # 与发送闸门密钥分离，避免签名域串扰

# --- Google OAuth state 防 CSRF 签名密钥 ---
GOOGLE_STATE_SECRET=your_secure_random_string # 与发送闸门密钥分离

# --- LLM 网关 (LiteLLM 配置) ---
LITELLM_API_BASE=http://litellm:4000
LITELLM_MASTER_KEY=sk-household-prod-key         # LiteLLM 的访问 Key
LLM_API_BASE=https://api.openai.com/v1           # OpenAI 兼容 API 基础地址
LLM_API_KEY=your_llm_api_key                     # OpenAI 兼容 API 授权 Key
GEN_MAIN_MODEL=gpt-4o                            # 主模型模型 ID
GEN_LIGHT_MODEL=gpt-4o-mini                      # 轻量模型模型 ID
EMBED_BASE=your_embedding_api_base               # 向量模型 API 基础地址（如 Ollama 或第三方）
EMBED_API_KEY=your_embedding_api_key             # 向量模型授权 Key

# --- 阿里云 OSS 对象存储 (新加坡节点) ---
OSS_ENDPOINT=oss-ap-southeast-1.aliyuncs.com
OSS_BUCKET=household-platform
OSS_ACCESS_KEY_ID=your_oss_ak
OSS_ACCESS_KEY_SECRET=your_oss_sk
EXPORT_DIR=/var/exports                          # PDF 报表临时存放目录

# --- 观测性配置 ---
SENTRY_DSN=your_sentry_dsn_url
ENVIRONMENT=production

# --- Web 通道配置 (PWA / 控制台) ---
WEB_DOMAIN=yourdomain.com
APP_ORIGIN=https://app.yourdomain.com            # 控制台访问地址
NEXT_PUBLIC_API_BASE_URL=https://api.yourdomain.com # 浏览器侧 API 路由

# Web Push VAPID 密钥对（使用 npx web-push generate-vapid-keys 生成）
VAPID_PUBLIC_KEY=your_vapid_public_key
VAPID_PRIVATE_KEY=your_vapid_private_key
VAPID_SUBJECT=mailto:ops@yourdomain.com
NEXT_PUBLIC_VAPID_PUBLIC_KEY=your_vapid_public_key # 需与 VAPID_PUBLIC_KEY 保持一致，构建期注入前端

# --- 容器镜像打包配置 ---
IMAGE_REGISTRY=registry.ap-southeast-1.aliyuncs.com/household
IMAGE_TAG=latest
```

---

## 5. 项目构建与启动顺序

### 5.1 Docker 镜像打包构建 (CI/CD 阶段)
在 CI/CD 服务器或部署主机上，将三个核心服务的 Docker 镜像打包并推送到阿里云镜像仓库：
```bash
# 切换至项目根目录
cd /opt/household-platform

# 编译打包 API 服务镜像
docker build -t $IMAGE_REGISTRY/household-api:$IMAGE_TAG \
  -f infra/docker/Dockerfile.api .

# 编译打包 Worker 服务镜像 (注意其内含 WeasyPrint 动态库编译)
docker build -t $IMAGE_REGISTRY/household-worker:$IMAGE_TAG \
  -f infra/docker/Dockerfile.worker .

# 编译打包 Console 前端镜像 (必须传入 build-args，内联前端公共变量)
docker build -t $IMAGE_REGISTRY/household-console:$IMAGE_TAG \
  -f infra/docker/Dockerfile.console \
  --build-arg NEXT_PUBLIC_API_BASE_URL="https://api.yourdomain.com" \
  --build-arg NEXT_PUBLIC_VAPID_PUBLIC_KEY="your_vapid_public_key" .
```

### 5.2 服务启动顺序
为保证服务间依赖关系正常，请务必遵循以下启动顺序：

#### 1. 启动基础设施服务
启动 PostgreSQL 数据库、Redis Main、本地 Redis Draft（无持久化）和 LiteLLM 网关服务。
如果使用开发环境 `docker-compose.yml`：
```bash
docker compose -f infra/compose/docker-compose.yml up -d --wait
```

#### 2. 运行数据库迁移 (Migrations)
在数据库正常响应后，利用 Alembic 跑完数据库表初始化与升级：
```bash
# 使用本地 uv 环境运行迁移
uv run alembic -c infra/alembic/alembic.ini upgrade head

# 或者使用运行中的 API 容器执行迁移
docker compose -f infra/compose/docker-compose.prod.yml run --rm api alembic -c infra/alembic/alembic.ini upgrade head
```
此步骤会依次执行迁移：
1. `0001_initial_schema_v1`（导入基础 17 个实体表、向量 HNSW 索引和 PDPA/G2/G4 治理触发器）。
2. `0002_enable_pg_trgm_and_trigram_index_on_fkb_`（启用模糊匹配 trigram 索引扩展）。
3. `0003_web_channel_tables`（Web 通道及未读推送表支持）。

#### 3. 运行初始化种子脚本（Seed - 仅首次部署/测试环境需要）
如需快速创建测试用的家庭空间与账号关系：
```bash
uv run python infra/scripts/seed.py --owner-wa-id 6591234567 --helper-wa-id 6598765432
```

#### 4. 启动应用服务进程
在数据库迁移完成后，启动 `api`、`worker`、`console` 和 `nginx` 代理：
```bash
# 生产环境 Compose 启动
docker compose -f infra/compose/docker-compose.prod.yml up -d --wait
```
各服务的启动指令说明：
- **API**：执行 `uvicorn api.app:create_app --factory --host 0.0.0.0 --port 8000` 监听端口 8000。
- **Worker**：执行 `arq worker.main.WorkerSettings` 启动任务消费与常驻的 Stream 分发器。
- **Console**：启动 Next.js SSR 监听 3000 端口。
- **Nginx**：挂载本地 `infra/nginx/nginx.conf`，将流量按子域名转发给控制台和后端。

---

## 6. 部署验证与排障

部署完成后，运维人员可使用以下四种方法对系统状态进行健康验证。

### 6.1 运行部署冒烟测试 (强烈推荐)
项目内置了部署验证脚本 [smoke.py](file:///Users/tyrone/Desktop/code/helper/infra/scripts/smoke.py)，会自动验证数据库、双 Redis 以及 API 的联通性与配置合规：
```bash
# 配置测试所需环境变量
export DATABASE_URL="postgresql+psycopg://household:your_secure_password@RDS_HOST:5432/household"
export REDIS_MAIN_URL="redis://:your_redis_password@TAIR_HOST:6379/0"
export REDIS_DRAFT_URL="redis://redis-draft:6379/0"
export API_BASE_URL="https://api.yourdomain.com" # 若不配置此项，将跳过网络验证

# 运行冒烟测试
python -m infra.scripts.smoke
```
**冒烟测试验证项**：
- [x] **PostgreSQL 联通及表结构**：确认能连上并能读取到核心表 `household_space`。
- [x] **Redis Main 联通**：`redis-main` Ping 响应正常。
- [x] **Redis Draft 联通及配置校验**：检测 `redis-draft` 能连上，且**验证其 `appendonly` 是否为 `"no"`、`save` 是否为空**。若开启了持久化，脚本将强制报错退出以防止隐私泄露风险。
- [x] **API 服务健康度**：请求 `/health` 返回 200。
- [x] **SSE 流隔离校验**：未授权访问 `/comm/stream` 应被 401 拦截而非 404/500，证明 Nginx SSE 代理及认证过滤链工作正常。

### 6.2 手动接口验证
运维人员可以通过直连或者外部命令行来验证服务运行状态：
```bash
# 验证 API 服务健康接口
curl -i https://api.yourdomain.com/health
# 预期响应：HTTP/1.1 200 OK，Body: {"status": "ok"}

# 验证 SSE 实时通信流代理（Nginx 配置排障）
curl -N -i -H "Cookie: web_access=dummy_token" https://api.yourdomain.com/comm/stream
# 检查响应头：
# 1. 确认没有被代理缓冲：Transfer-Encoding: chunked (未出现 Content-Length)
# 2. 确认跨域头正确配置。
```

### 6.3 常见部署排障指南
- **问题 1：生成 PDF 导出任务报错，日志提示 `RuntimeError` 缺少 native 库**
  - **原因**：运行 `worker` 的环境里没有安装 `weasyprint` 依赖的 Pango/Cairo 共享库或系统缺少 CJK 字体。
  - **解决方案**：如果是 Docker 部署，确保使用的是 `Dockerfile.worker` 镜像（其内含 `apt-get install libpango...` 逻辑），而非错误的 `Dockerfile.api` 镜像。如果是裸机部署，请重新运行系统依赖安装指令。
- **问题 2：工作台/收件箱数据不实时更新，SSE 总是自动断开**
  - **原因**：Nginx 边缘代理开启了响应缓存，或者读取超时时间设置过低。
  - **解决方案**：检查 Nginx 配置文件中 `/comm/stream` 的指令。确保包含以下行，并重新加载 nginx (`nginx -s reload`)：
    ```nginx
    proxy_buffering off;
    proxy_read_timeout 3600s;
    ```
- **问题 3：启动 API 或 Worker 发生 `ValidationError` 崩毁**
  - **原因**：环境变量有缺失。根据架构设计，核心的配置变量（如 `DATABASE_URL`、`META_ACCESS_TOKEN` 等）被声明为强校验，缺失任何一项都会在初始化 Settings 时直接抛错阻止进程引导。
  - **解决方案**：核对 `.env.prod` 配置文件，确保所有必填项无遗漏、无拼写错误。
