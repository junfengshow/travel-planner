# 旅行助手 API

旅行助手的独立 Python 服务。通过模型工具调用生成行程，支持本地城市资料回退。页面位于 `apps/travel-web`。

## 本地启动

在仓库根目录运行 `./scripts/start.sh`，然后从 [首页](http://127.0.0.1:5173/) 进入 [旅行助手](http://127.0.0.1:5173/travel-agent)。

共享前端已经运行时，可以执行 `npm run start:agent` 单独启动 FastAPI 服务。服务监听 `127.0.0.1:8788`，前端通过 `/api/travel-agent` 代理请求。[接口文档](http://127.0.0.1:8788/api/travel-agent/docs)

本服务需要 Python 3.11+ 和 uv。按 `Ctrl+C` 停止启动命令创建的服务。

## 聊天接口

`POST /api/travel-agent/chat` 接收 `session_id` 和 `messages`，每条消息含 `role` 与 `content`。最近一条带有行程的助手消息可同时传入 `itinerary`，用于后续调整。省略会话 ID 时服务会生成一个 UUID，可从响应头 `X-Travel-Session-Id` 读取。回复使用 `text/event-stream`，其中 `status` 是查询状态，`delta` 是新增文本，`plan` 是完整行程，`execution` 是执行记录快照，`done` 表示回复成功结束。

配置模型后，服务转发模型的文本增量，并在接收完工具参数后执行查询或提交行程。使用本地资料时，回复按状态、文字和行程发送。出发地和目的地不齐时会先追问。天数默认 3 天，人数默认 1 人，日期和预算可以留空。

## 会话执行过程

每轮聊天按会话 ID 保存用户原文、模型调用、工具参数及结果、分步耗时、回复和行程。执行记录保存在同一个 SQLite 文件的 `chat_executions` 表。列表接口为 `GET /api/travel-agent/sessions/{session_id}/runs`，在路径后追加运行 ID 可以读取明细。

`DELETE /api/travel-agent/sessions/{session_id}` 删除对应执行记录。删除完成后，旧会话 ID 的聊天请求返回 410。

用量取自流式模型服务上报的 Token，服务只累计已上报的数据。停止生成会保留已有输出和步骤，执行状态标记为已中止。[Chat Completions 流式用量](https://developers.openai.com/api/reference/resources/chat/subresources/completions/streaming-events/)

## 模型配置

在旅行助手左侧打开「模型配置」，填写 Chat Completions 基础地址、模型 ID 和可选 API Key。保存后下一次请求立即使用新配置，地址和模型同时留空时使用本地规划。页面设置优先于环境变量，保存在服务端 `.travel-data/travel-agent.llm.sqlite`，仅返回密钥是否已配置。可通过 `TRAVEL_AGENT_SETTINGS_DB` 指定配置数据库。

杭州、成都和西安可直接用本地资料生成行程。补充需求支持常见的交通方式、出行节奏和饮食偏好关键词。其他目的地及更细的偏好可以由模型处理。

| 环境变量 | 用途 |
| --- | --- |
| `DEEPSEEK_API_KEY` | 启用官方 DeepSeek 服务，默认模型为 `deepseek-flash` |
| `TRAVEL_AGENT_MODEL_URL` | 自定义 Chat Completions 兼容服务的基础地址 |
| `TRAVEL_AGENT_MODEL_NAME` | 自定义模型 ID，服务需支持函数工具调用 |
| `TRAVEL_AGENT_MODEL_TOKEN` | 自定义服务的密钥，与基础地址一起配置 |

密钥仅由服务端读取。启用模型后，生成请求中的旅行需求会发给配置的模型服务。模型失败时，支持的城市会回到本地资料。

## Agent 详情

在旅行助手侧栏打开「Agent 详情」，可查看当前 Agent 的工具声明、参数和本地回退关系。规划提示词用于行程生成接口和聊天，对话补充提示词只用于聊天。提示词与模型配置保存在同一 SQLite 文件，保存后用于下一次模型请求。保存默认文本会清除自定义覆盖。

班次、票价、开放时间和余票由查询平台确认。预算卡片给出分配建议，行程时间用于安排行程节奏。

## 服务端目录

| `travel_agent_api` 下的路径 | 职责 |
| --- | --- |
| `api.py` | FastAPI 入口，初始化共享配置和存储，注册各模块路由 |
| `chat/` | 聊天请求、SSE 回复、模型工具调用和本地对话回退 |
| `planning/` | 行程生成、约束校验、日期和预算分配、本地城市资料 |
| `llm/` | Chat Completions 客户端与模型配置 |
| `execution/` | 执行步骤、Token、SQLite 记录和会话查询 |
| `agent_config/` | Agent 信息和提示词配置 |

## 三方库在代码里的用途

| 库 | 用途 | 阅读入口 |
| --- | --- | --- |
| FastAPI | 注册 HTTP 路由、通过 `Depends` 读取本次请求使用的配置、通过 `StreamingResponse` 发送 SSE | [聊天路由](travel_agent_api/chat/routes.py) |
| Pydantic | 校验请求、行程和模型响应，通过 `model_json_schema()` 生成模型工具参数声明 | [行程数据模型](travel_agent_api/planning/schemas.py)、[聊天工具声明](travel_agent_api/chat/streaming.py) |
| HTTPX | 异步调用外部模型，用 `AsyncClient.stream()` 读取文本、工具参数片段和模型上报的 Token 用量 | [模型客户端](travel_agent_api/llm/client.py) |
| Uvicorn | 运行 FastAPI 应用，启动命令使用 `travel_agent_api.api:app` 作为入口 | [应用入口](travel_agent_api/api.py) |
| pytest、AnyIO | 运行异步测试，配合 HTTPX 的 `ASGITransport` 和 `MockTransport` 测试接口及模型流 | [聊天流测试](tests/test_chat.py) |

SQLite 持久化使用 Python 标准库 `sqlite3`。依赖范围写在 [pyproject.toml](pyproject.toml)，锁定版本写在 [uv.lock](uv.lock)。

模型接口与地图查询参数参见 [DeepSeek 工具调用](https://api-docs.deepseek.com/guides/tool_calls/) · [高德 URI 地点搜索](https://lbs.amap.com/api/uri-api/guide/search/search?type=spa)。杭州本地路线参考 [杭州市文化广电旅游局精品线路](https://wgly.hangzhou.gov.cn/module/download/downfile.jsp?classid=0&filename=c3ccb4250d3143a09047ee20fbe1170c.pdf#page=1) 与 [杭州世界遗产旅游资料](https://zjjcmspublic.oss-cn-hangzhou-zwynet-d01-a.internet.cloud.zj.gov.cn/jcms_files/jcms1/web3039/site/attach/538/2307051510367229.pdf#page=5)。
