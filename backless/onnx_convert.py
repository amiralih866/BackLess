"""Derived ONNX model conversions.

Some exported models (notably BEN2 Base) compute in FP16 internally. On
CUDA that can overflow to NaN on consumer GPUs, while CPU ONNX Runtime
handles the model correctly. Converting all FP16 tensors/casts to FP32
produces an accurate and fast CUDA model; the converted file is cached next
to the original model and generated once.
"""

from __future__ import annotations

import logging
import os
from pathlib import Path

logger = logging.getLogger(__name__)


def fp32_cache_path(source: Path, cache_dir: Path) -> Path:
    return cache_dir / f"{source.stem}.fp32.onnx"


def ensure_fp32_model(source: Path, cache_dir: Path) -> Path:
    """Return a cached FP32 copy of ``source``, converting it if needed."""
    source = Path(source)
    dest = fp32_cache_path(source, cache_dir)
    try:
        if (
            dest.is_file()
            and dest.stat().st_size > 0
            and dest.stat().st_mtime >= source.stat().st_mtime
        ):
            return dest
    except OSError:
        pass

    try:
        import onnx
        from onnx import TensorProto, numpy_helper
    except ImportError as exc:  # pragma: no cover - dependency is declared
        raise RuntimeError("برای تبدیل مدل به FP32 بسته‌ی onnx نصب نیست.") from exc

    logger.info("Converting %s to FP32 for CUDA (%s)", source.name, dest.name)
    model = onnx.load(str(source))
    graph = model.graph

    def convert_tensor(tensor):
        if tensor.data_type != TensorProto.FLOAT16:
            return tensor
        values = numpy_helper.to_array(tensor).astype("float32")
        converted = numpy_helper.from_array(values, name=tensor.name)
        return converted

    new_initializers = [convert_tensor(t) for t in graph.initializer]
    del graph.initializer[:]
    graph.initializer.extend(new_initializers)

    cast_count = 0
    tensor_count = 0
    for node in graph.node:
        if node.op_type == "Cast":
            for attr in node.attribute:
                if attr.name == "to" and attr.i == TensorProto.FLOAT16:
                    attr.i = TensorProto.FLOAT
                    cast_count += 1
        elif node.op_type in ("Constant", "ConstantOfShape"):
            for attr in node.attribute:
                if attr.name == "value" and attr.t.data_type == TensorProto.FLOAT16:
                    attr.t.CopyFrom(convert_tensor(attr.t))
                    tensor_count += 1

    for output in graph.output:
        if output.type.tensor_type.elem_type == TensorProto.FLOAT16:
            output.type.tensor_type.elem_type = TensorProto.FLOAT
    for value_info in graph.value_info:
        if value_info.type.tensor_type.elem_type == TensorProto.FLOAT16:
            value_info.type.tensor_type.elem_type = TensorProto.FLOAT

    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(f".{dest.name}.{os.getpid()}.tmp")
    try:
        onnx.save(model, str(tmp))
        os.replace(tmp, dest)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
    logger.info(
        "FP32 model ready: %s (%s casts, %s constants converted)",
        dest,
        cast_count,
        tensor_count,
    )
    return dest
