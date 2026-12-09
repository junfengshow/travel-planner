"""为工作流界面提供节点职责、实际用户提示和工具契约。"""

from typing import Literal

from pydantic import BaseModel, Field

from travel.agents.requirements import REQUIREMENT_QUESTIONS
from travel.providers.contracts import Providers


class WorkflowToolInfo(BaseModel):
    name: str
    entrypoint: str
    input: str
    output: str
    provider: str | None = None


class WorkflowNodeInfo(BaseModel):
    label: str
    mode: Literal["rules", "model", "workflow"] = "rules"
    rules: list[str]
    questions: list[str] = Field(default_factory=list)
    tools: list[WorkflowToolInfo] = Field(default_factory=list)


def describe_workflow(providers: Providers, max_replans: int) -> dict[str, WorkflowNodeInfo]:
    return {
        "requirements": WorkflowNodeInfo(
            label="需求 Agent",
            rules=[
                "收集出发地、目的地、出返程日、人数和总预算。缺项时返回补充问题。",
                "校验杭州目的地、出发日期及含首尾 3–5 天的行程，核对已订项目的时间和位置。",
                "把有效的已订班次、住宿和活动转换为锁定项，保留已付金额。",
            ],
            questions=list(REQUIREMENT_QUESTIONS.values()),
        ),
        "interpret_revision": WorkflowNodeInfo(
            label="解析修改指令",
            mode="model",
            rules=[
                "将修改文本解析为预算、出行、住宿或游玩的结构化调整指令。",
                "启用 LLM 时使用当前系统提示词和候选项。模型失败或未启用时采用本地规则。",
            ],
            tools=[WorkflowToolInfo(
                name="LLM 调用",
                entrypoint="complete_chat",
                input="系统提示词、当前交通／住宿／活动候选的 ID 与名称，以及用户的修改文本。",
                output="兼容 Chat Completions 的模型响应，随后校验为 Adjustment。",
            )],
        ),
        "dispatch": WorkflowNodeInfo(
            label="按需分派",
            mode="workflow",
            rules=[
                "按本轮范围、锁定项及报价有效期，决定是否并行查询出行、住宿和游玩候选。",
                "无需查询供应商时直接编排行程。需求待补充时结束本次运行。",
            ],
        ),
        "transport": WorkflowNodeInfo(
            label="出行 Agent",
            rules=[
                "按去程／返程与航班／高铁方式筛选候选，保留指定 ID 的报价刷新结果。",
                "启用省钱重排时按已知人民币报价排序。供应商超时或异常时返回对应提示。",
            ],
            tools=[WorkflowToolInfo(
                name="跨城交通查询",
                entrypoint="TransportProvider.transport",
                input="标准化旅行需求、查询时间、省钱标记、指定候选 ID、待查的往返方向及交通方式。",
                output="跨城班次候选、出发抵达时间及报价。",
                provider=providers.modes["transport"],
            )],
        ),
        "stay": WorkflowNodeInfo(
            label="住宿 Agent",
            rules=[
                "核对入住覆盖、容量、区域、房型、免费取消、距湖滨距离及每晚价格上限。",
                "刷新指定候选时保留匹配 ID 的结果。启用省钱重排时按已知人民币报价排序。",
            ],
            tools=[WorkflowToolInfo(
                name="住宿查询",
                entrypoint="StayProvider.stays",
                input="标准化旅行需求及住宿约束、查询时间、省钱标记、指定候选 ID。",
                output="酒店候选、房型、入住退房日期、容量和报价。",
                provider=providers.modes["stay"],
            )],
        ),
        "activity": WorkflowNodeInfo(
            label="游玩 Agent",
            rules=[
                "保留具有营业或预约时段的候选，以及按指定 ID 刷新的活动。",
                "供应商超时或异常时保留失败提示，其他并行查询继续执行。",
            ],
            tools=[WorkflowToolInfo(
                name="景点与活动查询",
                entrypoint="ActivityProvider.activities",
                input="标准化旅行需求及兴趣、查询时间、省钱标记、指定候选 ID。",
                output="景点与活动候选、可用时段、预约信息及报价。",
                provider=providers.modes["activity"],
            )],
        ),
        "itinerary": WorkflowNodeInfo(
            label="行程 Agent",
            rules=[
                "保留锁定项及本轮范围外的交通和住宿，用固定事件划分每天的可用时段。",
                "按可用窗口安排活动，检查市内路线和换乘缓冲，并逐段计算费用。",
                "按订单去重费用，计算已知人民币总额并标记报价是否完整。",
            ],
            tools=[WorkflowToolInfo(
                name="市内路线查询",
                entrypoint="RouteTool.transfer",
                input="起点、终点和换乘缓冲。路线供应商同时接收旅客人数与查询时间。",
                output="路线耗时、距离、报价及换乘缓冲。优先复用有效路线，供应商失败时使用距离估算。",
                provider=providers.modes["route"],
            )],
        ),
        "check": WorkflowNodeInfo(
            label="检查 Agent",
            rules=[
                "校验预算、交通班次、住宿要求及已锁定项目。",
                "检查时区、事件重叠、换乘耗时、营业窗口和每日安排强度。",
                "核对报价有效期、币种和金额，为可修复的问题标记可重查的范围。",
            ],
        ),
        "prepare_retry": WorkflowNodeInfo(
            label="定向重排",
            mode="workflow",
            rules=[
                f"最多自动重排 {max_replans} 轮。根据硬约束问题选择下一轮范围，预算问题每轮尝试一个可调环节。",
                "按问题记录需刷新报价的范围、待修复日期和应避开的候选。",
                "供应商超时或不可用的范围保留部分结果，由用户决定是否重查。",
            ],
        ),
        "result": WorkflowNodeInfo(
            label="返回结果",
            mode="workflow",
            rules=["根据检查问题和供应商结果返回完成、部分结果或冲突。缺少必要需求时返回补充问题。"],
        ),
    }
