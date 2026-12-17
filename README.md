# Rembg Studio (Backless)

صفحه‌ی تعاملی برای حذف پس‌زمینه‌ی تصاویر با چند مدل مختلف. معماری قبلی که فقط به `isnet-general-use` و کتابخانه‌ی `rembg` وابسته بود با یک موتور ماژولار جایگزین شده است:

- چند مدل قابل انتخاب و دانلود از داخل مرورگر (`BEN2`، `BiRefNet General`، `BRIA RMBG 2.0`، `BiRefNet HR` / `HR-Matting` و `IS-Net` برای مقایسه).
- انتخاب مدل برای هر تصویر به‌صورت جداگانه.
- بارگذاری مدل در پس‌زمینه، کش کردن مدل‌ها و تخلیه‌ی خودکار مدل‌های قدیمی برای کنترل حافظه.
- اجرای خودکار روی GPU در صورت وجود `onnxruntime-gpu` و بازگشت خودکار به CPU.
- خروجی RGBA با حفظ کامل ابعاد و نسبت تصویر اصلی.
- پردازش ایمن تصاویر بزرگ و خطاهای واضح.

پیش‌فرض پروژه مدل `ben2` است (دلایل انتخاب و نتایج مقایسه در [`benchmark/results/report.md`](benchmark/results/report.md) آمده است).

## نصب

با `uv` (وابستگی‌های اصلی: Flask، ONNX Runtime، Pillow، NumPy، SciPy و PyMatting):

```bash
uv sync
```

یا در محیط مجازی موجود:

```bash
uv pip install -e .
```

افزونه‌ی اختیاری برای مدل‌های `BiRefNet HR` و `BiRefNet HR-Matting` (نیازمند PyTorch):

```bash
uv pip install -e ".[hr]"
# روی CPU می‌توانید torch را از ایندکس CPU نصب کنید:
# uv pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
```

> اگر قبلاً از نسخه‌ی قدیمی استفاده می‌کردید، مدل `isnet-general-use` موجود در `~/.rembg/models` به‌صورت خودکار شناسایی می‌شود و نیازی به دانلود دوباره ندارد.

### GPU (اختیاری)

کد به‌صورت خودکار `CUDAExecutionProvider` را در صورت موجود بودن انتخاب می‌کند و هنگام خطا به CPU برمی‌گردد. برای فعال‌سازی GPU باید بسته‌ی `onnxruntime` را با نسخه‌ی GPU هماهنگ با CUDA/cuDNN سیستم جایگزین کنید. کتابخانه‌های CUDA را می‌توان از طریق چرخ‌های pip نصب کرد (در این پروژه با این ترکیب تست شده است):

```bash
uv pip uninstall onnxruntime
uv pip install onnxruntime-gpu==1.22.0 \
  nvidia-cuda-runtime-cu12 nvidia-cublas-cu12 nvidia-cudnn-cu12 \
  nvidia-cufft-cu12 nvidia-curand-cu12 nvidia-cuda-nvrtc-cu12 nvidia-nvjitlink-cu12
```

`onnxruntime-gpu` جدیدتر (مثلاً 1.32) به CUDA 13 نیاز دارد؛ در آن صورت نسخه‌های CUDA 13 را نصب کنید (`nvidia-cuda-runtime nvidia-cublas nvidia-cudnn-cu13 nvidia-cufft nvidia-cuda-nvrtc nvidia-nvjitlink nvidia-curand`). برنامه خودش کتابخانه‌های NVIDIA را پیش از ساخت نشست CUDA با `onnxruntime.preload_dlls()` بارگذاری می‌کند و نیازی به تنظیم دستی `LD_LIBRARY_PATH` نیست.

> نکته‌ی مهم درباره‌ی BEN2 و CUDA: فایل ONNX مدل BEN2 در داخل گراف از FP16 استفاده می‌کند و روی برخی کارت‌ها با CUDA مقدارهای NaN تولید می‌کند (روی CPU درست کار می‌کند). برنامه در اولین اجرای BEN2 روی GPU یک نسخه‌ی FP32 مشتق‌شده در `~/.backless/models/BEN2_Base.fp32.onnx` می‌سازد و از آن استفاده می‌کند؛ این کار دانلود اضافه ندارد و فقط یک‌بار انجام می‌شود. روی CPU همچنان از فایل اصلی استفاده می‌شود.

برای مدل‌های HR نیز در صورت نصب نسخه‌ی CUDA از PyTorch، به‌صورت خودکار از GPU استفاده می‌شود و در غیر این صورت CPU. با متغیر `BACKLESS_DEVICE=cpu` می‌توانید اجرا روی CPU را اجبار کنید.

### انتخاب کارت گرافیک در سیستم چندکارته

اگر دو یا چند کارت گرافیک دارید، ابتدا شماره‌ی کارت‌ها را ببینید:

```bash
nvidia-smi -L
nvidia-smi --query-gpu=index,name,memory.total,compute_cap --format=csv,noheader
```

کارتی که حافظه (VRAM) بیشتر و Compute Capability بالاتری دارد مناسب‌تر است (مثلاً RTX 4070 با ۱۲ گیگابایت نسبت به GTX 1650 با ۴ گیگابایت). سپس شماره‌ی آن کارت (ستون `index`، از ۰ شروع می‌شود) را تنظیم کنید:

```bash
# مثلاً اجرا روی کارت دوم
BACKLESS_GPU_ID=1 .venv/bin/python main.py

# یا در شل
export BACKLESS_GPU_ID=1
export BACKLESS_DEVICE=auto   # auto یا cuda هر دو دستگاه انتخاب‌شده را استفاده می‌کنند
.venv/bin/python main.py
```

- برای مدل‌های ONNX، `BACKLESS_GPU_ID` به‌صورت `device_id` به `CUDAExecutionProvider` داده می‌شود.
- برای مدل‌های HR (PyTorch)، از `torch.cuda.set_device(BACKLESS_GPU_ID)` استفاده می‌شود.
- اگر شماره‌ی کارت نامعتبر باشد یا `onnxruntime-gpu` نصب نباشد، برنامه هشدار می‌دهد و به‌صورت خودکار روی CPU ادامه می‌دهد.
- بررسی کنید که ONNX Runtime نسخه‌ی GPU را می‌بیند:
  ```bash
  .venv/bin/python -c "import onnxruntime as ort; print(ort.get_available_providers())"
  ```
  خروجی باید شامل `CUDAExecutionProvider` باشد. در غیر این صورت فقط `CPUExecutionProvider` را نشان می‌دهد و باید `onnxruntime-gpu` سازگار با CUDA/cuDNN نصب شود.
- اگر از `CUDA_VISIBLE_DEVICES` استفاده می‌کنید، آن متغیر ایندکس‌ها را بازنویسی می‌کند (مثلاً `CUDA_VISIBLE_DEVICES=1` کارت فیزیکی ۱ را به ایندکس ۰ تبدیل می‌کند). در آن حالت `BACKLESS_GPU_ID=0` بگذارید و هر دو متغیر را هم‌زمان ناهماهنگ تنظیم نکنید.

## اجرا

```bash
.venv/bin/python main.py
# یا:
.venv/bin/python app.py
```

سپس `http://127.0.0.1:8000` را باز کنید (مرورگر به‌صورت خودکار باز می‌شود). گزینه‌ها:

```bash
.venv/bin/python main.py --port 8100 --no-browser --model ben2
```

## کار با مدل‌ها در مرورگر

- **دکمه‌ی وضعیت مدل** در نوار بالا (pill) وضعیت مدل پیش‌فرض را نشان می‌دهد؛ با کلیک روی آن پنجره‌ی «مدل‌های حذف پس‌زمینه» باز می‌شود.
- در این پنجره همه‌ی مدل‌ها با حجم، مجوز، توضیح، وضعیت دانلود/بارگذاری و دکمه‌ی **دانلود** (آیکون دانلود) نمایش داده می‌شوند. پیشرفت دانلود به‌صورت زنده نشان داده می‌شود.
- مدل‌های دانلودشده را می‌توانید با دکمه‌ی «انتخاب به‌عنوان پیش‌فرض» به‌عنوان مدل پیش‌فرض تنظیم کنید.
- کنار دکمه‌های هر تصویر، منوی **«مدل این تصویر»** قرار دارد؛ برای هر تصویر می‌توانید مدل متفاوتی انتخاب کنید. مدل انتخابی در درخواست `/api/process` ارسال و در وضعیت همان تصویر ذخیره می‌شود.
- اگر مدل پیش‌فرض هنوز دانلود نشده باشد (یا با `--model` مدلی انتخاب شود که دانلود نشده)، دانلود آن در پس‌زمینه آغاز می‌شود و در نوار وضعیت نمایش داده می‌شود.
- **هیچ مدلی به‌صورت گروهی دانلود نمی‌شود**؛ فقط مدل پیش‌فرض در صورت نبود و مدل‌هایی که کاربر روی دکمه‌ی دانلود آن‌ها کلیک کند دریافت می‌شوند. باز کردن فهرست مدل‌ها یا فراخوانی `/api/models` هیچ دانلودی را شروع نمی‌کند.

## مدل‌ها و مجوزها

| کلید | مدل | حجم تقریبی | مجوز | استفاده‌ی تجاری |
|---|---|---|---|---|
| `ben2` | BEN2 (Background Erase Network, Base) | 213 MB | MIT | بله |
| `birefnet-general` | BiRefNet General | 928 MB | MIT | بله |
| `bria-rmbg` | BRIA RMBG 2.0 | 977 MB | BRIA RMBG 2.0 (CC BY-NC 4.0) | **خیر** — نیازمند مجوز BRIA |
| `birefnet-hr` | BiRefNet HR | 424 MB + PyTorch | MIT | بله |
| `birefnet-hr-matting` | BiRefNet HR-Matting | 424 MB + PyTorch | MIT | بله |
| `isnet-general-use` | IS-Net General (قدیمی) | 171 MB | Apache-2.0 | بله |

نکته‌های مجوز:
- `BRIA RMBG 2.0` طبق مدل‌کارت رسمی با مجوز غیرتجاری `CC BY-NC 4.0` منتشر شده است؛ برای استقرار تجاری باید مجوز جداگانه از BRIA بگیرید.
- مدل‌های `BEN2` (نسخه‌ی Base) و `BiRefNet` با مجوز MIT هستند. نسخه‌ی تجاری/سرویس BEN2 جداگانه است؛ لایسنس وزن‌های عمومی MIT است.
- همیشه قبل از استقرار تجاری، متن مجوز نسخه‌ی مشخص مدل را دوباره بررسی کنید.

مدل‌ها در `~/.backless/models` (قابل تغییر با `BACKLESS_MODEL_DIR`) ذخیره می‌شوند و با چک‌سام (SHA-256/MD5) بررسی می‌شوند. برای URLهای HuggingFace در صورت خطای شبکه، آینه‌ی `hf-mirror.com` نیز به‌صورت خودکار امتحان می‌شود.

## پیکربندی

همه‌ی تنظیمات با متغیرهای محیطی قابل تغییرند (فایل `.env` به‌طور خودکار خوانده نمی‌شود؛ در شل یا IDE تنظیم کنید):

| متغیر | پیش‌فرض | توضیح |
|---|---|---|
| `BACKLESS_MODEL` | `ben2` | مدل پیش‌فرض |
| `BACKLESS_MODEL_DIR` | `~/.backless/models` | مسیر کش مدل‌ها |
| `BACKLESS_DEVICE` | `auto` | `auto` / `cpu` / `cuda` |
| `BACKLESS_GPU_ID` | `0` | شماره‌ی کارت گرافیک فیزیکی (طبق `nvidia-smi -L`)؛ مثلاً `1` برای کارت دوم |
| `BACKLESS_MAX_CACHED_MODELS` | `1` | حداکثر مدل‌های بارگذاری‌شده هم‌زمان (مدل‌های سنگین چند گیگابایت RAM می‌گیرند) |
| `BACKLESS_MAX_PIXELS` | `100000000` | سقف ابعاد تصویر (۱۰۰ مگاپیکسل)؛ تصاویر بزرگ‌تر با خطای 413 رد می‌شوند |
| `BACKLESS_THREADS` | `0` | تعداد تردهای ONNX Runtime (۰ = پیش‌فرض) |
| `BACKLESS_CPU_MEM_ARENA` | `false` | خاموش بودن arena حافظه‌ی CPU را حدود نصف می‌کند و کمی کندتر است |
| `BACKLESS_EDGE_REFINE` | `auto` | `off` / `auto` / `on` — هموارسازی لبه با guided filter در وضوح اصلی |
| `BACKLESS_DECONTAMINATE` | `auto` | `off` / `auto` / `on` — حذف رنگ پس‌زمینه‌ی قبلی از پیکسل‌های نیمه‌شفاف (pymatting ML) |
| `BACKLESS_MATTING` | `false` | alpha matting با `pymatting` (کند؛ در تست‌ها به‌طور پیش‌فرض سود نشان نداد) |
| `BACKLESS_HIGH_RES` | `off` | `off` / `auto` / `on` — استنتاج کاشی‌کاشی (tiled) برای تصاویر بزرگ |
| `BACKLESS_HIGH_RES_MIN_PIXELS` | `3000000` | آستانه‌ی حالت `auto` |
| `BACKLESS_TILE_SIZE` | `1024` | اندازه‌ی کاشی |
| `BACKLESS_TILE_OVERLAP` | `128` | هم‌پوشانی کاشی‌ها |
| `BACKLESS_MAX_TILES` | `16` | سقف تعداد کاشی‌ها برای کنترل زمان/حافظه |
| `BACKLESS_HR_INPUT_SIZE` | `1024` | وضوح ورودی مدل‌های HR؛ برای کیفیت بیشینه `2048` (بسیار کندتر و پرحافظه‌تر) |

## پردازش پیشرفته

موارد زیر پیاده‌سازی و روی تصاویر مصنوعی با alpha واقعی و تصاویر واقعی بررسی شدند (جزئیات در گزارش بنچمارک):

- **پالایش لبه با guided filter** (`edge_refine`): فقط وقتی تصویر از رزولوشن ورودی مدل بزرگ‌تر باشد (وضوح کامل) اجرا می‌شود؛ لبه‌ی ماسک را با لبه‌های تصویر اصلی هم‌تراز می‌کند.
- **Decontamination** (`decontaminate`): با `pymatting.estimate_foreground_ml` رنگ پیش‌زمینه را از پیکسل‌های نیمه‌شفاف بازیابی می‌کند تا هاله/فِرِنگ پس‌زمینه‌ی قدیمی روی پس‌زمینه‌ی جدید دیده نشود؛ در حالت `auto` فقط وقتی پیکسل نیمه‌شفاف وجود دارد اجرا می‌شود.
- **Tiled inference** (`high_res`): برای تصاویر بزرگ‌تر از آستانه، مدل روی کاشی‌های با وضوح اصلی با هم‌پوشانی اجرا و با ماسک سراسری ترکیب می‌شود. پیش‌فرض خاموش است چون روی CPU می‌تواند چند برابر زمان بگیرد.
- **Alpha matting با pymatting** (`matting`): اختیاری و پیش‌فرض خاموش؛ روی تست مصنوعی با رشته‌های نازک، خطای لبه را افزایش داد و حدود ۱۰ ثانیه برای ۱۰۲۴×۱۰۲۴ طول کشید.
- **حفاظت از شفافیت و لبه**: آلفای اصلی تصویر در آلفای خروجی ضرب می‌شود، رزولوشن/نسبت اصلی حفظ می‌شود و RGB پیکسل‌های کاملاً مات دست‌نخورده می‌ماند.

## API

API قبلی حفظ شده و سازگار است:

- `GET /`, `GET /api/state`, `GET /api/status`, `POST /api/rescan`, `POST /api/process`, `POST /api/skip`, `POST /api/reset`, `POST /api/model/retry` مثل قبل کار می‌کنند.
- `POST /api/process` علاوه بر `path`، فیلد اختیاری `model` و `options` را می‌پذیرد:
  ```json
  {
    "path": "products/photo.jpg",
    "model": "ben2",
    "options": {"edge_refine": "auto", "decontaminate": "auto", "high_res": "off"}
  }
  ```
- مسیرهای جدید مدیریت مدل:
  - `GET /api/models` — فهرست مدل‌ها، وضعیت دانلود/بارگذاری، دستگاه و تنظیمات
  - `POST /api/models/download` با `{"model": "birefnet-general"}` — شروع دانلود در پس‌زمینه
  - `POST /api/models/select` با `{"model": "ben2"}` — انتخاب مدل پیش‌فرض (باید دانلود شده باشد)

## بنچمارک

```bash
# مقایسه‌ی مدل‌های اصلی روی تصاویر واقعی و مصنوعی (هر مدل در پروسه‌ی جداگانه)
.venv/bin/python benchmark/run_benchmark.py --mode models

# شامل کردن مدل‌های HR (نیازمند افزونه‌ی hr؛ روی زیرمجموعه‌ی تصاویر اجرا می‌شود)
.venv/bin/python benchmark/run_benchmark.py --mode models --include-hr

# بررسی پردازش‌های پیشرفته با مدل انتخاب‌شده
.venv/bin/python benchmark/run_benchmark.py --mode advanced --advanced-model ben2
```

خروجی‌ها در `benchmark/results/` ذخیره می‌شوند: `results.json`، `report.md` و تصاویر مقایسه در `sheets/`. تصاویر مصنوعی با alpha واقعی با `benchmark/synthetic/generate.py` بازتولید می‌شوند.

## نگهداری و تست‌ها

```bash
.venv/bin/python -m unittest tests.test_core -v
```

## نکته‌ها

- پیشرفت کار در `.rembg_state.json` ذخیره می‌شود؛ با بستن و باز کردن دوباره‌ی برنامه، تصاویر بررسی‌شده دوباره پرسیده نمی‌شوند.
- اگر فایل منبع تغییر کند، وضعیت آن در «بازخوانی پوشه» ریست می‌شود.
- دکمه‌ی «تغییر تصمیم» وضعیت یک تصویر را پاک می‌کند و خروجی قبلی آن را هم حذف می‌کند تا دوباره پردازش شود.
- هر بار یک تصویر پردازش می‌شود؛ مدل بارگذاری‌شده بین درخواست‌ها کش می‌ماند (بارگذاری مجدد در هر درخواست انجام نمی‌شود).
