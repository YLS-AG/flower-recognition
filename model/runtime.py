"""One-time model loading and thread-safe inference with GPU -> CPU fallback.

All CUDA work (load, warm-up, inference) is executed in one persistent worker
thread. On Windows/PyTorch, a new Python thread can pay a multi-second CUDA
context initialisation cost; Flask request threads therefore submit jobs to
this worker instead of calling CUDA directly.
"""

from __future__ import annotations

import atexit
import gc
import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import torch
import yaml
from PIL import Image

from config import Config
from model.architectures import build_classifier, build_gate
from model.preprocess import preprocess_image
from utils.decision import decide_branch, max_prob_and_margin, softmax_with_temperature, top_k

logger = logging.getLogger(__name__)


class ModelLoadError(RuntimeError):
    pass


class ModelNotReadyError(RuntimeError):
    pass


class InferenceError(RuntimeError):
    def __init__(self, code: str, message: str, http_status: int = 500):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status


def _is_oom(exc: BaseException) -> bool:
    if isinstance(exc, torch.cuda.OutOfMemoryError):
        return True
    text = str(exc).lower()
    return "out of memory" in text or "cuda error: out of memory" in text


def _load_checkpoint(path: str | Path, model: torch.nn.Module) -> None:
    checkpoint = torch.load(path, map_location="cpu", weights_only=False)
    state = checkpoint.get("model_state_dict", checkpoint) if isinstance(checkpoint, dict) else checkpoint
    model.load_state_dict(state, strict=True)


class ModelRuntime:
    def __init__(
        self,
        classifier_path: str | None = None,
        gate_path: str | None = None,
        classifier_config_path: str | None = None,
        gate_config_path: str | None = None,
        device_preference: str | None = None,
    ) -> None:
        self.classifier_path = Path(classifier_path or Config.CLASSIFIER_MODEL_PATH)
        self.gate_path = Path(gate_path or Config.GATE_MODEL_PATH)
        self.classifier_config_path = Path(classifier_config_path or Config.CLASSIFIER_CONFIG_PATH)
        self.gate_config_path = Path(gate_config_path or Config.GATE_CONFIG_PATH)
        self.device_preference = (device_preference or Config.DEVICE).lower()

        self.classifier: torch.nn.Module | None = None
        self.gate: torch.nn.Module | None = None
        self.device = torch.device("cpu")
        self.classifier_config: dict = {}
        self.gate_config: dict = {}
        self.model_ready = False
        self.load_error: str | None = None
        self.gpu_fallback = False
        self.fallback_reason: str | None = None
        self.gpu_available = bool(torch.cuda.is_available())
        self.device_name = "CPU"
        self.semaphore = threading.Semaphore(max(int(Config.MAX_CONCURRENT_INFERENCE), 1))
        # One persistent CUDA worker. All model/CUDA operations are submitted here.
        self._executor = ThreadPoolExecutor(
            max_workers=1, thread_name_prefix="flower-infer"
        )
        atexit.register(self._executor.shutdown, wait=False)

    @property
    def use_amp(self) -> bool:
        return bool(Config.USE_AMP and self.device.type == "cuda")

    def _desired_device(self) -> torch.device:
        if self.device_preference == "cpu" or not self.gpu_available:
            return torch.device("cpu")
        return torch.device("cuda")

    def _device_name(self) -> str:
        try:
            if self.device.type == "cuda":
                return torch.cuda.get_device_name(torch.cuda.current_device())
        except Exception:
            pass
        return "CPU"

    def _set_cpu(self, reason: str) -> None:
        self.device = torch.device("cpu")
        self.device_name = "CPU"
        if self.classifier is not None:
            self.classifier.to("cpu")
        if self.gate is not None:
            self.gate.to("cpu")
        if self.gpu_available:
            torch.cuda.empty_cache()
        gc.collect()
        self.gpu_fallback = True
        self.fallback_reason = reason
        logger.warning("Switched to CPU inference: %s", reason)

    def _warmup(self) -> None:
        """Touch both networks once in the worker thread to avoid cold-request CUDA cost."""
        dummy = torch.zeros(1, 3, Config.INPUT_SIZE, Config.INPUT_SIZE, device=self.device)
        with torch.inference_mode():
            with torch.autocast(
                device_type=self.device.type,
                dtype=torch.float16,
                enabled=self.use_amp,
            ):
                self.gate(dummy)
                self.classifier(dummy)
        if self.device.type == "cuda":
            torch.cuda.synchronize()

    def _load_impl(self) -> None:
        self.model_ready = False
        self.classifier_config = yaml.safe_load(
            self.classifier_config_path.read_text(encoding="utf-8")
        )
        self.gate_config = yaml.safe_load(
            self.gate_config_path.read_text(encoding="utf-8")
        )

        classifier = build_classifier(
            str(self.classifier_config.get("model", "efficientnet_b0")),
            int(self.classifier_config.get("num_classes", 102)),
        )
        gate = build_gate(str(self.gate_config.get("model", "mobilenet_v3_small")))
        _load_checkpoint(self.classifier_path, classifier)
        _load_checkpoint(self.gate_path, gate)
        classifier.eval()
        gate.eval()
        self.classifier = classifier
        self.gate = gate

        desired = self._desired_device()
        if self.device_preference in {"auto", "cuda"} and not self.gpu_available:
            self.gpu_fallback = True
            self.fallback_reason = "CUDA is not available; using CPU"
        self.device = desired
        try:
            classifier.to(self.device)
            gate.to(self.device)
        except Exception as exc:
            if desired.type == "cuda" and _is_oom(exc):
                self._set_cpu(f"CUDA model load failed: {type(exc).__name__}")
            else:
                raise

        self.device_name = self._device_name()
        try:
            self._warmup()
        except Exception as exc:
            if self.device.type == "cuda" and _is_oom(exc):
                self._set_cpu(f"CUDA warmup OOM: {type(exc).__name__}")
                self._warmup()
            else:
                raise

        self.model_ready = True
        logger.info(
            "Models loaded on %s (classifier=%s, gate=%s)",
            self.device,
            self.classifier_path.name,
            self.gate_path.name,
        )

    def load(self) -> None:
        self.model_ready = False
        self.load_error = None
        try:
            self._executor.submit(self._load_impl).result()
        except Exception as exc:
            self.model_ready = False
            self.load_error = f"{type(exc).__name__}: {exc}"
            logger.exception("Model load failed")
            raise ModelLoadError(self.load_error) from exc

    def _predict_on_device(self, image: Image.Image) -> dict:
        preprocess_start = time.perf_counter()
        tensor = preprocess_image(image, Config.INPUT_SIZE).unsqueeze(0).to(self.device)
        preprocess_ms = (time.perf_counter() - preprocess_start) * 1000

        with torch.inference_mode():
            with torch.autocast(
                device_type=self.device.type,
                dtype=torch.float16,
                enabled=self.use_amp,
            ):
                gate_logit = self.gate(tensor).squeeze(1)
            gate_score = float(torch.sigmoid(gate_logit).item())

            gate_ms = (time.perf_counter() - preprocess_start) * 1000 - preprocess_ms
            if gate_score < Config.GATE_THRESHOLD:
                return {
                    "branch": "not_flower",
                    "gate_score": gate_score,
                    "top3": [],
                    "top1_probability": None,
                    "margin": None,
                    "timings_ms": {
                        "preprocess": preprocess_ms,
                        "gate": max(gate_ms, 0.0),
                        "classifier": 0.0,
                        "total": (time.perf_counter() - preprocess_start) * 1000,
                    },
                    "device": self.device.type,
                    "fallback_used": self.gpu_fallback,
                }

            classifier_start = time.perf_counter()
            with torch.autocast(
                device_type=self.device.type,
                dtype=torch.float16,
                enabled=self.use_amp,
            ):
                logits = self.classifier(tensor)
            probs = softmax_with_temperature(logits, Config.TEMPERATURE)
            max_prob, margin_value = max_prob_and_margin(probs)
            top3 = top_k(probs, 3)
            classifier_ms = (time.perf_counter() - classifier_start) * 1000

        branch = decide_branch(
            gate_score=gate_score,
            max_prob=max_prob,
            margin=margin_value,
            gate_threshold=Config.GATE_THRESHOLD,
            classifier_threshold=Config.CLASSIFIER_THRESHOLD,
            margin_threshold=Config.MARGIN,
        )
        return {
            "branch": branch,
            "gate_score": gate_score,
            "top3": top3,
            "top1_probability": max_prob,
            "margin": margin_value,
            "timings_ms": {
                "preprocess": preprocess_ms,
                "gate": max(gate_ms, 0.0),
                "classifier": max(classifier_ms, 0.0),
                "total": (time.perf_counter() - preprocess_start) * 1000,
            },
            "device": self.device.type,
            "fallback_used": self.gpu_fallback,
        }

    def _predict_thread(self, image: Image.Image) -> dict:
        try:
            return self._predict_on_device(image)
        except Exception as exc:
            if self.device.type == "cuda" and _is_oom(exc):
                self._set_cpu(f"CUDA inference OOM: {type(exc).__name__}")
                try:
                    return self._predict_on_device(image)
                except Exception as exc_cpu:
                    if _is_oom(exc_cpu):
                        raise InferenceError(
                            "INFERENCE_OOM",
                            "GPU 与 CPU 回退均无法完成推理。",
                            503,
                        ) from exc_cpu
                    raise
            if _is_oom(exc):
                raise InferenceError("INFERENCE_OOM", "推理内存不足。", 503) from exc
            raise

    def predict(self, image: Image.Image) -> dict:
        if not self.model_ready or self.classifier is None or self.gate is None:
            raise ModelNotReadyError(self.load_error or "models are not ready")
        with self.semaphore:
            return self._executor.submit(self._predict_thread, image).result()

    def health(self) -> dict:
        return {
            "model_ready": self.model_ready,
            "device": self.device.type,
            "device_name": self.device_name,
            "gpu_available": self.gpu_available,
            "gpu_fallback": self.gpu_fallback,
            "fallback_reason": self.fallback_reason,
            "load_error": self.load_error,
            "classifier_model": "efficientnet_b0",
            "gate_model": "mobilenet_v3_small",
            "classifier_path": str(self.classifier_path),
            "gate_path": str(self.gate_path),
            "max_concurrent_inference": int(Config.MAX_CONCURRENT_INFERENCE),
        }
