---
title: 从 ReAct 到可落地的 Agent Loop
slug: agent-loop
category: agent
date: 2026-10-14
summary: 会调用工具只是开始。一个能长期运行的 Agent，需要状态机、结构化错误、预算闸门与可回放的轨迹。这是我反复重构后留下的骨架。
tags: Agent, 工具调用, 架构
vertical: 器 · Agent
---

## ReAct 只是论文里的一个循环

第一次读 ReAct，我以为 Agent 就是「让模型交替输出思考和动作」。真做起来才发现，那个循环只回答了「下一步做什么」，没有回答另外三个更要命的问题：

- 做到什么程度算完成？
- 工具失败了怎么办？
- 谁来阻止它无限循环？

一个能跑的 Demo 和一个能交付的系统，差距几乎全在这三个问题里。

## 最小可用的循环

我现在的 Agent 骨架只有四个阶段，外加一个显式状态：

~~~text
observe → plan → act → verify
   ↑                        │
   └────── 未完成 ──────────┘
~~~

- **observe**：收集当前事实（文件、接口返回、上一步结果）。
- **plan**：用结构化输出给出下一步动作与理由，最多一个动作。
- **act**：执行工具，捕获结构化结果或错误。
- **verify**：检查动作是否推进了目标，而不是「看起来做了点什么」。

关键在最后一步。很多 Agent 失败不是因为不会做，而是因为**把「调用成功」误当成「任务完成」**。

## 状态机比提示词可靠

我会把 Agent 的运行状态显式建模，而不是全部塞进对话历史：

| 状态 | 进入条件 | 允许的动作 |
| --- | --- | --- |
| planning | 新任务或上一步完成 | 只能产出计划 |
| acting | 计划已确认 | 只能调用一个工具 |
| verifying | 工具返回 | 只能判定推进/回退 |
| blocked | 缺信息或需授权 | 只能向人提问 |
| done | 验收通过 | 停止，输出摘要 |

状态机的价值在于：模型可以胡说，但系统知道它现在**被允许**做什么。把「自由对话」换成「受约束的转移」，失控概率会下降一个数量级。

## 工具设计的四条原则

工具是 Agent 的手。手不稳，脑子再清楚也没用。

1. **幂等优先**：读操作天然幂等；写操作尽量带事务号或 dry-run，避免重试造成二次破坏。
2. **小接口**：一个工具只做一件事。`read_file(path, range)` 比 `operate_repo(action, ...)` 可靠得多。
3. **结构化错误**：不要只返回一句报错。给出错误码、是否可重试、建议的下一步。模型对结构化信息的利用率远高于散文。
4. **可观测**：每次调用记录参数、耗时、结果摘要。出问题时能回放，比让模型「再想想」有用。

~~~json
{
  "ok": false,
  "code": "FILE_NOT_FOUND",
  "retryable": false,
  "hint": "检查路径大小写；仓库根目录为 /repo",
  "elapsed_ms": 12
}
~~~

## 刹车：预算、步数与无进展检测

我吃过一次亏：一个 Agent 在「读文件失败 → 换路径 → 再失败」之间循环了四十多步，烧掉了当天的额度。从那以后，所有 Agent 必须带三道闸：

- **步数上限**：普通任务 12 步，复杂任务 30 步，超过就停下来汇报。
- **预算上限**：按 token 与工具调用分别计数，任一超限即中止。
- **无进展检测**：连续两步的「世界状态摘要」相同，判定为原地打转，强制换策略或请求人工。

还有一道人工闸：涉及删除、支付、对外发送、修改生产配置的操作，一律要求确认。不是不信任模型，而是这类错误的代价不可逆。

## 观测：让每一步都能被复盘

我习惯把每一步写成一行 JSONL：

~~~json
{"step":3,"state":"acting","tool":"read_file","args":{"path":"src/app.ts"},"ok":true,"tokens":812,"ms":34}
~~~

这份轨迹至少有三个用途：失败时定位是哪一步开始偏的；调参时比较不同策略的步数与成本；给新同事看「Agent 到底在干什么」。

没有轨迹的 Agent，只是一个会随机花钱的黑盒。

## 一段骨架代码

~~~python
def run(task, tools, max_steps=12, budget=200000):
    state, history, spent = "planning", [], 0
    for step in range(max_steps):
        ctx = build_context(task, state, history)
        decision = model.decide(ctx, tools.schema())  # 结构化输出
        spent += decision.tokens
        if spent > budget:
            return stop("budget_exceeded", history)
        if decision.type == "finish":
            return verify_and_finish(task, decision, history)
        if decision.type == "ask_human":
            return block(decision.question, history)
        result = tools.call(decision.tool, decision.args)
        history.append(trace(step, decision, result))
        if no_progress(history):
            state = "blocked"
        else:
            state = "verifying"
    return stop("max_steps", history)
~~~

这段代码里没有一行「让模型自己判断要不要继续」。continue / stop / ask 都是显式分支，模型只负责在给定状态下做选择。

## 怎么判断一个 Agent 好不好

不要只看最终答案。我常用四个指标：

- **任务成功率**：在固定题集上，端到端完成的比例。
- **平均步数**：同样成功，步数越少越稳。
- **人工介入率**：需要人接管的比例，越低越好，但不能靠隐藏失败来降低。
- **单任务成本**：token 与工具调用折算成钱，决定它能不能规模化。

一个成功率 90%、但每十次有三次差点删库的 Agent，不如成功率 75%、边界清楚的版本。

## 结语

Agent 的难点不在「让它会思考」，而在「让它知道什么时候该停」。模型负责提出下一步，系统负责守住边界；前者要聪明，后者要固执。

把这两件事分开，Agent 才从演示走向可用。
