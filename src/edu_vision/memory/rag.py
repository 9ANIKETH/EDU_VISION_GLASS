"""Retrieval-augmented answers over local memory. Grounded by default."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List

from ..sos.http_client import dig, request_json
from .store import MemoryHit, MemoryStore


@dataclass
class RAGResult:
    answer: str
    hits: List[MemoryHit] = field(default_factory=list)
    mode: str = "none"           # none | template | llm
    detail: str = ""

    def as_dict(self) -> Dict[str, Any]:
        return {
            "answer": self.answer,
            "mode": self.mode,
            "detail": self.detail,
            "hits": [hit.as_dict() for hit in self.hits],
        }


class MemoryRAG:
    """Finds relevant memories, then answers from them without inventing facts.

    With no LLM endpoint configured it builds a grounded template answer from
    the retrieved text. If you later supply a generic LLM HTTP endpoint, it is
    used only to rephrase that same context — no provider is assumed here.
    """

    def __init__(self, store: MemoryStore, cfg: Dict[str, Any], log: Any = None) -> None:
        self.store = store
        self.cfg = cfg
        self.log = log
        section = (cfg.get("memory", {}) or {}).get("llm", {}) or {}
        self.endpoint = str(section.get("endpoint") or "")
        self.method = str(section.get("method") or "POST")
        self.headers = dict(section.get("headers") or {})
        self.body_template = str(section.get("body_template") or "")
        self.answer_path = str((section.get("response_paths") or {}).get("answer", "answer"))
        try:
            self.timeout_s = max(0.1, float(section.get("timeout_s", 10) or 10))
        except (TypeError, ValueError):
            self.timeout_s = 10.0
        self.allow_insecure_http = bool(section.get("allow_insecure_http", False))
        self.allow_private = bool(section.get("allow_private_endpoints", False))

    def answer(self, query: str, lang: str = "en", phrase_fn: Any = None) -> RAGResult:
        def say_key(key: str, **kwargs: Any) -> str:
            return phrase_fn(key, lang, **kwargs) if phrase_fn else key

        if not self.store.enabled:
            return RAGResult(answer=say_key("memory_disabled"), mode="none")
        hits = self.store.search(query)
        if not hits:
            return RAGResult(answer=say_key("memory_no_hit"), mode="none", detail="no matching events")

        opening = say_key("memory_found", count=len(hits))
        snippets = [f"{hit.kind}: {hit.text[:220]}" for hit in hits]
        grounded = opening + " " + " ".join(snippets)

        if self.endpoint:
            payload, error = request_json(
                self.endpoint,
                method=self.method,
                headers=self.headers,
                body_template=self.body_template,
                substitutions={"question": query, "context": grounded},
                timeout_s=self.timeout_s,
                allow_insecure_http=self.allow_insecure_http,
                allow_private=self.allow_private,
            )
            if error:
                return RAGResult(answer=grounded, hits=hits, mode="template", detail=f"LLM unavailable: {error}")
            generated = dig(payload, self.answer_path)
            if isinstance(generated, str) and generated.strip():
                clean = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", generated).strip()[:1200]
                return RAGResult(answer=clean, hits=hits, mode="llm", detail="LLM rephrased retrieved memories")
            return RAGResult(answer=grounded, hits=hits, mode="template", detail="LLM response had no answer field")

        return RAGResult(answer=grounded, hits=hits, mode="template", detail="grounded template; no LLM configured")
