# CacheSack Decision Explorer — Usage Guide

This guide explains how to run the project in the terminal, what each command does, and what to expect.

---

## 1. Prerequisites and setup

- **Python**: 3.9 or newer.
- **Shell**: Use PowerShell or Command Prompt from the **project root**  
  `c:\Users\parvs\CacheSackDesicionExplorer`

### Install dependencies

From the project root:

```powershell
cd c:\Users\parvs\CacheSackDesicionExplorer
pip install -e .
```

Or install dependencies only (no editable install):

```powershell
pip install click pandas matplotlib streamlit pyyaml
```

### Make sure the CLI can find the code

Run commands **from the project root**. If you get `ModuleNotFoundError` for `src` or `click`, either:

- Use the same Python that has the packages installed (e.g. `& "C:\Users\parvs\AppData\Local\Programs\Python\Python311\python.exe" -m src.cli.main ...`), or  
- Set `PYTHONPATH` so the project root is on the path:

```powershell
$env:PYTHONPATH = (Get-Location).Path
```

Then run any command (see below).

---

## 2. Running the CLI (terminal)

All commands are run as:

```powershell
python -m src.cli.main <command> [options]
```

Or with an explicit Python and `PYTHONPATH`:

```powershell
$env:PYTHONPATH = (Get-Location).Path
python -m src.cli.main analyze --trace data/sample_trace.jsonl
```

### List available commands

```powershell
python -m src.cli.main --help
```

You should see:

- `analyze` — Parse trace, compute category metrics, output CSV + plots  
- `optimize` — Run optimization and produce policy plan + report  
- `explain` — Regenerate the “why” decision report from a plan + trace  
- `whatif` — Sweep capacity and write-cost weight, output report + plots  

---

## 3. Command 1: `analyze`

**Purpose:** Parse a trace file, compute per-category metrics (requests, single-use %, inter-arrival stats), and write a CSV summary plus bar-chart plots.

### Basic usage

```powershell
python -m src.cli.main analyze --trace data/sample_trace.jsonl
```

### Options

| Option | Short | Default | Description |
|--------|--------|--------|-------------|
| `--trace` | (required) | — | Path to the JSONL trace file |
| `--categories` | — | (none) | Optional YAML file for category mapping |
| `--out-dir` | — | `out` | Directory for all outputs |

### Example with options

```powershell
python -m src.cli.main analyze --trace data/sample_trace.jsonl --out-dir out --categories data/sample_categories.yaml
```

### What to expect

- **Console:** Lines like  
  `Wrote out\category_metrics.csv`  
  `Wrote out\category_summary.md`  
  `Wrote out\plots\category_metrics.png`
- **`out/category_metrics.csv`** — One row per category: total_requests, read_count, write_count, unique_keys, single_use_pct, avg/median/p95 inter-arrival (ms).
- **`out/category_summary.md`** — Same info in markdown form.
- **`out/plots/category_metrics.png`** — Four bar charts: total requests, single-use %, avg inter-arrival, unique keys by category.

If the trace is empty or invalid, you’ll see: `No records parsed from trace.` and exit code 1.

---

## 4. Command 2: `optimize`

**Purpose:** Run the TTL-based model over a grid of retention times (D), evaluate all four admission policies per category, run the greedy capacity-constrained optimizer, and write the policy plan, global metrics, decision report, and policy distribution chart.

### Basic usage

```powershell
python -m src.cli.main optimize --trace data/sample_trace.jsonl --capacity 10000
```

### Options

| Option | Default | Description |
|--------|--------|-------------|
| `--trace` | (required) | Path to JSONL trace |
| `--capacity` | `10000` | Cache capacity in blocks |
| `--buffer-window` | `2000` | Buffer cache window (ms) |
| `--disk-weight` | `1.0` | Weight for disk read cost |
| `--write-weight` | `0.2` | Weight for flash write cost |
| `--storage-weight` | `0.0` | Weight for flash storage cost |
| `--categories` | (none) | Optional YAML category mapping |
| `--out-dir` | `out` | Output directory |

### Example with options

```powershell
python -m src.cli.main optimize --trace data/sample_trace.jsonl --capacity 5000 --write-weight 0.5 --out-dir out
```

### What to expect

- **Console:**  
  `Wrote out\policy_plan.json`  
  `Wrote out\global_metrics.json`  
  `Wrote out\decision_report.md`  
  `Wrote out\policy_distribution.png`
- **`out/policy_plan.json`** — Capacity, D grid, weights, `category_policy`, `category_D_ms`, `global_metrics`, `per_category_results` (chosen policy/D, cost, disk reads, flash writes, cache blocks, runner-ups).
- **`out/global_metrics.json`** — `total_disk_reads`, `total_flash_writes_bytes`, `total_cache_blocks`, `total_cost`.
- **`out/decision_report.md`** — Human-readable report: global settings, policy per category, then per-category “why” (chosen policy, rationale, key metrics, runner-ups, fragility score).
- **`out/policy_distribution.png`** — Horizontal bar chart: one bar per category, color by policy (NeverAdmit, AdmitOnSecondMiss, AdmitOnMiss, AdmitOnWrite), labels with policy and D.

Optimization may take several seconds to tens of seconds on larger traces.

---

## 5. Command 3: `explain`

**Purpose:** Load an existing `policy_plan.json` and a trace, recompute category metrics from the trace, and regenerate the full “why” decision report (useful if you changed the report template or want a fresh report from the same plan).

### Basic usage

```powershell
python -m src.cli.main explain --plan out/policy_plan.json --trace data/sample_trace.jsonl
```

### Options

| Option | Default | Description |
|--------|--------|-------------|
| `--plan` | (required) | Path to `policy_plan.json` |
| `--trace` | (required) | Path to JSONL trace (for metrics) |
| `--categories` | (none) | Optional YAML category mapping |
| `--out-dir` | `out` | Output directory |

### What to expect

- **Console:** `Wrote out\decision_report.md`
- **`out/decision_report.md`** — Overwritten with the full report (same structure as produced by `optimize`).

Run `optimize` at least once first so `out/policy_plan.json` exists.

---

## 6. Command 4: `whatif`

**Purpose:** Sweep cache capacity (e.g. 50%, 80%, 100%, 120%, 150% of base) and flash write cost weight (e.g. 0, 0.1, 0.2, 0.5, 1.0), run the optimizer for each scenario, and write a markdown report and sensitivity plots.

### Basic usage

```powershell
python -m src.cli.main whatif --trace data/sample_trace.jsonl --capacity 10000
```

### Options

| Option | Default | Description |
|--------|--------|-------------|
| `--trace` | (required) | Path to JSONL trace |
| `--capacity` | `10000` | Base capacity for the sweep |
| `--capacity-sweep` | flag on | Run capacity sweep |
| `--write-weight-sweep` | flag on | Run write-weight sweep |
| `--categories` | (none) | Optional YAML category mapping |
| `--out-dir` | `out` | Output directory |

### What to expect

- **Console:**  
  `Wrote out\whatif_report.md`  
  `Wrote out\plots\whatif_capacity.png`  
  `Wrote out\plots\whatif_write_weight.png`
- **`out/whatif_report.md`** — Tables: capacity vs total cost and disk reads; write weight vs total cost.
- **`out/plots/whatif_capacity.png`** — Two curves: total cost vs capacity, disk reads vs capacity.
- **`out/plots/whatif_write_weight.png`** — Total cost vs flash write cost weight.

This runs the optimizer multiple times, so it can take longer than a single `optimize`.

---

## 7. Streamlit app (interactive UI)

**Purpose:** Same analysis in a browser: upload or select a trace, set parameters, view category dashboard, optimization result, and per-category “Why?” explanations with sensitivity.

### How to run

From the project root:

```powershell
streamlit run src/app/streamlit_app.py
```

If `streamlit` is not on `PATH`:

```powershell
python -m streamlit run src/app/streamlit_app.py
```

Your browser should open to something like `http://localhost:8501`.

### What you can do

1. **Upload & Parameters**
   - Upload a JSONL file or enter path to a trace (e.g. `data/sample_trace.jsonl`).
   - Set capacity, buffer window (ms), disk/write/storage weights.
   - **Load trace** — Parses trace and fills category metrics.
   - **Run optimization** — Runs the optimizer and stores the plan in the app.

2. **Category dashboard**
   - Table of per-category metrics and a bar chart (e.g. total requests, unique keys).

3. **Optimization result**
   - Policy per category and D.
   - Global metrics (JSON).
   - Policy distribution chart (same as `out/policy_distribution.png`).

4. **Why?**
   - Select a category.
   - See chosen policy, rationale, key metrics, runner-up policies, fragility score.
   - Sensitivity plot: cost vs retention D for each policy for that category.

### What to expect

- First time: use **Load trace** then **Run optimization** so the other tabs have data.
- If the trace path is wrong or the file is missing, you’ll get an error in the app.

---

## 8. Trace format (input)

Each line of the trace file is a JSON object with at least:

- **`ts`** (number) — Timestamp in milliseconds (consistent scale, e.g. since start or Unix ms).
- **`key`** (string or number) — Object/block id.
- **`op`** (string, optional) — `"READ"` or `"WRITE"` (default treated as READ).
- **`category`** (string, optional) — Workload category; if missing, derived from `--categories` YAML or `"default"`.
- **`size`** (number, optional) — Size in blocks; default 1.

Example line:

```json
{"ts": 1000, "key": "obj_42", "op": "READ", "category": "hot", "size": 1}
```

The repo includes `data/sample_trace.jsonl` and `data/sample_trace_small.jsonl` in this format.

---

## 9. Typical workflow

1. **First time**
   - From project root: `pip install -e .`
   - Optional: `$env:PYTHONPATH = (Get-Location).Path`

2. **Explore the sample trace**
   ```powershell
   python -m src.cli.main analyze --trace data/sample_trace.jsonl
   python -m src.cli.main optimize --trace data/sample_trace.jsonl --capacity 10000
   ```
   Then open `out/decision_report.md` and `out/policy_distribution.png`.

3. **Explain (optional)**
   ```powershell
   python -m src.cli.main explain --plan out/policy_plan.json --trace data/sample_trace.jsonl
   ```

4. **What-if (optional)**
   ```powershell
   python -m src.cli.main whatif --trace data/sample_trace.jsonl --capacity 10000
   ```
   Then open `out/whatif_report.md` and `out/plots/whatif_*.png`.

5. **Interactive**
   ```powershell
   streamlit run src/app/streamlit_app.py
   ```
   Load trace, run optimization, then use the other tabs.

---

## 10. Tests

Run all tests from the project root:

```powershell
pytest tests/ -v
```

With `PYTHONPATH` if needed:

```powershell
$env:PYTHONPATH = (Get-Location).Path
pytest tests/ -v
```

You should see all tests pass (e.g. 14 passed). Tests cover parsing/schema, TTL behavior, optimizer output shape, and explainability fields/rationale.

---

## 11. Quick reference

| Goal | Command |
|------|--------|
| Category metrics + plots | `python -m src.cli.main analyze --trace data/sample_trace.jsonl` |
| Policy plan + report + chart | `python -m src.cli.main optimize --trace data/sample_trace.jsonl --capacity 10000` |
| Regenerate “why” report | `python -m src.cli.main explain --plan out/policy_plan.json --trace data/sample_trace.jsonl` |
| Capacity & write-weight sweeps | `python -m src.cli.main whatif --trace data/sample_trace.jsonl --capacity 10000` |
| Interactive UI | `streamlit run src/app/streamlit_app.py` |
| Run tests | `pytest tests/ -v` |

All outputs go under `out/` by default; use `--out-dir` to change that.
