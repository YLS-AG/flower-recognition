"""Preprocessing that mirrors stage-3 evaluation exactly.

Stage-3 eval transform (real domain):
    EXIF transpose -> RGB -> Resize(round(224*1.143), bicubic) ->
    CenterCrop(224) -> ToTensor -> ImageNet normalize.
No train-time random augmentation or style transfer is used at inference.
"""

from __future__ import annotations

from PIL import Image, ImageOps
from torchvision import transforms as T

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def build_eval_transform(input_size: int = 224) -> T.Compose:
    return T.Compose(
        [
            T.Resize(
                int(round(input_size * 1.143)),
                interpolation=T.InterpolationMode.BICUBIC,
            ),
            T.CenterCrop(input_size),
            T.ToTensor(),
            T.Normalize(IMAGENET_MEAN, IMAGENET_STD),
        ]
    )


def to_rgb(image: Image.Image) -> Image.Image:
    image = ImageOps.exif_transpose(image)
    if image.mode != "RGB":
        image = image.convert("RGB")
    return image


def preprocess_image(image: Image.Image, input_size: int = 224):
    """Return a [3, H, W] tensor ready for one-image inference."""
    return build_eval_transform(input_size)(to_rgb(image))
