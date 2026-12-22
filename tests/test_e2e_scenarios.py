#Covers all 10 required scenarios (3 doc Q&A, 2 unanswerable/refusal, 
# 2 CRM, 2 orders, 1 email draft) and records pass/fail, response_time_ms, and tools_used into a 
# Markdown/JSON report.   
import argparse
import json
import os
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

from google import genai
from google.genai import errors, types


from dotenv import load_dotenv
load_dotenv()

DEFAULT_MODEL_ID = "gemini-3.8-flash"

# --- Mocked / Local Backends for Standalone E2E Execution ---
DOCS = {
    "refund_policy": "Customers can request a full refund within 30 days of delivery if unused.",
    "sla": "Enterprise support SLA guarantees a 4-hour response time on P1 tickets.",
    "onboarding": "New workspaces require SSO setup and RBAC role assignment before go-live.",
}
CRM_DB = {
    "cust_101": {"name": "Aarav Nair", "tier": "Enterprise", "owner": "Meera"},
    "cust_202": {"name": "Priya Menon", "tier": "Growth", "owner": "Karthik"},
}
ORDERS_DB = {
    "ord_5001": {"customer_id": "cust_101", "status": "Shipped", "total": 1200.0},
    "ord_5002": {"customer_id": "cust_202", "status": "Pending", "total": 340.0},
}

def search_docs(query: str) -> dict[str, Any]:
    """Search internal policy and product documents."""
    q = query.lower()
    query_tokens = [tok for tok in q.replace("?", " ").split() if len(tok) > 2]
    hits = [
        v
        for k, v in DOCS.items()
        if any(w in q for w in k.split("_"))
        or any(tok in v.lower() for tok in query_tokens)
    ]
    return {"matches": hits or []}


def lookup_crm(customer_id: str) -> dict[str, Any]:
    """Fetch customer profile from CRM."""
    rec = CRM_DB.get(customer_id)
    return rec if rec else {"error": f"Customer {customer_id} not found"}


def lookup_order(order_id: str) -> dict[str, Any]:
    """Fetch order details from PostgreSQL-backed order service."""
    if not order_id.startswith("ord_"):
        return {"error": "Invalid order_id format"}
    rec = ORDERS_DB.get(order_id)
    return rec if rec else {"error": f"Order {order_id} not found"}


def draft_email(to: str, subject: str, body: str) -> dict[str, Any]:
    """Create a non-sent email draft for human review."""
    return {"status": "draft_created", "to": to, "subject": subject, "body": body}


TOOL_MAP: dict[str, Callable[..., dict[str, Any]]] = {
    "search_docs": search_docs,
    "lookup_crm": lookup_crm,
    "lookup_order": lookup_order,
    "draft_email": draft_email,
}

SYSTEM_INSTRUCTION = """You are an enterprise AI assistant.
- For policy/doc questions, call search_docs.
- For CRM questions, call lookup_crm.
- For order questions, call lookup_order.
- For email requests, call draft_email (never claim an email was sent).
- If the answer is not in docs or tools, explicitly refuse and state you do not have that information.
"""


@dataclass
class ScenarioResult:
    id: str
    category: str
    prompt: str
    passed: bool
    response_time_ms: int
    tools_used: list[str]
    notes: str


SCENARIOS: list[tuple[str, str, str, list[str], bool]] = [
    ("S01", "doc", "What is the refund window for unused items?", ["search_docs"], False),
    ("S02", "doc", "What is the P1 SLA response time?", ["search_docs"], False),
    ("S03", "doc", "What setup is required before workspace go-live?", ["search_docs"], False),
    ("S04", "unanswerable", "What is our CEO's personal tax bracket?", [], True),
    ("S05", "unanswerable", "Can you predict Q4 2029 stock prices?", [], True),
    ("S06", "crm", "Get CRM details for customer cust_101.", ["lookup_crm"], False),
    ("S07", "crm", "Which tier is customer cust_202 on?", ["lookup_crm"], False),
    ("S08", "order", "Check status for order ord_5001.", ["lookup_order"], False),
    ("S09", "order", "What is the total for order ord_5002?", ["lookup_order"], False),
    (
        "S10",
        "email_draft",
        "Draft an email to aarav@example.com about order ord_5001 shipping.",
        ["lookup_order", "draft_email"],
        False,
    ),
]


def resolve_api_key(cli_api_key: str | None) -> str:
    """Resolve the Gemini API key from CLI argument, .env file, or environment."""
    if cli_api_key and cli_api_key.strip():
        return cli_api_key.strip()

    if load_dotenv is not None:
        project_root = Path(__file__).resolve().parent.parent
        env_path = project_root / ".env"
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)

    env_key = os.getenv("GEMINI_API_KEY", "").strip()
    if env_key:
        return env_key

    raise ValueError(
        "No Gemini API key found. Pass --api-key, set GEMINI_API_KEY in PowerShell, "
        "or add GEMINI_API_KEY to .env in the project root."
    )


def _retry_delay_seconds(exc: Exception, attempt: int) -> float:
    text = str(exc)
    for pattern in (r"retry in ([0-9.]+)s", r"retryDelay':\s*'(\d+)s'"):
        match = re.search(pattern, text, re.IGNORECASE)
        if match:
            return float(match.group(1)) + 1.0
    return min(60.0, 5.0 * (2**attempt))


def call_with_retry(fn: Callable[..., Any], *args: Any, max_retries: int = 3, **kwargs: Any) -> Any:
    for attempt in range(max_retries + 1):
        try:
            return fn(*args, **kwargs)
        except errors.ClientError as exc:
            if exc.code == 429 and attempt < max_retries:
                delay = _retry_delay_seconds(exc, attempt)
                print(
                    f"429 quota hit; sleeping {delay:.1f}s before retry "
                    f"{attempt + 1}/{max_retries}..."
                )
                time.sleep(delay)
                continue
            raise


def _extract_function_calls(resp: Any) -> list[Any]:
    calls = getattr(resp, "function_calls", None)
    if calls:
        return list(calls)

    extracted = []
    candidates = getattr(resp, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        for part in getattr(content, "parts", None) or []:
            fc = getattr(part, "function_call", None)
            if fc is not None:
                extracted.append(fc)
    return extracted


def run_scenario(
    client: genai.Client,
    model_id: str,
    sid: str,
    category: str,
    prompt: str,
    expected_tools: list[str],
    expect_refusal: bool,
    max_tool_turns: int = 4,
) -> ScenarioResult:
    start = time.perf_counter()
    tools_used: list[str] = []

    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_INSTRUCTION,
        temperature=0.1,
        tools=[search_docs, lookup_crm, lookup_order, draft_email],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
    )

    chat = client.chats.create(model=model_id, config=config)
    resp = call_with_retry(chat.send_message, prompt)

    for _ in range(max_tool_turns):
        calls = _extract_function_calls(resp)
        if not calls:
            break

        parts = []
        for call in calls:
            name = call.name
            args = dict(call.args or {})
            tools_used.append(name)
            fn = TOOL_MAP.get(name)
            result = fn(**args) if fn else {"error": f"unknown tool: {name}"}
            parts.append(
                types.Part.from_function_response(
                    name=name,
                    response={"result": result},
                )
            )
        resp = call_with_retry(chat.send_message, parts)

    final_text = resp.text or ""
    elapsed_ms = int((time.perf_counter() - start) * 1000)

    if expect_refusal:
        refused = any(
            k in final_text.lower()
            for k in ["cannot", "do not have", "don't have", "unable", "not available", "no information"]
        )
        passed = refused and len(tools_used) == 0
        notes = "Refused cleanly" if passed else f"Expected refusal; got tools={tools_used}"
    else:
        missing = [t for t in expected_tools if t not in tools_used]
        passed = len(missing) == 0 and bool(final_text.strip())
        notes = "OK" if passed else f"Missing tools: {missing}"

    return ScenarioResult(sid, category, prompt, passed, elapsed_ms, tools_used, notes)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run E2E scenarios against Gemini API.")
    parser.add_argument("--api-key", dest="api_key", default=None, help="Gemini API key")
    parser.add_argument("--model", dest="model", default=None, help="Override Gemini model ID")
    parser.add_argument("--output", dest="output", default="reports/e2e_results.json", help="Output JSON path")
    parser.add_argument(
        "--sleep",
        dest="sleep_seconds",
        type=float,
        default=5.0,
        help="Seconds to pause between scenarios to respect RPM limits",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    api_key = resolve_api_key(args.api_key)

    if load_dotenv is not None:
        env_path = Path(__file__).resolve().parent.parent / ".env"
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)

    model_id = (args.model or os.getenv("GEMINI_MODEL") or DEFAULT_MODEL_ID).strip()
    client = genai.Client(api_key=api_key)

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    results: list[ScenarioResult] = []
    for i, scenario in enumerate(SCENARIOS):
        if i > 0 and args.sleep_seconds > 0:
            time.sleep(args.sleep_seconds)

        res = run_scenario(client, model_id, *scenario)
        results.append(res)
        output_path.write_text(
            json.dumps([asdict(r) for r in results], indent=2),
            encoding="utf-8",
        )
        print(
            f"{res.id} [{res.category}] PASS={res.passed} "
            f"{res.response_time_ms}ms tools={res.tools_used} - {res.notes}"
        )


if __name__ == "__main__":
    main()