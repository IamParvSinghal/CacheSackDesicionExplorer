"""Streamlit app: CacheSack Decision Explorer — interactive exploration."""

from __future__ import annotations

import sys
from pathlib import Path

# Ensure project root on path when running: streamlit run src/app/streamlit_app.py
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import streamlit as st
import tempfile
from collections import defaultdict

from src.core.config import AnalysisConfig
from src.core.parser import parse_trace
from src.core.ghost_cache import GhostCache
from src.core.metrics import compute_category_metrics
from src.core.optimizer import run_optimizer
from src.core.explainability import explain_category
from src.core.schema import POLICY_NAMES
from src.core.cost_model import evaluate_category_policy_D
from src.viz.plots import plot_policy_distribution, plot_sensitivity_D

st.set_page_config(page_title="CacheSack Decision Explorer", layout="wide")
st.title("CacheSack Decision Explorer")
st.caption("Admission decision explainability and what-if analysis (analysis tool, not a production cache)")

# Session state for trace and results
if "records" not in st.session_state:
    st.session_state.records = None
if "metrics_by_cat" not in st.session_state:
    st.session_state.metrics_by_cat = {}
if "plan" not in st.session_state:
    st.session_state.plan = None
if "by_cat" not in st.session_state:
    st.session_state.by_cat = {}

tab1, tab2, tab3, tab4 = st.tabs(["Upload & Parameters", "Category dashboard", "Optimization result", "Why?"])

with tab1:
    st.header("Trace and parameters")
    trace_file = st.file_uploader("Upload trace (JSONL)", type=["jsonl", "json"])
    trace_path_in = st.text_input("Or path to trace file", value="data/sample_trace.jsonl")
    use_upload = trace_file is not None
    capacity = st.number_input("Capacity (blocks)", min_value=100, value=10_000, step=1000)
    buffer_window_ms = st.number_input("Buffer window (ms)", min_value=100, value=2000, step=100)
    disk_weight = st.number_input("Disk read cost weight", min_value=0.0, value=1.0, step=0.1)
    write_weight = st.number_input("Flash write cost weight", min_value=0.0, value=0.2, step=0.1)
    storage_weight = st.number_input("Flash storage cost weight", min_value=0.0, value=0.0, step=0.1)

    if st.button("Load trace"):
        if use_upload and trace_file:
            import io
            content = trace_file.read().decode("utf-8")
            lines = [l for l in content.splitlines() if l.strip()]
            import json
            records = []
            for line in lines:
                try:
                    d = json.loads(line)
                    if isinstance(d, dict) and "ts" in d and "key" in d:
                        from src.core.schema import TraceRecord
                        rec = TraceRecord(
                            ts=int(d["ts"]),
                            key=d["key"],
                            op=str(d.get("op", "READ")).upper(),
                            category=str(d.get("category", "default")),
                            size=int(d.get("size", 1)),
                        )
                        records.append(rec)
                except Exception:
                    pass
            st.session_state.records = records
        else:
            p = Path(trace_path_in)
            if p.exists():
                config = AnalysisConfig(trace_path=str(p))
                records = parse_trace(p, None)
                st.session_state.records = records
            else:
                st.error("Trace file not found.")
                records = []
        if st.session_state.records:
            ghost = GhostCache()
            ghost.feed_trace(st.session_state.records)
            metrics_list = compute_category_metrics(st.session_state.records, ghost)
            st.session_state.metrics_by_cat = {m.category: m for m in metrics_list}
            by_cat = defaultdict(list)
            for r in st.session_state.records:
                by_cat[r.category].append(r)
            st.session_state.by_cat = dict(by_cat)
            st.success(f"Loaded {len(st.session_state.records)} records, {len(st.session_state.metrics_by_cat)} categories.")
        else:
            st.warning("No records loaded.")

    if st.button("Run optimization"):
        if not st.session_state.records:
            st.warning("Load a trace first.")
        else:
            config = AnalysisConfig(
                trace_path=trace_path_in,
                capacity_blocks=int(capacity),
                buffer_window_ms=int(buffer_window_ms),
                disk_read_cost_weight=float(disk_weight),
                flash_write_cost_weight=float(write_weight),
                flash_storage_cost_weight=float(storage_weight),
            )
            plan = run_optimizer(st.session_state.by_cat, config)
            st.session_state.plan = plan
            st.success("Optimization complete.")

with tab2:
    st.header("Category dashboard")
    if st.session_state.metrics_by_cat:
        import pandas as pd
        rows = []
        for cat, m in st.session_state.metrics_by_cat.items():
            rows.append({
                "category": m.category,
                "total_requests": m.total_requests,
                "read_count": m.read_count,
                "write_count": m.write_count,
                "unique_keys": m.unique_keys,
                "single_use_pct": round(m.single_use_pct, 2),
                "avg_inter_arrival_ms": round(m.avg_inter_arrival_ms, 2),
            })
        df = pd.DataFrame(rows)
        st.dataframe(df, use_container_width=True)
        st.bar_chart(df.set_index("category")[["total_requests", "unique_keys"]])
    else:
        st.info("Load a trace in the first tab.")

with tab3:
    st.header("Optimization result")
    if st.session_state.plan:
        plan = st.session_state.plan
        st.subheader("Policy distribution")
        for cat, pol in plan.category_policy.items():
            D = plan.category_D_ms.get(cat, 0)
            st.write(f"- **{cat}**: {pol} (D={D}ms)")
        st.subheader("Global metrics")
        st.json(plan.global_metrics)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
            tmp = f.name
        try:
            plot_policy_distribution(plan, tmp)
            st.image(tmp)
        finally:
            Path(tmp).unlink(missing_ok=True)
    else:
        st.info("Run optimization in the first tab.")

with tab4:
    st.header("Why? — Explainability")
    if st.session_state.plan and st.session_state.metrics_by_cat:
        plan = st.session_state.plan
        metrics_by_cat = st.session_state.metrics_by_cat
        chosen_cat = st.selectbox("Select category", options=list(plan.category_policy.keys()))
        if chosen_cat:
            ex = explain_category(chosen_cat, plan, metrics_by_cat.get(chosen_cat))
            st.subheader(f"Chosen policy: {ex['chosen_policy']} (D={ex.get('chosen_D_ms', '—')}ms)")
            st.write("**Why:** " + ex["rationale"])
            st.write("**Key metrics:**")
            st.json(ex["key_metrics"])
            st.write("**Runner-up policies:**")
            for r in ex["runner_ups"]:
                st.write(f"- {r['policy']} (D={r['D_ms']}ms): cost={r['cost']:.2f}")
            st.write(f"**Fragility score:** {ex['fragility_score']} (1 = fragile to capacity/weight changes)")
            # Sensitivity: cost vs D for this category
            config = AnalysisConfig(trace_path="data/sample_trace.jsonl")
            D_grid = config.D_grid_ms
            costs_by_policy = {p: [] for p in POLICY_NAMES}
            for D_ms in D_grid:
                for policy in POLICY_NAMES:
                    res = evaluate_category_policy_D(
                        st.session_state.by_cat[chosen_cat],
                        chosen_cat,
                        policy,
                        D_ms,
                        config,
                    )
                    costs_by_policy[policy].append(res.cost)
            with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as f:
                tmp = f.name
            try:
                plot_sensitivity_D(
                    chosen_cat,
                    D_grid,
                    costs_by_policy,
                    ex["chosen_policy"],
                    ex.get("chosen_D_ms", D_grid[0]),
                    tmp,
                )
                st.subheader("Sensitivity: cost vs retention D")
                st.image(tmp)
            finally:
                Path(tmp).unlink(missing_ok=True)
    else:
        st.info("Load a trace and run optimization first.")
