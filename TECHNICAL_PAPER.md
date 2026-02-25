# CacheSack Decision Explorer: Technical Paper

**A Complete Technical Reference for Explainability and What-If Analysis of Cache Admission Decisions**

---

## Document purpose

This paper explains the **CacheSack Decision Explorer** in enough detail that a technical manager or engineer can understand:

- **Why** the tool exists and what problem it solves  
- **What** every concept, unit, and model means and why it is defined that way  
- **How** the pipeline works from trace input to reports and UI  
- **Where** each behavior is implemented and how components connect  

It is written to leave no open questions about purpose, design, or implementation. Sections are ordered so they can be read top-to-bottom; cross-references allow jumping to specifics.

---

# Part I: Context and purpose

## 1. What is CacheSack (and why it matters)

CacheSack is a production cache admission optimization system described in the paper *“CacheSack: Admission Optimization for Google Datacenter Flash Caches.”* It operates in a datacenter environment where:

- **Flash servers** hold cached data.  
- **Cache index servers** decide what gets admitted into the flash cache.  
- **Disk servers** (with their own RAM buffer caches) serve data when the flash cache does not have it.

Important constraints:

1. **Flash write endurance**  
   Flash has limited program/erase cycles. Writing everything that is missed would wear the devices and increase TCO. So admission cannot be “cache everything.”

2. **Hit rate is not the right objective**  
   Many “flash hits” do not remove HDD reads, because the disk server’s RAM buffer may already hold the block. So the system must model the **downstream effect** (e.g. actual disk reads) rather than raw flash hit rate.

3. **Workload diversity**  
   Different request streams (e.g. scan-like vs hot repeated) need different admission behavior. So CacheSack partitions traffic into **categories** and chooses a **policy per category**.

CacheSack’s high-level approach:

- **Traffic partitioning**: Group requests into categories (workload segments), not per-key.  
- **Fast LRU modeling**: Approximate LRU with a **TTL model**: a key is “in cache” if the time since its last access is at most a retention time **D**.  
- **Ghost cache**: Track last (and optionally second-last) access time per key even when the key is not in flash, to compute inter-arrival times and reuse behavior.  
- **Optimization**: Choose an admission policy (and optionally D) per category to minimize a **cost** (e.g. disk reads + flash writes + storage) subject to a **cache capacity** constraint, often with a greedy or knapsack-like algorithm.

This tool does **not** implement CacheSack itself. It implements a **standalone analysis tool** that uses the same ideas (TTL approximation, categories, cost, capacity) to explain and explore admission decisions.

---

## 2. Why this tool exists

In production, CacheSack (or any such optimizer) makes many decisions that can be hard to interpret. Engineers need to answer:

- **“Why did the optimizer choose policy X for category Y?”**  
- **“What happens if we change cache size or write cost?”**  
- **“Which categories drive cost, and which decisions are fragile?”**

The **CacheSack Decision Explorer** is built to answer these questions by:

1. **Explainability**  
   For each category, producing a human-readable “why” (rationale, key metrics, runner-up options, “why not” other policies, fragility and stability).

2. **What-if analysis**  
   Sweeping capacity and write-cost weight and reporting how total cost, disk reads, and **policy churn** (how many categories change policy) behave.

3. **Reproducibility**  
   A CLI that runs the same pipeline on trace files and configuration so results can be reproduced and shared.

4. **Interactive exploration**  
   A Streamlit UI (the “Decision Explorer”) to load traces, run optimization, and drill into categories and sensitivity.

So: the tool exists to **explain and explore** admission decisions using CacheSack-style modeling, not to act as the production cache or index server.

---

## 3. What the tool is not

- It is **not** a distributed cache implementation.  
- It is **not** a full LRU simulator; it uses a **TTL approximation** for speed.  
- It does **not** replace production CacheSack; it consumes traces and configuration to produce reports and plots for analysis and tuning.

---

# Part II: Core concepts (definitions and why they exist)

## 4. Trace and units

### 4.1 Trace format

The only required input is a **trace**: a time-ordered log of storage accesses. Each line is one JSON object with at least:

| Field       | Type    | Required | Meaning |
|------------|---------|----------|---------|
| `ts`       | number  | Yes      | Timestamp of this access. |
| `key`      | string or number | Yes | Object/block identifier. |
| `op`       | string  | No       | `"READ"` or `"WRITE"`. Default: READ. |
| `category` | string  | No       | Workload category; can be derived from rules if missing. |
| `size`     | number  | No       | Size in “blocks”; default 1. Used for flash write bytes. |

**Why this shape**  
- `ts` and `key` are the minimum needed to order events and compute per-key inter-arrival times.  
- `op` is needed because admission policies differ for reads vs writes (e.g. AdmitOnWrite).  
- `category` enables per-category policy choice; derivation from key (e.g. prefix) supports traces that do not already have categories.  
- `size` lets the model count **bytes** written to flash when a block is admitted, not just “one block.”

### 4.2 Units: everything in milliseconds

**All time in the system is in milliseconds (ms).** Mixing seconds and milliseconds would make the TTL and buffer models wrong in hard-to-see ways, so the codebase enforces a single unit.

- **`ts`**  
  Interpreted as milliseconds (e.g. since trace start or Unix ms). Documented in `schema.TraceRecord` and `parser` docstrings.

- **`D` (retention time)**  
  Stored and used as **D_ms**. The TTL rule is: “if time since last access ≤ D_ms, treat as would-have-hit.”

- **`buffer_window_ms`**  
  Buffer cache window in ms. Inter-arrival ≤ buffer_window_ms ⇒ buffer hit ⇒ no disk read on a flash miss.

- **D grid**  
  List of retention times in ms, e.g. `[1000, 5000, 30000, 120000, 600000, 3600000]` (1 s to 1 h). Used to evaluate multiple D values per category.

This is documented in `config.py` (module docstring) and used consistently in `ttl_model`, `cost_model`, and reports.

---

## 5. Categories and bucketing

### 5.1 Category as workload segment

A **category** is a label that groups requests believed to have similar reuse and access patterns. The optimizer picks **one (policy, D) per category**. Categories might come from:

- Explicit `category` field in the trace.  
- Derivation from key (e.g. key prefix or rules in a YAML file).  
- Optional **bucketing** (see below).

**Why categories**  
CacheSack partitions by workload segment so that scan-like traffic can get NeverAdmit while hot repeated traffic gets AdmitOnMiss (or similar). One global policy would be a poor fit for mixed workloads.

### 5.2 Optional category bucketing (production-style scaling)

When there are many categories (e.g. thousands), running the full optimizer on every category can be expensive. The tool supports **category bucketing**:

- **`--bucket-count N`** (e.g. 5000): map each category string to a bucket index `bucket_id = stable_hash(category) % N`.  
- Every record’s category is then treated as `bucket_<bucket_id>` for the rest of the pipeline.  
- **Stable hash**: SHA-256 of the category string, then first 16 hex chars converted to an integer, then mod N. Same category always maps to the same bucket across runs.  
- **Collision rate** is reported: fraction of buckets that contain more than one original category. So the team can see how much mixing occurs when scaling to many buckets.

**Why it exists**  
To mirror production scaling (e.g. Section 6 of the CacheSack paper) where a large number of segments are mapped to a bounded number of buckets. The collision rate tells you whether you are losing too much granularity.

Implementation: `categories.bucket_category`, `categories.apply_category_bucketing`; used in the analyze and optimize CLI after parsing when `config.bucket_count` is set.

---

## 6. Ghost cache

The **ghost cache** is a conceptual structure (from the CacheSack paper) that stores **metadata** about keys (e.g. last access time) even when the key is not in the real flash cache.

In this tool:

- We store, per key, the **last one or two** access timestamps (not the full history).  
- Used to:  
  - Compute **inter-arrival times** (time between consecutive accesses to the same key) for metrics and for the TTL rule.  
  - Know whether a key was seen once (“single use”) or more, which matters for policies like AdmitOnSecondMiss.

**Why only last (and second-last)**  
Full history would be expensive and is not needed: the TTL model only needs “time since last access” at each request, and we get that by scanning the trace in time order and maintaining `last_ts[key]`. The ghost cache here is used mainly to feed **metrics** (e.g. single-use %, inter-arrival stats) and to clarify the conceptual link to the paper; the TTL simulation itself can work with a simple `last_ts` map over the trace.

Implementation: `ghost_cache.GhostCache` (update, feed_trace, last_access, second_last_access, inter_arrival_ms, access_count).

---

## 7. Admission policies (the four choices)

The tool supports exactly **four** policy names (as in the spec and the paper):

| Policy               | Meaning |
|----------------------|--------|
| **NeverAdmit**       | Never put the key in flash. Every access is a flash miss. Good for scan-like or one-hit workloads. |
| **AdmitOnSecondMiss** | Admit only after the **second** miss to that key (LARC-style). Reduces flash writes for one-timers. |
| **AdmitOnMiss**      | Admit on the first read miss. Good when reuse within retention D is common. |
| **AdmitOnWrite**     | Admit when the request is a write. Aggressive; increases flash writes. |

**Why these four**  
They match the paper’s set of static heuristics that CacheSack improves upon. The optimizer chooses one of these per category (plus a retention D from the grid).

Policy behavior is implemented in `ttl_model._simulate_category`: for each request we decide whether to “admit” based on policy, op, and (for AdmitOnSecondMiss) per-key miss count.

---

## 8. TTL model (retention D)

We do **not** simulate a full LRU cache. We use a **TTL approximation**:

- For a given retention time **D** (in ms), a key is considered “in cache” at a request if:  
  **time since last access to that key ≤ D**.  
- So: if the inter-arrival time `d_ms ≤ D_ms` and the key was previously admitted, we count a **flash hit**. Otherwise we count a **flash miss** (and may re-admit under the policy).

**Why TTL**  
Full LRU would require maintaining an ordered list of keys and evicting by recency; that is heavier and not needed for the paper’s style of fast evaluation. TTL gives a one-dimensional knob (D) and matches the “modeled retention time” idea in the paper.

**Eviction**  
If the key was in flash and `d_ms > D_ms`, we treat it as evicted (no hit) and then apply the admission rule again for this miss.

Implementation: `ttl_model._simulate_category` (and the same logic reused in `estimate_cache_blocks_for_category`). All comparisons use `d_ms` and `D_ms` in ms.

---

## 9. Buffer cache and disk reads (Section 6.4)

A **flash miss** does not always cause a **disk read**, because the disk server has a **RAM buffer cache**. So we model:

- **Flash hit** → no disk read.  
- **Flash miss** →  
  - **Buffer hit** → no disk read.  
  - **Buffer miss** → one disk read.

**Buffer hit rule**  
We use a simple TTL-style rule: if the **inter-arrival time** since the last access to that key is ≤ **buffer_window_ms**, we treat the request as a buffer hit. So “recently seen” keys are assumed to still be in the RAM buffer. First access to a key is always a buffer miss (no previous access).

**Why this matters**  
If we counted every flash miss as a disk read, we would overstate the benefit of flash and mislead the optimizer. The disk-read count is what drives “disk read cost” and should reflect actual HDD reads.

Implementation: In `ttl_model._simulate_category`, after determining flash hit/miss we compute `buffer_hit = (not is_first_access) and (d_ms <= buffer_window_ms)` and increment `disk_reads` only when `not flash_hit and not buffer_hit`. `is_first_access` is computed before updating `last_ts` so the first occurrence of a key is never a buffer hit.

---

## 10. Cost model

**Cost** is a weighted sum of three terms:

- **disk_read_cost_weight × estimated_disk_reads**  
- **flash_write_cost_weight × estimated_flash_writes_bytes**  
- **flash_storage_cost_weight × estimated_cache_blocks**

Default weights: disk 1.0, write 0.2, storage 0.0. All are configurable (CLI and UI).

**Why these terms**  
- Disk reads: proxy for HDD load and latency.  
- Flash writes: proxy for wear and write amplification.  
- Cache blocks: optional proxy for capacity usage; the optimizer already constrains total blocks, so storage weight is often 0.

The optimizer **minimizes** this cost subject to total cache usage ≤ capacity. So we prefer options that reduce disk reads and/or flash writes without exceeding capacity.

Implementation: `cost_model.compute_cost` and `cost_model.evaluate_category_policy_D` (which calls the TTL simulation and cache-block estimate, then applies the weights).

---

## 11. Capacity and cache-block estimate

We have a **global capacity** in “blocks.” Each category’s chosen (policy, D) consumes some number of blocks. The sum over categories must be ≤ capacity.

**Cache-block estimate**  
For a given category, policy, and D, we estimate how many blocks that category would use. Implementation: `ttl_model.estimate_cache_blocks_for_category` runs the same admission/eviction logic (by time order), then at **trace end** counts keys that are still “in flash” and whose last access is within D of trace end. That count is the category’s **estimated_cache_blocks** for that (policy, D). So we approximate “steady-state” usage at the end of the trace.

**Why this proxy**  
A full simulation of LRU capacity would be more complex. This gives a consistent, comparable number per (category, policy, D) so the optimizer can enforce the capacity constraint.

---

## 12. Optimizer (greedy knapsack)

We need to pick **exactly one** (policy, D) per category so that **total estimated cache blocks ≤ capacity** and **total cost is minimized**.

**Algorithm (greedy knapsack)**  
- **Baseline**: Start every category at **NeverAdmit** (with D = first value in the D grid). That uses zero blocks and has some baseline cost per category.  
- **Upgrades**: An “upgrade” is moving one category from its current (policy, D) to another (policy, D) that has **strictly lower cost** and **strictly higher cache blocks**.  
  - **Benefit** of an upgrade = cost reduction (current cost − new cost).  
  - **Weight** of an upgrade = increase in cache blocks (new blocks − current blocks).  
- **Greedy step**: Among all possible upgrades that still keep total blocks ≤ capacity, choose the one with **largest benefit/weight**. Apply it and repeat until no such upgrade exists.

**Why start at NeverAdmit**  
It gives a feasible solution (zero blocks) and a clear “benefit” when we add caching: we only upgrade when we both reduce cost and use more capacity. Benefit/weight favors options that save the most cost per extra block.

**Why benefit/weight**  
Classic knapsack greedy: we fill capacity with the most “efficient” improvements first. We do not claim global optimality (it’s greedy), but the behavior is stable and interpretable.

Implementation: `optimizer.run_optimizer`. It builds all (category, policy, D) results via `evaluate_category_policy_D`, groups by category, sets baseline and current assignment, then loops upgrading by best benefit/weight until no upgrade fits.

---

## 13. Decision stability (Stable / Moderate / Fragile)

Beyond “why this policy,” we want to know **whether the choice would change** under small changes in environment. That is **decision stability**.

**How we compute it**  
For the **same** trace and categories, we re-run the optimizer under four perturbed configs:

- Capacity × 0.9  
- Capacity × 1.1  
- Write weight × 0.8  
- Write weight × 1.2  

For each category we check whether its **(policy, D)** changed in any of these four runs. We also check whether a **neighboring D** (same policy, D_{i±1} in the grid) has cost within 5% of the chosen option; if so, the choice is sensitive to D.

**Label**  
- **Stable**: No change in any of the four runs and no close D neighbor.  
- **Moderate**: One or two changes, or close D neighbor.  
- **Fragile**: Three or four changes, or multiple sensitivities.

**Why it exists**  
Teams care whether a policy will “thrash” when capacity or write cost is slightly wrong. Stability labels make that explicit.

Implementation: `stability.compute_stability` (runs the optimizer four times and compares); called from the optimize command and the result is attached to `per_category_results[cat]["stability"]` and shown in the decision report.

---

## 14. Explainability (rationale, runner-ups, why-not, fragility score)

For each category the report provides:

- **Chosen policy and D**  
- **Rationale**: 2–4 sentences (policy description, single-use %, write %, inter-arrival vs D, next-best option).  
- **Key metrics**: single_use_pct, avg/median/p95 inter-arrival (ms), read/write counts, unique keys.  
- **Runner-up policies**: Other (policy, D) options sorted by cost, with cost and optionally disk_reads and flash_writes_bytes.  
- **Why-not**: For each of the other three policy names, one sentence: e.g. “Why not AdmitOnMiss? Would add X flash writes for only Y disk reads avoided.”  
- **Fragility score**: Heuristic 0–1 from the cost gap to the next-best option (small gap ⇒ more fragile).  
- **Decision stability**: Stable / Moderate / Fragile from the stability module.

**Why-not**  
Directly answers “why didn’t we pick the other policy?” with a concrete trade-off (extra writes vs. disk reads avoided), which is high signal for debugging and tuning.

Implementation: `explainability.explain_category`, `explainability._build_why_not`, `explainability.generate_decision_report`. Runner-ups now include `disk_reads` and `flash_writes_bytes` from the optimizer so why-not can compute deltas.

---

## 15. Top cost drivers

The decision report includes a **Top cost drivers** section:

- Top 10 categories by **disk reads**  
- Top 10 by **flash writes (bytes)**  
- Top 10 by **cost contribution**

**Why**  
So the team can quickly see which categories dominate cost and where to focus tuning or capacity.

Implementation: In `generate_decision_report`, we sort `per_category_results` by each of these three and emit the top 10.

---

## 16. What-if sweeps and policy churn

**What-if** runs the optimizer multiple times over:

- **Capacity sweep**: e.g. 50%, 80%, 100%, 120%, 150% of base capacity.  
- **Write-weight sweep**: e.g. 0, 0.1, 0.2, 0.5, 1.0.

For each run we record total cost and (for capacity) total disk reads. We also record the **policy assignment** per category.

**Policy churn**  
Between **consecutive** steps we count how many categories **changed (policy, D)**. That is reported as:

- “Capacity 5000 → 8000: N categories changed policy.”  
- “Write weight 0.1 → 0.2: M categories changed policy.”

**Why**  
Teams ask “if we change capacity or write cost, do our policies flip a lot?” Policy churn answers that.

Implementation: `whatif` command builds lists of plans for each capacity and each write weight, then compares consecutive `category_policy` (and D) and writes the churn counts into the what-if report.

---

# Part III: Data flow and pipeline

## 17. End-to-end pipeline

1. **Input**: Trace file (JSONL), optional category YAML, optional `--bucket-count`, and config (capacity, D grid, buffer window, weights).  
2. **Parse**: Read JSONL, validate ts/key/op/size, derive category if missing. Optionally apply bucketing and report collision rate.  
3. **Ghost cache**: Feed trace to ghost cache for metrics (and conceptual consistency).  
4. **Metrics**: Compute per-category metrics (requests, single-use %, inter-arrival stats).  
5. **Group by category**: Build `records_by_category`.  
6. **Optimizer**: For each category and each (policy, D), evaluate cost and cache blocks; run greedy knapsack; produce **PolicyPlan** (chosen policy and D per category, global metrics, per_category_results with runner-ups).  
7. **Stability**: Re-run optimizer under ±10% capacity and ±20% write weight; compute Stable/Moderate/Fragile per category; attach to plan.  
8. **Report**: Generate decision report (settings, global metrics, policy distribution, top cost drivers, per-category explanations with stability and why-not).  
9. **Outputs**: policy_plan.json, global_metrics.json, decision_report.md, policy_distribution.png; what-if adds whatif_report.md and sensitivity plots.

---

## 18. Where each piece lives (file-level map)

- **config.py**  
  AnalysisConfig (paths, capacity, D_grid_ms, buffer_window_ms, weights, bucket_count). Unit contract: all times in ms.

- **schema.py**  
  TraceRecord, CategoryMetrics, PolicyResult, PolicyPlan, POLICY_NAMES. Single source of truth for policy names and data shapes.

- **parser.py**  
  parse_trace: read JSONL, validate, derive category (optional YAML), return list of TraceRecord. Docstring states ts in ms.

- **categories.py**  
  load_category_rules (YAML), derive_category (prefix/rules), bucket_category (stable hash), apply_category_bucketing (map to bucket_<id>, return collision stats).

- **ghost_cache.py**  
  GhostCache: per-key last (and second-last) access time; feed_trace, access_count, inter_arrival_ms, etc.

- **metrics.py**  
  compute_inter_arrival_list, compute_category_metrics (per-category totals, single-use %, inter-arrival avg/median/p95).

- **ttl_model.py**  
  _simulate_category: TTL + admission policy → flash_hits, flash_misses, disk_reads (with buffer rule), flash_writes_bytes, unique_admitted. estimate_cache_blocks_for_category: same logic, count keys still in flash at trace end within D.

- **buffer_cache_model.py**  
  buffer_hit(d_ms, buffer_window_ms); the actual disk-read rule is in ttl_model using this idea.

- **cost_model.py**  
  compute_cost (weighted sum), evaluate_category_policy_D (sim + cache blocks + cost), evaluate_all.

- **optimizer.py**  
  run_optimizer: build all (cat, policy, D) results, baseline = NeverAdmit per category, greedy upgrade by benefit/weight until capacity full; return PolicyPlan with per_category_results including runner_ups (with disk_reads, flash_writes_bytes).

- **stability.py**  
  compute_stability: run optimizer at cap×0.9/1.1 and write×0.8/1.2, compare (policy, D) per category; check close D neighbor; assign Stable/Moderate/Fragile.

- **explainability.py**  
  explain_category (rationale, key_metrics, runner_ups, fragility_score, stability, why_not), _build_why_not (per-policy sentence), generate_decision_report (full markdown with top cost drivers and per-category blocks).

- **reports.py**  
  ensure_out_dir; write category_metrics CSV/summary MD; write/load policy_plan JSON; write global_metrics JSON; write decision_report MD; write whatif_report MD.

- **viz/plots.py**  
  plot_category_metrics, plot_policy_distribution, plot_whatif_capacity, plot_whatif_write_weight, plot_sensitivity_D (cost vs D for a category).

- **cli/commands/**  
  analyze (parse, ghost, metrics, CSV/summary/plots; optional bucketing). optimize (parse, optional bucketing, ghost, metrics, optimizer, stability merge, reports, policy_distribution). explain (load plan, parse trace, metrics, regenerate decision report). whatif (parse, sweep capacity and write weight, churn counts, report, plots).

- **app/streamlit_app.py**  
  Tabs: Upload/Parameters (trace, capacity, weights, load trace, run optimization); Category dashboard (metrics table/charts); Optimization result (policy list, global metrics, distribution chart); Why? (category selector, explanation, sensitivity cost vs D).

---

# Part IV: Inputs, outputs, and usage

## 19. Inputs

- **Trace (required)**: JSONL path. Each line: `ts`, `key`, optional `op`, `category`, `size`. ts in ms.  
- **Categories YAML (optional)**: Mapping rules or default category when `category` is missing.  
- **Bucket count (optional)**: Integer N; categories are hashed to bucket_0..bucket_{N-1}; collision rate reported.  
- **Capacity**: Integer blocks; default 10_000.  
- **D grid**: List of retention times in ms; default [1e3, 5e3, 3e4, 12e4, 6e5, 36e5].  
- **Buffer window**: ms; default 2000.  
- **Weights**: disk_read (default 1.0), flash_write (default 0.2), flash_storage (default 0.0).

---

## 20. Outputs

- **analyze**: out/category_metrics.csv, out/category_summary.md, out/plots/category_metrics.png. If bucketing: collision stats to console.  
- **optimize**: out/policy_plan.json, out/global_metrics.json, out/decision_report.md, out/policy_distribution.png. Plan includes per_category_results with stability and runner_ups (with disk_reads, flash_writes_bytes).  
- **explain**: out/decision_report.md (regenerated from loaded plan + trace).  
- **whatif**: out/whatif_report.md, out/plots/whatif_capacity.png, out/plots/whatif_write_weight.png; report includes policy churn per step.  
- **Streamlit**: Same logic as CLI; results and charts shown in the browser.

---

## 21. CLI and UI

- **CLI**: `python -m src.cli.main <analyze|optimize|explain|whatif> [options]`. All options documented in USAGE.md (trace, capacity, weights, buffer-window, categories, bucket-count, out-dir).  
- **Streamlit**: `streamlit run src/app/streamlit_app.py`. Load trace (file or path), set parameters, run optimization, then inspect dashboard, policy distribution, and Why? tab (with sensitivity plot cost vs D).

---

# Part V: Implementation details (for deep dives)

## 22. Disk read rule (exact logic)

In `ttl_model._simulate_category`, for each request in time order:

1. `is_first_access = (key not in last_ts)` before updating last_ts.  
2. `d_ms = ts - last_ts[key]` if key was seen else a large sentinel; then `last_ts[key] = ts`.  
3. Flash hit iff key is in flash and `d_ms <= D_ms`; else flash miss and possibly evict (set in_flash[key]=False if d_ms > D_ms).  
4. If flash miss, apply admission policy; if admitted, add to flash and add size to flash_writes_bytes.  
5. `buffer_hit = (not is_first_access) and (d_ms <= buffer_window_ms)`.  
6. `disk_reads += 1` iff `not flash_hit and not buffer_hit`.

So: disk read only when both flash miss and buffer miss (first access or d_ms > buffer_window_ms).

---

## 23. Greedy optimizer (exact steps)

1. Evaluate every (category, policy, D) via evaluate_category_policy_D; group results by category into `by_cat`.  
2. Baseline: for each category, take the NeverAdmit result with smallest D (e.g. D_grid[0]); set `current[cat] = baseline_per_cat[cat]`.  
3. total_blocks = sum of current[*].estimated_cache_blocks; total_cost = sum of current[*].cost.  
4. Loop:  
   - For each category cat and each option r in by_cat[cat] different from current[cat]:  
     - delta_benefit = current[cat].cost - r.cost (must be > 0).  
     - delta_weight = r.estimated_cache_blocks - current[cat].estimated_cache_blocks (must be > 0).  
     - If total_blocks + delta_weight ≤ capacity, ratio = delta_benefit / delta_weight.  
   - If no such (cat, r): break.  
   - Else pick (cat, r) with maximum ratio; set current[cat]=r, update total_blocks and total_cost; repeat.  
5. Build category_policy, category_D_ms, global_metrics, per_category_results (with runner_ups sorted by cost, top 10, including disk_reads and flash_writes_bytes).

---

## 24. Stability labels (exact rule)

- Run optimizer at cap×0.9, cap×1.1, write×0.8, write×1.2.  
- For each category: num_changes = count of runs where (policy, D) changed.  
- close_d_neighbor: chosen D has index i in D_grid; if any runner-up with same policy has D in {D_grid[i-1], D_grid[i+1]} and cost within 5% of chosen cost, set True.  
- Label: Stable if num_changes==0 and not close_d_neighbor; Moderate if num_changes≤2 and not close_d_neighbor; else Fragile.

---

## 25. Why-not text (exact rule)

For each policy P ≠ chosen: among runner_ups with policy P, take the one with minimum cost. Compare its disk_reads and flash_writes_bytes to the chosen option.  
- If delta_fw > 0 and delta_dr_saved ≤ 0: “Would add X flash writes for no disk read reduction (or fewer reads avoided).”  
- If delta_fw > 0 and delta_dr_saved > 0: “Would add X flash writes for only Y disk reads avoided.”  
- If delta_dr_saved > 0 only: “Would save Y disk reads but at higher total cost (see runner-ups).”  
- Else: “Higher cost for similar or worse disk reads and flash writes.”  
If there is no runner-up with policy P: “Not among top alternatives by cost.”

---

# Part VI: Summary for the technical manager

- **Purpose**: Explain and explore cache admission decisions using CacheSack-style modeling (TTL, categories, cost, capacity), without implementing the production cache.  
- **Core ideas**: Trace in ms; categories (with optional bucketing); four admission policies; TTL retention D; buffer window for disk reads; cost = weighted disk reads + flash writes + storage; capacity constraint; greedy knapsack optimizer; stability under capacity/write-weight/D; explainability (rationale, runner-ups, why-not, fragility, top cost drivers); what-if sweeps and policy churn.  
- **Implementation**: Single codebase with consistent ms units; modular core (parser, categories, ghost cache, metrics, TTL, cost, optimizer, stability, explainability, reports, viz); CLI and Streamlit UI share the same pipeline.  
- **Deliverables**: Reproducible CLI, decision report with “why” and “why not,” stability labels, what-if report with churn, optional bucketing and collision rate, and an interactive Decision Explorer UI.

This document, together with the code comments and USAGE.md, is intended to leave no question unanswered about why anything in the project exists or how it works.
