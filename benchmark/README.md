# Benchmark

Reproducible benchmark for the backless background-removal engine.

## Dataset

- `images/` — 10 real test cases copied from the app's `media/` corpus plus three
  public examples from the `danielgatis/rembg` repository used for hair/fine
  detail evaluation:
  - portraits with hair (`public_portrait_hair_1.jpg`, `public_portrait_hair_2.jpg`, `portrait_avatar.jpg`)
  - reflective / transparent objects (`multiple_glass_cups.png`, `product_white_bg_bottle.png`)
  - complex boundaries / clutter (`product_cherries_complex.webp`, `product_pattern_clutter.jpg`, `graphic_steering_wheel.jpg`)
  - fine detail (`public_plants_fine_detail.jpg`)
  - large image (`large_product_2480x3508.png`, 8.7 MP)
- `synthetic/` — deterministic generated cases with known alpha ground truth
  (`python benchmark/synthetic/generate.py`): hair/fur strands, semi-transparent
  material, similar foreground/background colour, multiple objects, complex
  boundaries with holes, and a large fine-detail 4.3 MP case.

## Run

```bash
.venv/bin/python benchmark/run_benchmark.py --mode models
.venv/bin/python benchmark/run_benchmark.py --mode advanced --advanced-model ben2
# optional HR checkpoints on a compute-bounded subset:
.venv/bin/python benchmark/run_benchmark.py --mode models --include-hr
```

Each model/configuration runs in a separate worker subprocess so peak RSS is
measured cleanly. Model comparison runs with all post-processing disabled
(`edge_refine=off`, `decontaminate=off`, `high_res=off`) to isolate model
quality. The advanced run evaluates pipeline stages using the same inputs.

Outputs: `results/results.json`, `results/report.md`, `results/sheets/overview.png`
and `results/runs/<model>/worker.log`.
