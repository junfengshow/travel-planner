# 行间 · 多 Agent 旅行规划

面向目的地已确定的 3–5 天自由行。第一版支持北京、上海、广州、深圳、成都出发前往杭州。Demo 无需模型或供应商凭据。

[首页](http://127.0.0.1:5173/)提供两个入口。[行程](http://127.0.0.1:5173/planner)是带侧栏的规划工作台。[旅行助手](http://127.0.0.1:5173/travel-agent)是独立聊天页，支持用对话生成和调整 1–7 天的交通、景点和美食计划，并实时展示流式回复。[Python 服务与配置](apps/travel-agent-api/README.md)

## 本地启动

需要 Node.js 20.19+ 或 22.12+、Python 3.11+ 和 uv。在仓库根目录运行。

```bash
./scripts/start.sh
```

脚本会准备依赖并启动共享前端、原规划后端和旅行助手 Python 服务。按 `Ctrl+C` 停止这三个服务。

访问 [行间](http://127.0.0.1:5173/) 或 [API 文档](http://127.0.0.1:8787/api/docs)。行程和历史存放在仓库根目录的 `.travel-data/trips.sqlite`。可以用 `TRAVEL_DB` 指定数据库文件。

## 使用

1. 从首页进入「行程」，填写旅行需求。点击「确认旅行约束」，检查日期、总预算、住宿限制和已订项目。
2. 点击「搜索并生成行程」。查看每日时间线、交通方式与换乘缓冲、费用、候选来源和平台入口。
3. 使用时间线上的锁定按钮保留班次、酒店或活动时段。在「调整行程」输入「保持航班，换一家便宜的酒店」「第二天轻松一点」或「把总预算改成 9000」。
4. 在「修改历史」查看版本，以及当前版本与上版的费用、时间、路线和安排差异。超时后可以重查缺失数据。行程地址带有 `?trip=` 参数，可以在同一台本机重新打开。
5. 在行程详情或行程列表打开「执行过程」，可按版本查看用户输入、各轮 Agent 执行及工具结果。旧版本展示已保存的快照。

已经预订的酒店和活动可选择附近地标用于路线估算。Demo 的班次与价格是样例，平台入口为样例供应商返回的通用链接。正式报价失效后，页面暂停显示该报价的预订入口并触发重新查询。

## 运行日志

在「评测与运维 → 运行日志」切换两个页签。

- **系统日志**记录服务启停、API 路由模板、HTTP 状态码、请求耗时和异常类型。SQLite 保留最近 2,000 条。
- **Agent 执行日志**记录各次执行的状态、耗时、关联行程和版本。展开可查看 Agent、工具调用、重排轮次以及超时和回退。需求待补充和生成失败的记录也可查询。

两类日志保存在行程使用的 SQLite 数据库中。新记录可通过请求 ID 关联，API 响应通过 `X-Request-ID` 返回该 ID。运行日志页面展示运维字段，完整执行轨迹可从行程的「执行过程」查看。

每个页签的「清空」会处理该分类的全部日志。清空后，新日志会继续记录，行程详情中的执行过程仍可查看。

## 评测集

在「评测与运维 → 评测集」新增、编辑、删除或运行用例。新增时可选场景模板，调整出发地、天数、人数和预算，并添加对行程状态、费用等字段的断言。「自定义行程断言」只执行填写的断言。首次启动导入 6 条已有用例，之后以 SQLite 保存的用例为准。每次评测保留当时的用例名称、版本和断言结果，编辑或删除用例后仍可查看历史报告。

评测通过实际规划 API 执行，使用固定供应商样例、本地解析规则和两轮重排上限。评测行程与步骤使用独立的临时数据库，评测报告保存在应用 SQLite 数据库中。运行记录的请求 ID 可与系统日志核对。

启用「配置」中的 LLM 后，在评测页勾选「LLM 裁判」即可对可用的样例行程评分。裁判使用配置的 Chat Completions 兼容模型和 JSON 输出，对偏好匹配、行程节奏、路线衔接、可执行性分别给出 1–5 分和理由，四项等权计算总分。报告保存裁判模型、评分标准版本和分项理由，结构化断言单独计算通过率。无完整行程的用例会标记跳过，裁判请求出错时会在报告中显示原因。

在 Langfuse 项目设置中创建 API 密钥，然后打开「评测与运维 → 配置 → Langfuse 配置」，填写服务地址、Public Key 和 Secret Key 后保存。配置立即生效，服务地址和密钥存放在后端数据库同目录的 `trips.sqlite.langfuse.sqlite`，文件权限为 `0600`。也可通过启动环境的 `LANGFUSE_BASE_URL`、`LANGFUSE_PUBLIC_KEY` 和 `LANGFUSE_SECRET_KEY` 提供初始配置。保存后，配置页仅显示状态，地址留空代表沿用已保存地址。

保存后可点击「测试连接」，验证这组密钥能否访问当前实例的项目。然后在评测页勾选「记录到 Langfuse」，通过 Langfuse 2.x API 同步报告。可在 Langfuse 中通过评测报告里的实验名称或 Trace ID 查找对应记录。导出失败也会保留本地断言结果。

## 验证

启动服务后在仓库根目录执行以下命令。

```bash
npm test
npm run build
python3 scripts/smoke.py
```

HTTP 冒烟使用前端代理，覆盖正常生成、预设 ¥8,000 超预算重排、锁定航班后通过自然语言换酒店、住宿超时后展示部分结果并重查。要直连后端可传 `--base http://127.0.0.1:8787`。

## 目录与执行流程

| 路径 | 职责 |
| --- | --- |
| `apps/travel-web` | React 与 TypeScript 界面 |
| `apps/travel-web/src/travel-agent` | 旅行助手页面与每日行程 |
| `apps/travel-agent-api` | FastAPI 服务、模型工具循环与本地城市资料 |
| `apps/travel-web/src/evaluations` | 评测用例、运行历史与断言结果 |
| `apps/travel-web/src/logs` | 运行日志页签、清空操作与行程执行详情 |
| `apps/travel-agents/travel/agents` | 六个 Agent、硬约束检查和自然语言修改解析 |
| `apps/travel-agents/travel/evaluations` | 评测用例、离线执行、报告存储与 API |
| `apps/travel-agents/travel/logs` | 系统日志、Agent 执行轨迹、日志存储与 API |
| `apps/travel-agents/travel/providers` | 四类供应商协议、Demo、HTTP 网关与 OSRM 适配器 |
| `apps/travel-agents/travel/workflow.py` | LangGraph 的条件分流、搜索扇入及最多两轮自动调整 |
| `apps/travel-agents/travel/storage.py` | SQLite 版本快照，按基准版本比较后追加 |
| `scripts/start.sh` | 启动和停止本地开发服务 |
| `scripts/smoke.py` | 对运行中的服务执行四个 HTTP 验收场景 |

需求确认后，出行、住宿、游玩节点并行查询。行程节点选择候选，计算活动时段、市内交通与费用。检查节点以结构化问题反馈预算、时区、重叠、衔接、营业窗口、锁定项、报价时效及体验问题。存在可修复的硬约束冲突时，图只调度相应的供应商节点，再计算必要的路线和行程。每轮的快照、问题和执行环节随版本保存。

## 数据接入

| 数据 | 本地默认 | 配置入口 | 本次验证 |
| --- | --- | --- | --- |
| 航班与高铁 | 杭州 Demo | `TRAVEL_TRANSPORT_URL` / `TRAVEL_TRANSPORT_TOKEN` | Demo |
| 酒店 | 杭州 Demo | `TRAVEL_STAY_URL` / `TRAVEL_STAY_TOKEN` | Demo |
| 景点与活动 | 杭州 Demo | `TRAVEL_ACTIVITY_URL` / `TRAVEL_ACTIVITY_TOKEN` | Demo |
| 市内路线 | 离线 Demo | `TRAVEL_ROUTE_URL` / `TRAVEL_ROUTE_TOKEN`，或 `TRAVEL_OSRM_URL` | Demo 与真实 OSRM API |
| 自然语言解析 | DeepSeek Flash，无 Key 时使用本地中文规则 | 左侧导航「评测与运维」下的「配置」或 `TRAVEL_MODEL_URL` / `TRAVEL_MODEL_NAME` / `TRAVEL_MODEL_TOKEN` | 本地规则与模拟模型接口 |

后端通过进程环境读取配置。HTTP 供应商适配器支持已授权的网关地址和可选 Bearer Token。商业供应商需在网关将原始回包映射到应用的数据模型。网关的 `POST` 合约如下。

- 交通、住宿、活动查询输入为 `{type, requirements, cheaper, ids}`，交通另含 `slots` 和 `mode`。响应为 `{"items": [...]}`，分别使用 `Leg`、`Stay`、`Activity` 模型。应支持按 `ids` 重新查询指定报价。
- 路线查询输入为 `{type:"route", origin, destination, travelers}`，响应使用 `Route` 模型。配置 `TRAVEL_OSRM_URL` 时，OSRM 适配器直接调用路线 API。
- 供应商回传的 `quote` 保留来源、查询时间、币种、最小货币单位金额、报价有效期、预订链接和数据状态。正式报价标记为 `live` 并提供有效期。总预算按人民币校验，外币金额保留原币种并标为待确认。
- 模型使用兼容 Chat Completions 的基础地址，例如网关的 `/v1`。模型用于将修改文本解析为结构化指令。价格、时间、锁定和校验由代码与供应商数据决定。
- 默认 LLM 地址为 `https://api.deepseek.com`，模型 ID 为 `deepseek-flash`。通过配置页保存 Key，或启动时提供 `DEEPSEEK_API_KEY`，即可启用。无 Key 时继续使用本地规则。[DeepSeek 模型文档](https://api-docs.deepseek.com/quick_start/pricing/)
- 页面保存的模型配置立即生效，并优先于环境变量。Key 存放在后端数据库同目录的 `trips.sqlite.llm.sqlite`，文件权限为 `0600`。更换协议、主机或端口时，请填写新服务的 Key。
- 供应商超时默认为 4 秒，可设置 `TRAVEL_PROVIDER_TIMEOUT`。自动调整默认最多两轮，可用 `TRAVEL_MAX_REPLANS` 减少轮数。

模型字段可查看 [数据模型](apps/travel-agents/travel/models.py)。本次未找到交通、住宿、景点或模型的商业凭据。真实路线接入用 OSRM 公共演示端点单次查询「西湖湖滨 → 雷峰塔」，得到驾车 2.5 公里、4 分钟，车费仍为估算。OSRM 公共实例仅用于符合其使用条款的低频演示，应用默认使用离线 Demo。[OSRM 演示服务使用条款](https://github.com/Project-OSRM/osrm-backend/wiki/Demo-server)

西湖摄影来自 Yinweichen，图片经过缩放及 JPEG 压缩。[Wikimedia Commons 原图](https://commons.wikimedia.org/wiki/File:West_Lake_Panorama_at_Dusk.jpg) · [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)
