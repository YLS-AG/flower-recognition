"""Read-only knowledge-base lookup with pending/high-risk display degradation.

The service never mutates the knowledge files. `production_ready` in the
status file is an explicit release flag; a full profile is returned only when
both production_ready is true AND review_status is verified.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd

from config import Config

logger = logging.getLogger(__name__)


class KnowledgeService:
    def __init__(
        self,
        knowledge_file: str | Path | None = None,
        status_file: str | Path | None = None,
        class_names_file: str | Path | None = None,
    ) -> None:
        self.knowledge_file = Path(knowledge_file or Config.KNOWLEDGE_FILE)
        self.status_file = Path(status_file or Config.KNOWLEDGE_STATUS_FILE)
        self.class_names_file = Path(class_names_file or Config.CLASS_NAMES_FILE)
        self.entries: dict[int, dict] = {}
        self.statuses: dict[int, dict] = {}
        self.class_names: dict[int, str] = {}
        self.version = Config.KNOWLEDGE_VERSION
        self.available = False
        self.error: str | None = None

    def load(self) -> None:
        try:
            knowledge = json.loads(self.knowledge_file.read_text(encoding="utf-8"))
            status_payload = json.loads(self.status_file.read_text(encoding="utf-8"))
            class_frame = pd.read_csv(self.class_names_file)
            self.entries = {int(item["label_index"]): item for item in knowledge}
            self.statuses = {
                int(key): value for key, value in status_payload.get("entries", {}).items()
            }
            self.class_names = {
                int(row.label_index): str(row.name_en) for row in class_frame.itertuples()
            }
            self.version = status_payload.get("knowledge_version", self.version)
            self.available = True
            self.error = None
            logger.info("Knowledge loaded: %s entries, version %s", len(self.entries), self.version)
        except Exception as exc:  # keep the API available in degraded mode
            self.available = False
            self.error = f"{type(exc).__name__}: {exc}"
            logger.exception("Knowledge load failed")

    def health(self) -> dict:
        verified = sum(
            1 for value in self.statuses.values() if value.get("review_status") == "verified"
        )
        ready = sum(1 for value in self.statuses.values() if value.get("production_ready") is True)
        high_risk = sum(1 for value in self.statuses.values() if value.get("risk_level") == "high")
        return {
            "available": self.available,
            "version": self.version,
            "entries": len(self.entries),
            "verified": verified,
            "pending": len(self.statuses) - verified,
            "production_ready_entries": ready,
            "high_risk": high_risk,
            "production_ready": bool(
                self.available
                and len(self.statuses) == len(self.entries)
                and verified == len(self.entries)
                and ready == len(self.entries)
            ),
            "error": self.error,
        }

    def _status(self, label_index: int) -> dict:
        return self.statuses.get(
            label_index,
            {
                "review_status": "pending",
                "production_ready": False,
                "risk_level": "high",
            },
        )

    def _entry_id(self, label_index: int) -> str:
        entry = self.entries.get(label_index)
        if entry and entry.get("id"):
            return str(entry["id"])
        return f"oxford_{label_index:03d}"

    def annotate_top3(self, top3: list[dict]) -> list[dict]:
        annotated = []
        for item in top3:
            idx = int(item["label_index"])
            status = self._status(idx) if self.available else {}
            annotated.append(
                {
                    **item,
                    "id": self._entry_id(idx),
                    "name_en": self.class_names.get(
                        idx, self.entries.get(idx, {}).get("name_en", f"class_{idx}")
                    ),
                    "knowledge_status": (
                        status.get("review_status", "pending")
                        if self.available
                        else "unavailable"
                    ),
                    "knowledge_risk_level": (
                        status.get("risk_level", "unknown")
                        if self.available
                        else "unknown"
                    ),
                }
            )
        return annotated

    def lookup(self, label_index: int) -> dict:
        """Return a display-safe knowledge object for one predicted class."""
        if not self.available:
            return {
                "status": "unavailable",
                "review_status": "unknown",
                "production_ready": False,
                "risk_level": "unknown",
                "display_mode": "none",
                "warning": "知识库不可用，无法展示百科资料",
                "hidden_fields": [],
                "profile": None,
            }

        entry = self.entries.get(label_index)
        if entry is None:
            return {
                "status": "missing",
                "review_status": "unknown",
                "production_ready": False,
                "risk_level": "unknown",
                "display_mode": "none",
                "warning": Config.KNOWLEDGE_MISSING_WARNING,
                "hidden_fields": [],
                "profile": None,
            }

        status = self._status(label_index)
        review_status = status.get("review_status", "pending")
        production_ready = bool(status.get("production_ready", False))
        risk_level = status.get("risk_level", "high")

        # Full profile only for explicitly verified + production-ready entries.
        if production_ready and review_status == "verified":
            return {
                "status": "verified",
                "review_status": "verified",
                "production_ready": True,
                "risk_level": risk_level,
                "display_mode": "full",
                "warning": None,
                "hidden_fields": [],
                "profile": {k: v for k, v in entry.items() if k not in {"review_status", "production_ready"}},
            }

        # Pending: never show high-risk content. High-risk entries are redacted entirely.
        if risk_level == "high":
            return {
                "status": "pending",
                "review_status": review_status,
                "production_ready": False,
                "risk_level": "high",
                "display_mode": "redacted",
                "warning": Config.KNOWLEDGE_HIGH_RISK_WARNING,
                "hidden_fields": sorted(set(entry.keys()) - {"id", "label_index", "name_en"}),
                "profile": None,
            }

        preview = {
            field: entry[field]
            for field in Config.KNOWLEDGE_PREVIEW_FIELDS
            if field in entry
        }
        hidden = [field for field in Config.KNOWLEDGE_HIDDEN_FIELDS if field in entry]
        return {
            "status": "pending",
            "review_status": review_status,
            "production_ready": False,
            "risk_level": "normal",
            "display_mode": "pending_preview",
            "warning": Config.KNOWLEDGE_TEMP_WARNING,
            "hidden_fields": hidden,
            "profile": preview,
        }

    def not_requested(self) -> dict:
        return {
            "status": "not_requested",
            "review_status": "unknown",
            "production_ready": False,
            "risk_level": "unknown",
            "display_mode": "none",
            "warning": None,
            "hidden_fields": [],
            "profile": None,
        }
