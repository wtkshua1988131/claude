# AI Native 技术架构前置选型报告

> 面向"原有业务重构为 AI Native 工作方式"的整体技术选型与评测体系设计。

---

## 第一部分：核心模块选型与整体链路

将传统业务重构为 AI Native 模式，本质是把"流程驱动 + 人工决策"改造为"Agent 驱动 + LLM 决策 + 工具执行"。下面逐模块拆解。

### 一、各模块作用

#### 1. Agent 框架（编排层）
负责 **任务规划、推理循环（ReAct/Plan-Execute）、多 Agent 协作、状态机管理**。是整个系统的"大脑调度器"。
- 选型参考：Claude Agent SDK、LangGraph、AutoGen、CrewAI、Dify
- 关键能力：循环控制、子 Agent 分发、上下文压缩、错误重试

#### 2. Memory 层（记忆）
解决 LLM 无状态问题，分三层：
- **短期记忆**：当前会话 context（窗口内）
- **工作记忆**：跨轮次摘要、scratchpad
- **长期记忆**：用户偏好、历史决策、事实库（向量库 + KV）
- 选型：Mem0、Zep、Letta、自建（Redis + PGVector）

#### 3. Skill（技能/能力包）
对"高频复合任务"的封装，是 prompt + tool + workflow 的组合包。比 Tool 粒度更粗，比 Agent 更轻。
- 例：「写周报」「数据清洗」「合同审查」
- Claude Skills、OpenAI GPTs Action 都属此类
- 价值：复用、降本（少 token）、行为标准化

#### 4. MCP（Model Context Protocol）
**标准化的"模型-工具/数据源"连接协议**，相当于 AI 时代的 USB-C。
- 作用：解耦 Agent 与外部系统（数据库、SaaS、内部服务）
- 一次接入，多 Agent 复用；客户端/服务端分离
- 选型：官方 MCP Server（GitHub、Slack、Postgres 等）+ 自研业务 MCP Server

#### 5. Tool Use（工具调用）
LLM 通过 function calling 调用原子能力。是最细粒度的执行单元。
- 分类：检索类、计算类、写操作类、外部 API
- 关键：schema 设计、参数校验、幂等、错误返回结构化

#### 6. Runtime（运行时）
Agent 实际执行环境，承载推理循环 + 工具调用 + 状态持久化。
- 关注点：并发模型、流式输出、超时/中断、Token 计费、可观测性（Trace）
- 选型：Temporal、Restate、LangGraph Server、自研 K8s Job

#### 7. 沙箱（Sandbox）
执行**不可信代码 / 高风险操作**的隔离环境（代码解释器、Shell、浏览器自动化）。
- 选型：E2B、Daytona、Firecracker microVM、gVisor、Docker + seccomp
- 关键：网络白名单、文件系统隔离、资源配额、会话生命周期

#### 8. 权限（Auth & Policy）
- **身份**：用户 / Agent / 服务 三类主体，OIDC + Service Account
- **授权**：工具级 RBAC、数据行级 ABAC、Human-in-the-loop 审批
- **审计**：每次 tool call 留痕，可回放
- 关键：Agent 代表用户调用时的 token 传递（On-Behalf-Of）

#### 9. 知识库（RAG）
企业私有知识的检索源。
- Pipeline：文档解析 → 切片 → embedding → 向量库 + 倒排 → 混合检索 → rerank → 注入 context
- 选型：向量库（Milvus、Qdrant、PGVector）+ 检索框架（LlamaIndex、Haystack）
- 进阶：GraphRAG、Agentic RAG（让 Agent 自己决定检索策略）

---

### 二、整体链路

```
┌─────────────────────────────────────────────────────────────┐
│  用户 / 上游系统 (Web / IM / API / 工单)                       │
└───────────────────────┬─────────────────────────────────────┘
                        │ 请求 + 身份 token
                        ▼
┌─────────────────────────────────────────────────────────────┐
│  接入层：网关 + AuthN/AuthZ + 限流 + 路由                       │
└───────────────────────┬─────────────────────────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────────┐
│  Agent 框架（编排层）                                          │
│   ├─ Planner：拆解任务                                         │
│   ├─ Router：选 Skill / 子 Agent                              │
│   └─ Executor：ReAct 循环                                     │
└──┬─────────┬──────────┬──────────┬───────────┬───────────────┘
   │         │          │          │           │
   ▼         ▼          ▼          ▼           ▼
┌──────┐ ┌──────┐ ┌──────────┐ ┌──────┐ ┌───────────┐
│Memory│ │Skill │ │   MCP    │ │ Tool │ │ 知识库 RAG  │
│ 三层  │ │ 复用 │ │ 协议层   │ │ 原子 │ │ 向量+图谱   │
└──┬───┘ └──┬───┘ └────┬─────┘ └──┬───┘ └─────┬─────┘
   │        │          │          │           │
   └────────┴──────────┴──────────┴───────────┘
                        │
                        ▼
┌─────────────────────────────────────────────────────────────┐
│  Runtime（执行时）：调度 / 流式 / 状态 / Trace                  │
└───────────────────────┬─────────────────────────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────────┐
│  沙箱层：代码执行 / Shell / 浏览器 / 文件 IO                    │
└───────────────────────┬─────────────────────────────────────┘
                        ▼
┌─────────────────────────────────────────────────────────────┐
│  数据/系统层：业务 DB、SaaS、内部服务、对象存储                  │
└─────────────────────────────────────────────────────────────┘

横切关注点：权限（贯穿每层）、可观测性（Trace/Log/Metric）、成本（Token 计量）、安全（PII/越权）
```

**典型一次请求时序**：
1. 用户请求 → 网关鉴权 → 注入用户身份
2. Agent 框架接收 → 从 **Memory** 拉取上下文与偏好
3. **Planner** 拆解 → 选择 **Skill**（或直接进入 ReAct）
4. 推理时若需事实 → 查 **知识库 RAG**
5. 需操作外部系统 → 经 **MCP** 调用对应 **Tool**
6. 涉及代码/Shell → 进 **沙箱** 执行
7. 写操作 → 走 **权限** 二次校验（必要时 HITL 审批）
8. 结果回流 → **Memory** 沉淀 → 流式返回用户
9. 全链路 **Runtime** 记录 Trace、Token、耗时

---

### 三、核心模块选型优先级

| 阶段 | 必备 | 可后置 |
|---|---|---|
| MVP | Agent 框架、Tool Use、RAG、基础权限 | Skill、长期 Memory |
| 试点 | + MCP、沙箱、可观测性 | 多 Agent |
| 规模化 | + Skill 市场、长期 Memory、HITL 审批、成本治理 | GraphRAG、自研 Runtime |

建议**先用 Claude Agent SDK / LangGraph + MCP 跑通一条业务线**，再横向扩展，避免一次性铺大平台导致选型空转。

---

## 第二部分：评测体系选型与嵌入

评测（Evaluation）不是上线后才做的事，而是**贯穿设计、开发、灰度、运行全生命周期的基础设施**，地位等同于传统软件的"测试 + 监控"。

### 一、评测体系的模块拆解

#### 1. 评测对象分层
不同层用不同方法，混在一起评测必然失真。

| 层级 | 评测目标 | 方法 |
|---|---|---|
| **Model 层** | 基座模型选型（Opus/Sonnet/Haiku/开源） | 公开 benchmark + 业务私有集 |
| **Prompt/Skill 层** | 单个 Skill 的稳定性、格式遵从 | 单元级 eval、回归集 |
| **Tool/MCP 层** | 工具调用准确率、参数正确性 | Function calling eval |
| **RAG 层** | 检索召回、答案忠实度 | RAGAS、Ragas-faithfulness |
| **Agent 层** | 端到端任务完成率、轨迹质量 | Trajectory eval、Task success |
| **系统层** | 延迟、成本、稳定性、安全 | APM + 红队 |

#### 2. 评测数据集（Golden Set）
- **来源**：业务真实日志脱敏 + 专家标注 + 合成数据（用大模型造 corner case）
- **结构**：input / expected output / 评分标准 / 难度标签 / 业务场景标签
- **治理**：版本化（像代码一样管理）、定期淘汰过时样本、防数据泄漏到训练
- **规模建议**：核心场景 200–500 条高质量优于 5000 条噪声样本

#### 3. 评测方法
- **Rule-based**：正则、JSON schema、关键字段精确匹配（成本最低，优先用）
- **Reference-based**：BLEU/ROUGE/Embedding 相似度（适合摘要、翻译）
- **LLM-as-Judge**：用更强模型打分（适合开放式回答）
  - 关键：rubric 要细、用 pairwise 比较优于 1-5 打分、消除位置偏差
- **Human eval**：金标准，用于校准 LLM judge、抽样审计
- **A/B / Online**：CTR、采纳率、转人工率、用户点赞

#### 4. 评测工具选型

| 类型 | 选项 |
|---|---|
| 框架 | Promptfoo、DeepEval、Langfuse、Braintrust、Phoenix(Arize)、Evidently |
| RAG 专用 | RAGAS、TruLens |
| Agent 轨迹 | LangSmith、Langfuse Traces、AgentBench |
| 红队/安全 | Garak、PyRIT、Giskard |
| 自建 | Pytest + LLM Judge + 自家 dashboard |

#### 5. 评测运行模式
- **离线评测（CI 卡点）**：Prompt/Skill 改动 → 跑回归集 → 不达标阻断合并
- **预发评测（金丝雀）**：新版本对历史 trace 重放比对
- **在线评测（生产）**：流量采样 → 异步 LLM Judge → 漂移告警
- **持续评测**：每日跑核心集，监控指标漂移（模型供应商悄悄换权重时尤其重要）

#### 6. 核心指标体系
- **质量**：Task Success Rate、Faithfulness、Groundedness、Format Compliance
- **效率**：P50/P95 延迟、Token 消耗、工具调用次数
- **成本**：每任务 $、每用户 $
- **安全**：越狱率、PII 泄漏率、有害输出率
- **体验**：用户采纳率、转人工率、重试率

---

### 二、评测嵌入到主链路

评测作为**第二条平行链路 + 横切层**接入：

```
┌────────────────────────────────────────────────────────────┐
│             业务运行主链路（第一部分架构）                     │
│  用户 → 网关 → Agent → Memory/Skill/MCP/Tool/RAG            │
│            → Runtime → 沙箱 → 数据/系统层                    │
└──────────────────────────┬─────────────────────────────────┘
                           │ Trace 采样 / 日志
                           ▼
┌────────────────────────────────────────────────────────────┐
│             评测平台（Eval Platform）                         │
│  ┌──────────────┐  ┌──────────────┐  ┌──────────────────┐  │
│  │ 数据集管理    │  │ Judge 引擎    │  │ 指标 & Dashboard │  │
│  │ (Golden Set) │  │(Rule+LLM+Human)│ │  (漂移/对比)      │  │
│  └──────┬───────┘  └──────┬───────┘  └────────┬─────────┘  │
│         └─────────┬───────┴───────────────────┘            │
│                   ▼                                         │
│            评测 Runner（离线/在线/CI）                        │
└─────┬──────────────┬─────────────┬──────────────┬──────────┘
      │              │             │              │
   选模型         Prompt CI     发布门禁       生产漂移告警
      ▼              ▼             ▼              ▼
┌──────────┐   ┌──────────┐  ┌──────────┐  ┌──────────────┐
│ Model 选型│   │ Skill 库 │  │ Release  │  │ 回滚 / 调参   │
└──────────┘   └──────────┘  └──────────┘  └──────────────┘
```

#### 各模块的具体接入点

| 主链路模块 | 评测接入方式 |
|---|---|
| **Agent 框架** | 全链路 Trace 上报；Trajectory eval 打分；多 Agent 协作成功率 |
| **Memory** | 记忆召回准确率、过期/冲突检测、人格漂移检测 |
| **Skill** | 每个 Skill 维护独立回归集，Skill 上架前过测，强制 CI |
| **MCP / Tool** | Schema 校验 + Tool selection accuracy + 参数正确率 |
| **Runtime** | 延迟/成本/失败率指标，绑定到具体 Skill 维度 |
| **沙箱** | 代码执行成功率、超时率、恶意行为拦截率 |
| **权限** | 越权调用拦截评测（红队用例） |
| **知识库 RAG** | RAGAS 四件套：Context Precision / Recall / Faithfulness / Answer Relevance |

---

## 第三部分：合并落地节奏

将主链路建设与评测体系建设统一规划。

| 阶段 | 主链路投入 | 评测投入 |
|---|---|---|
| **MVP** | Agent 框架、Tool Use、RAG、基础权限 | 50–100 条人工标注 Golden Set + Pytest + LLM Judge；本地脚本即可 |
| **试点** | + MCP、沙箱、可观测性 | 引入 Langfuse/Promptfoo；CI 卡点；Trace 全采样；RAGAS 接入 |
| **规模化** | + Skill 市场、长期 Memory、HITL 审批、成本治理 | 评测平台化（数据集治理、Judge 校准、A/B 框架、红队常态化、漂移告警）；专人维护 Eval |

---

## 第四部分：关键经验与避坑

1. **先建评测，再调 Prompt** —— 没有 eval 的优化是盲调，改一处坏三处。
2. **LLM Judge 必须用 Human eval 校准**，定期算 Judge-Human 一致率（Cohen's Kappa）。
3. **评测集要与训练/few-shot 严格隔离**，否则虚高。
4. **业务指标 > 技术指标**：F1 提升 5% 不等于用户满意度提升，最终以采纳率/转人工率为准。
5. **评测成本本身要算账**：LLM Judge 跑全量很贵，分层采样 + 缓存。
6. **模型供应商热更新**：哪怕没改代码，今天的模型也可能不是上周的，必须有持续评测兜底。
7. **MCP 优先于自研协议**：尽早把"Agent ↔ 外部系统"切到 MCP，避免后期协议碎片化。
8. **沙箱不要省**：只要 Agent 能写代码或执行命令，就必须有隔离环境，否则是定时炸弹。
9. **权限要在 Tool 层而非 UI 层**：传统系统权限挂在前端，AI Native 必须下沉到工具调用层。
10. **不要一次性铺大平台**：先用 Claude Agent SDK / LangGraph + MCP 跑通一条业务线，再横向扩展。

---

## 附：模块速查表

| 模块 | 一句话定位 | 推荐起步选型 |
|---|---|---|
| Agent 框架 | 大脑调度器 | Claude Agent SDK / LangGraph |
| Memory | 跨会话记忆 | Mem0 / Redis + PGVector |
| Skill | 高频任务能力包 | Claude Skills |
| MCP | Agent ↔ 外部系统标准协议 | 官方 MCP Server + 自研 |
| Tool Use | 原子能力调用 | Function Calling |
| Runtime | 执行与状态管理 | LangGraph Server / Temporal |
| 沙箱 | 不可信代码隔离 | E2B / Firecracker |
| 权限 | 身份与策略 | OIDC + RBAC + HITL |
| 知识库 | 私有事实检索 | Qdrant / PGVector + RAGAS |
| 评测 | 全链路质量基线 | Promptfoo / Langfuse + RAGAS |
