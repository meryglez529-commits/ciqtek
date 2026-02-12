import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))

import question_analytics  # noqa: E402
from generate_intent_refresh_report import build_report  # noqa: E402


def test_normalize_question():
    q = "  SEM5000 的 分辨率？？  "
    assert question_analytics.normalize_question(q) == "sem5000 的 分辨率"


def test_log_event_and_build_report(tmp_path: Path, monkeypatch):
    log_path = tmp_path / "q.jsonl"
    monkeypatch.setenv("QUESTION_LOG_ENABLED", "1")
    monkeypatch.setenv("QUESTION_LOG_PATH", str(log_path))

    question_analytics.log_question_event(
        message="我想购买设备",
        session_id="s1",
        intent="business_inquiry",
        confidence="embedding",
        product_line="电镜",
        models=[],
    )
    question_analytics.log_question_event(
        message="我想购买设备",
        session_id="s2",
        intent="business_inquiry",
        confidence="llm",
        product_line="电镜",
        models=[],
    )

    assert log_path.exists()
    rows = [json.loads(x) for x in log_path.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert len(rows) == 2

    examples = {"business_inquiry": ["这台设备多少钱"]}
    report = build_report(rows, examples, top_n=10, min_count=2)
    assert report["summary"]["total_events"] == 2
    assert report["summary"]["intent_distribution"]["business_inquiry"] == 2
    assert report["refresh_candidates"]["business_inquiry"][0]["question"] == "我想购买设备"

