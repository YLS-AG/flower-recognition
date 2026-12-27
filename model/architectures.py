"""Network definitions for the frozen stage-3 weights.

The important part is the exact torchvision head replacement used during
training: EfficientNet classifier[1] and MobileNetV3 classifier[-1].
"""

from __future__ import annotations

import torch.nn as nn
from torchvision import models


def _replace_head(model: nn.Module, model_name: str, num_outputs: int) -> nn.Module:
    name = model_name.lower()
    if name == "efficientnet_b0":
        model.classifier[1] = nn.Linear(model.classifier[1].in_features, num_outputs)
    elif name == "mobilenet_v3_small":
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, num_outputs)
    elif name == "mobilenet_v3_large":
        model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, num_outputs)
    else:
        raise ValueError(f"Unsupported model: {model_name}")
    return model


def build_classifier(model_name: str = "efficientnet_b0", num_classes: int = 102) -> nn.Module:
    name = model_name.lower()
    if name != "efficientnet_b0":
        raise ValueError("The frozen stage-3 classifier is EfficientNet-B0.")
    model = models.efficientnet_b0(weights=None)
    return _replace_head(model, name, num_classes)


def build_gate(model_name: str = "mobilenet_v3_small") -> nn.Module:
    name = model_name.lower()
    if name == "mobilenet_v3_small":
        model = models.mobilenet_v3_small(weights=None)
    elif name == "mobilenet_v3_large":
        model = models.mobilenet_v3_large(weights=None)
    else:
        raise ValueError("The frozen stage-3 gate is MobileNetV3-Small.")
    return _replace_head(model, name, 1)
