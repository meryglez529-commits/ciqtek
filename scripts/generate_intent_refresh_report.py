#!/usr/bin/env python3
"""
Generate periodic high-frequency question report and intent-example candidates.
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
import sys

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from question_analytics import normalize_question


def load_events(log_path: Path) -> list[dict[str, Any]]:
    if not log_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    with log_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def filter_events_by_days(events: list[dict[str, Any]], since_days: int | None) -> list[dict[str, Any]]:
    if since_days is None or since_days <= 0:
        return events
    cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)
    out: list[dict[str, Any]] = []
    for row in events:
        ts = row.get("ts")
        if not ts:
            continue
        try:
            dt = datetime.fromisoformat(str(ts))
        except ValueError:
            continue
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if dt >= cutoff:
            out.append(row)
    return out


def load_examples(path: Path) -> dict[str, list[str]]:
    return json.loads(path.read_text(encoding="utf-8"))


def build_report(
    events: list[dict[str, Any]],
    examples: dict[str, list[str]],
    *,
    top_n: int,
    min_count: int,
) -> dict[str, Any]:
    total = len(events)
    intent_counter = Counter(e.get("intent", "unknown") for e in events)
    source_counter = Counter(e.get("confidence", "unknown") for e in events)

    by_question = Counter(e.get("normalized_question", "") for e in events if e.get("normalized_question"))
    top_questions = [{"question": q, "count": c} for q, c in by_question.most_common(top_n)]

    by_intent_question: dict[str, Counter[str]] = defaultdict(Counter)
    for e in events:
        intent = e.get("intent", "unknown")
        nq = e.get("normalized_question", "")
        if nq:
            by_intent_question[intent][nq] += 1

    # Build normalized existing sample set.
    existing: dict[str, set[str]] = {}
    for intent, rows in examples.items():
        existing[intent] = {normalize_question(x) for x in rows}

    candidates: dict[str, list[dict[str, Any]]] = {}
    for intent, counter in by_intent_question.items():
        items: list[dict[str, Any]] = []
        for q, c in counter.most_common():
            if c < min_count:
                continue
            if q in existing.get(intent, set()):
                continue
            items.append({"question": q, "count": c})
            if len(items) >= top_n:
                break
        if items:
            candidates[intent] = items

    return {
        "summary": {
            "total_events": total,
            "intent_distribution": dict(intent_counter),
            "source_distribution": dict(source_counter),
        },
        "top_questions": top_questions,
        "refresh_candidates": candidates,
    }


def render_markdown(report: dict[str, Any]) -> str:
    s = report["summary"]
    lines = [
        "# Intent Refresh Report",
        "",
        "## Summary",
        f"- Total events: {s['total_events']}",
        f"- Intent distribution: `{s['intent_distribution']}`",
        f"- Source distribution: `{s['source_distribution']}`",
        "",
        "## Top Questions",
    ]
    for row in report["top_questions"]:
        lines.append(f"- `{row['question']}` ({row['count']})")

    lines.append("")
    lines.append("## Refresh Candidates (Not In intent_examples)")
    candidates = report["refresh_candidates"]
    if not candidates:
        lines.append("- None")
    else:
        for intent, rows in candidates.items():
            lines.append(f"- {intent}")
            for r in rows:
                lines.append(f"  - `{r['question']}` ({r['count']})")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--log-path", default="logs/question_events.jsonl")
    parser.add_argument("--examples-path", default="intent_examples.json")
    parser.add_argument("--output-dir", default="reports")
    parser.add_argument("--top-n", type=int, default=30)
    parser.add_argument("--min-count", type=int, default=2)
    parser.add_argument("--since-days", type=int, default=None, help="Only include events within the last N days")
    args = parser.parse_args()

    log_path = Path(args.log_path)
    examples_path = Path(args.examples_path)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    events = filter_events_by_days(load_events(log_path), args.since_days)
    examples = load_examples(examples_path)
    report = build_report(events, examples, top_n=args.top_n, min_count=args.min_count)

    json_path = output_dir / "intent_refresh_report.json"
    md_path = output_dir / "intent_refresh_report.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")

    print(f"saved: {json_path}")
    print(f"saved: {md_path}")


if __name__ == "__main__":
    main()

