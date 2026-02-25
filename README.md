# CacheSack Decision Explorer

**Admission Decision Explainability + What-If Tool**

> **Statement:** This is an analysis tool for understanding and exploring cache admission decisions. It is **not** a production cache implementation.

## What is CacheSack?

CacheSack is a production cache admission optimization system (see the paper *"CacheSack: Admission Optimization for Google Datacenter Flash Caches"*). It runs in datacenter flash cache environments where:
- **Flash servers** store cached data
- **Cache index servers** decide what to admit

Flash caches have limited write endurance, so admission cannot be blind. CacheSack improves on static heuristics (admit-on-miss, LARC-style, never-admit, admit-on-write) by:
- **Traffic partitioning** into workload segments (categories)
- **Fast LRU modeling** via a TTL approximation (retention time D)
- **Cost-based optimization** (disk reads + flash writes + storage) under capacity

Hit rate alone is not the goal—buffer caches at disk servers mean many flash hits don’t reduce HDD reads. CacheSack models downstream effects.

## What This Tool Does

This standalone tool helps answer:

- **Why** did the optimizer choose policy X for category Y?
- **What if** cache size or write-cost weight changes?
- Which categories drive cost and which decisions are fragile?

It provides **explainability** and **what-if analysis** inspired by CacheSack’s modeling and optimization—without implementing a distributed cache.

## Quick Start

**For a detailed terminal and UI guide (commands, options, what to expect), see [USAGE.md](USAGE.md).**  
**For a complete technical explanation (purpose, design, implementation, every concept and file), see [TECHNICAL_PAPER.md](TECHNICAL_PAPER.md).**

```bash
# Install
pip install -e .

# Analyze a trace (category metrics, plots)
python -m src.cli.main analyze --trace data/sample_trace.jsonl

# Run optimization (policy plan, distribution chart)
python -m src.cli.main optimize --trace data/sample_trace.jsonl --capacity 10000

# Explain decisions (why report)
python -m src.cli.main explain --plan out/policy_plan.json --trace data/sample_trace.jsonl

# What-if sweeps (capacity, write cost)
python -m src.cli.main whatif --trace data/sample_trace.jsonl --capacity 10000
```

## Streamlit App

Launch the interactive Decision Explorer:

```bash
streamlit run src/app/streamlit_app.py
```

Tabs:
- **Upload/Parameters** — Select trace, set capacity, D range, weights, buffer window
- **Category dashboard** — Table and charts by category
- **Optimization** — Policy distribution, global metrics
- **Why?** — Pick a category, see chosen policy, runner-ups, metrics, explanation, sensitivity

## Outputs

| Command   | Outputs |
|----------|---------|
| `analyze` | `out/category_metrics.csv`, `out/category_summary.md`, `out/plots/*.png` |
| `optimize` | `out/policy_plan.json`, `out/policy_distribution.png`, `out/global_metrics.json`, `out/decision_report.md` |
| `explain` | `out/decision_report.md` (extended) |
| `whatif`  | `out/whatif_report.md`, `out/plots/whatif_*.png` |

## Example Output (Placeholders)

- **Policy distribution:** Bar chart of categories vs. admission policy (NeverAdmit, AdmitOnSecondMiss, AdmitOnMiss, AdmitOnWrite).
- **Decision report:** Per-category “why” text, runner-up comparison, fragility score.

## Running Tests

```bash
pytest tests/ -v
```

## Project Layout

```
cachesack-decision-explorer/
  README.md
  pyproject.toml
  data/           # sample traces, optional category mapping
  src/
    cli/          # CLI entrypoint and commands
    app/          # Streamlit app
    core/         # parser, ghost cache, TTL model, optimizer, explainability
    viz/          # plotting
  tests/
  out/            # generated reports and plots (created on first run)
```

## Admission Policies

- **NeverAdmit** — Do not cache (scan-like / one-hit workloads).
- **AdmitOnSecondMiss** — LARC-style: admit only after second miss.
- **AdmitOnMiss** — Cache on first read miss.
- **AdmitOnWrite** — Admit on write (aggressive, more writes).

## License

Use as needed for analysis and exploration.
