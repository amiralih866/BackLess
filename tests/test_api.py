"""API-level tests that do not require model inference."""

from __future__ import annotations

import importlib
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image


class ApiTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.old_env = os.environ.get("BACKLESS_MODEL_DIR")
        os.environ["BACKLESS_MODEL_DIR"] = str(self.tmp / "models")
        import backless.config as config

        config.reset_settings_cache()
        # Reload app so it picks up the temporary model directory.
        import app as app_module

        self.app_module = importlib.reload(app_module)
        self.app_module.MEDIA_DIR = self.tmp / "media"
        self.app_module.EXPORT_DIR = self.tmp / "export"
        self.app_module.STATE_FILE = self.tmp / "state.json"
        self.app_module.STATE = {}
        self.app_module.SOURCES = []
        self.app_module.SOURCE_KEYS = set()
        self.app_module.MODEL = self.app_module.ModelService(self.app_module.SETTINGS)
        self.app_module.bootstrap()
        self.client = self.app_module.app.test_client()

    def tearDown(self):
        if self.old_env is None:
            os.environ.pop("BACKLESS_MODEL_DIR", None)
        else:
            os.environ["BACKLESS_MODEL_DIR"] = self.old_env
        import backless.config as config

        config.reset_settings_cache()
        self._tmp.cleanup()

    def test_models_endpoint_lists_all_models(self):
        response = self.client.get("/api/models")
        self.assertEqual(response.status_code, 200)
        payload = response.get_json()
        keys = [m["key"] for m in payload["models"]]
        for key in ("ben2", "birefnet-general", "bria-rmbg", "birefnet-hr", "birefnet-hr-matting"):
            self.assertIn(key, keys)
        ben2 = next(m for m in payload["models"] if m["key"] == "ben2")
        self.assertEqual(ben2["state"], "not_downloaded")
        self.assertFalse(ben2["downloaded"])
        # Listing models must not trigger any downloads.
        self.assertEqual(list((self.tmp / "models").iterdir()), [])

    def test_unknown_model_actions_return_404(self):
        response = self.client.post("/api/models/download", json={"model": "nope"})
        self.assertEqual(response.status_code, 404)
        response = self.client.post("/api/models/select", json={"model": "nope"})
        self.assertEqual(response.status_code, 404)

    def test_select_missing_model_returns_409(self):
        response = self.client.post("/api/models/select", json={"model": "ben2"})
        self.assertEqual(response.status_code, 409)
        payload = response.get_json()
        self.assertIn("error", payload)

    def test_process_unknown_path_returns_404(self):
        response = self.client.post(
            "/api/process", json={"path": "missing.jpg", "model": "ben2"}
        )
        self.assertEqual(response.status_code, 404)

    def test_index_renders_model_manager_markup(self):
        self.app_module.MODEL.start_default = lambda: None
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertIn('id="modelModal"', html)
        self.assertIn('id="imageModelSelect"', html)
        self.assertIn('id="modelList"', html)
        self.assertIn('id="tabBulk"', html)
        self.assertIn('id="bulkGrid"', html)
        self.assertIn('id="bulkRunPanel"', html)

    def _write_samples(self, count=2):
        media = self.tmp / "media"
        media.mkdir(parents=True, exist_ok=True)
        paths = []
        for index in range(count):
            name = f"sample-{index}.png"
            Image.new("RGBA", (8, 8), (index * 20, 100, 200, 255)).save(
                media / name
            )
            paths.append(name)
        response = self.client.post("/api/rescan")
        self.assertEqual(response.status_code, 200)
        return paths

    def _wait_for_bulk(self, timeout=5.0):
        deadline = time.time() + timeout
        job = None
        while time.time() < deadline:
            response = self.client.get("/api/bulk/status")
            self.assertEqual(response.status_code, 200)
            job = response.get_json()["job"]
            if job["state"] != "running":
                return job
            time.sleep(0.02)
        self.fail(f"Bulk job did not finish: {job}")

    def test_bulk_start_validates_selection(self):
        response = self.client.post("/api/bulk/start", json={"items": []})
        self.assertEqual(response.status_code, 400)
        response = self.client.post(
            "/api/bulk/start",
            json={"items": [{"path": "missing.png", "action": "copy"}]},
        )
        self.assertEqual(response.status_code, 404)
        paths = self._write_samples(1)
        response = self.client.post(
            "/api/bulk/start",
            json={
                "items": [
                    {"path": paths[0], "action": "copy"},
                    {"path": paths[0], "action": "copy"},
                ]
            },
        )
        self.assertEqual(response.status_code, 400)

    def test_bulk_copy_queue_writes_exports_without_touching_models(self):
        paths = self._write_samples(2)
        unload_calls = []

        with mock.patch.object(
            self.app_module.MODEL,
            "unload_all",
            side_effect=lambda: unload_calls.append(True),
        ):
            response = self.client.post(
                "/api/bulk/start",
                json={
                    "items": [
                        {"path": paths[0], "action": "copy"},
                        {"path": paths[1], "action": "copy"},
                    ]
                },
            )
            self.assertEqual(response.status_code, 200)
            start_job = response.get_json()["job"]
            self.assertIn(start_job["state"], ("running", "done"))
            job = self._wait_for_bulk()

        self.assertEqual(job["state"], "done")
        self.assertEqual(job["total"], 2)
        self.assertEqual(job["done"], 2)
        self.assertEqual(job["succeeded"], 2)
        self.assertEqual(job["failed"], 0)
        self.assertIsNone(job["model_loaded"])
        self.assertIsNotNone(job["last_result"])
        self.assertEqual(job["last_result"]["action"], "copy")
        self.assertEqual(unload_calls, [])
        for name in paths:
            self.assertTrue((self.tmp / "export" / name).is_file())
        state = self.client.post("/api/rescan").get_json()
        statuses = {item["path"]: item["status"] for item in state["items"]}
        self.assertEqual(statuses, {paths[0]: "kept", paths[1]: "kept"})

    def test_bulk_remove_rejects_model_not_downloaded(self):
        paths = self._write_samples(1)
        response = self.client.post(
            "/api/bulk/start",
            json={
                "items": [
                    {"path": paths[0], "action": "remove", "model": "ben2"}
                ]
            },
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(response.get_json()["code"], "model_not_downloaded")

    def test_bulk_remove_keeps_model_hot_for_batch_and_unloads_once(self):
        paths = self._write_samples(2)
        loaded = []
        unloaded = []

        def fake_remove(rel, model_key, options):
            return {
                "path": rel,
                "name": Path(rel).name,
                "dir": "",
                "status": "removed",
                "output": rel,
                "out_url": f"/export/{rel}",
                "model": model_key,
                "model_title": "BEN2",
            }

        model_info = {
            "key": "ben2",
            "title": "BEN2",
            "state": "downloaded",
            "backend_available": True,
            "downloaded": True,
        }
        with mock.patch.object(
            self.app_module.MODEL, "model_info", return_value=model_info
        ), mock.patch.object(
            self.app_module.MODEL,
            "get_backend",
            side_effect=lambda key: loaded.append(key) or object(),
        ), mock.patch.object(
            self.app_module.MODEL,
            "unload",
            side_effect=lambda key: unloaded.append(key),
        ), mock.patch.object(
            self.app_module.MODEL,
            "unload_all",
            side_effect=lambda: unloaded.append("all"),
        ), mock.patch.object(
            self.app_module, "_bulk_remove_one", side_effect=fake_remove
        ):
            response = self.client.post(
                "/api/bulk/start",
                json={
                    "items": [
                        {
                            "path": paths[0],
                            "action": "remove",
                            "model": "ben2",
                        },
                        {
                            "path": paths[1],
                            "action": "remove",
                            "model": "ben2",
                        },
                    ]
                },
            )
            self.assertEqual(response.status_code, 200)
            job = self._wait_for_bulk()

        self.assertEqual(job["state"], "done")
        self.assertEqual(job["succeeded"], 2)
        self.assertEqual(loaded, ["ben2"])
        self.assertEqual(unloaded, ["all"])
        self.assertIsNone(job["model_loaded"])
        self.assertEqual(job["last_result"]["model"], "ben2")


if __name__ == "__main__":
    unittest.main()
