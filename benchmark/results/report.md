# Benchmark results

Generated: 2026-12-16T09:32:25+00:00

## Environment

- Python: `3.12.14`
- Platform: `Linux-7.0.0-48-generic-x86_64-with-glibc2.43`
- Device setting: `auto`
- HR input size: `1024`
- CPU mem arena: `False`

## Candidate models

| Model | License | Commercial | Input | Size | Avg pipeline (s) | Avg load (s) | Peak RSS (MB) |
|---|---|---|---|---|---|---|---|
| BEN2 (`ben2`) | MIT | yes | 1024px | 213 MB | 10.611 | 1.342 | 3943.4 |
| BiRefNet General (`birefnet-general`) | MIT | yes | 1024px | 928 MB | 16.482 | 2.968 | 7880.6 |
| BRIA RMBG 2.0 (`bria-rmbg`) | BRIA RMBG 2.0 (CC BY-NC 4.0) | no — license required | 1024px | 977 MB | 18.346 | 3.614 | 7976.7 |
| IS-Net General (`isnet-general-use`) | Apache-2.0 | yes | 1024px | 170 MB | 1.077 | 0.432 | 869.5 |
| BiRefNet HR (`birefnet-hr`) | MIT | yes | 1024px | 424 MB | 20.296 | 4.079 | 4290.3 |
| BiRefNet HR-Matting (`birefnet-hr-matting`) | MIT | yes | 1024px | 424 MB | 28.02 | 3.233 | 4303.1 |

## Synthetic ground-truth quality

Lower MAE/SAD and higher IoU are better. Boundary MAE is measured on GT pixels with 0.05 < alpha < 0.95.

| Model | MAE mean | Boundary MAE mean | IoU mean | SAD mean |
|---|---|---|---|---|
| `ben2` | 0.01826 | 0.26351 | 0.82611 | 0.17324 |
| `birefnet-general` | 0.03184 | 0.24968 | 0.81307 | 0.3102 |
| `bria-rmbg` | 0.0372 | 0.26809 | 0.79889 | 0.34042 |
| `isnet-general-use` | 0.07212 | 0.30158 | 0.64939 | 0.44413 |
| `birefnet-hr` | 0.08624 | 0.40123 | 0.32375 | 0.89921 |
| `birefnet-hr-matting` | 0.24237 | 0.18122 | 0.30499 | 2.41354 |

### Per-case mae

| Model | synthetic_complex_boundaries | synthetic_hair_fur | synthetic_large_fine_details | synthetic_multiple_objects | synthetic_semitransparent | synthetic_similar_color |
|---|---|---|---|---|---|---|
| `ben2` | 0.00543 | 0.00574 | 0.00449 | 0.00353 | 0.08763 | 0.00273 |
| `birefnet-general` | 0.00328 | 0.00533 | 0.00383 | 0.00054 | 0.16512 | 0.01293 |
| `bria-rmbg` | 0.00426 | 0.00543 | 0.00312 | 0.02395 | 0.17342 | 0.01302 |
| `isnet-general-use` | 0.27376 | 0.00464 | 0.01516 | 0.00087 | 0.13687 | 0.00143 |
| `birefnet-hr` | — | 0.08332 | 0.01245 | — | 0.16294 | — |
| `birefnet-hr-matting` | — | 0.44153 | 0.17694 | — | 0.10865 | — |

### Per-case boundary_mae

| Model | synthetic_complex_boundaries | synthetic_hair_fur | synthetic_large_fine_details | synthetic_multiple_objects | synthetic_semitransparent | synthetic_similar_color |
|---|---|---|---|---|---|---|
| `ben2` | 0.15873 | 0.24865 | 0.24822 | 0.25969 | 0.28282 | 0.38292 |
| `birefnet-general` | 0.11513 | 0.28633 | 0.22778 | 0.0815 | 0.61906 | 0.1683 |
| `bria-rmbg` | 0.15389 | 0.28893 | 0.23116 | 0.14875 | 0.61749 | 0.16834 |
| `isnet-general-use` | 0.51025 | 0.23777 | 0.25271 | 0.11606 | 0.5143 | 0.17842 |
| `birefnet-hr` | — | 0.48284 | 0.20482 | — | 0.51603 | — |
| `birefnet-hr-matting` | — | 0.18495 | 0.18793 | — | 0.17077 | — |

### Per-case iou

| Model | synthetic_complex_boundaries | synthetic_hair_fur | synthetic_large_fine_details | synthetic_multiple_objects | synthetic_semitransparent | synthetic_similar_color |
|---|---|---|---|---|---|---|
| `ben2` | 0.98311 | 0.95659 | 0.98544 | 0.99299 | 0.04848 | 0.99003 |
| `birefnet-general` | 0.98996 | 0.95918 | 0.98478 | 0.997 | 0.01871 | 0.92879 |
| `bria-rmbg` | 0.98596 | 0.959 | 0.98974 | 0.91182 | 0.01814 | 0.92867 |
| `isnet-general-use` | 0.00018 | 0.96367 | 0.92438 | 0.99734 | 0.01895 | 0.99181 |
| `birefnet-hr` | — | 0.00382 | 0.94561 | — | 0.02181 | — |
| `birefnet-hr-matting` | — | 0.15493 | 0.7584 | — | 0.00163 | — |

## Per-image timings (seconds, pipeline wall time)

| Image | `ben2` | `birefnet-general` | `bria-rmbg` | `isnet-general-use` | `birefnet-hr` | `birefnet-hr-matting` |
|---|---|---|---|---|---|---|
| `graphic_steering_wheel` | 9.8994 | 15.3093 | 18.0935 | 1.037 | — | — |
| `large_product_2480x3508` | 10.8769 | 16.2922 | 20.9031 | 1.4932 | — | — |
| `multiple_glass_cups` | 9.5829 | 17.0822 | 17.9588 | 1.0595 | — | — |
| `portrait_avatar` | 12.4842 | 14.8194 | 18.7575 | 1.1077 | — | — |
| `product_cherries_complex` | 11.981 | 15.0916 | 17.5444 | 1.0333 | — | — |
| `product_pattern_clutter` | 11.243 | 17.4799 | 17.9894 | 1.1003 | — | — |
| `product_white_bg_bottle` | 11.2516 | 14.597 | 18.4106 | 1.0374 | — | — |
| `public_plants_fine_detail` | 10.9258 | 14.8237 | 18.3654 | 1.0525 | — | — |
| `public_portrait_hair_1` | 10.3647 | 16.6151 | 16.7873 | 1.0388 | — | — |
| `public_portrait_hair_2` | 10.5517 | 18.0157 | 18.8198 | 1.0695 | 20.6216 | 19.7795 |
| `synthetic_complex_boundaries` | 9.5536 | 15.9893 | 18.4895 | 1.0089 | — | — |
| `synthetic_hair_fur` | 10.3154 | 20.8145 | 17.705 | 1.0345 | 20.4712 | 27.072 |
| `synthetic_large_fine_details` | 10.4035 | 18.2857 | 19.0113 | 1.1121 | 20.1176 | 32.8934 |
| `synthetic_multiple_objects` | 9.6148 | 15.2738 | 18.5263 | 1.0425 | — | — |
| `synthetic_semitransparent` | 10.5396 | 17.5931 | 18.1147 | 1.0084 | 19.9718 | 32.3363 |
| `synthetic_similar_color` | 10.1914 | 15.6232 | 18.0668 | 0.9925 | — | — |

## Advanced pipeline evaluation

Model: `ben2`

| Config | Avg pipeline (s) | Peak RSS (MB) | synthetic_hair_fur MAE | synthetic_semitransparent MAE | fg color MAE (semitransparent) |
|---|---|---|---|---|---|
| base | 15.034 | 3818.1 | 0.00574 | 0.08763 | 58.479 |
| edge_refine | 15.026 | 3857.7 | 0.00587 | 0.08697 | 58.479 |
| decontaminate | 15.398 | 3978.5 | 0.00574 | 0.08763 | 50.979 |
| edge_and_decontaminate | 15.659 | 3992.2 | 0.00587 | 0.08697 | 48.255 |
| matting | 18.469 | 3935.7 | 0.00522 | 0.09153 | 58.479 |
| tiled_high_res | 142.096 | 4151.8 | — | — | — |

Detailed metrics (all synthetic cases) are in `results.json`.

## Visual comparison

See `sheets/overview.png` for core models, `sheets/overview_hr.png` for HR models,
and `sheets/advanced_pipeline.png` for the base vs. refined vs. tiled pipeline.

## Analysis, model selection and advanced-processing findings

### Scope and method

- **Test set:** 10 real images (portraits with hair, reflective/transparent glass
  cups, products on cluttered/similar backgrounds, complex graphics, fine-detail
  plants and an 8.7 MP product) plus 6 synthetic images with pixel-accurate alpha
  ground truth (hair/fur strands, semi-transparent material, similar foreground
  and background colours, multiple objects, complex boundaries with holes and a
  large 4.3 MP fine-detail case).
- **Isolation:** every model and advanced configuration ran in a fresh worker
  process with all post-processing disabled for model comparison, so timings
  and peak RSS are not polluted by other models. Peak RSS is `ru_maxrss` with
  ONNX Runtime CPU memory arena disabled (`BACKLESS_CPU_MEM_ARENA=false`), which
  roughly halves resident memory versus the arena default.
- **Hardware:** CPU-only run (12 logical cores, ONNX Runtime 1.32
  `CPUExecutionProvider`, PyTorch CPU for HR). GPU providers are implemented and
  automatically selected when available, but were not benchmarked on this
  machine.
- **HR subset:** BiRefNet HR / HR-Matting ran on a 4-image subset at the
  CPU-safe 1024 input size. Their overall means are therefore not directly
  comparable to the 6-case means of the core models; per-case numbers are.

### Selected default: BEN2

BEN2 (`ben2`) is the default because it gives the best overall quality/speed/
memory/licence balance for this app:

- **Synthetic quality:** best mean MAE (`0.01826`), best mean IoU (`0.82611`)
  and best SAD (`0.17324`) among the core models. It is especially strong on the
  semi-transparent case (MAE `0.0876` vs. `0.1651` for BiRefNet and `0.1734`
  for BRIA) and the similar-colour case (MAE `0.00273` vs. `0.0129`/`0.0130`).
- **Speed:** `10.61 s` average pipeline time vs. `16.48 s` (BiRefNet General)
  and `18.35 s` (BRIA RMBG 2.0) — roughly 1.6–1.7x faster.
- **Memory / size:** `3.94 GB` peak RSS and a `213 MB` download vs. `7.88–7.98 GB`
  and `928–977 MB` for BiRefNet/BRIA. The model loads once (`1.34 s`) and stays
  cached across requests.
- **Licence:** MIT, suitable for commercial deployment.

BEN2 is not universally best on every single synthetic case: BiRefNet General
has the best mean boundary MAE (`0.24968` vs. `0.26351`), wins clearly on
multiple objects (MAE `0.00054` vs. `0.00353`, boundary MAE `0.0815` vs.
`0.25969`) and complex boundaries (MAE `0.00328` vs. `0.00543`), and BRIA has
the lowest MAE on the large fine-detail case (`0.00312`). This is why BiRefNet
General is kept as a selectable per-image option (`BACKLESS_MODEL=birefnet-general`
or choose it in the browser) rather than being discarded.

Model notes:

| Model | Result / disposition |
|---|---|
| **BEN2** | **Default.** Best mean synthetic quality, fastest and lightest of the three new candidates, MIT. |
| **BiRefNet General** | High-quality alternative for complex multi-object scenes/boundaries; MIT; ~1.6x slower and ~2x memory. |
| **BRIA RMBG 2.0** | Good on large fine detail, but weaker on multiple objects (`0.02395` MAE) and semi-transparent material, slowest and heaviest; **non-commercial CC BY-NC 4.0** — not used as default. |
| **IS-Net General** | Legacy baseline: fastest (`1.08 s`) and lightest (`870 MB`) but fails the complex-boundary case (IoU `0.00018`, MAE `0.27376`) and is clearly behind new models overall. Kept only for compatibility/comparison. |
| **BiRefNet HR / HR-Matting** | Optional PyTorch checkpoints. At the CPU-safe 1024 input they are slower (`20.3 s` / `28.0 s`) and not better than BEN2; HR-Matting on a 718x478 portrait at native 2048 took `74.6 s` and `11.5 GB` peak RSS on this CPU. Recommended only on GPU with `BACKLESS_HR_INPUT_SIZE=2048`; they remain optional via `uv pip install -e ".[hr]"`. |

### Advanced processing

- **Foreground colour decontamination** (`pymatting.estimate_foreground_ml`):
  clearly effective. Foreground colour MAE on synthetic edge pixels drops from
  `22.85` to `11.61` (hair/fur), `26.99` to `9.81` (large fine details), and
  `58.48` to `50.98` (semi-transparent). Visual inspection on dark backgrounds
  shows the light fringe around hair disappearing. Cost: ~`0.36 s` average and
  ~`0.16 GB` peak RSS. Kept enabled by default in `auto` mode.
- **Edge refinement** (native-resolution guided filter): improves boundary MAE
  on the large synthetic case from `0.24822` to `0.23785` and IoU `0.98544` →
  `0.98768` (and on forced small cases `0.24865` → `0.24104`); virtually no time
  increase (`0.48 s` on 4.3 MP). Kept in `auto` mode for images larger than the
  model input and <=25 MP.
- **Combined default path** (`edge_refine` + `decontaminate`): boundary MAE
  `0.23785`, foreground colour MAE `10.18`, average pipeline `15.66 s` vs.
  `15.03 s` base — best quality for a small overhead.
- **Alpha matting** (`pymatting.estimate_alpha_cf` on a trimap band): rejected as
  default. It added ~`3.4 s` average (up to ~`25 s` on the semi-transparent
  1024 image), worsened boundary MAE (`0.24865` → `0.27612` on hair/fur;
  `0.28282` → `0.35360` on semi-transparent) and reduced semi-transparent IoU to
  `0`. Still available behind `BACKLESS_MATTING=true` for experimentation.
- **Tiled high-resolution inference:** mixed and expensive. On the 4.3 MP
  synthetic case it improved the boundary band (`0.24822` → `0.22349`) but
  worsened overall MAE (`0.00449` → `0.01170`) and IoU (`0.98544` → `0.96759`),
  and averaged `142 s` (`98.6 s` for the 4.3 MP synthetic image and `185.6 s`
  for the 8.7 MP product) vs. `~10–16 s` at base resolution. Kept optional and
  **off by default** (`BACKLESS_HIGH_RES=on` to force it).
- **Outputs:** all 72 core model outputs were verified to be `RGBA` at the exact
  original dimensions; original source transparency is multiplied in, fully
  opaque RGB is kept byte-identical, and no lossy intermediate files are used.

### Caveats

- Semi-transparent objects remain hard for all segmentation models: with low
  ground-truth alpha (e.g. 0.35–0.47) IoU@0.5 is not meaningful; MAE/boundary
  MAE are the useful numbers there, and all models still need refinement for
  fully transparent/glass objects.
- The visual differences between BEN2, BiRefNet General and BRIA on ordinary
  product photos are small (see `sheets/overview.png`); the largest gains over
  the old IS-Net baseline are on complex shapes, hair/fine detail and
  transparency, which is why per-image model selection is exposed in the UI.
- Licence findings: BEN2 (base) MIT, BiRefNet MIT, IS-Net Apache-2.0, BRIA RMBG
  2.0 non-commercial CC BY-NC 4.0 (commercial licence required from BRIA). Verify
  the exact version's licence before any commercial deployment.
