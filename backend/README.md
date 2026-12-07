# 命盘说-万象有解后端

Python 3.12、FastAPI、SQLAlchemy 异步会话、asyncmy、MySQL 8.4 LTS、Alembic 和 Docker Compose。PC 和 H5 使用同源代理接入，API 放在 `/api/v1`。

## 1. 启动数据库和 API

从项目根目录运行以下命令。

```sh
cd backend
cp .env.example .env
docker compose up -d --build --wait
```

Compose 启动 MySQL，随后运行数据库迁移、导入基础知识，再启动一个 Uvicorn 进程。默认 API 绑定 `127.0.0.1:8000`，数据库留在 Compose 网络，数据保存在 `mysql_data` 命名卷。

- [接口文档](http://127.0.0.1:8000/api/docs)
- [OpenAPI JSON](http://127.0.0.1:8000/api/openapi.json)
- [API 存活检查](http://127.0.0.1:8000/api/health/live)
- [数据库就绪检查](http://127.0.0.1:8000/api/health/ready)

部署时在创建数据库前把 `MYSQL_PASSWORD` 换成随机十六进制密码，设置 `COOKIE_SECURE=true` 和 `ENVIRONMENT=production`，把实际 HTTPS 源写入 `WEB_ORIGINS`。小服务器上的 Compose 配置给数据库和 API 分别设置了 448 MiB 与 320 MiB 的内存上限。[API 反代配置](deploy/nginx-api.conf)

### 从已有 PostgreSQL 数据库迁移

在原有 `.env` 中增加 `MYSQL_PASSWORD`，并保留现有 `POSTGRES_PASSWORD`。下面的命令使用 Compose 中的 PostgreSQL `0008` 数据库和空的 MySQL 实例。先备份 PostgreSQL，在导入期间停止旧 API 以及其他写入程序。新项目直接执行上面的启动命令即可。

```sh
docker compose --profile legacy-postgres up -d --wait db mysql
docker compose build api
docker compose run --rm --no-deps api alembic upgrade head
docker compose stop api
docker compose run --rm --no-deps --user root api \
  uv run --frozen --no-dev --extra postgres-import python -m scripts.import_postgres
docker compose up -d --wait api
docker compose --profile legacy-postgres stop db
```

迁移保持账号、会话、阅读记录、出生档案、对话和知识库的原有 ID。导入在同一事务中校验每张表的行数，目标已有业务数据时会停止。外部 PostgreSQL 可通过 `LEGACY_DATABASE_URL` 指定 `postgresql+psycopg` 连接。旧 `postgres_data` 卷保留为切换前快照。

## 2. 联调核心业务

以下路径均在 `/api/v1` 下。

| 模块 | 接口和行为 |
| --- | --- |
| 账号与会话 | `/auth/status` 返回当前支持的登录方式。`/auth/register` 使用用户名与密码，`/auth/login` 接收用户名或邮箱及密码，`/auth/credentials` 设置或更新密码。`/auth/email/code` 和 `/auth/email/bind` 用于绑定邮箱，`/auth/email/login/code` 和 `/auth/email/login` 用于网页验证码登录，`/auth/send-code` 和 `/auth/reset-password` 用于找回密码。小程序使用 `/auth/wechat` 和 `/auth/wechat/bind` 登录或绑定微信。Web 使用 HttpOnly Cookie，小程序使用独立的 Bearer 会话。 |
| 出生档案与日记 | `/me/profiles` 支持新增、查看、编辑和删除。 `/me/journal` 按日期保存与回看，可绑定本人体验结果。 |
| 排盘与占卜 | `POST /readings/bazi` 支持公历、农历闰月、时区和未知时辰。 `/readings/tarot` 提供 78 张牌和五套牌阵， `/readings/daily-tarot` 按账号与选定时区的当地日期保留一张。 `/readings/oracle` 抽原创签文， `/readings/liuyao` 支持三钱模拟与手动录入。 |
| 体验记录 | 执行普通体验时带 `Idempotency-Key`。同一账号、功能及键返回同一次结果，键复用到不同输入返回 409。记录保存输入或档案快照及规则版本，可查、保存、写笔记、删除。 |
| 西洋本命盘 | `POST /readings/astro` 使用 pyephemera 计算盘面，支持普拉西德、等宫制和整宫制、回归或恒星黄道，以及相位容许度。 |
| 轻占卜与梦境 | `/readings/dice`、`/readings/book`、`/readings/dream` 保存对应结果，梦境可以绑定解梦助手。 |
| 分享与基础报告 | `/shares` 生成七天有效的可撤回摘要，`/reports` 按体验快照生成八字、本命盘或回顾报告。 |
| 体验权益 | `/me/benefits` 返回免费额度、试用期、星币及活动状态，`/me/benefits/usage` 和 `/me/benefits/stars` 可查看按账号归属的流水。每日额度和签到在北京时间 00:00 刷新。 |
| 图鉴、运势、历法 | `/zodiac`、`/zodiac/{sign}`、`/fortune/{sign}`、`/calendar/day`。运势接口用 `content_kind` 标明周期编辑稿或星历参考。 |
| AI 对话 | `/ai/roles`、`/ai/conversations`、`/ai/conversations/{id}/turns`。每个新会话独立保存，读取历史无需模型。发送使用 POST SSE 返回状态和校验后的结果。 |

八字采用当地钟表时间和北京时间节气瞬间，默认在当地午夜分日，也可按 23 时换日。日柱和时干共用同一换日规则。未知时辰时省略时柱，跨节气时保留能够确定的柱。历法输入支持 1901–2099 年，月相依据当地中午的日月黄经差划分八个阶段。 [lunar-python 四柱参考样本](https://github.com/6tail/lunar-python/blob/master/test/EightCharTest.py) · [美国海军天文台月相说明](https://aa.usno.navy.mil/faq/moon_phases)

邮箱验证码配置见 `.env.example`。配置 SMTP 和 `AUTH_CODE_SECRET` 后可绑定邮箱、用邮箱验证码登录或找回密码。验证码 5 分钟失效，30 秒可重发，各用途独立。绑定邮箱需要邮箱验证码，以及当前密码或小程序内对同一微信账号的重新验证。在后端环境中配置与小程序构建一致的 `WECHAT_APP_ID` 和对应的 `WECHAT_APP_SECRET` 后启用自动微信登录，后端按 AppID 和 OpenID 识别账号，并为新账号分配用户名。用户可按需绑定邮箱，再用邮箱验证码登录同一个账号，既有账号密码登录继续可用。重设密码会撤销旧会话。 [uni.login](https://uniapp.dcloud.net.cn/api/plugins/login.html)

新密码至少 8 个字符。本地开发可在 `.env` 设置 `DEVELOPMENT_ADMIN_PASSWORD` 来预置 `admin`。数据库保存初始密码的哈希，重启会保留已设置的密码。该账号仅在开发模式且密码配置有效时启用。

开发管理员首次启用档案初始化时会获得两份可编辑的示例档案。已有默认档案会保留，空账号默认使用林晚。删除示例档案后重启服务也会保留删除结果。

西洋排盘的城市目录取自 GeoNames `cities15000`，本项目保留 80 个城市的名称、标识、经纬度及 IANA 时区，目录版本为 `geonames-cities15000-2026-11-30`。原始数据采用 CC BY 4.0 许可。 [GeoNames 数据说明](https://www.geonames.org/export/)

星座运势使用 [`fortune_editorial.json`](app/readings/fortune_editorial.json) 的当期稿件和 [`solar_fortune.py`](app/readings/solar_fortune.py) 的星历参考。未发稿的周期按所选太阳星座、期间的代表日星位和编辑规则生成分项建议。周运从周一开始，月运和年运从公历周期的首日开始。长周期按当前日期标出进度和阶段建议。更正稿件保留旧版，收藏按原版次回看。新版深度解读提交所选周期的标识，由后端复核版本、阶段和对应栏目后保存依据。

## 3. 接入 AI 模型与知识库

在 `.env` 设置 `AI_PROVIDER`、`AI_API_KEY`、`AI_MODEL`，重新创建 API 容器。使用官方 DeepSeek 时设 `AI_PROVIDER=deepseek`、`AI_MODEL=deepseek-flash`，省略 `AI_BASE_URL` 即使用官方端点。DeepSeek 对话以非思考模式执行工具调用。`AI_BASE_URL` 可配置自定义服务端点。

使用支持 Embedding 的端点时，可设置 `AI_EMBEDDING_MODEL` 并选择支持输出 1536 维向量的模型，再执行 `seed_knowledge --embed`。DeepSeek 官方聊天端点使用术语检索。

```sh
docker compose up -d --wait
docker compose exec api python -m scripts.seed_knowledge --embed
```

当前包含 AI 塔罗师、占卜师、占星师、解梦助手和报告助手。每轮校验角色和已绑定的体验，裁剪最近六轮历史，按角色检索知识，再由 Pydantic AI 调用只读工具、生成结构化结果并核对引用。知识片段和向量保存在 MySQL，按术语别名匹配，配置向量后由 Python 对同角色、同模型的片段补做余弦相似度排序。[Pydantic AI](https://ai.pydantic.dev/agents/)

发送传入 `client_message_id`、`text` 和 `task`。同一会话同时生成一轮；中断或失败后可用相同消息 ID 和 `retry: true` 重试。Agent 在发消息的请求内运行，支持超时与断开取消。SSE 先发 `status`，再发带引用的 `result`。 [FastAPI SSE](https://fastapi.tiangolo.com/tutorial/server-sent-events/)

## 4. 微信小程序虚拟支付

首个道具提供额外 1 次报告精修。用户在微信小程序的体验权益页购买，到账后账号可跨端使用。每日免费 AI 次数优先，报告精修保存成功后扣除，生成失败时释放暂占次数。已确认的全额退款会收回该订单的剩余权益。

- 微信公众平台开通个人主体虚拟支付、发布道具并核对道具单价。iOS 购买还需要设置小程序简称和开通 Apple IAP。 [微信个人主体接入指引](https://developers.weixin.qq.com/miniprogram/dev/platform-capabilities/business-capabilities/virtual-payment/person.html)
- 后端私有环境配置使用 `WECHAT_APP_ID`、`WECHAT_APP_SECRET`、`WECHAT_VIRTUAL_PAY_OFFER_ID`、`WECHAT_VIRTUAL_PAY_APP_KEY`、`WECHAT_VIRTUAL_PAY_PRODUCT_ID` 与 `WECHAT_VIRTUAL_PAY_PRICE_FEN`。支付金额以分保存，现网环境标记为 0。
- 在微信公众平台的消息推送设置中使用 HTTPS 地址 `/api/v1/pay/notify`，消息格式选择 XML，加密方式选择安全模式。服务器配置对应的 `WECHAT_PUSH_TOKEN` 和 `WECHAT_PUSH_ENCODING_AES_KEY`。 [微信消息推送](https://developers.weixin.qq.com/miniprogram/dev/framework/server-ability/message-push.html)
- 在独立 MySQL 库预演迁移，正式部署前备份。应用通过发货推送或签名查单确认到账。同一微信订单只发放一次，查单补发后回告微信。 [微信查单接口](https://developers.weixin.qq.com/miniprogram/dev/server/API/VirtualPayment/api_query_order.html)
- 核对消息推送和商户配置后，以 `WECHAT_VIRTUAL_PAY_ENABLED=true` 开放入口。开通 iOS 后另设 `WECHAT_VIRTUAL_PAY_IOS_ENABLED=true`。用获授权的小额真机订单核对支付、发货、额度和后台账单金额，验收后再提交小程序正式审核。

## 5. 开发与验证

```sh
uv sync
uv run ruff check .
uv run python -m pytest -q
```

将 `TEST_DATABASE_URL` 指向独立的 MySQL 测试数据库。先以该地址作为 `DATABASE_URL` 运行 `uv run alembic upgrade head` 和 `uv run python -m scripts.seed_knowledge`。集成测试使用模型替身验证对话、工具和引用，真实模型联调取决于模型配置。

前端联调与现有示例范围见[前端 README](../frontend/README.md)。进阶盘型、云端深度报告、真人社交和权益服务仍属后续范围。支付保持关闭。

## 社区审核与真人匹配

开发环境管理员可从「关系与社区 → 社区审核」处理举报。正式环境用 `COMMUNITY_REVIEWER_IDS` 配置已注册普通账号的 UUID 数组，审核权限由服务端校验。

开发环境默认开放真人匹配。正式环境在私聊、审核和拉黑验收后通过 `COMMUNITY_MATCHING_ENABLED=true` 开放入口。用户仍需先开放主页并明确参与。同生日选项仅使用本人选择公开的公历月日。
