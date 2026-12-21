import json
import os
import re
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple

from openai import AsyncOpenAI

from db import get_recent_history_for_trends, save_submission
from sandbox import image_to_data_url, run_verification_python

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://host.docker.internal:11434/v1")
LOCAL_VISION_MODEL = os.getenv("LOCAL_VISION_MODEL", "gemma4:e2b")

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-helium")
GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"

ollama_client = AsyncOpenAI(base_url=OLLAMA_BASE_URL, api_key="ollama-local")
gemini_client = (
    AsyncOpenAI(base_url=GEMINI_BASE_URL, api_key=GEMINI_API_KEY)
    if GEMINI_API_KEY and not GEMINI_API_KEY.startswith("AIza-your-")
    else None
)

EventCallback = Optional[Callable[[Dict[str, Any]], Awaitable[None]]]


_VALID_ESCAPES = '"\\/bfnrtu'
_AFTER_COMMA = re.compile(r'\s*(["{\[\]}]|-?\d|true\b|false\b|null\b|$)')


def _repair_json(text: str) -> Tuple[str, bool]:
    """
    Fixes common model mistakes in a JSON object: unescaped quotes, bad escapes, missing or
    trailing commas, and cut-off output. Returns (repaired_text, was_truncated).
    """
    out: List[str] = []
    closers: List[str] = []
    in_string = False
    last = ""  # last significant character written outside a string
    i, n = 0, len(text)

    while i < n:
        char = text[i]
        if in_string:
            if char == "\\":
                following = text[i + 1 : i + 2]
                if following and following in _VALID_ESCAPES:
                    out.append(char + following)
                    i += 2
                    continue
                out.append("\\\\")
            elif char == '"':
                j = i + 1
                while j < n and text[j].isspace():
                    j += 1
                following = text[j : j + 1]
                closes = (
                    following in ("", ":", "}", "]")
                    or (following == "," and _AFTER_COMMA.match(text, j + 1) is not None)
                    or (following in ('"', "{", "[") and "\n" in text[i + 1 : j])
                )
                if closes:
                    in_string = False
                    last = '"'
                    out.append('"')
                else:
                    out.append('\\"')
            else:
                out.append(char)
        elif char.isspace():
            out.append(char)
        elif char == ",":
            if last not in (",", "{", "["):
                out.append(char)
                last = char
        elif char in "}]":
            if not closers or closers[-1] != char:
                raise ValueError("Mismatched bracket in model JSON")
            if last == ",":
                del out[len(out) - 1 - out[::-1].index(",")]
            out.append(closers.pop())
            last = char
            if not closers:
                return "".join(out), False
        else:
            if char in '"{[' and last and last not in ",:{[":
                out.append(",")
            if char == '"':
                in_string = True
            elif char in "{[":
                closers.append("}" if char == "{" else "]")
            out.append(char)
            last = char
        i += 1

    # Output was cut off: close whatever is still open.
    repaired = "".join(out) + ('"' if in_string else "")
    repaired = repaired.rstrip().rstrip(",")
    if repaired.endswith(":"):
        repaired += " null"
    return repaired + "".join(reversed(closers)), True


def _extract_json(text: str) -> Dict[str, Any]:
    """Parses the JSON object in a model reply. Raises ValueError if it cannot be recovered."""
    cleaned = re.sub(r"^\s*```[a-zA-Z]*\s*|\s*```\s*$", "", text or "")
    start = cleaned.find("{")
    if start == -1:
        raise ValueError(f"No JSON object in model response: {cleaned[:250]}")
    cleaned = cleaned[start:]
    try:
        return json.JSONDecoder(strict=False).raw_decode(cleaned)[0]
    except json.JSONDecodeError:
        pass
    repaired, truncated = _repair_json(cleaned)
    parsed = json.loads(repaired, strict=False)
    if truncated:
        parsed["_truncated"] = True
    return parsed


def _unverified_result(reason: str, reported_metrics: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "audit_status": "UNVERIFIED",
        "executive_summary": f"The audit did not complete: {reason} The reported numbers have not been checked.",
        "metrics": reported_metrics,
        "discrepancies": [],
        "trends": [],
        "next_steps": ["Resubmit this run to audit it again."],
        "python_verification_code": "",
        "plotly_chart": None,
    }


def _build_multimodal_content(text: str, images: List[Dict[str, Any]]) -> Any:
    valid = [img for img in images if img.get("local_path") and os.path.exists(img["local_path"])]
    if not valid:
        return text
    blocks: List[Dict[str, Any]] = [{"type": "text", "text": text}]
    for img in valid[:4]:
        try:
            blocks.append({"type": "image_url", "image_url": {"url": image_to_data_url(img["local_path"])}})
        except Exception:
            continue
    return blocks


async def _emit(cb: EventCallback, sub_id: str, agent: str, domain: str, stage: str, message: str, payload: Any = None):
    if cb:
        await cb(
            {
                "submission_id": sub_id,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "agent": agent,
                "domain": domain,
                "stage": stage,
                "message": message,
                "payload": payload,
            }
        )


async def process_submission(
    sub_id: str,
    source_agent: str,
    title: str,
    summary: str,
    domain_hint: Optional[str],
    unpacked: Dict[str, Any],
    reported_metrics: List[Dict[str, Any]],
    event_cb: EventCallback = None,
) -> Dict[str, Any]:
    """
    M.E.R.L.I.N. Human-in-the-Loop Audit Pipeline ($0/month):
      1. Local Gemma 4 (RTX 5060) classifies domain (handles Round Table crossover like ChatGPT wing rebuilds)
         and inspects CFD contours / wing diagrams / screenshots locally for $0.
      2. Loads recent historical Round Table runs from PostgreSQL for the same domain.
      3. M.E.R.L.I.N. Chief Auditor (Gemini Free Tier, or local Gemma 4 fallback if no key) verifies numbers in
         the local Python sandbox, checks Round Table consensus/discrepancies, computes trends, generates an
         interactive Plotly.js chart, and recommends next steps.
      4. HARD STOP: Saves to PostgreSQL and broadcasts to HUD. Never auto-prompts external agents.
    """
    images = unpacked.get("images", [])
    csv_summaries = unpacked.get("csv_summaries", [])
    text_excerpts = unpacked.get("text_excerpts", [])

    # Step 1: Free Local Gemma 4 Triage & Visual Read
    await _emit(
        event_cb,
        sub_id,
        "GEMMA4_LOCAL",
        domain_hint or "ALL",
        "TRIAGING",
        f"Gemma 4 (RTX 5060) is classifying '{title}' & scanning {len(images)} visual(s)...",
    )

    domain = domain_hint if domain_hint in ("AEROSPACE", "APPAREL") else "AEROSPACE"
    visual_notes = ""

    triage_prompt = (
        "You are M.E.R.L.I.N. Local Triage running on an RTX 5060.\n"
        "Classify this incoming Round Table deliverable into AEROSPACE or APPAREL.\n"
        "Note: ChatGPT sometimes does secondary aerospace work (like wing sections or CAD) — classify by CONTENT, not by who sent it.\n"
        "If images (CFD contours, pressure plots, wing profiles, website screenshots) are attached, write a crisp 2-3 sentence 'visual_notes' summary.\n"
        'Return ONLY valid JSON: {"domain": "AEROSPACE" or "APPAREL", "visual_notes": "..."}.\n\n'
        f"Source: {source_agent}\nTitle: {title}\nSummary: {summary}\nFiles: {unpacked.get('files', [])}"
    )

    try:
        triage_resp = await ollama_client.chat.completions.create(
            model=LOCAL_VISION_MODEL,
            messages=[{"role": "user", "content": _build_multimodal_content(triage_prompt, images)}],
            temperature=0,
            max_tokens=260,
        )
        parsed_triage = _extract_json(triage_resp.choices[0].message.content or "")
        if not domain_hint and parsed_triage.get("domain") in ("AEROSPACE", "APPAREL"):
            domain = parsed_triage["domain"]
        visual_notes = str(parsed_triage.get("visual_notes", "")).strip()
    except Exception:
        if not domain_hint:
            blob = f"{title} {summary} {' '.join(unpacked.get('files', []))}".lower()
            apparel_kw = ["shirt", "hoodie", "apparel", "shopify", "order", "store", "checkout", "sku", "margin", "inventory", "website"]
            aero_kw = ["cfd", "wing", "airfoil", "drag", "lift", "mach", "thrust", "propulsion", "rocket", "cad", "aerospace", "rib"]
            apparel_hits = sum(1 for w in apparel_kw if w in blob)
            aero_hits = sum(1 for w in aero_kw if w in blob)
            domain = "APPAREL" if apparel_hits > aero_hits else "AEROSPACE"

    await _emit(
        event_cb,
        sub_id,
        "GEMMA4_LOCAL",
        domain,
        "TRIAGED",
        f"Tagged as {domain}." + (f" Visual scan: {visual_notes}" if visual_notes else ""),
        {"domain": domain, "visual_notes": visual_notes},
    )

    # Step 2: Pull historical Round Table runs from PostgreSQL for trend analysis & cross-checking
    history = get_recent_history_for_trends(domain=domain, exclude_id=sub_id, limit=6)

    # Step 3: M.E.R.L.I.N. Chief Auditor (Gemini Free Tier) — or local Gemma 4 fallback if GEMINI_API_KEY is blank
    auditor_client = gemini_client or ollama_client
    auditor_model = GEMINI_MODEL if gemini_client else LOCAL_VISION_MODEL
    auditor_label = "MERLIN_GEMINI" if gemini_client else "MERLIN_LOCAL"

    await _emit(
        event_cb,
        sub_id,
        auditor_label,
        domain,
        "AUDITING",
        f"M.E.R.L.I.N. is verifying numbers in Python, cross-checking {len(history)} prior Round Table run(s), and building interactive charts...",
    )

    audit_system = (
        "You are M.E.R.L.I.N. (Multi-agent Executive Reasoning, Logistics and Intelligence Network), the Chief Executive Auditor overseeing The Round Table.\n"
        "You review finished deliverables pushed by frontier models (Claude, ChatGPT, Codex) or GitHub.\n"
        "You NEVER trigger or re-prompt external agents — you ONLY verify, synthesize Round Table consensus/conflicts, chart, and advise the founder.\n\n"
        "Your tasks:\n"
        "1. Extract key numeric metrics from the summary, reported_metrics, and unpacked CSV stats.\n"
        "2. Write a short pure-Python verification script (standard library / numpy only) that double-checks any derived math (e.g. L/D = Cl/Cd, profit margins, deltas vs prior runs) and prints PASS or FAIL per check.\n"
        "3. Cross-check against `recent_domain_history` from The Round Table (e.g., flag if a recent wing-section rebuild conflicts with a CFD run, or compare Run N vs Run N-1, or Week N vs Week N-1).\n"
        "4. Output a Plotly.js JSON object (`data` and `layout`) styled for a dark HUD (#0a0f1c paper_bgcolor/plot_bgcolor, cyan #22d3ee / emerald #10b981 / amber #f59e0b) charting the current data or trend across historical runs. Set to null only if there is zero numeric data.\n"
        "5. Provide 2-4 crisp, actionable `next_steps` for the founder to decide on.\n\n"
        "Return ONLY valid JSON matching:\n"
        "{\n"
        '  "audit_status": "VERIFIED" or "MISMATCH_DETECTED" or "DISCREPANCY_FOUND",\n'
        '  "executive_summary": "Concise executive counsel for the founder: 2-4 short sentences, no more",\n'
        '  "metrics": [{"label": "Peak L/D", "value": 18.4, "unit": "ratio"}],\n'
        '  "discrepancies": ["Any math error or Round Table geometry/assumption conflict (empty list if none)"],\n'
        '  "trends": ["Trend vs prior runs/weeks (empty list if first run)"],\n'
        '  "next_steps": ["Concrete suggested next step for the founder"],\n'
        '  "python_verification_code": "import math\\nprint(\'Check 1: PASS\')",\n'
        '  "plotly_chart": {"data": [...], "layout": {...}} or null\n'
        "}"
    )

    audit_payload = {
        "source_agent": source_agent,
        "domain": domain,
        "title": title,
        "summary": summary,
        "local_visual_notes": visual_notes,
        "reported_metrics": reported_metrics,
        "unpacked_csv_summaries": csv_summaries,
        "text_excerpts": text_excerpts[:4],
        "recent_domain_history": history,
    }

    try:
        resp = await auditor_client.chat.completions.create(
            model=auditor_model,
            messages=[
                {"role": "system", "content": audit_system},
                {"role": "user", "content": _build_multimodal_content(json.dumps(audit_payload, indent=2), images)},
            ],
            temperature=0.1,
            max_tokens=16384,
            response_format={"type": "json_object"},
        )
        try:
            parsed = _extract_json(resp.choices[0].message.content or "")
        except ValueError as exc:  # includes json.JSONDecodeError
            print(f"[auditor] {sub_id}: unreadable model reply: {exc}", flush=True)
            parsed = _unverified_result("the auditor's reply could not be read.", reported_metrics)
        if parsed.pop("_truncated", False):
            partial = str(parsed.get("executive_summary", ""))
            parsed = _unverified_result("the auditor's reply was cut off.", reported_metrics)
            if partial:
                parsed["executive_summary"] += f" Partial reply: {partial}"
    except Exception as exc:
        parsed = {
            "audit_status": "DISCREPANCY_FOUND",
            "executive_summary": f"M.E.R.L.I.N. encountered an error while auditing output: {str(exc)}",
            "metrics": reported_metrics,
            "discrepancies": [str(exc)],
            "trends": [],
            "next_steps": ["Check GEMINI_API_KEY in .env or ensure Ollama gemma4:e2b is running."],
            "python_verification_code": "",
            "plotly_chart": None,
        }

    py_code = parsed.get("python_verification_code", "")
    ok, py_out = run_verification_python(py_code)
    status = parsed.get("audit_status", "UNVERIFIED")
    discrepancies = parsed.get("discrepancies", [])
    if not ok:
        status = "DISCREPANCY_FOUND"
        discrepancies.append(f"Python sandbox check flagged an error: {py_out}")

    public_images = [{k: v for k, v in img.items() if k != "local_path"} for img in images]

    record = save_submission(
        {
            "id": sub_id,
            "source_agent": source_agent,
            "domain": domain,
            "title": title,
            "summary": summary,
            "local_visual_notes": visual_notes,
            "audit_status": status,
            "executive_summary": parsed.get("executive_summary", ""),
            "metrics": parsed.get("metrics", reported_metrics),
            "discrepancies": discrepancies,
            "trends": parsed.get("trends", []),
            "next_steps": parsed.get("next_steps", []),
            "python_verification_output": py_out,
            "plotly_chart": parsed.get("plotly_chart"),
            "images": public_images,
            "files": unpacked.get("files", []),
        }
    )

    await _emit(
        event_cb,
        sub_id,
        auditor_label,
        domain,
        "AUDIT_COMPLETE",
        f"Audit finished ({status}): {title}",
        record,
    )
    return record
