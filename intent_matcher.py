"""
Lightweight local intent matcher with TF-IDF style vectors.
No external model dependency; suitable for on-device routing.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Tuple


TOKEN_SPLIT_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")


@dataclass
class MatchResult:
    intent: str
    confidence: float
    best_similarity: float
    top_examples: List[Tuple[str, str, float]]


class IntentMatcher:
    def __init__(self, examples_path: str | Path):
        self.examples_path = Path(examples_path)
        self._last_mtime_ns: int = 0
        self.intent_examples: Dict[str, List[str]] = self._load_examples()
        self._example_rows: List[Tuple[str, str]] = []
        self._idf: Dict[str, float] = {}
        self._example_vectors: List[Dict[str, float]] = []
        self._example_norms: List[float] = []
        self._build_index()

    def _load_examples(self) -> Dict[str, List[str]]:
        stat = self.examples_path.stat()
        self._last_mtime_ns = stat.st_mtime_ns
        payload = json.loads(self.examples_path.read_text(encoding="utf-8"))
        if not isinstance(payload, dict) or not payload:
            raise ValueError("intent examples file is empty or invalid")
        return payload

    def ensure_latest(self) -> bool:
        """
        Hot reload examples when the JSON file changes.
        Returns True when a reload is performed.
        """
        current_mtime_ns = self.examples_path.stat().st_mtime_ns
        if current_mtime_ns == self._last_mtime_ns:
            return False
        self.intent_examples = self._load_examples()
        self._build_index()
        return True

    @staticmethod
    def _normalize(text: str) -> str:
        text = text.lower().strip()
        text = re.sub(r"\s+", " ", text)
        return text

    @staticmethod
    def _char_ngrams(text: str, n: int = 3) -> List[str]:
        compact = re.sub(r"\s+", "", text)
        if len(compact) < n:
            return [f"c:{compact}"] if compact else []
        return [f"c:{compact[i:i+n]}" for i in range(len(compact) - n + 1)]

    @staticmethod
    def _word_tokens(text: str) -> List[str]:
        parts = [p for p in TOKEN_SPLIT_RE.split(text) if p]
        return [f"w:{p}" for p in parts]

    def _to_tokens(self, text: str) -> List[str]:
        norm = self._normalize(text)
        return self._word_tokens(norm) + self._char_ngrams(norm, n=3)

    @staticmethod
    def _tf(tokens: List[str]) -> Dict[str, float]:
        counts: Dict[str, int] = {}
        for t in tokens:
            counts[t] = counts.get(t, 0) + 1
        total = max(len(tokens), 1)
        return {k: v / total for k, v in counts.items()}

    @staticmethod
    def _l2_norm(vec: Dict[str, float]) -> float:
        return math.sqrt(sum(v * v for v in vec.values()))

    def _build_index(self) -> None:
        self._example_rows.clear()
        doc_tokens: List[List[str]] = []
        for intent, examples in self.intent_examples.items():
            for text in examples:
                self._example_rows.append((intent, text))
                doc_tokens.append(self._to_tokens(text))

        doc_count = len(doc_tokens)
        df: Dict[str, int] = {}
        for toks in doc_tokens:
            for tok in set(toks):
                df[tok] = df.get(tok, 0) + 1

        self._idf = {tok: math.log((doc_count + 1) / (freq + 1)) + 1.0 for tok, freq in df.items()}

        self._example_vectors = []
        self._example_norms = []
        for toks in doc_tokens:
            tf = self._tf(toks)
            vec = {tok: tfv * self._idf.get(tok, 1.0) for tok, tfv in tf.items()}
            self._example_vectors.append(vec)
            self._example_norms.append(self._l2_norm(vec))

    def _vectorize_query(self, text: str) -> Tuple[Dict[str, float], float]:
        tokens = self._to_tokens(text)
        tf = self._tf(tokens)
        vec = {tok: tfv * self._idf.get(tok, 1.0) for tok, tfv in tf.items()}
        return vec, self._l2_norm(vec)

    @staticmethod
    def _cosine(v1: Dict[str, float], n1: float, v2: Dict[str, float], n2: float) -> float:
        if n1 <= 0 or n2 <= 0:
            return 0.0
        small, large = (v1, v2) if len(v1) < len(v2) else (v2, v1)
        dot = 0.0
        for k, sv in small.items():
            dot += sv * large.get(k, 0.0)
        return dot / (n1 * n2)

    def match(
        self,
        text: str,
        top_k: int = 5,
        min_similarity: float = 0.18,
        min_confidence: float = 0.42,
    ) -> MatchResult | None:
        q_vec, q_norm = self._vectorize_query(text)
        scored: List[Tuple[int, float]] = []
        for i, ex_vec in enumerate(self._example_vectors):
            sim = self._cosine(q_vec, q_norm, ex_vec, self._example_norms[i])
            if sim > 0:
                scored.append((i, sim))

        if not scored:
            return None

        scored.sort(key=lambda x: x[1], reverse=True)
        top = scored[:top_k]
        best_i, best_sim = top[0]
        if best_sim < min_similarity:
            return None

        intent_score: Dict[str, float] = {}
        details: List[Tuple[str, str, float]] = []
        for idx, sim in top:
            intent, example = self._example_rows[idx]
            details.append((intent, example, sim))
            intent_score[intent] = intent_score.get(intent, 0.0) + sim

        ranked = sorted(intent_score.items(), key=lambda kv: kv[1], reverse=True)
        best_intent, best_intent_score = ranked[0]
        total = sum(intent_score.values()) or 1.0
        confidence = best_intent_score / total
        if confidence < min_confidence:
            return None

        return MatchResult(
            intent=best_intent,
            confidence=confidence,
            best_similarity=best_sim,
            top_examples=details,
        )

