"""Model catalogue.

Every supported model is described declaratively here. Adding a new ONNX
model only requires a new ``ModelSpec`` entry; the downloader, runtime and
UI pick it up automatically.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping

_IMAGENET_MEAN = (0.485, 0.456, 0.406)
_IMAGENET_STD = (0.229, 0.224, 0.225)
_IDENTITY_MEAN = (0.0, 0.0, 0.0)
_IDENTITY_STD = (1.0, 1.0, 1.0)


@dataclass(frozen=True)
class ModelSpec:
    """Declarative description of one background-removal model."""

    key: str
    title: str
    subtitle: str
    description: str
    family: str
    license: str
    license_note: str
    commercial_use: str  # "yes" | "check" | "no"
    source_url: str
    homepage_url: str
    backend: str = "onnx"  # "onnx" | "torch_birefnet"
    # Single-file ONNX models
    filename: str = ""
    url: str = ""
    sha256: str | None = None
    md5: str | None = None
    size_bytes: int = 0
    # Multi-file backends (optional PyTorch models): list of
    # (relative path, url, expected bytes) under model_dir/<key>/.
    files: tuple[tuple[str, str, int], ...] = ()
    legacy_paths: tuple[str, ...] = ()
    input_size: int = 1024
    mean: tuple[float, float, float] = _IMAGENET_MEAN
    std: tuple[float, float, float] = _IMAGENET_STD
    normalize: str = "unit"  # "unit" (/255) | "max_div" (legacy rembg)
    resize_filter: str = "lanczos"  # "lanczos" | "bilinear"
    activation: str = "none"  # "none" | "sigmoid"
    postprocess: str = "clamp"  # "clamp" | "minmax"
    repo_id: str | None = None
    requires_extra: str | None = None
    # Models exported with an FP16 compute graph can produce NaN inside
    # CUDAExecutionProvider on some GPUs; a cached FP32 copy is generated for
    # GPU sessions (CPU keeps using the original file).
    cuda_fp32: bool = False
    tags: tuple[str, ...] = ()
    notes: str = ""

    @property
    def storage_name(self) -> str:
        if self.filename:
            return self.filename
        return self.key

    @property
    def total_size_bytes(self) -> int:
        if self.files:
            return self.size_bytes or sum(item[2] for item in self.files)
        return self.size_bytes

    def to_public_dict(self, *, default_model: str) -> dict:
        return {
            "key": self.key,
            "title": self.title,
            "subtitle": self.subtitle,
            "description": self.description,
            "family": self.family,
            "license": self.license,
            "license_note": self.license_note,
            "commercial_use": self.commercial_use,
            "source_url": self.source_url,
            "homepage_url": self.homepage_url,
            "backend": self.backend,
            "input_size": self.input_size,
            "requires_extra": self.requires_extra,
            "backend_kind": self.backend,
            "size_bytes": self.total_size_bytes,
            "tags": list(self.tags),
            "notes": self.notes,
            "is_default": self.key == default_model,
        }


_REMBG_RELEASE = "https://github.com/danielgatis/rembg/releases/download/v0.0.0"

MODEL_SPECS: dict[str, ModelSpec] = {}


def _register(spec: ModelSpec) -> None:
    MODEL_SPECS[spec.key] = spec


_register(
    ModelSpec(
        key="ben2",
        title="BEN2",
        subtitle="Background Erase Network — Base",
        description=(
            "مدل BEN2 با رفع‌کنندهٔ مبتنی بر اطمینان، برای مو، خز و لبه‌های ریز "
            "بسیار خوب عمل می‌کند؛ سبک‌تر از BiRefNet و مناسب پردازش روی CPU و GPU."
        ),
        family="BEN2",
        license="MIT",
        license_note="کد و وزن مدل پایه BEN2 با مجوز MIT منتشر شده است.",
        commercial_use="yes",
        source_url="https://huggingface.co/PramaLLC/BEN2/resolve/main/BEN2_Base.onnx",
        homepage_url="https://github.com/PramaLLC/BEN2",
        filename="BEN2_Base.onnx",
        url="https://huggingface.co/PramaLLC/BEN2/resolve/main/BEN2_Base.onnx",
        sha256="22cea62108ff53b7ccc20f7a008bf30494228d84b1687f29ecbe76936a998101",
        size_bytes=222932053,
        input_size=1024,
        mean=_IDENTITY_MEAN,
        std=_IDENTITY_STD,
        normalize="unit",
        resize_filter="bilinear",
        activation="none",
        postprocess="clamp",
        cuda_fp32=True,
        tags=("پیشنهادی", "سبک‌تر", "مو و خز"),
        notes=(
            "مدل پیش‌فرض؛ تعادل خوب کیفیت، سرعت و مصرف حافظه. روی GPU یک نسخهٔ "
            "FP32 مشتق‌شده به‌طور خودکار ساخته می‌شود تا خروجی CUDA صحیح باشد."
        ),
    )
)

_register(
    ModelSpec(
        key="birefnet-general",
        title="BiRefNet General",
        subtitle="Bilateral Reference Network — General",
        description=(
            "مدل عمومی BiRefNet با کیفیت بالا در جداکردن سوژه از پس‌زمینه‌های "
            "پیچیده و لبه‌های دقیق؛ سنگین‌تر و کندتر از BEN2."
        ),
        family="BiRefNet",
        license="MIT",
        license_note="کد و وزن مدل با مجوز MIT منتشر شده است.",
        commercial_use="yes",
        source_url=(
            _REMBG_RELEASE + "/BiRefNet-general-epoch_244.onnx"
        ),
        homepage_url="https://github.com/ZhengPeng7/BiRefNet",
        filename="BiRefNet-general-epoch_244.onnx",
        url=_REMBG_RELEASE + "/BiRefNet-general-epoch_244.onnx",
        md5="7a35a0141cbbc80de11d9c9a28f52697",
        size_bytes=972666916,
        input_size=1024,
        mean=_IMAGENET_MEAN,
        std=_IMAGENET_STD,
        normalize="unit",
        resize_filter="lanczos",
        activation="sigmoid",
        postprocess="clamp",
        tags=("کیفیت بالا", "سنگین"),
        notes="لبه‌های بسیار تمیز؛ روی CPU حدود دو برابر BEN2 زمان می‌برد.",
    )
)

_register(
    ModelSpec(
        key="birefnet-hr",
        title="BiRefNet HR",
        subtitle="High-Resolution BiRefNet",
        description=(
            "نسخهٔ High-Resolution از BiRefNet برای تصاویر بزرگ و جزئیات ریز؛ "
            "به افزونهٔ اختیاری PyTorch نیاز دارد."
        ),
        family="BiRefNet",
        license="MIT",
        license_note="کد و وزن مدل با مجوز MIT منتشر شده است.",
        commercial_use="yes",
        source_url="https://huggingface.co/ZhengPeng7/BiRefNet_HR",
        homepage_url="https://github.com/ZhengPeng7/BiRefNet",
        backend="torch_birefnet",
        filename="",
        files=(
            (
                "config.json",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR/resolve/main/config.json",
                0,
            ),
            (
                "BiRefNet_config.py",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR/resolve/main/BiRefNet_config.py",
                0,
            ),
            (
                "birefnet.py",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR/resolve/main/birefnet.py",
                0,
            ),
            (
                "model.safetensors",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR/resolve/main/model.safetensors",
                444473596,
            ),
        ),
        size_bytes=444473596,
        input_size=1024,
        mean=_IMAGENET_MEAN,
        std=_IMAGENET_STD,
        normalize="unit",
        resize_filter="lanczos",
        activation="sigmoid",
        postprocess="clamp",
        repo_id="ZhengPeng7/BiRefNet_HR",
        requires_extra="hr",
        tags=("خروجی با کیفیت", "نیازمند PyTorch"),
        notes=(
            "برای اجرا: uv pip install -e '.[hr]' — نسخهٔ اصلی روی 2048x2048 "
            "آموزش دیده؛ با BACKLESS_HR_INPUT_SIZE=2048 کیفیت بیشینه (کندتر) فعال می‌شود."
        ),
    )
)

_register(
    ModelSpec(
        key="birefnet-hr-matting",
        title="BiRefNet HR-Matting",
        subtitle="High-Resolution Matting BiRefNet",
        description=(
            "نسخهٔ Matting از BiRefNet HR با آلفای نرم برای مو و اجسام "
            "نیمه‌شفاف؛ به افزونهٔ اختیاری PyTorch نیاز دارد."
        ),
        family="BiRefNet",
        license="MIT",
        license_note="کد و وزن مدل با مجوز MIT منتشر شده است.",
        commercial_use="yes",
        source_url="https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting",
        homepage_url="https://github.com/ZhengPeng7/BiRefNet",
        backend="torch_birefnet",
        filename="",
        files=(
            (
                "config.json",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting/resolve/main/config.json",
                0,
            ),
            (
                "BiRefNet_config.py",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting/resolve/main/BiRefNet_config.py",
                0,
            ),
            (
                "birefnet.py",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting/resolve/main/birefnet.py",
                0,
            ),
            (
                "model.safetensors",
                "https://huggingface.co/ZhengPeng7/BiRefNet_HR-matting/resolve/main/model.safetensors",
                444473596,
            ),
        ),
        size_bytes=444473596,
        input_size=1024,
        mean=_IMAGENET_MEAN,
        std=_IMAGENET_STD,
        normalize="unit",
        resize_filter="lanczos",
        activation="sigmoid",
        postprocess="clamp",
        repo_id="ZhengPeng7/BiRefNet_HR-matting",
        requires_extra="hr",
        tags=("آلفا نرم", "نیازمند PyTorch"),
        notes=(
            "مناسب مو و لبه‌های نیمه‌شفاف؛ نیازمند افزونهٔ hr. برای کیفیت "
            "بیشینه BACKLESS_HR_INPUT_SIZE=2048 را تنظیم کنید."
        ),
    )
)

_register(
    ModelSpec(
        key="bria-rmbg",
        title="BRIA RMBG 2.0",
        subtitle="BRIA Background Removal 2.0",
        description=(
            "مدل RMBG 2.0 از BRIA با لبه‌های تمیز روی محصولات و پرتره. "
            "مجوز مدل غیرتجاری (CC BY-NC 4.0) است."
        ),
        family="RMBG",
        license="BRIA RMBG 2.0 (CC BY-NC 4.0)",
        license_note=(
            "استفادهٔ تجاری نیازمند مجوز جداگانه از BRIA است؛ مدل‌کارت "
            "لایسنس غیرتجاری BY-NC 4.0 را ذکر کرده است."
        ),
        commercial_use="no",
        source_url=_REMBG_RELEASE + "/bria-rmbg-2.0.onnx",
        homepage_url="https://huggingface.co/briaai/RMBG-2.0",
        filename="bria-rmbg-2.0.onnx",
        url=_REMBG_RELEASE + "/bria-rmbg-2.0.onnx",
        sha256="5b486f08200f513f460da46dd701db5fbb47d79b4be4b708a19444bcd4e79958",
        size_bytes=1024331469,
        input_size=1024,
        mean=_IMAGENET_MEAN,
        std=_IMAGENET_STD,
        normalize="unit",
        resize_filter="lanczos",
        activation="none",
        postprocess="clamp",
        tags=("کیفیت بالا", "غیرتجاری"),
        notes="برای استقرار تجاری مجوز BRIA را بررسی کنید.",
    )
)

_register(
    ModelSpec(
        key="isnet-general-use",
        title="IS-Net General",
        subtitle="IS-Net DIS — مدل قدیمی (خط پایه)",
        description=(
            "مدل قدیمی IS-Net که قبلاً استفاده می‌شد؛ سریع است اما در مو، "
            "خز و پس‌زمینه‌های شلوغ ضعیف‌تر از گزینه‌های جدید است."
        ),
        family="IS-Net",
        license="Apache-2.0",
        license_note="پروژهٔ IS-Net/DIS با مجوز Apache-2.0 منتشر شده است.",
        commercial_use="yes",
        source_url=_REMBG_RELEASE + "/isnet-general-use.onnx",
        homepage_url="https://github.com/xuebinqin/DIS",
        filename="isnet-general-use.onnx",
        url=_REMBG_RELEASE + "/isnet-general-use.onnx",
        md5="fc16ebd8b0c10d971d3513d564d01e29",
        size_bytes=178648008,
        input_size=1024,
        mean=(0.5, 0.5, 0.5),
        std=(1.0, 1.0, 1.0),
        normalize="max_div",
        resize_filter="lanczos",
        activation="none",
        postprocess="minmax",
        legacy_paths=(
            "~/.rembg/models/isnet-general-use/isnet-general-use.onnx",
            "~/.u2net/isnet-general-use.onnx",
        ),
        tags=("قدیمی", "سریع"),
        notes="برای مقایسه و سازگاری با نسخهٔ قبلی نگه داشته شده است.",
    )
)

MODEL_KEYS: tuple[str, ...] = tuple(MODEL_SPECS.keys())


def get_spec(key: str) -> ModelSpec:
    spec = MODEL_SPECS.get(key)
    if spec is None:
        raise KeyError(key)
    return spec


def list_specs() -> list[ModelSpec]:
    return [MODEL_SPECS[key] for key in MODEL_KEYS]


def is_known(key: str) -> bool:
    return key in MODEL_SPECS


def model_public_list(
    statuses: Mapping[str, dict], *, default_model: str
) -> list[dict]:
    """Combine static specs with runtime/download statuses for the UI."""
    result: list[dict] = []
    for spec in list_specs():
        entry = spec.to_public_dict(default_model=default_model)
        entry.update(statuses.get(spec.key, {}))
        result.append(entry)
    return result
