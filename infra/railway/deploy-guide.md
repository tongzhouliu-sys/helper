# Railway 部署指南

本指南说明如何将 AI 家庭协作沟通平台部署到 [Railway](https://railway.com)。

## 架构总览

部署到 Railway 后的服务拓扑：

| 服务 | 来源 | 说明 |
|---|---|---|
| **api** | `infra/docker/Dockerfile.api` | FastAPI 主服务（Google OAuth + WhatsApp 网关 + Console API） |
| **worker** | `infra/docker/Dockerfile.worker` | arq 后台 worker（ASR/TTS/生成/翻译/总结） |
| **console** | `infra/docker/Dockerfile.console` | Next.js 管理面板（雇主工作台 + 雇员 PWA） |
| **litellm** | `infra/railway/Dockerfile.litellm` | LiteLLM Proxy（逻辑模型→供应商路由） |
| **postgres** | Railway Postgres 插件 | 业务数据库（需手动启用 pgvector 扩展） |
| **redis-main** | Railway Redis 插件 | 队列 / 会话状态机 / 幂等去重（持久化） |
| **redis-draft** | `infra/railway/Dockerfile.redis-draft` | 草稿域 Redis（**无持久化**，P5/G4） |

## 前置条件

1. [Railway 账号](https://railway.com)（Hobby 或 Pro plan，Pro plan 支持多服务）
2. GitHub 仓库已授权给 Railway
3. 以下密钥/凭据准备就绪：
   - `CONFIRMATION_TOKEN_SECRET`（发送闸门签名密钥，随机生成即可）
   - `LLM_API_BASE`（OpenAI 兼容的 API 基础地址）
   - `LLM_API_KEY`（OpenAI 兼容的 API 密钥）
   - `GEN_MAIN_MODEL`（主生成/翻译任务的模型 ID，例如 `gpt-4o` 或 `deepseek-chat`）
   - `GEN_LIGHT_MODEL`（轻量化意图/任务模型 ID，例如 `gpt-4o-mini`）
   - Embedding 服务凭据（`EMBED_BASE`、`EMBED_API_KEY`）
   - **可选**：Google OAuth 凭据（`GOOGLE_CLIENT_ID`、`GOOGLE_CLIENT_SECRET`）— 需要先在 [Google Cloud Console](https://console.cloud.google.com) 创建 OAuth 2.0 客户端
   - **可选**：Meta WhatsApp Business API 凭据（`META_VERIFY_TOKEN`、`META_APP_SECRET`、`META_ACCESS_TOKEN`、`META_PHONE_NUMBER_ID`）— 省略则运行在纯 Web 模式

> **注意**：一键部署默认只创建 API 服务。部署完成后，需要按照下方「手动添加其余服务」步骤添加 Worker、Console 等服务。

## 方式二：完整手动部署

### 步骤 1：创建项目

1. 登录 [Railway Dashboard](https://railway.com/dashboard)
2. 点击 **New Project** → **Deploy from GitHub repo**
3. 选择本仓库

### 步骤 2：添加数据库插件

在项目中添加以下插件（点击 **+ New** → **Database**）：

1. **PostgreSQL** — 业务主库
   - 部署完成后，连接到数据库并执行：
     ```sql
     CREATE EXTENSION IF NOT EXISTS vector;
     CREATE EXTENSION IF NOT EXISTS pg_trgm;
     ```
   - Railway 自动提供 `DATABASE_URL` 变量（格式为 `postgresql://...`）
   - ⚠️ 本项目使用 `psycopg` 驱动，需要将连接串改为 `postgresql+psycopg://` 前缀，参见环境变量配置

2. **Redis** — 主库（队列/状态机/幂等）
   - Railway 自动提供 `REDIS_URL` 变量
   - 重命名为 `redis-main` 以区分

### 步骤 3：配置应用服务

为每个应用服务创建一个 Railway Service（**+ New** → **GitHub Repo** → 选择同一仓库）：

#### 3.1 API 服务

- **Service Name**: `api`
- **Settings → General → Config as Code path**: `/infra/railway/api.railway.json`
- **Settings → General → Root Directory**: `/`（留空，Dockerfile 从仓库根构建）

#### 3.2 Worker 服务

- **Service Name**: `worker`
- **Settings → General → Config as Code path**: `/infra/railway/worker.railway.json`
- **Settings → General → Root Directory**: `/`

#### 3.3 Console 服务

- **Service Name**: `console`
- **Settings → General → Config as Code path**: `/infra/railway/console.railway.json`
- **Settings → General → Root Directory**: `/`

#### 3.4 LiteLLM 服务

- **Service Name**: `litellm`
- **Settings → General → Config as Code path**: `/infra/railway/litellm.railway.json`
- **Settings → General → Root Directory**: `/`

#### 3.5 Redis Draft 服务

- **Service Name**: `redis-draft`
- **Settings → General → Config as Code path**: `/infra/railway/redis-draft.railway.json`
- **Settings → General → Root Directory**: `/`

### 步骤 4：配置环境变量

在 Railway Dashboard 中，为各服务配置以下环境变量。使用 Railway 的 [Shared Variables](https://docs.railway.com/guides/variables#shared-variables) 功能在多个服务间共享变量。

#### 共享变量（Shared Variables）

在项目级别创建以下共享变量，供 api 和 worker 同时引用：

```env
# Postgres — 引用 Railway 插件注入的变量
# 注意：Railway 的 Postgres 插件提供 DATABASE_URL（格式 postgresql://），
# 但本项目的 SQLAlchemy 配置需要 postgresql+psycopg:// 前缀。
# 使用 Railway 的变量引用语法拼装：
DATABASE_URL=postgresql+psycopg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}

# Redis main — 引用 Railway 插件注入的变量
REDIS_MAIN_URL=${{redis-main.REDIS_URL}}

# Redis draft — 指向自建的 redis-draft 服务
REDIS_DRAFT_URL=redis://${{redis-draft.RAILWAY_PRIVATE_DOMAIN}}:6379/0

# WhatsApp Cloud API
META_VERIFY_TOKEN=<your-verify-token>
META_APP_SECRET=<your-app-secret>
META_ACCESS_TOKEN=<your-access-token>
META_PHONE_NUMBER_ID=<your-phone-number-id>

# 发送闸门签名密钥
CONFIRMATION_TOKEN_SECRET=<generate-a-random-secret>

# 媒体上传引用 HMAC 密钥（与发送闸门分离）
MEDIA_HMAC_SECRET=<generate-a-random-secret>

# Google OAuth 2.0（可选，省略则禁用 Google 登录）
# 在 Google Cloud Console 创建 OAuth 2.0 Client ID（Web 应用类型）
# Authorised redirect URI 必须填写 API 服务的实际公开域名
GOOGLE_CLIENT_ID=<your-google-client-id>.apps.googleusercontent.com
GOOGLE_CLIENT_SECRET=<your-google-client-secret>
GOOGLE_REDIRECT_URI=https://<api-service-public-domain>/auth/google/callback
GOOGLE_STATE_SECRET=<generate-a-random-secret>
APP_ORIGIN=https://<console-service-public-domain>

# LiteLLM 网关 — 指向 litellm 服务的内部地址
LITELLM_API_BASE=http://${{litellm.RAILWAY_PRIVATE_DOMAIN}}:4000
LITELLM_MASTER_KEY=<generate-a-random-key>
```

#### LiteLLM 服务专有变量

```env
LLM_API_BASE=<your-openai-compatible-base-url>
LLM_API_KEY=<your-openai-compatible-api-key>
GEN_MAIN_MODEL=<your-gen-main-model-id, e.g., gpt-4o or deepseek-chat>
GEN_LIGHT_MODEL=<your-gen-light-model-id, e.g., gpt-4o-mini>
EMBED_BASE=<your-embedding-service-base-url>
EMBED_API_KEY=<your-embedding-api-key>
LITELLM_MASTER_KEY=<same-as-shared>
```

#### Console 服务专有变量

```env
NEXT_PUBLIC_API_BASE_URL=https://<api-service-public-domain>
NEXT_PUBLIC_VAPID_PUBLIC_KEY=<your-vapid-public-key>
```

### 步骤 5：运行数据库迁移

部署完成后，在 API 或 Worker 服务的 Shell 中执行：

```bash
alembic -c infra/alembic/alembic.ini upgrade head
```

或者使用 Railway CLI：

```bash
railway run alembic -c infra/alembic/alembic.ini upgrade head
```

### 步骤 6：运行种子脚本（可选）

```bash
railway run python infra/scripts/seed.py --owner-wa-id 6591234567 --helper-wa-id 6598765432
```

### 步骤 7：配置公开域名

1. 在 API 服务的 **Settings → Networking** 中生成公开域名或绑定自定义域名
2. 在 Console 服务中同样配置
3. 将 API 的公开域名配置到 Meta WhatsApp 的 Webhook URL

## 环境变量速查表

| 变量 | 服务 | 说明 | 示例 |
|---|---|---|---|
| `DATABASE_URL` | api, worker | Postgres 连接串（`postgresql+psycopg://` 前缀） | `postgresql+psycopg://...` |
| `REDIS_MAIN_URL` | api, worker | Redis 主库连接串 | `redis://...` |
| `REDIS_DRAFT_URL` | api, worker | Redis 草稿库连接串 | `redis://redis-draft:6379/0` |
| `META_VERIFY_TOKEN` | api | WhatsApp Webhook 验证 token | 自定义字符串 |
| `META_APP_SECRET` | api | WhatsApp App Secret | Meta 后台获取 |
| `META_ACCESS_TOKEN` | api, worker | WhatsApp Access Token | Meta 后台获取 |
| `META_PHONE_NUMBER_ID` | api, worker | WhatsApp 发送号码 ID | Meta 后台获取 |
| `CONFIRMATION_TOKEN_SECRET` | api, worker | 发送闸门 JWT 密钥 | 随机生成 |
| `MEDIA_HMAC_SECRET` | api | 媒体上传引用 HMAC 密钥（与闸门分离） | 随机生成 |
| `LITELLM_API_BASE` | worker | LiteLLM 网关地址 | `http://litellm.railway.internal:4000` |
| `LITELLM_MASTER_KEY` | worker, litellm | LiteLLM 访问密钥 | 随机生成 |
| `LLM_API_BASE` | litellm | OpenAI 兼容 API 基础地址 | `https://api.openai.com/v1` |
| `LLM_API_KEY` | litellm | OpenAI 兼容 API 密钥 | `sk-...` |
| `GEN_MAIN_MODEL` | litellm | 主生成模型 ID | `gpt-4o` |
| `GEN_LIGHT_MODEL` | litellm | 轻量化意图模型 ID | `gpt-4o-mini` |
| `EMBED_BASE` | litellm | Embedding 服务地址 | `https://...` |
| `EMBED_API_KEY` | litellm | Embedding 服务密钥 | API Key |
| `NEXT_PUBLIC_API_BASE_URL` | console | API 公开域名 | `https://api.xxx.railway.app` |
| `GOOGLE_CLIENT_ID` | api | Google OAuth Client ID（可选） | `xxxx.apps.googleusercontent.com` |
| `GOOGLE_CLIENT_SECRET` | api | Google OAuth Client Secret（可选） | Google Cloud Console 获取 |
| `GOOGLE_REDIRECT_URI` | api | OAuth 回调地址，必须与 Google 后台注册一致（可选） | `https://api.xxx.railway.app/auth/google/callback` |
| `GOOGLE_STATE_SECRET` | api | OAuth state 防 CSRF 签名密钥（可选） | 随机生成 |
| `APP_ORIGIN` | api | Console 前端公开域名，用于 OAuth 跳回（可选） | `https://console.xxx.railway.app` |
| `PORT` | api, console | Railway 自动注入的端口 | 自动 |

## Railway 配置文件说明

```text
railway.json                              # 仓库根：默认服务（API）配置
infra/railway/
├── api.railway.json                      # API 服务配置
├── worker.railway.json                   # Worker 服务配置
├── console.railway.json                  # Console 服务配置
├── litellm.railway.json                  # LiteLLM 服务配置
├── redis-draft.railway.json              # 草稿 Redis 服务配置
├── Dockerfile.litellm                    # LiteLLM 镜像（内嵌 router.yaml）
├── Dockerfile.redis-draft                # 无持久化 Redis 镜像
└── deploy-guide.md                       # 本文档
```

## 注意事项

### pgvector 扩展

Railway 的 Postgres 插件不预装 pgvector。部署后需要手动执行：

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
```

如果 Railway 的 Postgres 版本不支持 pgvector，可以考虑使用外部托管的 Postgres（如 Supabase、Neon），将 `DATABASE_URL` 指向外部数据库。

### redis-draft 持久化

`redis-draft` 服务使用自建 Dockerfile（非 Railway Redis 插件），以确保持久化完全关闭（P5/G4 要求：取消即销毁，不留痕）。Railway Redis 插件无法关闭持久化，因此不适用于草稿域。

### Railway 内部网络

Railway 同一项目中的服务可以通过 `${{service.RAILWAY_PRIVATE_DOMAIN}}` 互相访问，不需要公开域名。只有 API 和 Console 需要配置公开域名。

### 构建上下文

所有 Dockerfile 的构建上下文为仓库根目录（`/`），因为 COPY 指令引用了多个顶层目录（`apps/`、`packages/`、`infra/`）。在 Railway Dashboard 中不要设置 Root Directory，保持为 `/`。

### 费用预估

Railway Hobby plan（$5/月）足以运行基础配置。Pro plan（$20/月）支持更多服务和资源。完整部署（7 个服务）建议使用 Pro plan。
