"""Tools, dialogue state, and policy decisions for the support desk."""
import csv
import json
import re
import sqlite3
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent


def read_order(number):
    with (ROOT / "orders.csv").open(encoding="utf-8", newline="") as source:
        return next((row for row in csv.DictReader(source) if row["id"] == number), None)


def open_ticket(case, issue, database):
    with sqlite3.connect(database) as db:
        db.execute("CREATE TABLE IF NOT EXISTS tickets (id INTEGER PRIMARY KEY, case_id TEXT UNIQUE, issue TEXT)")
        db.execute("INSERT OR IGNORE INTO tickets(case_id, issue) VALUES (?, ?)", (case, issue))
        return db.execute("SELECT id FROM tickets WHERE case_id = ?", (case,)).fetchone()[0]


def intent(message, model):
    if model:
        prompt = ("Classify this support message as track (order status), return (return eligibility), "
                  "human (explicit request for a person), or other. Answer with one label. Message: " + message)
        body = json.dumps({"model": model, "prompt": prompt, "think": False, "stream": False}).encode()
        request = Request("http://127.0.0.1:11434/api/generate", body, {"Content-Type": "application/json"})
        with urlopen(request, timeout=45) as response:
            label = json.load(response)["response"].strip().lower().strip(".")
        if label not in {"track", "return", "human", "other"}:
            raise ValueError("Unexpected classification")
        return label
    for label, pattern in [("human", r"\b(human|person|representative)\b"), ("return", r"\b(return|refund|send back)\b"),
                           ("track", r"\b(track|tracking|where|status|arrive)\b")]:
        if re.search(pattern, message, re.I):
            return label
    return "other"


def respond(message, state, case, database, model=""):
    trace = []
    msg = message.lower().replace("’", "'")
    try:
        action = intent(msg, model)
        trace.append(f"Intent → {action} ({model or 'offline rules'})")
    except (OSError, ValueError, KeyError):
        action = intent(msg, "")
        trace.append(f"Model unavailable or invalid response → offline intent: {action}")
    match = re.search(r"\b\d{4}\b", msg)
    if match:
        state["order"] = match.group()
    if action != "other":
        state["task"] = action
    task = state.get("task")
    if task in ("return", "track"):
        if not state.get("order"):
            return "What is your four-digit order number?", trace
        order = read_order(state["order"])
        trace.append(f"orders.csv → order {state['order']}: " + (order["status"] if order else "no match"))
        if order and task == "track":
            age = order["days_since_delivery"]
            state.pop("task")
            return (f"{order['item']} (#{order['id']}): " +
                    (f"delivered {age} days ago." if age else "in transit. An arrival date is unavailable.")), trace
        if order:
            policy = json.loads((ROOT / "policy.json").read_text())
            window = policy["window_days"]
            required = policy["required_condition"]
            trace.append(f"{policy['id']} → within {window} days of delivery, item must be {required}")
            if order["status"] != "Delivered":
                answer = "Your order is still in transit. Check return eligibility after delivery."
            elif int(order["days_since_delivery"]) > window:
                answer = f"Delivered {order['days_since_delivery']} days ago, outside the {window}-day window."
            else:
                if re.search(r"\b(unopened|sealed|not opened|never opened|haven't opened|didn't open)\b", msg) or (state.get("asked") and msg.strip(" .!") == "no"):
                    condition = "unopened"
                elif re.search(r"\b(opened|unsealed)\b", msg) or (state.get("asked") and msg.strip(" .!") == "yes"):
                    condition = "opened"
                else:
                    state["asked"] = True
                    return f"Your {order['item'].lower()} arrived {order['days_since_delivery']} days ago. Have you opened it?", trace
                trace.append("Customer reports item is " + condition)
                answer = (f"Eligible. Ask support to start your return for #{order['id']}." if condition == required
                          else f"Ineligible. The policy requires an {required} item.")
                answer += f" Your item is {condition} and arrived {order['days_since_delivery']} days ago."
            state.pop("task", None)
            state.pop("asked", None)
            return answer + f" ({policy['id']}, {window}-day window.)", trace
    issue = f"Order {state.get('order', 'unspecified')} | {task or 'other'} | {message}"
    ticket = open_ticket(case, issue, database)
    trace.append(f"SQLite → ticket #{ticket}")
    return f"I’ve recorded this case for review in local ticket #{ticket}.", trace
