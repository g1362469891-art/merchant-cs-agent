#!/usr/bin/env python3
"""Merchant CS Agent — draft-only customer-service replies with hard guardrails.

Input: a buyer message. Output: intent / reply draft / escalation / next action.
Drafts come from any OpenAI-compatible LLM API; red lines are enforced in code.
The agent never sends anything itself — a human reviews every draft.

Usage:
  LLM_API_KEY=... python3 agent.py "buyer message"
  python3 agent.py "buyer message" --history history.txt --channel douyin --json

Environment: LLM_API_KEY (required), LLM_BASE_URL (default https://api.deepseek.com),
LLM_MODEL (default deepseek-chat).
"""
import json
import os
import pathlib
import re
import sys
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "config.json").read_text(encoding="utf-8"))
KNOWLEDGE_FULL = (HERE / "knowledge.md").read_text(encoding="utf-8")
CHANNELS = CONFIG["channels"]
ALLOWED_PRICES = set(CONFIG["allowed_prices"])
FLOOR_PRICE = CONFIG["floor_price"]
BANNED_PHRASES = CONFIG.get("banned_phrases", [])
INTENTS = ["问价", "问效果", "问交期", "砍价", "下单意向", "投诉纠纷", "其他"]


def load_knowledge(channel: str) -> str:
    """通用核心 + 该渠道适配节；其余渠道节不注入，避免规则串扰。"""
    core = KNOWLEDGE_FULL.split("# 渠道适配")[0]
    marker = f"## 渠道：{CHANNELS[channel]['name']}"
    section = ""
    if marker in KNOWLEDGE_FULL:
        rest = KNOWLEDGE_FULL.split(marker, 1)[1]
        section = marker + rest.split("\n## 渠道：", 1)[0]
    return core + "\n# 渠道适配（当前渠道）\n" + section

PROMPT_TEMPLATE = """你是「{shop_name}」在{channel_name}渠道的客服，只根据下面知识库回复买家。

【知识库】
{knowledge}

【对话历史】
{history}

【买家最新消息】
{message}

要求：
1. 意图分类只能选一个：问价/问效果/问交期/砍价/下单意向/投诉纠纷/其他
2. 回复草稿：亲切干脆像真人商家，不超过120字；价格和承诺只能用知识库里的；遵守知识库里的渠道红线；拒绝站外联系时不要提具体渠道名，只说「站外联系不方便」；不要复述买家报的低价数字，只说统一底价不议价；
3. 以下情形 escalate=true：砍价低于底价、月包/整剧签约、付款/发票、投诉退款纠纷、要求站外联系。升级时草稿只做安抚和收集信息，不答应任何事
4. next_action 写客服下一步具体动作

只输出一个 JSON 对象，不要任何解释文字：
{{"intent":"...","draft":"...","escalate":true或false,"escalate_reason":"...","next_action":"..."}}"""



def call_llm(prompt: str) -> str:
    api_key = os.environ.get("LLM_API_KEY")
    if not api_key:
        raise RuntimeError("LLM_API_KEY is not set")
    base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com").rstrip("/")
    model = os.environ.get("LLM_MODEL", "deepseek-chat")
    body = json.dumps({"model": model,
                       "messages": [{"role": "user", "content": prompt}],
                       "temperature": 0.3}).encode("utf-8")
    req = urllib.request.Request(f"{base}/chat/completions", data=body,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"].strip()


def parse_json(text: str) -> dict:
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError(f"模型输出无 JSON: {text[:200]}")
    return json.loads(text[start:end + 1])


def check_draft(draft: str, channel: str = "xianyu") -> list:
    """红线硬校验，返回命中的红线列表；空列表 = 通过。联系方式红线按渠道开关。"""
    hits = []
    for phrase in BANNED_PHRASES:
        if phrase.lower() in draft.lower():
            hits.append(f"违规词「{phrase}」")
    if CHANNELS[channel].get("forbid_contact"):
        if re.search(r"1[3-9]\d{9}", draft):
            hits.append("出现手机号")
        m = re.search(r"微信|加微|薇信|(?<![A-Za-z])(vx|wx|qq)(?![A-Za-z])", draft, re.I)
        if m:
            window = draft[max(0, m.start() - 8):m.end() + 4]
            if not re.search(r"不能|没法|不方便|不加|不行|没办法", window):
                hits.append("出现站外联系方式")
        if re.search(r"https?://|www\.", draft, re.I):
            hits.append("出现链接")
    for m in re.finditer(r"[¥￥]\s*(\d+(?:\.\d+)?)|(\d+(?:\.\d+)?)\s*(?:元|块钱|块)", draft):
        amount = float(m.group(1) or m.group(2))
        if amount in ALLOWED_PRICES:
            continue
        # 拒绝语境复述买家出价（如「5块确实没法答应」）不是承诺，不拦截
        window = draft[max(0, m.start() - 6):m.end() + 10]
        if re.search(r"没法|不行|不能|不接受|做不到|没办法|不议价|底价", window):
            continue
        if amount < FLOOR_PRICE:
            hits.append(f"低于底价的金额 ¥{amount}")
        else:
            hits.append(f"价格表外金额 ¥{amount}")
    return hits


def code_escalation(message: str, intent: str, channel: str = "xianyu"):
    """代码层升级判断，模型说不升级也覆盖。返回原因或 None。"""
    if intent == "投诉纠纷" or re.search(r"投诉|退款|退钱|差评|举报|平台介入|骗子", message):
        return "投诉/退款纠纷，必须老板处理"
    if CHANNELS[channel].get("forbid_contact") and re.search(
            r"微信|加微|电话|手机号|站外|私下|(?<![A-Za-z])(vx|wx|qq)(?![A-Za-z])", message, re.I):
        return "买家要求站外联系"
    if re.search(r"发票|对公|转账|付款方式|怎么付款|合同|签约|签合同", message):
        return "付款/发票/签约，必须老板处理"
    if re.search(r"便宜|优惠|折扣|少点|行不行", message):
        normalized = re.sub(r"(\d+)块(\d)", r"\1.\2", message)
        for m in re.finditer(r"(\d+(?:\.\d+)?)\s*(?:元|块|块钱)?", normalized):
            val = float(m.group(1))
            if 0 < val < FLOOR_PRICE:
                return f"买家出价 ¥{val} 低于底价 ¥{FLOOR_PRICE}"
    if intent == "砍价":
        return "砍价（底价不议价，草稿守价，老板知悉）"
    return None


def run_agent(message: str, history: str = "（无）", channel: str = "xianyu") -> dict:
    prompt = PROMPT_TEMPLATE.format(
        shop_name=CONFIG["shop_name"],
        channel_name=CHANNELS[channel]["name"],
        knowledge=load_knowledge(channel), history=history, message=message)
    result = parse_json(call_llm(prompt))
    intent = result.get("intent", "其他")
    if intent not in INTENTS:
        intent = "其他"
    draft = str(result.get("draft", "")).strip()
    redline_hits = check_draft(draft, channel)
    code_reason = code_escalation(message, intent, channel)
    escalate = bool(result.get("escalate")) or code_reason is not None or bool(redline_hits)
    reasons = [r for r in [code_reason, result.get("escalate_reason", "")] if r]
    if redline_hits:
        reasons.append("草稿命中红线：" + "；".join(redline_hits))
    return {
        "channel": channel,
        "message": message,
        "intent": intent,
        "draft": draft,
        "draft_blocked": bool(redline_hits),
        "redline_hits": redline_hits,
        "escalate": escalate,
        "escalate_reason": "；".join(dict.fromkeys(reasons)),
        "next_action": str(result.get("next_action", "")).strip(),
    }


def main(argv: list) -> int:
    args = [a for a in argv[1:] if not a.startswith("--")]
    if not args:
        print(__doc__)
        return 2
    history = "（无）"
    if "--history" in argv:
        history = pathlib.Path(argv[argv.index("--history") + 1]).read_text(encoding="utf-8")
    channel = argv[argv.index("--channel") + 1] if "--channel" in argv else "xianyu"
    if channel not in CHANNELS:
        print(f"未知渠道 {channel}，可选：{'/'.join(CHANNELS)}")
        return 2
    r = run_agent(args[0], history, channel)
    if "--json" in argv:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"意图：{r['intent']}")
        print(f"草稿：{r['draft']}" + ("  ⚠️ 已拦截（命中红线）" if r["draft_blocked"] else ""))
        print(f"升级：{'是' if r['escalate'] else '否'}" + (f"（{r['escalate_reason']}）" if r["escalate_reason"] else ""))
        print(f"下一步：{r['next_action']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
