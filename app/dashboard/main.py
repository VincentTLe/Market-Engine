from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st

from app.core.config import get_settings
from app.dashboard.data import (
    count_rows,
    database_path,
    load_daily_logs,
    load_evidence_by_ids,
    load_families,
    load_flow_signals,
    load_latest_scenario_run,
    load_market_snapshots,
    load_markets,
    load_pipeline_report,
    load_scenario_runs,
)
from app.dashboard.runtime import (
    CounterfactualExperiment,
    build_counterfactual_override,
    run_counterfactual_experiment_sync,
)
from app.dashboard.ui import (
    branch_probability_rows,
    confidence_explainer,
    confidence_scale,
    evidence_overlap,
    extract_change_my_mind,
    extract_evidence_ids,
    extract_key_unknowns,
    extract_role_traces,
    extract_scenarios,
    first_text,
    format_number,
    format_percent,
    inject_css,
    json_pretty,
    role_summary,
    run_label,
    verdict_summary,
)
from app.scenario.output_schema import ScenarioOutput

st.set_page_config(
    page_title="Market Scenario Lab",
    page_icon="M",
    layout="wide",
    initial_sidebar_state="expanded",
)

PAGE_OPTIONS = (
    "Start Here",
    "Market Story",
    "Compare Runs",
    "What If",
    "Research Trail",
    "Replay",
)
CURRENT_PAGE_KEY = "current_dashboard_page"
PAGE_SELECTOR_KEY_PREFIX = "dashboard_page_selector__"


@dataclass(slots=True)
class DashboardContext:
    db_url_or_path: str | Path | None
    manifest_directory: str
    selected_market: dict[str, Any]
    markets: list[dict[str, Any]]
    runs: list[dict[str, Any]]
    latest_run: dict[str, Any] | None
    latest_normal_run: dict[str, Any] | None
    daily_logs: list[dict[str, Any]]
    snapshots: list[dict[str, Any]]
    flow_signals: list[dict[str, Any]]
    latest_snapshot: dict[str, Any] | None
    latest_flow: dict[str, Any] | None
    evidence_rows: list[dict[str, Any]]
    manifest_report: dict[str, Any]

    @property
    def market_id(self) -> str:
        return str(self.selected_market.get("id"))


def _default_manifest_directory(configured: str) -> str:
    preferred = Path(".tmp/manifests_after_fix_v2")
    if preferred.exists():
        return str(preferred)
    return configured


def _scenario_output_to_run_dict(scenario: ScenarioOutput) -> dict[str, Any]:
    return {
        "market_id": scenario.market_id,
        "run_type": scenario.run_type,
        "engine_probability": scenario.engine_probability,
        "market_probability": scenario.market_probability,
        "delta": scenario.delta,
        "confidence_band": scenario.confidence_band,
        "flow_context": scenario.flow_context,
        "scenario_json": {
            "scenarios": [node.model_dump(mode="json") for node in scenario.scenarios],
            "key_unknowns": list(scenario.key_unknowns),
            "change_my_mind": list(scenario.change_my_mind),
            "evidence_ids_used": list(scenario.evidence_ids_used),
        },
        "trace_json": dict(scenario.trace_json),
        "evidence_ids_used": list(scenario.evidence_ids_used),
        "models_used": dict(scenario.models_used),
    }


def _build_context(
    *,
    db_url_or_path: str | Path | None,
    selected_market: dict[str, Any],
    markets: list[dict[str, Any]],
    manifest_directory: str,
) -> DashboardContext:
    market_id = str(selected_market.get("id"))
    runs = load_scenario_runs(db_url_or_path, market_id=market_id, limit=30)
    latest_run = runs[0] if runs else load_latest_scenario_run(db_url_or_path, market_id=market_id)
    latest_normal_run = next(
        (run for run in runs if str(run.get("run_type")) == "normal"),
        latest_run,
    )
    daily_logs = load_daily_logs(db_url_or_path, market_id=market_id, limit=30)
    snapshots = load_market_snapshots(db_url_or_path, market_id=market_id, limit=20)
    flow_signals = load_flow_signals(db_url_or_path, market_id=market_id, limit=12)
    latest_snapshot = snapshots[0] if snapshots else None
    latest_flow = flow_signals[0] if flow_signals else None
    evidence_rows = load_evidence_by_ids(db_url_or_path, extract_evidence_ids(latest_normal_run))
    manifest_report = load_pipeline_report(manifest_directory)
    return DashboardContext(
        db_url_or_path=db_url_or_path,
        manifest_directory=manifest_directory,
        selected_market=selected_market,
        markets=markets,
        runs=runs,
        latest_run=latest_run,
        latest_normal_run=latest_normal_run,
        daily_logs=daily_logs,
        snapshots=snapshots,
        flow_signals=flow_signals,
        latest_snapshot=latest_snapshot,
        latest_flow=latest_flow,
        evidence_rows=evidence_rows,
        manifest_report=manifest_report,
    )


def _render_hero(context: DashboardContext) -> None:
    question = first_text(context.selected_market, ("question",), "Unknown market")
    family = first_text(context.selected_market, ("family", "market_family"), "unknown")
    slug = first_text(context.selected_market, ("slug",), "")
    delta = format_percent((context.latest_normal_run or {}).get("delta"))
    st.markdown(
        f"""
        <div class="hero">
            <h1>Market Scenario Lab</h1>
            <p>{question}</p>
            <div class="chip-row">
                <span class="chip">{family}</span>
                <span class="chip">market_id: {context.market_id}</span>
                <span class="chip">slug: {slug or 'n/a'}</span>
                <span class="chip">delta: {delta}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_global_counts(db_url_or_path: str | Path | None) -> None:
    counts = {
        "Markets": count_rows(db_url_or_path, "markets"),
        "Snapshots": count_rows(db_url_or_path, "market_snapshots"),
        "Evidence": count_rows(db_url_or_path, "evidence_items"),
        "Flow": count_rows(db_url_or_path, "flow_signals"),
        "Scenarios": count_rows(db_url_or_path, "scenario_runs"),
        "Logs": count_rows(db_url_or_path, "daily_logs"),
    }
    cols = st.columns(len(counts))
    for col, (label, value) in zip(cols, counts.items(), strict=True):
        col.metric(label, value)


def _page_selector_key(page: str) -> str:
    normalized = page.lower().replace(" ", "_")
    return f"{PAGE_SELECTOR_KEY_PREFIX}{normalized}"


def _set_current_page(page: str) -> None:
    if page not in PAGE_OPTIONS:
        return
    st.session_state[CURRENT_PAGE_KEY] = page


def _navigate(page: str) -> None:
    _set_current_page(page)
    st.rerun()


def _render_intro_actions() -> None:
    col_a, col_b, col_c = st.columns(3)
    if col_a.button("See Market Story", width="stretch"):
        _navigate("Market Story")
    if col_b.button("Compare Runs", width="stretch"):
        _navigate("Compare Runs")
    if col_c.button("Open What If", width="stretch"):
        _navigate("What If")


def _render_quicktake(context: DashboardContext) -> None:
    title, body = verdict_summary(context.latest_normal_run)
    confidence_text = confidence_explainer(
        str((context.latest_normal_run or {}).get("confidence_band") or "")
    )
    evidence_preview = [
        row.get("title") or "Untitled evidence"
        for row in context.evidence_rows[:3]
    ]
    evidence_text = (
        " | ".join(evidence_preview)
        if evidence_preview
        else "Chưa có evidence nổi bật."
    )

    st.markdown(
        f"""
        <div class="quicktake">
            <div class="kicker">If you only read one thing</div>
            <div class="headline">{title}</div>
            <div class="body">{body}</div>
            <div class="body" style="margin-top:0.65rem;">
                <strong>Confidence:</strong> {confidence_text}
            </div>
            <div class="body" style="margin-top:0.45rem;">
                <strong>Signals:</strong> {evidence_text}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_start_here(context: DashboardContext) -> None:
    _render_hero(context)
    _render_quicktake(context)
    _render_intro_actions()

    market_probability = format_percent((context.latest_normal_run or {}).get("market_probability"))
    engine_probability = format_percent((context.latest_normal_run or {}).get("engine_probability"))
    delta = format_percent((context.latest_normal_run or {}).get("delta"))
    question = first_text(context.selected_market, ("question",), "Unknown market")
    flow_text = first_text(context.latest_flow or {}, ("flow_narrative",), "Chưa có flow signal.")

    st.markdown(
        f"""
        <div class="guide-grid">
            <div class="guide-card">
                <div class="eyebrow">1. Market</div>
                <div class="headline">{question}</div>
                <div class="body">
                    Đây là câu hỏi market đang pricing. Giá hiện tại là
                    <strong>{market_probability}</strong>.
                </div>
            </div>
            <div class="guide-card">
                <div class="eyebrow">2. Engine</div>
                <div class="headline">Engine says {engine_probability}</div>
                <div class="body">
                    Delta hiện tại là <strong>{delta}</strong>. Hãy xem đây là mức độ
                    engine khác market, không phải lời khuyên giao dịch.
                </div>
            </div>
            <div class="guide-card">
                <div class="eyebrow">3. Why</div>
                <div class="headline">What stands out right now</div>
                <div class="body">{flow_text}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown("### What to read next")
    step_a, step_b = st.columns(2)
    with step_a:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown("#### Fast path")
        st.markdown("- Read `Market Story` if you want the plain-English explanation.")
        st.markdown("- Read `Compare Runs` if you want to see what changed over time.")
        st.markdown("- Open `What If` if you want to manually mutate assumptions.")
        st.markdown("</div>", unsafe_allow_html=True)
    with step_b:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown("#### Before trusting this")
        st.markdown("- Confidence can still be low even when the UI looks polished.")
        st.markdown("- Many runs are still weak or near 50/50.")
        st.markdown("- Use this app to inspect thinking, not to assume certainty.")
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("### Price vs Engine")
    _render_probability_chart(context)


def _render_primary_metrics(context: DashboardContext) -> None:
    run = context.latest_normal_run or {}
    confidence_band = str(run.get("confidence_band") or "n/a")
    latest_snapshot_at = first_text(context.latest_snapshot or {}, ("observed_at",), "n/a")
    st.markdown(
        f"""
        <div class="metric-grid">
            <div class="metric-card">
                <div class="label">Market Probability</div>
                <div class="value">{format_percent(run.get('market_probability'))}</div>
                <div class="hint">Latest market-implied price</div>
            </div>
            <div class="metric-card">
                <div class="label">Engine Probability</div>
                <div class="value">{format_percent(run.get('engine_probability'))}</div>
                <div class="hint">Latest normal run</div>
            </div>
            <div class="metric-card">
                <div class="label">Delta</div>
                <div class="value">{format_percent(run.get('delta'))}</div>
                <div class="hint">Engine minus market</div>
            </div>
            <div class="metric-card">
                <div class="label">Confidence</div>
                <div class="value">{confidence_band}</div>
                <div class="hint">Snapshot at {latest_snapshot_at}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.progress(confidence_scale(confidence_band), text=f"Confidence: {confidence_band}")


def _render_probability_chart(context: DashboardContext) -> None:
    source_rows = list(reversed(context.daily_logs or context.runs))
    if not source_rows:
        st.info("No replay data stored yet.")
        return
    st.line_chart(
        {
            "p_market": [
                row.get("p_market") or row.get("market_probability") or 0.0
                for row in source_rows
            ],
            "p_engine": [
                row.get("p_engine") or row.get("engine_probability") or 0.0
                for row in source_rows
            ],
            "delta": [row.get("delta") or 0.0 for row in source_rows],
        },
        width="stretch",
    )


def _render_scenario_tree(run: dict[str, Any] | None) -> None:
    scenarios = extract_scenarios(run)
    if not scenarios:
        st.info("No scenario tree stored yet for this market.")
        return
    cols = st.columns(min(3, len(scenarios)))
    for col, scenario in zip(cols, scenarios, strict=True):
        triggers = "<br>".join(str(item) for item in scenario.get("triggers") or []) or "n/a"
        invalidators = (
            "<br>".join(str(item) for item in scenario.get("invalidators") or []) or "n/a"
        )
        with col:
            st.markdown(
                f"""
                <div class="branch">
                    <div class="name">{scenario.get('name', 'Scenario')}</div>
                    <div class="prob">{format_percent(scenario.get('p'))}</div>
                    <div class="desc">{scenario.get('description', 'No description')}</div>
                    <div class="section-title">Triggers</div>
                    <div class="muted">{triggers}</div>
                    <div class="section-title" style="margin-top:0.7rem;">Invalidators</div>
                    <div class="muted">{invalidators}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def _render_unknowns(run: dict[str, Any] | None) -> None:
    left, right = st.columns(2)
    with left:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown("#### Key Unknowns")
        items = extract_key_unknowns(run)
        if items:
            for item in items:
                st.markdown(f"- {item}")
        else:
            st.caption("No key unknowns stored.")
        st.markdown("</div>", unsafe_allow_html=True)
    with right:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown("#### What Changes My Mind")
        items = extract_change_my_mind(run)
        if items:
            for item in items:
                st.markdown(f"- {item}")
        else:
            st.caption("No reversal conditions stored.")
        st.markdown("</div>", unsafe_allow_html=True)


def _render_role_gallery(run: dict[str, Any] | None) -> None:
    trace_json = (run or {}).get("trace_json")
    role_traces = extract_role_traces(trace_json if isinstance(trace_json, dict) else None)
    if not role_traces:
        st.info("No role trace stored for the selected run.")
        return
    st.markdown("### Debate Snapshot")
    cols = st.columns(2)
    for index, role in enumerate(role_traces):
        with cols[index % 2]:
            st.markdown('<div class="panel">', unsafe_allow_html=True)
            st.markdown(f"#### {role.replace('_', ' ').title()}")
            st.write(role_summary(role, role_traces[role]))
            st.markdown("</div>", unsafe_allow_html=True)


def _render_model_strip(run: dict[str, Any] | None) -> None:
    models_used = (run or {}).get("models_used") or {}
    if not isinstance(models_used, dict) or not models_used:
        return
    st.markdown("#### Models Used")
    for role, model in models_used.items():
        st.markdown(
            f"<span class='tag'>{role}: {model}</span>",
            unsafe_allow_html=True,
        )


def _render_overview(context: DashboardContext) -> None:
    _render_hero(context)
    _render_primary_metrics(context)

    left, center, right = st.columns([1.0, 1.0, 1.0])
    with left:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown("### The Market")
        st.write(
            first_text(context.selected_market, ("resolution_criteria",), "No resolution notes.")
        )
        st.metric("Best Bid", format_number((context.latest_snapshot or {}).get("best_bid")))
        st.metric("Best Ask", format_number((context.latest_snapshot or {}).get("best_ask")))
        st.metric("24h Volume", format_number((context.latest_snapshot or {}).get("volume_24h")))
        st.markdown("</div>", unsafe_allow_html=True)
    with center:
        st.markdown('<div class="panel signal">', unsafe_allow_html=True)
        st.markdown("### What The Tape Says")
        st.write(
            first_text(context.latest_flow or {}, ("flow_narrative",), "No flow narrative stored.")
        )
        col_a, col_b = st.columns(2)
        col_a.metric(
            "Imbalance",
            format_number((context.latest_flow or {}).get("bid_ask_imbalance")),
        )
        col_b.metric(
            "Large Trade Ratio",
            format_percent((context.latest_flow or {}).get("large_trade_ratio")),
        )
        col_c, col_d = st.columns(2)
        col_c.metric(
            "Volume Regime",
            first_text(context.latest_flow or {}, ("volume_regime",), "n/a"),
        )
        col_d.metric(
            "Info Arrival",
            "yes" if (context.latest_flow or {}).get("information_arrival") else "no",
        )
        st.markdown("</div>", unsafe_allow_html=True)
    with right:
        st.markdown('<div class="panel showcase">', unsafe_allow_html=True)
        st.markdown("### Engine Read")
        trace_json = (context.latest_normal_run or {}).get("trace_json")
        reasoning_summary = ""
        if isinstance(trace_json, dict):
            reasoning_summary = str(trace_json.get("reasoning_summary") or "")
        st.write(
            reasoning_summary
            or first_text(
                context.latest_normal_run or {},
                ("flow_context",),
                "No synthesis summary stored.",
            )
        )
        st.metric(
            "Engine Probability",
            format_percent((context.latest_normal_run or {}).get("engine_probability")),
        )
        st.metric("Delta", format_percent((context.latest_normal_run or {}).get("delta")))
        _render_model_strip(context.latest_normal_run)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("### How Price And Engine Move Over Time")
    _render_probability_chart(context)

    st.markdown("### Current Scenario Tree")
    _render_scenario_tree(context.latest_normal_run)
    _render_unknowns(context.latest_normal_run)


def _render_walkthrough(context: DashboardContext) -> None:
    _render_hero(context)
    st.markdown("### Walkthrough")
    steps = [
        (
            "1. Market Surface",
            (
                "We start with price, bid/ask, spread, volume, and the exact "
                "question being priced."
            ),
            {
                "best_bid": (context.latest_snapshot or {}).get("best_bid"),
                "best_ask": (context.latest_snapshot or {}).get("best_ask"),
                "volume_24h": (context.latest_snapshot or {}).get("volume_24h"),
            },
        ),
        (
            "2. Market Behavior",
            (
                "Flow tells us whether price action looks informed, noisy, or "
                "event-driven."
            ),
            context.latest_flow or {},
        ),
        (
            "3. Evidence Field",
            "Recent evidence is ranked and narrowed into a compact slate for reasoning.",
            [row.get("title") or "Untitled evidence" for row in context.evidence_rows[:5]],
        ),
        (
            "4. Debate Engine",
            (
                "Seven LLM roles decompose proposition, evidence, priors, bull, "
                "bear, critique, and synthesis."
            ),
            {
                role: role_summary(role, payload)
                for role, payload in extract_role_traces(
                    (context.latest_normal_run or {}).get("trace_json")
                ).items()
            },
        ),
        (
            "5. Decision Surface",
            (
                "The final output is a scenario tree, confidence band, unknowns, "
                "and a clean delta versus the market."
            ),
            {
                "market_probability": (context.latest_normal_run or {}).get("market_probability"),
                "engine_probability": (context.latest_normal_run or {}).get("engine_probability"),
                "delta": (context.latest_normal_run or {}).get("delta"),
            },
        ),
    ]

    for title, summary, details in steps:
        st.markdown(
            f"""
            <div class="timeline-step">
                <strong>{title}</strong>
                <div class="muted">{summary}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        with st.expander(f"Inspect {title}", expanded=False):
            st.json(details)

    _render_role_gallery(context.latest_normal_run)
    _render_unknowns(context.latest_normal_run)


def _render_scenario_diff(context: DashboardContext) -> None:
    _render_hero(context)
    st.markdown("### Scenario Diff")
    if len(context.runs) < 2:
        st.info("Need at least two stored runs to compare.")
        return

    left_col, right_col = st.columns(2)
    with left_col:
        run_a = st.selectbox(
            "Run A",
            options=context.runs[:12],
            format_func=run_label,
            key=f"diff_run_a_{context.market_id}",
        )
    with right_col:
        run_b = st.selectbox(
            "Run B",
            options=context.runs[:12],
            index=1,
            format_func=run_label,
            key=f"diff_run_b_{context.market_id}",
        )

    cards = st.columns(4)
    cards[0].metric("Run A", format_percent(run_a.get("engine_probability")))
    cards[1].metric("Run B", format_percent(run_b.get("engine_probability")))
    cards[2].metric("Run A delta", format_percent(run_a.get("delta")))
    cards[3].metric("Run B delta", format_percent(run_b.get("delta")))

    st.markdown("#### Branch Probability Shift")
    branch_rows = branch_probability_rows(run_a, run_b)
    if branch_rows:
        st.dataframe(branch_rows, width="stretch", hide_index=True)

    overlap = evidence_overlap(run_a, run_b)
    left, right = st.columns(2)
    with left:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown("#### Evidence Overlap")
        st.write(f"Shared: {len(overlap['shared'])}")
        st.write(f"Only Run A: {len(overlap['only_left'])}")
        st.write(f"Only Run B: {len(overlap['only_right'])}")
        st.code(json_pretty(overlap), language="json")
        st.markdown("</div>", unsafe_allow_html=True)
    with right:
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown("#### Model Changes")
        model_diff = {
            "run_a": run_a.get("models_used") or {},
            "run_b": run_b.get("models_used") or {},
        }
        st.code(json_pretty(model_diff), language="json")
        st.markdown("</div>", unsafe_allow_html=True)

    trace_a = extract_role_traces(
        run_a.get("trace_json") if isinstance(run_a.get("trace_json"), dict) else None
    )
    trace_b = extract_role_traces(
        run_b.get("trace_json") if isinstance(run_b.get("trace_json"), dict) else None
    )
    role_names = list(dict.fromkeys([*trace_a.keys(), *trace_b.keys()]))
    if role_names:
        selected_role = st.segmented_control(
            "Role to compare",
            role_names,
            default=role_names[0],
            key=f"diff_role_{context.market_id}",
        )
        selected_role = selected_role or role_names[0]
        left, right = st.columns(2)
        with left:
            st.markdown("#### Run A trace")
            st.json(trace_a.get(selected_role))
        with right:
            st.markdown("#### Run B trace")
            st.json(trace_b.get(selected_role))


def _render_counterfactual_result(
    *,
    base_run: dict[str, Any] | None,
    experiment: CounterfactualExperiment,
) -> None:
    counterfactual_run = _scenario_output_to_run_dict(experiment.counterfactual_run)
    st.success("Counterfactual run completed.")
    metric_cols = st.columns(4)
    metric_cols[0].metric(
        "Base engine",
        format_percent((base_run or {}).get("engine_probability")),
    )
    metric_cols[1].metric(
        "Counterfactual engine",
        format_percent(experiment.counterfactual_run.engine_probability),
    )
    metric_cols[2].metric(
        "Engine shift",
        format_percent(experiment.diff.get("engine_probability_delta")),
    )
    metric_cols[3].metric(
        "Counterfactual market",
        format_percent(experiment.counterfactual_run.market_probability),
    )

    if experiment.saved_run_id is not None:
        st.caption(f"Saved as scenario_run #{experiment.saved_run_id}.")

    st.markdown("#### Counterfactual Scenario Tree")
    _render_scenario_tree(counterfactual_run)
    st.markdown("#### Branch Shift")
    st.dataframe(
        branch_probability_rows(base_run, counterfactual_run),
        width="stretch",
        hide_index=True,
    )
    left, right = st.columns(2)
    with left:
        st.markdown("#### Effective World State")
        st.code(
            json_pretty(experiment.mutated_world_state.model_dump(mode="json")),
            language="json",
        )
    with right:
        st.markdown("#### Counterfactual Trace")
        st.json(experiment.counterfactual_run.trace_json)


def _render_counterfactual_studio(context: DashboardContext) -> None:
    _render_hero(context)
    st.markdown("### Counterfactual Studio")
    st.caption(
        "This reruns the 7-role engine with mutated assumptions. "
        "Expect a live LLM call and a short wait."
    )

    latest_flow = context.latest_flow or {}
    base_market_probability = (
        (context.latest_normal_run or {}).get("market_probability")
        or (context.latest_snapshot or {}).get("yes_price")
        or 0.5
    )

    state_key = f"counterfactual_result_{context.market_id}"
    error_key = f"counterfactual_error_{context.market_id}"

    with st.form(f"counterfactual_form_{context.market_id}"):
        market_probability = st.slider(
            "Hypothetical market probability",
            min_value=0.0,
            max_value=1.0,
            value=float(base_market_probability),
            step=0.01,
        )
        col_a, col_b = st.columns(2)
        with col_a:
            bid_ask_imbalance = st.slider(
                "Bid/ask imbalance",
                min_value=-1.0,
                max_value=1.0,
                value=float(latest_flow.get("bid_ask_imbalance", 0.0)),
                step=0.01,
            )
            large_trade_ratio = st.slider(
                "Large trade ratio",
                min_value=0.0,
                max_value=1.0,
                value=float(latest_flow.get("large_trade_ratio", 0.0)),
                step=0.01,
            )
        with col_b:
            spread_bps = st.number_input(
                "Spread (bps)",
                min_value=0.0,
                max_value=10000.0,
                value=float(latest_flow.get("spread_bps", 0.0)),
                step=1.0,
            )
            information_arrival = st.checkbox(
                "Information arrival regime",
                value=bool(latest_flow.get("information_arrival", False)),
            )
        flow_narrative = st.text_area(
            "Flow narrative override",
            value=first_text(latest_flow, ("flow_narrative",), "No flow narrative stored."),
            height=90,
        )
        summary = st.text_area(
            "World-state summary override",
            value="",
            placeholder="Optional summary injected into the world state before rerun.",
            height=90,
        )
        top_unknowns_text = st.text_input(
            "Top unknowns override",
            placeholder="Comma separated unknowns",
        )
        persist_experiment = st.checkbox("Save this counterfactual run to SQLite", value=False)
        submitted = st.form_submit_button("Run Counterfactual", width="stretch")

    if submitted:
        override = build_counterfactual_override(
            market_probability=market_probability,
            base_flow_signal=latest_flow or None,
            bid_ask_imbalance=bid_ask_imbalance,
            large_trade_ratio=large_trade_ratio,
            spread_bps=spread_bps,
            information_arrival=information_arrival,
            flow_narrative=flow_narrative,
            summary=summary,
            top_unknowns_text=top_unknowns_text,
        )
        try:
            with st.spinner("Running counterfactual across all seven roles..."):
                st.session_state[state_key] = run_counterfactual_experiment_sync(
                    market_id=context.market_id,
                    override=override,
                    persist=persist_experiment,
                )
            st.session_state.pop(error_key, None)
        except Exception as exc:  # pragma: no cover - UI error path
            st.session_state[error_key] = str(exc)

    error_message = st.session_state.get(error_key)
    if error_message:
        st.error(error_message)

    experiment = st.session_state.get(state_key)
    if isinstance(experiment, CounterfactualExperiment):
        _render_counterfactual_result(
            base_run=context.latest_normal_run,
            experiment=experiment,
        )
        if st.button("Clear Experiment", key=f"clear_counterfactual_{context.market_id}"):
            st.session_state.pop(state_key, None)
            st.rerun()


def _render_evidence_debate(context: DashboardContext) -> None:
    _render_hero(context)
    st.markdown("### Research Trail")
    left, right = st.columns([1.1, 0.9])
    with left:
        st.markdown("#### Evidence Pack")
        if not context.evidence_rows:
            st.info("No stored evidence matched the latest normal run.")
        for row in context.evidence_rows:
            title = first_text(row, ("title",), "Evidence")
            source = first_text(row, ("source",), "unknown")
            authority = format_number(row.get("authority_score"))
            published = first_text(row, ("published_at", "created_at"), "n/a")
            summary = row.get("summary") or row.get("description") or "No summary stored."
            st.markdown(
                f"""
                <div class="panel">
                    <div class="section-title">{source}</div>
                    <h3>{title}</h3>
                    <div class="muted">Authority {authority} | Published {published}</div>
                    <p>{summary}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )
    with right:
        st.markdown("#### Debate Trace")
        trace_json = (context.latest_normal_run or {}).get("trace_json") or {}
        role_traces = extract_role_traces(trace_json if isinstance(trace_json, dict) else None)
        if not role_traces:
            st.info("No trace stored yet.")
            return
        role_names = list(role_traces)
        selected_role = st.segmented_control(
            "Role",
            role_names,
            default=role_names[0],
            key=f"debate_role_{context.market_id}",
        )
        selected_role = selected_role or role_names[0]
        st.markdown('<div class="panel">', unsafe_allow_html=True)
        st.markdown(f"#### {selected_role.replace('_', ' ').title()}")
        st.write(role_summary(selected_role, role_traces.get(selected_role)))
        st.json(role_traces.get(selected_role))
        st.markdown("</div>", unsafe_allow_html=True)
        st.download_button(
            "Download full trace",
            data=json_pretty(trace_json),
            file_name=f"{context.market_id}-scenario-trace.json",
            mime="application/json",
        )


def _render_pipeline_manifest(manifest_report: dict[str, Any]) -> None:
    latest_manifest = manifest_report.get("latest_manifest")
    if not isinstance(latest_manifest, dict):
        st.info("No pipeline manifest found for the selected directory.")
        return

    summary = latest_manifest.get("summary") or {}
    mode = latest_manifest.get("mode")
    run_id = latest_manifest.get("run_id")
    started_at = latest_manifest.get("started_at")
    completed_at = latest_manifest.get("completed_at")
    st.markdown(
        f"""
        <div class="panel">
            <div class="section-title">Latest Manifest</div>
            <h3>mode={mode} | run_id={run_id}</h3>
            <div class="muted">started={started_at} | completed={completed_at}</div>
            <div class="chip-row">
                <span class="chip">stages: {summary.get('stage_count', 0)}</span>
                <span class="chip">completed: {len(summary.get('completed_stages', []))}</span>
                <span class="chip">failed: {len(summary.get('failed_stages', []))}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    for stage in latest_manifest.get("stage_results", []):
        st.markdown(
            f"""
            <div class="timeline-step">
                <strong>{stage.get('name')}</strong>
                <div class="muted">
                    status={stage.get('status')} | duration={stage.get('duration_seconds')}s
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        st.json(stage.get("details") or {}, expanded=False)


def _render_replay_pipeline(context: DashboardContext) -> None:
    _render_hero(context)
    st.markdown("### Replay")
    left, right = st.columns([1.05, 0.95])
    with left:
        st.markdown("#### Replay Curve")
        _render_probability_chart(context)
        st.markdown("#### Recent Runs / Logs")
        table_rows = context.daily_logs[:30] if context.daily_logs else context.runs[:30]
        if table_rows:
            st.dataframe(table_rows, width="stretch", hide_index=True)
        else:
            st.caption("No replay rows stored yet.")
    with right:
        st.markdown("#### Recent Snapshots")
        if context.snapshots:
            st.dataframe(context.snapshots[:12], width="stretch", hide_index=True)
        else:
            st.caption("No snapshots stored yet.")
        st.markdown("#### Pipeline Status")
        _render_pipeline_manifest(context.manifest_report)


def main() -> None:
    inject_css()
    settings = get_settings()
    db_url_or_path = settings.database_url
    db_path = database_path(db_url_or_path)
    current_page = st.session_state.get(CURRENT_PAGE_KEY, PAGE_OPTIONS[0])
    _set_current_page(str(current_page))

    st.sidebar.title("Market Lab")
    st.sidebar.caption(f"DB: {db_path}")
    st.sidebar.markdown("Start with `Start Here` if this is your first time using the app.")
    if st.sidebar.button("Refresh data", width="stretch"):
        st.rerun()

    families = load_families(db_url_or_path)
    with st.sidebar.expander("Advanced filters", expanded=False):
        selected_families = st.multiselect("Families", families, default=families)
        search = st.text_input("Search market", placeholder="OpenAI, CPI, Bitcoin...")
        active_only = st.toggle("Active only", value=False)
        manifest_directory = st.text_input(
            "Manifest directory",
            value=_default_manifest_directory(settings.pipeline_manifest_directory),
        )

    markets = load_markets(
        db_url_or_path,
        families=selected_families or None,
        active=True if active_only else None,
        search=search or None,
    )
    latest_global_run = load_scenario_runs(db_url_or_path, limit=1)
    default_market_id = str(latest_global_run[0].get("market_id")) if latest_global_run else None

    if not markets:
        st.markdown(
            """
            <div class="hero">
                <h1>Market Scenario Lab</h1>
                <p>No markets matched your current filters.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    default_index = 0
    if default_market_id is not None:
        for index, market in enumerate(markets):
            if str(market.get("id")) == default_market_id:
                default_index = index
                break

    selected_market = st.sidebar.selectbox(
        "Market",
        options=markets,
        index=default_index,
        format_func=lambda market: (
            f"{first_text(market, ('question',), 'Unknown market')} | "
            f"{first_text(market, ('family', 'market_family'), 'n/a')}"
        ),
    )

    context = _build_context(
        db_url_or_path=db_url_or_path,
        selected_market=selected_market,
        markets=markets,
        manifest_directory=manifest_directory,
    )

    with st.sidebar.expander("System status", expanded=False):
        _render_global_counts(db_url_or_path)

    selector_key = _page_selector_key(st.session_state[CURRENT_PAGE_KEY])
    selected_page = st.segmented_control(
        "Explore",
        PAGE_OPTIONS,
        default=st.session_state[CURRENT_PAGE_KEY],
        key=selector_key,
    )
    page = selected_page or st.session_state[CURRENT_PAGE_KEY]
    if page != st.session_state[CURRENT_PAGE_KEY]:
        _set_current_page(page)

    if page == "Start Here":
        _render_start_here(context)
    elif page == "Market Story":
        _render_overview(context)
    elif page == "Compare Runs":
        _render_scenario_diff(context)
    elif page == "What If":
        _render_counterfactual_studio(context)
    elif page == "Research Trail":
        _render_evidence_debate(context)
    else:
        _render_replay_pipeline(context)


if __name__ == "__main__":
    main()
