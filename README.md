# Merchant CS Agent 商家客服智能体

渠道无关的客服回复起草核心：知识库 + 意图分类 + 回复起草 + 红线硬校验 + 升级判断。
为在闲鱼 / 抖音 / 小红书等平台卖服务的商家设计，换配置即可接入新渠道、新商家。

A channel-agnostic customer-service drafting core for merchants selling services
on marketplaces (Xianyu, Douyin, Xiaohongshu, WeChat, own shop): knowledge base +
intent classification + reply drafting + hard guardrail checks + escalation rules.

## 设计边界（刻意的）

**只起草、不发送。** 输出草稿给人工确认后发送，不接任何平台的自动发送：
避免平台风控处罚，避免未经确认的承诺发出去。红线在代码层硬校验，
不依赖模型自觉；升级判断由代码覆盖模型的「不升级」。

Draft-only by design: a human reviews every reply before it is sent.
Guardrails are enforced in code, not left to the model.

## 快速开始

纯 Python 标准库，无第三方依赖。需要一个 OpenAI 兼容的模型 API（默认 DeepSeek）。

```bash
export LLM_API_KEY=你的密钥
# 可选：export LLM_BASE_URL=https://api.deepseek.com
# 可选：export LLM_MODEL=deepseek-chat

python3 agent.py "修一张产品图多少钱？"                  # 默认闲鱼渠道
python3 agent.py "那我拍了，怎么下单" --history hist.txt  # 带对话历史
python3 agent.py "修图多少钱" --channel douyin           # 换渠道
python3 agent.py "买家消息" --json                       # 机器可读输出
python3 -m unittest discover tests                      # 离线测试红线层（不调模型）
```

输出四件套：意图分类（问价/问效果/问交期/砍价/下单意向/投诉纠纷/其他）、
回复草稿、是否升级及原因、建议下一步。

## 配置

- `knowledge.md`：单一事实源。通用核心（商品/价格/SOP/红线）+ 渠道适配（每渠道一节）。
  换商家 = 换商品节；新渠道 = 加一节 + `config.json` 的 `channels` 加一行。
- `config.json`：店名、价格表（`allowed_prices`）、底价（`floor_price`）、
  违规承诺词（`banned_phrases`）、渠道开关（`forbid_contact` 控制站外联系红线）。
  **改价时 knowledge.md 和 config.json 一起改。**

## 红线硬校验（check_draft）

草稿命中任意一条即标记 `draft_blocked`，绝不放行：

- 违规承诺词（保证爆单、不要钱、全网最低…，可配置）
- 手机号、站外联系方式、链接（仅 `forbid_contact` 渠道）
- 价格表外金额、低于底价金额
- 拒绝语境不误拦：「5块没法答应」「不能加微信」正常通过

## 升级硬规则（code_escalation）

投诉退款、站外联系要求、付款/发票/签约、出价低于底价、一切砍价 →
强制升级给老板处理，模型说了不算。

## 架构

```
买家消息 ──► agent.py
               ├─ load_knowledge(channel)   通用核心 + 该渠道节（防规则串扰）
               ├─ LLM 起草                   意图 + 草稿 + 升级判断 + 下一步（JSON）
               ├─ check_draft()             红线代码硬校验
               └─ code_escalation()         代码层升级判断，覆盖模型
```

## 路线图

- [ ] 巡检自动起草：收件箱发现新咨询 → 自动起草 → 人工一键确认发送
- [ ] 多租户：知识库按商家拆分，价格表/红线开关按商家配置
- [ ] 质量回路：人工改过的草稿回流成测试集

## License

MIT
