import json
import time
from pathlib import Path

from intent_matcher import IntentMatcher


def test_intent_matcher_hot_reload(tmp_path: Path):
    p = tmp_path / "intent_examples.json"
    p.write_text(
        json.dumps(
            {
                "greeting": ["你好"],
                "business_inquiry": ["我想购买设备"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    matcher = IntentMatcher(p)
    r1 = matcher.match("你好")
    assert r1 is not None
    assert r1.intent == "greeting"

    # Ensure mtime changes on fast filesystems.
    time.sleep(0.01)
    p.write_text(
        json.dumps(
            {
                "greeting": ["你好"],
                "business_inquiry": ["我想购买设备", "我要报价"],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    assert matcher.ensure_latest() is True
    r2 = matcher.match("我要报价")
    assert r2 is not None
    assert r2.intent == "business_inquiry"

