# Rembg Studio

An interactive web application for high-quality background removal with multiple selectable models. Rembg Studio replaces the legacy `rembg` / `isnet-general-use`-only stack with a modular engine that supports ONNX and PyTorch backends, automatic GPU acceleration, per-image model selection, and batch processing.

- Multiple models selectable and downloadable from the browser (`BEN2`, `BiRefNet General`, `BRIA RMBG 2.0`, `BiRefNet HR` / `HR-Matting`, and legacy `IS-Net`).
- Per-image model selection and processing options.
- Background model loading, session caching, and automatic eviction of old models to control memory usage.
- Automatic GPU execution when `onnxruntime-gpu` is available, with seamless fallback to CPU.
- RGBA output that preserves the original image dimensions and aspect ratio.
- Safe handling of large images with clear error messages.
- Batch "remove background" and "keep original" workflows with resumable progress.

The default model is `ben2` (selection rationale and benchmark comparisons are available in [`benchmark/results/report.md`](benchmark/results/report.md)).

## Table of Contents

- [Requirements](#requirements)
- [Installation](#installation)
  - [Using uv (recommended)](#using-uv-recommended)
  - [Using pip and a virtual environment](#using-pip-and-a-virtual-environment)
  - [Optional: high-resolution PyTorch models](#optional-high-resolution-pytorch-models)
  - [GPU acceleration](#gpu-acceleration)
- [Quick Start](#quick-start)
- [Usage](#usage)
  - [Working with models in the browser](#working-with-models-in-the-browser)
  - [Image workflow](#image-workflow)
- [Models and Licenses](#models-and-licenses)
- [Configuration](#configuration)
- [Advanced Processing](#advanced-processing)
- [API Reference](#api-reference)
- [Benchmarking](#benchmarking)
- [Testing](#testing)
- [Production Deployment](#production-deployment)
- [Project Structure](#project-structure)
- [Troubleshooting](#troubleshooting)
- [License](#license)

## Requirements

- **Python 3.12+**
- **Operating system:** Linux, macOS, or Windows
- **Memory:** at least 4 GB RAM recommended (more for the larger models)
- **Disk space:** ~1 GB for the default model; additional space for each optional model
- **GPU (optional):** NVIDIA GPU with a CUDA/cuDNN-compatible driver for `onnxruntime-gpu` or PyTorch CUDA

Core dependencies: Flask, ONNX Runtime, Pillow, NumPy, SciPy, PyMatting, and ONNX.

## Installation

### Using uv (recommended)

[uv](https://docs.astral.sh/uv/) manages the virtual environment and lockfile automatically:

```bash
git clone <your-repository-url>
cd rembg
uv sync
```

Activate the environment if you prefer to run commands without the `uv run` prefix:

```bash
source .venv/bin/activate
```

Alternatively, install into an existing virtual environment:

```bash
uv venv
uv pip install -e .
```

### Using pip and a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate        # Linux/macOS
# .venv\Scripts\activate         # Windows
pip install --upgrade pip
pip install -e .
```

### Optional: high-resolution PyTorch models

`BiRefNet HR` and `BiRefNet HR-Matting` require PyTorch and the extra `hr` dependency group:

```bash
uv pip install -e ".[hr]"
# or, with pip:
pip install -e ".[hr]"
```

On CPU-only machines, install the CPU wheels of PyTorch first:

```bash
uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
uv pip install -e ".[hr]"
```

> If you previously used the original `rembg` application, an existing `isnet-general-use` model in `~/.rembg/models` is detected automatically and does not need to be downloaded again.

### GPU acceleration

The application automatically selects `CUDAExecutionProvider` when available and falls back to CPU on failure. To enable GPU execution, replace `onnxruntime` with the GPU package matching your CUDA/cuDNN version. CUDA libraries can be installed from pip wheels (this combination is tested with the project):

```bash
uv pip uninstall onnxruntime
uv pip install onnxruntime-gpu==1.22.0 \
  nvidia-cuda-runtime-cu12 nvidia-cublas-cu12 nvidia-cudnn-cu12 \
  nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-cuda-nvrtc-cu12 nvidia-nvjitlink-cu12
```

Newer `onnxruntime-gpu` releases (for example, 1.32) require CUDA 13. In that case, install the CUDA 13 packages instead (`nvidia-cuda-runtime nvidia-cublas nvidia-cudnn-cu13 nvidia-cufft nvidia-cuda-nvrtc nvidia-nvjitlink nvidia-curand`).

The application preloads NVIDIA libraries with `onnxruntime.preload_dlls()` before creating a CUDA session, so manual `LD_LIBRARY_PATH` configuration is not required.

Verify that ONNX Runtime sees the GPU:

```bash
.venv/bin/python -c "import onnxruntime as ort; print(ort.get_available_providers())"
```

The output must include `CUDAExecutionProvider`. If it only lists `CPUExecutionProvider`, install an `onnxruntime-gpu` build compatible with your CUDA/cuDNN version.

> **Important note about BEN2 and CUDA:** The BEN2 ONNX file uses FP16 inside the graph, which can produce `NaN` outputs on some GPUs under CUDA (it works correctly on CPU). On the first GPU run of BEN2, the application derives an FP32 copy at `~/.backless/models/BEN2_Base.fp32.onnx` and uses it from then on. This requires no extra download and happens only once. CPU execution continues to use the original file.

HR models automatically use the GPU when a CUDA-enabled PyTorch build is installed, and CPU otherwise. Set `BACKLESS_DEVICE=cpu` to force CPU execution.

#### Selecting a GPU on multi-GPU systems

First list the available GPUs and their indices:

```bash
nvidia-smi -L
nvidia-smi --query-gpu=index,name,memory.total,compute_cap --format=csv,noheader
```

Prefer the card with more VRAM and a higher compute capability (for example, an RTX 4070 with 12 GB over a GTX 1650 with 4 GB). Then set the GPU index (the `index` column, starting at `0`):

```bash
# Run on the second GPU
BACKLESS_GPU_ID=1 .venv/bin/python main.py

# Or via shell environment variables
export BACKLESS_GPU_ID=1
export BACKLESS_DEVICE=auto   # both "auto" and "cuda" use the selected device
.venv/bin/python main.py
```

- For ONNX models, `BACKLESS_GPU_ID` is passed as `device_id` to `CUDAExecutionProvider`.
- For HR (PyTorch) models, `torch.cuda.set_device(BACKLESS_GPU_ID)` is used.
- An invalid GPU index or a missing `onnxruntime-gpu` package produces a warning and automatically falls back to CPU.
- If you use `CUDA_VISIBLE_DEVICES`, that variable remaps indices (for example, `CUDA_VISIBLE_DEVICES=1` exposes physical GPU 1 as index 0). In that case set `BACKLESS_GPU_ID=0` and do not set both variables inconsistently.

## Quick Start

```bash
.venv/bin/python main.py
```

Open `http://127.0.0.1:8000` in your browser. The browser opens automatically unless `--no-browser` is passed. Place images you want to process in the `media/` directory; the application scans them recursively.

Options:

```bash
.venv/bin/python main.py --port 8100 --no-browser --model ben2
```

| Flag | Default | Description |
|---|---|---|
| `--host` | `127.0.0.1` | Interface to bind |
| `--port` | `8000` | Port to listen on |
| `--no-browser` | off | Do not open the browser automatically |
| `--model` | `ben2` | Default model key (overrides `BACKLESS_MODEL`) |

You can also launch the application with `python app.py` or `python main.py`.

## Usage

### Working with models in the browser

- The **model status pill** in the top bar shows the state of the default model. Click it to open the **"Background Removal Models"** dialog.
- The dialog lists every model with its size, license, description, download/load status, and a **Download** button. Download progress is shown live.
- Downloaded models can be set as the default using **"Set as default"**.
- Each image has an **"Image model"** selector so different images can use different models. The selected model is sent in the `/api/process` request and stored with the image state.
- If the default model is not downloaded yet (or `--model` selects a model that is not downloaded), its download starts in the background and is shown in the status bar.
- **Models are never downloaded in bulk.** Only the default model (when missing) and models for which the user clicks the Download button are fetched. Opening the model list or calling `/api/models` never starts a download.

### Image workflow

- Put source images in `media/` (subdirectories are preserved).
- For each image, choose **Remove background** or **Keep original**; skipped images are copied unchanged to `export/`.
- Processed images are written to `export/` with the same relative path as the source.
- Use **Bulk** actions to process or copy multiple images in one job, with live progress and cancellation support.
- Progress is persisted in `.rembg_state.json`; restarting the application does not re-ask about already-reviewed images.
- If a source file changes, its state is reset on **Rescan folder**.
- **Change decision** clears an image's state and removes its previous output so it can be processed again.
- One image is processed at a time; the loaded model stays cached between requests.

## Models and Licenses

| Key | Model | Approx. size | License | Commercial use |
|---|---|---|---|---|
| `ben2` | BEN2 (Background Erase Network, Base) | 213 MB | MIT | Yes |
| `birefnet-general` | BiRefNet General | 928 MB | MIT | Yes |
| `bria-rmbg` | BRIA RMBG 2.0 | 977 MB | BRIA RMBG 2.0 (CC BY-NC 4.0) | **No** — requires a commercial license from BRIA |
| `birefnet-hr` | BiRefNet HR | 424 MB + PyTorch | MIT | Yes |
| `birefnet-hr-matting` | BiRefNet HR-Matting | 424 MB + PyTorch | MIT | Yes |
| `isnet-general-use` | IS-Net General (legacy) | 171 MB | Apache-2.0 | Yes |

License notes:

- `BRIA RMBG 2.0` is released under the non-commercial `CC BY-NC 4.0` license according to its official model card. Commercial deployment requires a separate license from BRIA.
- `BEN2` (Base) and `BiRefNet` weights are MIT-licensed. BEN2's commercial service offering is separate; the public weights are MIT.
- Always re-check the license text of the specific model version before commercial deployment.

Models are cached under `~/.backless/models` (configurable with `BACKLESS_MODEL_DIR`) and verified with checksums (SHA-256/MD5). For HuggingFace URLs, the `hf-mirror.com` mirror is also tried automatically on network errors.

## Configuration

All settings are overridable through environment variables. A `.env` file is **not** loaded automatically; set variables in your shell, service manager, or IDE.

| Variable | Default | Description |
|---|---|---|
| `BACKLESS_MODEL` | `ben2` | Default model key |
| `BACKLESS_MODEL_DIR` | `~/.backless/models` | Model cache directory |
| `BACKLESS_DEVICE` | `auto` | `auto`, `cpu`, or `cuda` |
| `BACKLESS_GPU_ID` | `0` | Physical GPU index (matching `nvidia-smi -L`), e.g. `1` for the second GPU |
| `BACKLESS_MAX_CACHED_MODELS` | `1` | Maximum number of simultaneously loaded models (large models can use several GB of RAM) |
| `BACKLESS_MAX_PIXELS` | `100000000` | Maximum image dimensions in pixels (100 MP); larger images are rejected with HTTP 413 |
| `BACKLESS_THREADS` | `0` | ONNX Runtime thread count (`0` = runtime default) |
| `BACKLESS_CPU_MEM_ARENA` | `false` | Disabling the CPU memory arena roughly halves peak memory at a small speed cost |
| `BACKLESS_EDGE_REFINE` | `auto` | `off`, `auto`, or `on` — guided-filter edge refinement at full resolution |
| `BACKLESS_DECONTAMINATE` | `auto` | `off`, `auto`, or `on` — remove old background color from semi-transparent pixels (PyMatting ML) |
| `BACKLESS_MATTING` | `false` | Alpha matting with `pymatting` (slow; did not show a benefit by default in tests) |
| `BACKLESS_HIGH_RES` | `off` | `off`, `auto`, or `on` — tiled inference for large images |
| `BACKLESS_HIGH_RES_MIN_PIXELS` | `3000000` | Threshold for `high_res=auto` |
| `BACKLESS_TILE_SIZE` | `1024` | Tile size |
| `BACKLESS_TILE_OVERLAP` | `128` | Tile overlap |
| `BACKLESS_MAX_TILES` | `16` | Maximum tile count to bound time and memory |
| `BACKLESS_HR_INPUT_SIZE` | `1024` | Input resolution for HR models; set to `2048` for maximum quality (much slower and more memory-intensive) |

## Advanced Processing

The following stages are implemented and evaluated on synthetic images with ground-truth alpha and real images (details in the benchmark report):

- **Guided-filter edge refinement** (`edge_refine`): runs only when the image is larger than the model input resolution (full resolution); aligns mask edges with the source image edges.
- **Decontamination** (`decontaminate`): uses `pymatting.estimate_foreground_ml` to recover foreground color in semi-transparent pixels so old background halos/fringes do not show against new backgrounds. In `auto` mode it runs only when semi-transparent pixels exist.
- **Tiled inference** (`high_res`): for images above the threshold, runs the model on overlapping full-resolution tiles and blends them with a global mask. Off by default because it can multiply CPU time severalfold.
- **Alpha matting with PyMatting** (`matting`): optional and off by default; on a synthetic test with thin strands it increased edge error and took about 10 seconds for 1024×1024.
- **Transparency and edge preservation**: original image alpha is multiplied into the output alpha, original resolution/aspect ratio is preserved, and RGB values of fully opaque pixels remain untouched.

## API Reference

The legacy API is preserved for compatibility.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Web UI |
| `GET` | `/api/state` | Current image list, statuses, and counts |
| `GET` | `/api/status` | Processing status, active model, and model list |
| `GET` | `/api/models` | Model list with download/load state, device, and settings |
| `POST` | `/api/models/download` | Start a background download: `{"model": "birefnet-general"}` |
| `POST` | `/api/models/select` | Select default model (must be downloaded): `{"model": "ben2"}` |
| `POST` | `/api/rescan` | Rescan `media/` and reset changed files |
| `POST` | `/api/process` | Process one image |
| `POST` | `/api/skip` | Keep an image unchanged |
| `POST` | `/api/reset` | Reset an image decision and remove its output |
| `POST` | `/api/bulk/start` | Start a batch job |
| `GET` | `/api/bulk/status` | Batch job progress |
| `POST` | `/api/bulk/cancel` | Cancel the running batch job |
| `POST` | `/api/model/retry` | Retry loading a failed model |

### Processing a single image

`POST /api/process` accepts `path`, an optional `model`, and optional `options`:

```json
{
  "path": "products/photo.jpg",
  "model": "ben2",
  "options": {
    "edge_refine": "auto",
    "decontaminate": "auto",
    "high_res": "off"
  }
}
```

Typical responses:

- `404` if the image path is missing
- `409` with `code: "model_not_downloaded"` if the selected model is not downloaded
- `413` if the image exceeds `BACKLESS_MAX_PIXELS`

### Selecting a default model

```bash
curl -X POST http://127.0.0.1:8000/api/models/select \
  -H "Content-Type: application/json" \
  -d '{"model": "birefnet-general"}'
```

## Benchmarking

```bash
# Compare the main models on real and synthetic images (each model in a separate process)
.venv/bin/python benchmark/run_benchmark.py --mode models

# Include HR models (requires the hr extra; runs on a subset of images)
.venv/bin/python benchmark/run_benchmark.py --mode models --include-hr

# Evaluate advanced processing with a specific model
.venv/bin/python benchmark/run_benchmark.py --mode advanced --advanced-model ben2
```

Outputs are written to `benchmark/results/`: `results.json`, `report.md`, and comparison sheets under `sheets/`. Synthetic images with ground-truth alpha can be regenerated with `benchmark/synthetic/generate.py`.

## Testing

Run the fast unit and API tests (no model downloads required):

```bash
.venv/bin/python -m unittest tests.test_core -v
.venv/bin/python -m unittest tests.test_api -v
```

Or run the full test suite:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## Production Deployment

Rembg Studio is designed as a single-process, local-first application. Keep these constraints in mind when deploying it behind a reverse proxy or on a server:

- **Run exactly one application process.** Model cache, bulk-job state, and processing locks live in memory, and state is persisted to `.rembg_state.json`. Multiple worker processes would duplicate model memory and conflict on state and output files.
- **Use the built-in server only for local or trusted-network use.** For a production server, expose the app through a reverse proxy (Nginx, Caddy, Traefik) and keep the upstream bound to `127.0.0.1` or a private network:

  ```bash
  .venv/bin/python main.py --host 127.0.0.1 --port 8000 --no-browser
  ```

  The built-in Flask server is threaded and suitable for small teams, but it is not hardened for direct public exposure.
- **Persist data volumes.** Back up and mount these paths when running in a container or ephemeral environment:
  - `media/` — source images
  - `export/` — generated outputs
  - `.rembg_state.json` — review/bulk state
  - `~/.backless/models/` (or `BACKLESS_MODEL_DIR`) — downloaded models
- **Pre-download models at startup.** To avoid a large first-request delay, select and download the models you need before serving traffic (for example via `POST /api/models/download` and waiting for status), and consider setting `BACKLESS_MODEL` in the service environment.
- **Limit memory.** Keep `BACKLESS_MAX_CACHED_MODELS=1` unless the host has ample RAM/VRAM. Set `BACKLESS_MAX_PIXELS` to a value appropriate for your workload to reject oversized uploads early.
- **Security.** The app has no built-in authentication and serves files from `media/` and `export/`. Put it behind an authenticated reverse proxy or VPN before exposing it, and restrict access to trusted users.
- **Process manager.** Use systemd or a container supervisor with a restart policy. Ensure the working directory is the project root so relative paths (`media/`, `export/`, `.rembg_state.json`) resolve correctly.

Example systemd unit:

```ini
[Unit]
Description=Rembg Studio
After=network.target

[Service]
WorkingDirectory=/opt/rembg
Environment=BACKLESS_DEVICE=auto
Environment=BACKLESS_MODEL=ben2
ExecStart=/opt/rembg/.venv/bin/python /opt/rembg/main.py --host 127.0.0.1 --port 8000 --no-browser
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

## Project Structure

```text
.
├── app.py                  # Flask app, routes, state, bulk jobs, CLI entrypoint
├── main.py                 # Launcher for the Flask app
├── backless/               # Background-removal engine
│   ├── config.py           # Environment-driven settings
│   ├── downloads.py        # Model download manager with checksums and mirror fallback
│   ├── errors.py           # Domain errors
│   ├── onnx_convert.py     # FP16 → FP32 conversion for CUDA safety
│   ├── pipeline.py         # Inference and post-processing pipeline
│   ├── registry.py         # Model catalogue (URLs, licenses, sizes, metadata)
│   └── runtime.py          # Model loading, caching, device selection
├── templates/index.html    # Web UI
├── static/                 # CSS, JS, favicon
├── media/                  # Source images (ignored by git)
├── export/                 # Generated outputs (ignored by git)
├── benchmark/              # Reproducible quality/performance benchmark
├── tests/                  # Unit and API tests
├── pyproject.toml          # Dependencies and optional extras
├── uv.lock                 # uv lockfile
└── LICENSE                 # MIT license
```

## Troubleshooting

### The GPU is not detected

- Confirm `onnxruntime-gpu` is installed instead of `onnxruntime`:

  ```bash
  .venv/bin/python -c "import onnxruntime as ort; print(ort.get_available_providers())"
  ```

- Make sure the installed CUDA/cuDNN wheels match the `onnxruntime-gpu` release.
- Check `nvidia-smi` for driver availability and GPU index.
- Set `BACKLESS_DEVICE=cpu` to verify the app itself works independently of GPU setup.

### BEN2 produces blank or NaN output on GPU

The app should automatically create and use the FP32-derived model on the first GPU run. Verify that `~/.backless/models/BEN2_Base.fp32.onnx` exists and is writable; delete it to force regeneration if it was corrupted, and check that the model directory has enough free disk space.

### Model download fails behind a network proxy

HuggingFace downloads automatically retry via `hf-mirror.com`. If your network blocks both, download the model file manually and place it at the expected path under `~/.backless/models/` (or `BACKLESS_MODEL_DIR`), then restart the app. Checksums are verified against the registry in `backless/registry.py`.

### Out-of-memory errors

- Keep `BACKLESS_MAX_CACHED_MODELS=1`.
- On CPU, `BACKLESS_CPU_MEM_ARENA=false` (the default) reduces peak memory.
- Lower `BACKLESS_HR_INPUT_SIZE` and avoid `BACKLESS_HIGH_RES=on` for very large images.
- Lower `BACKLESS_MAX_PIXELS` to cap accepted image sizes.

### Images larger than expected are rejected

Requests exceeding `BACKLESS_MAX_PIXELS` (default 100 MP) return HTTP 413 by design. Increase the value if your server has enough memory, or resize images before adding them to `media/`.

### HR models are unavailable

Install the optional PyTorch dependencies:

```bash
uv pip install -e ".[hr]"
```

The model dialog reports the missing extra when `requires_extra` is not installed.

## License

This project is licensed under the MIT License. See [`LICENSE`](LICENSE) for details. Model weights have their own licenses; see [Models and Licenses](#models-and-licenses).
