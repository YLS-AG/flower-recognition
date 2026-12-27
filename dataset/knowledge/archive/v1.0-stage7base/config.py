"""Backend configuration for the frozen stage-3 flower recognition models.

Thresholds and temperature are intentionally fixed to the stage-3 values.
Changing them requires re-running stage-3 calibration and an independent test.
"""

from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _env_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    value = os.getenv(name)
    try:
        return int(value) if value is not None else default
    except ValueError:
        return default


def _origins() -> list[str]:
    raw = os.getenv(
        "FLOWER_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,"
        "http://localhost:4173,http://127.0.0.1:4173",
    )
    return [item.strip() for item in raw.split(",") if item.strip()]


class Config:
    # Flask / service identity
    API_PREFIX = "/api"
    SERVICE_NAME = "flower-identification-backend"
    API_VERSION = "stage4-v1"
    MODEL_VERSION = "stage3-effnet-b0-final"
    KNOWLEDGE_VERSION = "v1.0"
    KNOWLEDGE_FILE = str(BASE_DIR / "data" / "knowledge" / "flowers_102.json")
    KNOWLEDGE_STATUS_FILE = str(BASE_DIR / "data" / "knowledge" / "knowledge_status.json")
    CLASS_NAMES_FILE = str(BASE_DIR / "data" / "annotations" / "oxford102_class_names.csv")

    # Frozen model artifacts
    MODEL_DIR = BASE_DIR / "model"
    CLASSIFIER_MODEL_PATH = str(MODEL_DIR / "flower_classifier.pt")
    GATE_MODEL_PATH = str(MODEL_DIR / "flower_gate.pt")
    CLASSIFIER_CONFIG_PATH = str(MODEL_DIR / "classifier_config.yaml")
    GATE_CONFIG_PATH = str(MODEL_DIR / "gate_config.yaml")

    # Runtime
    DEVICE = os.getenv("FLOWER_DEVICE", "auto")  # auto | cuda | cpu
    USE_AMP = _env_bool("FLOWER_USE_AMP", True)
    MAX_CONCURRENT_INFERENCE = _env_int("FLOWER_MAX_CONCURRENT_INFERENCE", 1)

    # Stage-3 frozen decision policy. Do not tune these online.
    GATE_THRESHOLD = 0.79638671875
    CLASSIFIER_THRESHOLD = 0.60
    MARGIN = 0.08
    TEMPERATURE = 0.5040191821579522
    INPUT_SIZE = 224

    # Upload / image safety
    MAX_UPLOAD_MB = 8
    MAX_CONTENT_LENGTH = 8 * 1024 * 1024
    MAX_FILE_SIZE_BYTES = 8 * 1024 * 1024
    MAX_IMAGE_PIXELS = 25_000_000
    ALLOWED_EXTENSIONS = {"jpg", "jpeg", "png"}
    ALLOWED_MIMETYPES = {"image/jpeg", "image/jpg", "image/png"}
    TEMP_DIR = BASE_DIR / "static" / "tmp"
    ENABLE_TEMP_CLEANUP = _env_bool("FLOWER_ENABLE_TEMP_CLEANUP", True)
    TEMP_MAX_AGE_SECONDS = _env_int("FLOWER_TEMP_MAX_AGE_SECONDS", 3600)
    TEMP_CLEANUP_INTERVAL_SECONDS = _env_int("FLOWER_TEMP_CLEANUP_INTERVAL_SECONDS", 600)

    # Optional batch endpoint (P1)
    ENABLE_BATCH = _env_bool("FLOWER_ENABLE_BATCH", True)
    BATCH_MAX_FILES = _env_int("FLOWER_BATCH_MAX_FILES", 8)

    # CORS (P1)
    ENABLE_CORS = _env_bool("FLOWER_ENABLE_CORS", True)
    CORS_ORIGINS = _origins()

    # Logging
    LOG_DIR = BASE_DIR / "logs"
    LOG_LEVEL = os.getenv("FLOWER_LOG_LEVEL", "INFO")
    INFERENCE_LOG = str(LOG_DIR / "inference.log")

    # Error / knowledge display policy
    KNOWLEDGE_PREVIEW_FIELDS = [
        "name_zh",
        "name_en",
        "scientific_name",
        "family",
        "genus",
        "aliases",
        "image",
        "image_credit",
    ]
    KNOWLEDGE_HIDDEN_FIELDS = [
        "bloom_period",
        "care",
        "care_summary",
        "flower_language",
        "intro",
        "category_tags",
        "sources",
    ]
    KNOWLEDGE_TEMP_WARNING = "该内容待核验，仅供参考"
    KNOWLEDGE_HIGH_RISK_WARNING = "该条目属于高风险条目，百科内容已隐藏，待核验"
    KNOWLEDGE_MISSING_WARNING = "该类别暂无百科资料"
    KNOWLEDGE_NOT_REQUESTED = "当前分支不查询百科"


def validate_config() -> dict:
    """Return a serializable runtime policy summary for health/documentation."""
    return {
        "model_version": Config.MODEL_VERSION,
        "knowledge_version": Config.KNOWLEDGE_VERSION,
        "thresholds": {
            "gate": Config.GATE_THRESHOLD,
            "classifier": Config.CLASSIFIER_THRESHOLD,
            "margin": Config.MARGIN,
            "temperature": Config.TEMPERATURE,
        },
        "device": Config.DEVICE,
        "max_upload_mb": Config.MAX_UPLOAD_MB,
        "max_content_length": Config.MAX_CONTENT_LENGTH,
        "batch_max_files": Config.BATCH_MAX_FILES,
        "max_concurrent_inference": Config.MAX_CONCURRENT_INFERENCE,
        "cors_enabled": Config.ENABLE_CORS,
    }
