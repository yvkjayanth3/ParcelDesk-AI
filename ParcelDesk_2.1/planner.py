"""Observation-driven Ollama loop. Every final message is rendered from evidence."""
import json
import re
from urllib.request import Request, urlopen
from agent import ROOT, read_order, open_ticket

def choose(model, context):
    instructions = (
        "You operate a customer support desk. Choose one allowed action each turn. "
        "Return JSON with action and a short reason. For tracking, look up the order then "
        "report tracking. For returns, inspect the order and policy then assess eligibility. "
        "Ask for the order number if missing. Escalate unknown orders, unsupported requests "
        "and explicit requests for a person. Use observations from previous tool calls. "
        "A later customer message may correct an earlier one.\n"
    )
    schema = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": context["allowed"]},
            "reason": {"type": "string"},
        },
        "required": ["action", "reason"],
    }
    data = {"model": model, "prompt": instructions + json.dumps(context),
            "think": False, "stream": False, "format": schema, "options": {"temperature": 0}}
    req = Request("http://127.0.0.1:11434/api/generate", json.dumps(data).encode(),
                  {"Content-Type": "application/json"})
    with urlopen(req, timeout=90) as response:
        return json.loads(json.load(response)["response"])

def run(message, state, case, database, model, decide=choose):
    history = state.setdefault("history", [])
    history.append(message)
    numbers = re.findall(r"\b\d{4}\b", message)
    if numbers and numbers[-1] != state.get("number"):
        state.pop("condition", None)
        state.pop("asked_condition", None)
    if numbers:
        state["number"] = numbers[-1]
    words = message.lower().strip(" .!?")
    if re.search(r"\b(unopened|sealed|not opened|never opened)\b", words):
        state["condition"] = "unopened"
    elif re.search(r"\b(opened|unsealed)\b", words):
        state["condition"] = "opened"
    elif state.get("asked_condition") and words in ("yes", "no"):
        state["condition"] = "opened" if words == "yes" else "unopened"
    if re.search(r"\b(return|returning|returns|refund|send back)\b", words):
        state["pending_return"] = True
    elif re.search(r"\b(track|tracking|where|status|human|representative)\b", words):
        state.pop("pending_return", None)
        state.pop("asked_condition", None)
    returning = state.get("pending_return", False)
    obs, trace = {}, []
    def finish(answer):
        trace.append("Outcome: " + answer)
        return answer, trace
    for _ in range(5):
        allowed = ["escalate"]
        if "order" not in obs:
            allowed.append("lookup_order" if state.get("number") else "ask_number")
        if "policy" not in obs:
            allowed.append("read_policy")
        order = obs.get("order")
        if order:
            if not returning:
                allowed.append("report_tracking")
            if "policy" in obs:
                allowed.append("assess_return")
        try:
            decision = decide(model, {"pending_return": returning, "conversation": history[-8:], "order_number": state.get("number"),
                                      "condition": state.get("condition"), "observations": obs, "allowed": allowed})
            action = decision["action"]
            if returning and action == "report_tracking" and order:
                action = "assess_return" if "policy" in obs else "read_policy"
                trace.append(f"Blocked tracking-only reply for a return. Python selected {action}.")
            elif action not in allowed:
                raise ValueError("Action unavailable given current evidence")
            else:
                trace.append(f"Model selected {action}: {decision.get('reason', '')}")
            if action == "lookup_order":
                obs["order"] = read_order(state["number"])
                trace.append("orders.csv → " + json.dumps(obs["order"]))
            elif action == "read_policy":
                obs["policy"] = json.loads((ROOT / "policy.json").read_text())
                trace.append("policy.json → " + json.dumps(obs["policy"]))
            elif action == "ask_number":
                return finish("What is your four-digit order number?")
            elif action == "escalate":
                ticket = open_ticket(case, " | ".join(history[-8:]), database)
                trace.append(f"SQLite selected ticket #{ticket} for this case")
                return finish(f"Recorded for review in local ticket #{ticket}.")
            elif action == "report_tracking":
                return finish(f"Order {order['id']} ({order['item']}): {order['status']}.")
            else:
                state.pop("pending_return", None)
                p = obs["policy"]
                if order["status"] != "Delivered":
                    return finish("Check eligibility after delivery.")
                age, limit = int(order["days_since_delivery"]), p["window_days"]
                evidence = f"{p['id']}: delivered {age} days ago; window {limit} days."
                if age > limit:
                    return finish("Outside the return window. " + evidence)
                if not state.get("condition"):
                    state["pending_return"] = True
                    state["asked_condition"] = True
                    return finish("Have you opened the item? " + evidence)
                state.pop("asked_condition", None)
                condition = state["condition"]
                verdict = "Eligible" if condition == p["required_condition"] else "Ineligible"
                return finish(f"{verdict}. Customer reports {condition}. " + evidence)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
            trace.append(f"Stopped: {type(err).__name__}: {err}")
            return finish("Unable to complete this request. Check the model and tools, then retry.")
    return finish("Decision limit reached. Please retry or contact support.")
