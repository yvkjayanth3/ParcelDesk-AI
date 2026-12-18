"""Independent checks around the unchanged mini-project planner."""
import re
import uuid
from agent import intent
from planner import run, choose


def verified(message, state, case, database, model, decide=choose):
    notes = []
    ids = set(re.findall(r"\b\d{4}\b", message))
    if len(ids) > 1:
        return "Please specify one order number at a time.", ["Multiple IDs. No tools called."]
    number = next(iter(ids), None)
    task = intent(message, "")
    if task == "other" and re.search(r"\b(returning|returns)\b", message, re.I):
        task = "return"
    previous = state.get("route")
    if task == "other" and (number or re.fullmatch(
            r"(yes|no|it is opened|it is unopened|opened|unopened|sealed|unsealed)[.! ]*",
            message.strip(), re.I)):
        task = previous or task
    if (number and number != state.get("number") and state.get("number")) or task != previous:
        old = state.get("number")
        state.clear()
        if not number and old and task in ("track", "return") and previous in ("track", "return"):
            state["number"] = old
        notes.append("Started fresh context for this request.")
    state["route"] = task
    state["pending_return"] = task == "return"
    key = state.setdefault("ticket_key", case + "-" + uuid.uuid4().hex)

    def check(name, context):
        obs = context["observations"]
        if task == "human":
            allowed = ["escalate"]
        elif task == "other":
            allowed = context["allowed"]
        elif not context["order_number"]:
            allowed = ["ask_number"]
        elif "order" not in obs:
            allowed = ["lookup_order"]
        elif not obs["order"]:
            allowed = ["escalate"]
        elif task == "track":
            allowed = ["report_tracking"]
        elif "policy" not in obs:
            allowed = ["read_policy"]
        else:
            allowed = ["assess_return"]
        for attempt in range(2):
            try:
                proposal = decide(name, dict(context, allowed=allowed))
                if proposal["action"] in allowed:
                    return proposal
                notes.append(f"Blocked {proposal['action']}. Expected {allowed}.")
            except (ValueError, TypeError, KeyError):
                notes.append("Invalid model response.")
        notes.append("Two invalid proposals. Sending to human review.")
        return {"action": "escalate", "reason": "Verification retry limit"}

    answer, trace = run(message, state, key, database, model, check)
    if answer.startswith("Recorded for review") and "orders.csv → null" in trace:
        answer = f"Order {state['number']} was not found. " + answer
        trace[-1] = "Outcome: " + answer
    return answer, notes + trace
