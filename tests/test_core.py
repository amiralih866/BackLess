"""Fast unit tests for the backless engine (no model downloads needed)."""

from __future__ import annotations

import hashlib
import http.server
import socketserver
import tempfile
import threading
import time
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from backless.config import Settings
from backless.downloads import DownloadManager
from backless.errors import (
    ImageDecodeError,
    ImageTooLargeError,
    ModelNotDownloadedError,
)
from backless.pipeline import (
    PipelineOptions,
    decontaminate_rgb_ml,
    guided_refine_alpha,
    load_image,
    remove_background,
)
from backless.registry import MODEL_KEYS, ModelSpec, get_spec
from backless.onnx_convert import ensure_fp32_model
from backless.runtime import ModelService, _onnx_providers


class FakeOrt:
    @staticmethod
    def get_available_providers():
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]


class Fp32ConversionTests(unittest.TestCase):
    def test_fp16_model_is_converted_for_cuda(self):
        import onnx
        from onnx import TensorProto, helper, numpy_helper

        x = helper.make_tensor_value_info("x", TensorProto.FLOAT, [3])
        y = helper.make_tensor_value_info("y", TensorProto.FLOAT16, [3])
        weight = numpy_helper.from_array(np.ones((3,), dtype=np.float16), name="w")
        nodes = [
            helper.make_node("Cast", ["x"], ["x16"], to=TensorProto.FLOAT16),
            helper.make_node("Add", ["x16", "w"], ["y"]),
        ]
        graph = helper.make_graph(nodes, "tiny-fp16", [x], [y], [weight])
        model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 15)])
        with tempfile.TemporaryDirectory() as tmp:
            source = Path(tmp) / "tiny.onnx"
            onnx.save(model, str(source))
            converted = ensure_fp32_model(source, Path(tmp))
            self.assertTrue(converted.is_file())
            loaded = onnx.load(str(converted))
            self.assertTrue(
                all(t.data_type != TensorProto.FLOAT16 for t in loaded.graph.initializer)
            )
            self.assertEqual(loaded.graph.output[0].type.tensor_type.elem_type, TensorProto.FLOAT)
            for node in loaded.graph.node:
                if node.op_type == "Cast":
                    self.assertNotEqual(
                        next(a.i for a in node.attribute if a.name == "to"),
                        TensorProto.FLOAT16,
                    )
            # The cached file is reused on subsequent calls.
            again = ensure_fp32_model(source, Path(tmp))
            self.assertEqual(converted, again)


class DeviceSelectionTests(unittest.TestCase):
    def test_onnx_provider_uses_selected_gpu(self):
        providers, requested = _onnx_providers(FakeOrt, "auto", gpu_id=1)
        self.assertEqual(requested, "cuda")
        self.assertEqual(
            providers[0], ("CUDAExecutionProvider", {"device_id": 1})
        )
        self.assertEqual(providers[-1], "CPUExecutionProvider")

    def test_cpu_device_never_requests_cuda(self):
        providers, requested = _onnx_providers(FakeOrt, "cpu", gpu_id=1)
        self.assertEqual(requested, "cpu")
        self.assertEqual(providers, ["CPUExecutionProvider"])

    def test_device_summary_includes_gpu_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = ModelService(Settings(model_dir=Path(tmp), gpu_id=1))
            self.assertEqual(service.device_summary()["gpu_id"], 1)


class FakeService:
    def __init__(self, settings: Settings, alpha: np.ndarray | None = None):
        self.settings = settings
        self.alpha = alpha

    def predict(self, key: str, image: Image.Image) -> np.ndarray:
        if self.alpha is not None:
            return self.alpha
        w, h = image.size
        alpha = np.zeros((256, 256), dtype=np.float32)
        alpha[64:192, 64:192] = 1.0
        return alpha


def _gradient_ground_truth(size: int = 256) -> tuple[np.ndarray, np.ndarray]:
    yy, xx = np.indices((size, size))
    fg = np.zeros((size, size, 3), dtype=np.float32)
    fg[..., 0] = 200
    fg[..., 1] = 80
    fg[..., 2] = 60
    bg = np.zeros((size, size, 3), dtype=np.float32)
    bg[..., 0] = 40
    bg[..., 1] = 120
    bg[..., 2] = 180
    alpha = np.clip((xx - 70) / 50.0, 0, 1) * np.clip((190 - xx) / 40.0, 0, 1)
    rgb = alpha[..., None] * fg + (1 - alpha[..., None]) * bg
    return np.clip(rgb, 0, 255).astype(np.uint8), alpha.astype(np.float32)


class RegistryTests(unittest.TestCase):
    def test_required_models_registered(self):
        for key in ("ben2", "birefnet-general", "birefnet-hr", "birefnet-hr-matting", "bria-rmbg"):
            self.assertIn(key, MODEL_KEYS)
        self.assertEqual(get_spec("bria-rmbg").commercial_use, "no")
        self.assertEqual(get_spec("ben2").license, "MIT")
        self.assertEqual(get_spec("birefnet-general").activation, "sigmoid")
        self.assertIn("isnet-general-use", MODEL_KEYS)

    def test_unknown_model_lookup(self):
        with self.assertRaises(KeyError):
            get_spec("does-not-exist")

    def test_service_reports_missing_models(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(model_dir=Path(tmp), default_model="ben2")
            service = ModelService(settings)
            models = {m["key"]: m for m in service.list_models()}
            self.assertEqual(models["ben2"]["state"], "not_downloaded")
            self.assertFalse(models["ben2"]["downloaded"])
            with self.assertRaises(ModelNotDownloadedError):
                service.select_default("ben2")
            with self.assertRaises(ModelNotDownloadedError):
                service.get_backend("ben2")


class ImageSafetyTests(unittest.TestCase):
    def test_load_image_rejects_oversized(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "big.png"
            Image.new("RGB", (500, 500), (10, 20, 30)).save(path)
            settings = Settings(max_image_pixels=100_000)
            with self.assertRaises(ImageTooLargeError):
                load_image(path, settings)

    def test_load_image_rejects_invalid(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "broken.png"
            path.write_bytes(b"not an image")
            with self.assertRaises(ImageDecodeError):
                load_image(path, Settings())

    def test_load_image_applies_exif_transpose(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rot.jpg"
            image = Image.new("RGB", (40, 20), (200, 100, 50))
            exif = image.getexif()
            exif[274] = 6  # rotate 90 CW on display
            image.save(path, exif=exif)
            loaded = load_image(path, Settings())
            self.assertEqual(loaded.size, (20, 40))


class DownloadManagerTests(unittest.TestCase):
    def test_download_and_checksum(self):
        payload = b"backless model payload" * 2048
        with tempfile.TemporaryDirectory() as served:
            served_path = Path(served)
            (served_path / "weights.bin").write_bytes(payload)

            class Handler(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=served, **kwargs)

                def log_message(self, *args, **kwargs):
                    pass

            with socketserver.TCPServer(("127.0.0.1", 0), Handler) as httpd:
                port = httpd.server_address[1]
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    with tempfile.TemporaryDirectory() as model_dir:
                        spec = ModelSpec(
                            key="unit-download",
                            title="Unit",
                            subtitle="",
                            description="",
                            family="test",
                            license="MIT",
                            license_note="",
                            commercial_use="yes",
                            source_url=f"http://127.0.0.1:{port}/weights.bin",
                            homepage_url="",
                            filename="weights.bin",
                            url=f"http://127.0.0.1:{port}/weights.bin",
                            sha256=hashlib.sha256(payload).hexdigest(),
                            size_bytes=len(payload),
                        )
                        settings = Settings(model_dir=Path(model_dir))
                        manager = DownloadManager(settings)
                        self.assertEqual(manager.status(spec)["download_state"], "not_downloaded")
                        manager.start(spec)
                        deadline = time.time() + 10
                        while time.time() < deadline:
                            status = manager.status(spec)
                            if status["download_state"] in ("downloaded", "error"):
                                break
                            time.sleep(0.05)
                        self.assertEqual(status["download_state"], "downloaded", status)
                        self.assertEqual((Path(model_dir) / "weights.bin").read_bytes(), payload)
                        self.assertTrue(manager.is_downloaded(spec))
                finally:
                    httpd.shutdown()

    def test_bad_checksum_reports_error(self):
        payload = b"x" * 4096
        with tempfile.TemporaryDirectory() as served:
            (Path(served) / "bad.bin").write_bytes(payload)

            class Handler(http.server.SimpleHTTPRequestHandler):
                def __init__(self, *args, **kwargs):
                    super().__init__(*args, directory=served, **kwargs)

                def log_message(self, *args, **kwargs):
                    pass

            with socketserver.TCPServer(("127.0.0.1", 0), Handler) as httpd:
                port = httpd.server_address[1]
                thread = threading.Thread(target=httpd.serve_forever, daemon=True)
                thread.start()
                try:
                    with tempfile.TemporaryDirectory() as model_dir:
                        spec = ModelSpec(
                            key="unit-bad-download",
                            title="Unit",
                            subtitle="",
                            description="",
                            family="test",
                            license="MIT",
                            license_note="",
                            commercial_use="yes",
                            source_url=f"http://127.0.0.1:{port}/bad.bin",
                            homepage_url="",
                            filename="bad.bin",
                            url=f"http://127.0.0.1:{port}/bad.bin",
                            sha256="0" * 64,
                            size_bytes=len(payload),
                        )
                        manager = DownloadManager(Settings(model_dir=Path(model_dir)))
                        manager.start(spec)
                        deadline = time.time() + 30
                        while time.time() < deadline:
                            status = manager.status(spec)
                            if status["download_state"] in ("downloaded", "error"):
                                break
                            time.sleep(0.2)
                        self.assertEqual(status["download_state"], "error")
                        self.assertIn("checksum", status["download_error"] or "")
                finally:
                    httpd.shutdown()


class PipelineTests(unittest.TestCase):
    def test_output_preserves_size_and_rgba(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(model_dir=Path(tmp), max_cached_models=1)
            service = FakeService(settings)
            image = Image.open(
                Path(__file__).resolve().parent.parent / "benchmark/images/portrait_avatar.jpg"
            ).convert("RGB")
            result = remove_background(
                image,
                "ben2",
                service=service,
                settings=settings,
                options=PipelineOptions(
                    edge_refine="off", decontaminate="off", high_res="off", matting=False
                ),
            )
            self.assertEqual(result.mode, "RGBA")
            self.assertEqual(result.size, image.size)
            alpha = np.asarray(result.getchannel("A"))
            self.assertGreater(int(alpha.max()), 200)
            self.assertEqual(int(alpha.min()), 0)

    def test_existing_transparency_is_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(model_dir=Path(tmp), max_image_pixels=100_000_000)
            service = FakeService(settings, np.ones((64, 64), dtype=np.float32))
            rgba = np.zeros((64, 64, 4), dtype=np.uint8)
            rgba[..., :3] = 120
            rgba[..., 3] = 128  # half transparent everywhere
            image = Image.fromarray(rgba, "RGBA")
            result = remove_background(
                image,
                "ben2",
                service=service,
                settings=settings,
                options=PipelineOptions(
                    edge_refine="off", decontaminate="off", high_res="off", matting=False
                ),
            )
            alpha = np.asarray(result.getchannel("A"), dtype=np.float32) / 255.0
            self.assertTrue(np.allclose(alpha, 128 / 255.0, atol=0.01))

    def test_guided_refine_improves_edge(self):
        rgb, gt = _gradient_ground_truth(256)
        small = Image.fromarray((gt * 255).astype(np.uint8)).resize(
            (64, 64), Image.Resampling.LANCZOS
        )
        low = (
            np.asarray(small.resize((256, 256), Image.Resampling.LANCZOS), dtype=np.float32)
            / 255.0
        )
        refined = guided_refine_alpha(rgb, low, radius=2)
        band = (gt > 0.05) & (gt < 0.95)
        before = float(np.abs(low - gt)[band].mean())
        after = float(np.abs(refined - gt)[band].mean())
        self.assertLessEqual(after, before)

    def test_decontaminate_recovers_foreground_colour(self):
        rgb, gt = _gradient_ground_truth(128)
        fg = np.zeros((128, 128, 3), dtype=np.uint8)
        fg[..., 0], fg[..., 1], fg[..., 2] = 200, 80, 60
        out = decontaminate_rgb_ml(rgb, gt)
        band = (gt > 0.1) & (gt < 0.9)
        before = float(np.abs(rgb.astype(np.float32) - fg.astype(np.float32))[band].mean())
        after = float(np.abs(out.astype(np.float32) - fg.astype(np.float32))[band].mean())
        self.assertLess(after, before)

    def test_tiled_inference_runs_and_keeps_shape(self):
        with tempfile.TemporaryDirectory() as tmp:
            settings = Settings(model_dir=Path(tmp), high_res_tile_size=512, high_res_overlap=64)
            service = FakeService(settings)
            image = Image.new("RGB", (1200, 900), (90, 140, 90))
            result = remove_background(
                image,
                "ben2",
                service=service,
                settings=settings,
                options=PipelineOptions(
                    edge_refine="off",
                    decontaminate="off",
                    high_res="on",
                    high_res_tile_size=512,
                    high_res_overlap=64,
                    high_res_max_tiles=16,
                    matting=False,
                ),
            )
            self.assertEqual(result.size, (1200, 900))
            self.assertEqual(result.mode, "RGBA")


if __name__ == "__main__":
    unittest.main()
