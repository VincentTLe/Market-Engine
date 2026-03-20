from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

import streamlit as st

ROLE_ORDER = ("spec", "evidence", "base_rate", "bull", "bear", "critic", "synthesizer")


def inject_css() -> None:
    st.markdown(
        """
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Fraunces:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');
        :root {
            --bg: #f5efe5;
            --bg-2: #fbf7f1;
            --panel: rgba(255, 252, 247, 0.96);
            --panel-strong: #fff9f1;
            --ink: #181511;
            --muted: #5f584f;
            --accent: #b14d2b;
            --accent-2: #235d65;
            --accent-3: #2d7a56;
            --danger: #8f3c2f;
            --border: rgba(24, 21, 17, 0.10);
            --shadow: 0 18px 40px rgba(24, 21, 17, 0.06);
        }
        html, body, [class*="st-"],
        [data-testid="stAppViewContainer"],
        [data-testid="stSidebar"] * {
            color: var(--ink);
        }
        .stApp {
            font-family: "IBM Plex Sans", "Segoe UI", sans-serif;
            background: linear-gradient(180deg, var(--bg-2) 0%, var(--bg) 100%);
            color: var(--ink);
        }
        h1, h2, h3, h4 {
            font-family: "Fraunces", Georgia, serif !important;
            color: var(--ink) !important;
            letter-spacing: -0.02em;
        }
        .block-container {
            max-width: 1360px;
            padding-top: 1.05rem;
            padding-bottom: 2.7rem;
        }
        [data-testid="stSidebar"] {
            background: #efe4d5;
            border-right: 1px solid var(--border);
        }
        [data-testid="stHeader"] {
            background: transparent;
        }
        [data-testid="stToolbar"] {
            right: 1rem;
        }
        [data-testid="stMetric"] {
            background: rgba(255, 252, 247, 0.9);
            border: 1px solid var(--border);
            border-radius: 18px;
            padding: 0.75rem 0.9rem;
        }
        [data-testid="stMetricValue"], [data-testid="stMetricLabel"] {
            color: var(--ink) !important;
        }
        .stButton button, .stDownloadButton button {
            border-radius: 999px;
            border: 1px solid rgba(177, 77, 43, 0.20);
            background: #fff9f1;
            color: var(--ink);
        }
        .stButton button:hover, .stDownloadButton button:hover {
            border-color: rgba(177, 77, 43, 0.45);
            color: var(--ink);
        }
        div[data-baseweb="select"] > div,
        div[data-baseweb="input"] > div,
        .stTextInput input,
        .stTextArea textarea,
        .stNumberInput input {
            background: #fffdf9 !important;
            color: var(--ink) !important;
            border-color: rgba(24, 21, 17, 0.12) !important;
        }
        .stSlider [data-testid="stThumbValue"] {
            color: var(--ink) !important;
        }
        .stTabs [data-baseweb="tab-list"] {
            gap: 0.4rem;
        }
        .stTabs [data-baseweb="tab"] {
            background: rgba(255, 252, 247, 0.72);
            border: 1px solid var(--border);
            border-radius: 999px;
            color: var(--ink) !important;
        }
        .stTabs [aria-selected="true"] {
            background: #fff7eb;
            border-color: rgba(177, 77, 43, 0.25);
        }
        .hero {
            border: 1px solid var(--border);
            border-radius: 28px;
            padding: 1.35rem 1.4rem 1.25rem 1.4rem;
            background:
                linear-gradient(135deg, rgba(255,252,247,0.98), rgba(246,236,221,0.98)),
                linear-gradient(90deg, rgba(177,77,43,0.08), rgba(35,93,101,0.06));
            box-shadow: var(--shadow);
        }
        .hero h1 {
            margin: 0;
            font-size: 2.5rem;
            line-height: 1.02;
            letter-spacing: -0.03em;
        }
        .hero p {
            margin: 0.45rem 0 0 0;
            color: var(--muted);
            font-size: 1.02rem;
        }
        .chip-row {
            margin-top: 0.7rem;
        }
        .chip {
            display: inline-block;
            margin: 0 0.4rem 0.35rem 0;
            padding: 0.28rem 0.62rem;
            border-radius: 999px;
            font-size: 0.8rem;
            border: 1px solid rgba(24,21,17,0.08);
            background: rgba(255,255,255,0.72);
            color: var(--ink);
        }
        .panel {
            border: 1px solid var(--border);
            border-radius: 22px;
            padding: 1rem 1rem 0.95rem 1rem;
            background: var(--panel);
            box-shadow: 0 14px 30px rgba(24, 23, 19, 0.04);
        }
        .panel h3, .panel h4 {
            margin-top: 0;
            margin-bottom: 0.55rem;
        }
        .muted {
            color: var(--muted);
            font-size: 0.93rem;
        }
        .guide-grid {
            display: grid;
            grid-template-columns: repeat(3, minmax(0, 1fr));
            gap: 0.8rem;
            margin-top: 0.95rem;
        }
        .guide-card {
            border-radius: 22px;
            border: 1px solid var(--border);
            padding: 1rem;
            background: rgba(255,255,255,0.84);
            min-height: 190px;
        }
        .guide-card .eyebrow {
            color: var(--muted);
            text-transform: uppercase;
            letter-spacing: 0.08em;
            font-size: 0.76rem;
        }
        .guide-card .headline {
            margin-top: 0.35rem;
            font-size: 1.2rem;
            font-weight: 700;
            color: var(--ink);
        }
        .guide-card .body {
            margin-top: 0.45rem;
            color: var(--muted);
            line-height: 1.45;
        }
        .quicktake {
            border: 1px solid rgba(177,77,43,0.16);
            border-radius: 24px;
            padding: 1rem 1.05rem;
            background: linear-gradient(135deg, #fff9f1, #fffdf8);
            box-shadow: var(--shadow);
        }
        .quicktake .kicker {
            color: var(--muted);
            font-size: 0.78rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
        }
        .quicktake .headline {
            font-size: 1.45rem;
            font-weight: 700;
            margin-top: 0.25rem;
            color: var(--ink);
        }
        .quicktake .body {
            margin-top: 0.45rem;
            color: var(--muted);
            line-height: 1.5;
        }
        .metric-grid {
            display: grid;
            grid-template-columns: repeat(4, minmax(0, 1fr));
            gap: 0.8rem;
            margin-top: 0.95rem;
        }
        .metric-card {
            border-radius: 20px;
            border: 1px solid var(--border);
            padding: 0.9rem;
            background: rgba(255,255,255,0.70);
        }
        .metric-card .label {
            color: var(--muted);
            font-size: 0.82rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
        }
        .metric-card .value {
            font-size: 1.75rem;
            line-height: 1.05;
            margin-top: 0.25rem;
            font-weight: 700;
        }
        .metric-card .hint {
            margin-top: 0.3rem;
            color: var(--muted);
            font-size: 0.82rem;
        }
        .branch {
            border: 1px solid var(--border);
            border-radius: 22px;
            padding: 0.95rem;
            min-height: 255px;
            background: linear-gradient(180deg, rgba(255,255,255,0.75), rgba(247,239,226,0.85));
        }
        .branch .name {
            font-size: 0.82rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: var(--muted);
        }
        .branch .prob {
            font-size: 2rem;
            font-weight: 700;
            margin: 0.25rem 0;
        }
        .branch .desc {
            min-height: 74px;
            color: var(--ink);
        }
        .section-title {
            font-size: 0.85rem;
            text-transform: uppercase;
            letter-spacing: 0.08em;
            color: var(--muted);
            margin-bottom: 0.45rem;
        }
        .signal {
            border-left: 4px solid var(--accent-2);
            padding-left: 0.8rem;
        }
        .timeline-step {
            border: 1px solid var(--border);
            border-radius: 18px;
            padding: 0.85rem;
            background: rgba(255,255,255,0.70);
            margin-bottom: 0.7rem;
        }
        .timeline-step strong {
            display: block;
        }
        .tag {
            display: inline-block;
            padding: 0.22rem 0.5rem;
            border-radius: 999px;
            margin-right: 0.3rem;
            margin-bottom: 0.35rem;
            font-size: 0.78rem;
            color: #4e4741;
            background: rgba(29, 92, 99, 0.08);
            border: 1px solid rgba(29, 92, 99, 0.10);
        }
        .showcase {
            border: 1px solid var(--border);
            border-radius: 22px;
            padding: 1rem;
            background:
                linear-gradient(135deg, rgba(255,255,255,0.78), rgba(240, 230, 214, 0.88));
        }
        .showcase h2 {
            margin: 0 0 0.35rem 0;
            font-size: 1.4rem;
        }
        .showcase p {
            margin: 0;
            color: var(--muted);
        }
        .delta-positive {
            color: var(--accent-3);
            font-weight: 700;
        }
        .delta-negative {
            color: var(--danger);
            font-weight: 700;
        }
        @media (max-width: 980px) {
            .guide-grid, .metric-grid {
                grid-template-columns: 1fr;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def format_number(value: Any, *, digits: int = 3) -> str:
    if value is None:
        return "n/a"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def format_percent(value: Any) -> str:
    if not isinstance(value, (int, float)):
        return "n/a"
    return f"{value * 100:.1f}%"


def first_text(record: dict[str, Any], keys: Sequence[str], default: str = "n/a") -> str:
    for key in keys:
        value = record.get(key)
        if value not in {None, ""}:
            return str(value)
    return default


def json_pretty(value: Any) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False, default=str)


def confidence_scale(confidence_band: str | None) -> float:
    return {"low": 0.34, "medium": 0.67, "high": 1.0}.get((confidence_band or "").lower(), 0.0)


def extract_role_traces(trace_json: dict[str, Any] | None) -> dict[str, Any]:
    if not isinstance(trace_json, dict):
        return {}
    return {
        role: trace_json.get(role)
        for role in ROLE_ORDER
        if trace_json.get(role) is not None
    }


def extract_scenarios(run: dict[str, Any] | None) -> list[dict[str, Any]]:
    if run is None:
        return []
    scenario_json = run.get("scenario_json") or []
    if isinstance(scenario_json, dict):
        scenarios = scenario_json.get("scenarios") or []
        return [item for item in scenarios if isinstance(item, dict)]
    if isinstance(scenario_json, list):
        return [item for item in scenario_json if isinstance(item, dict)]
    return []


def extract_key_unknowns(run: dict[str, Any] | None) -> list[str]:
    if run is None:
        return []
    scenario_json = run.get("scenario_json")
    if isinstance(scenario_json, dict):
        values = scenario_json.get("key_unknowns") or []
        if isinstance(values, list):
            return [str(item) for item in values if item]
    return []


def extract_change_my_mind(run: dict[str, Any] | None) -> list[str]:
    if run is None:
        return []
    scenario_json = run.get("scenario_json")
    if isinstance(scenario_json, dict):
        values = scenario_json.get("change_my_mind") or []
        if isinstance(values, list):
            return [str(item) for item in values if item]
    return []


def extract_evidence_ids(run: dict[str, Any] | None) -> list[str]:
    if run is None:
        return []
    trace_json = run.get("trace_json")
    evidence_ids: list[str] = []
    if isinstance(trace_json, dict):
        evidence_trace = trace_json.get("evidence")
        if isinstance(evidence_trace, dict):
            values = evidence_trace.get("ranked_evidence_ids") or []
            if isinstance(values, list):
                evidence_ids.extend(str(item) for item in values if item)
    values = run.get("evidence_ids_used") or []
    if isinstance(values, list):
        evidence_ids.extend(str(item) for item in values if item)
    return list(dict.fromkeys(evidence_ids))


def run_label(run: dict[str, Any]) -> str:
    run_type = first_text(run, ("run_type",), "run")
    observed_at = first_text(run, ("observed_at", "created_at"), "")
    engine_probability = format_percent(run.get("engine_probability"))
    return f"{run_type} | {observed_at} | {engine_probability}"


def role_summary(role: str, payload: Any) -> str:
    if not isinstance(payload, dict):
        return "No trace stored."

    if role == "spec":
        return str(payload.get("normalized_proposition") or "No proposition stored.")
    if role == "evidence":
        value = payload.get("flow_interpretation")
        if value:
            return str(value)
        points = payload.get("top_supporting_points") or []
        if isinstance(points, list) and points:
            return str(points[0])
        return "No evidence summary stored."
    if role == "base_rate":
        prior = format_percent(payload.get("prior_probability"))
        analogs = payload.get("analogs") or []
        analog_text = (
            str(analogs[0])
            if isinstance(analogs, list) and analogs
            else "No analog stored."
        )
        return f"Prior {prior}. {analog_text}"
    if role in {"bull", "bear"}:
        return str(payload.get("thesis") or "No thesis stored.")
    if role == "critic":
        failures = payload.get("assumption_failures") or []
        if isinstance(failures, list) and failures:
            return str(failures[0])
        return "No critic objection stored."
    if role == "synthesizer":
        return str(payload.get("reasoning_summary") or "No final synthesis stored.")
    return "No trace stored."


def branch_probability_rows(
    left_run: dict[str, Any] | None,
    right_run: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    left_map = {
        str(item.get("name", f"Scenario {index + 1}")): float(item.get("p", 0.0))
        for index, item in enumerate(extract_scenarios(left_run))
    }
    right_map = {
        str(item.get("name", f"Scenario {index + 1}")): float(item.get("p", 0.0))
        for index, item in enumerate(extract_scenarios(right_run))
    }
    names = list(dict.fromkeys([*left_map.keys(), *right_map.keys()]))
    return [
        {
            "scenario": name,
            "run_a": left_map.get(name),
            "run_b": right_map.get(name),
            "shift": (
                None
                if name not in left_map or name not in right_map
                else round(right_map[name] - left_map[name], 3)
            ),
        }
        for name in names
    ]


def evidence_overlap(
    left_run: dict[str, Any] | None,
    right_run: dict[str, Any] | None,
) -> dict[str, list[str]]:
    left = set(extract_evidence_ids(left_run))
    right = set(extract_evidence_ids(right_run))
    return {
        "shared": sorted(left & right),
        "only_left": sorted(left - right),
        "only_right": sorted(right - left),
    }


def verdict_summary(run: dict[str, Any] | None) -> tuple[str, str]:
    if run is None:
        return (
            "Chưa có kết luận nào để đọc.",
            "Hãy chạy pipeline trước khi dùng dashboard này để xem engine nghĩ gì.",
        )

    engine_probability = run.get("engine_probability")
    market_probability = run.get("market_probability")
    delta = run.get("delta")

    if not isinstance(engine_probability, (int, float)):
        return (
            "Engine chưa có xác suất rõ ràng.",
            "Scenario run hiện tại không có output xác suất hợp lệ.",
        )

    if 0.45 <= engine_probability <= 0.55:
        if isinstance(delta, (int, float)) and abs(delta) >= 0.2:
            return (
                "Engine đang do dự, dù market không như vậy.",
                "Đây là dạng run cần đọc kỹ hơn: model chưa hình thành một thesis đủ mạnh.",
            )
        return (
            "Hiện chưa có một thesis đủ mạnh.",
            (
                "Run này đang nghiêng về trạng thái 50/50. Nó hữu ích để đọc "
                "unknowns hơn là để tìm conviction."
            ),
        )

    if not isinstance(delta, (int, float)) or not isinstance(market_probability, (int, float)):
        return (
            "Engine đã có góc nhìn định hướng.",
            "Nhưng dữ liệu market đi kèm chưa đủ để giải thích mức độ khác biệt.",
        )

    if abs(delta) < 0.05:
        return (
            "Engine gần như đồng ý với market.",
            "Giá thị trường và scenario engine hiện đang kể cùng một câu chuyện.",
        )

    if delta > 0:
        return (
            "Engine đang bullish hơn market.",
            "Nghĩa là engine thấy xác suất YES cao hơn mức crowd đang pricing.",
        )

    return (
        "Engine đang bearish hơn market.",
        "Nghĩa là engine thấy xác suất YES thấp hơn mức crowd đang pricing.",
    )


def confidence_explainer(confidence_band: str | None) -> str:
    if confidence_band == "high":
        return "Confidence cao: engine thấy evidence tương đối nhất quán."
    if confidence_band == "medium":
        return "Confidence trung bình: có thesis, nhưng chưa đủ sạch để xem là chắc."
    if confidence_band == "low":
        return "Confidence thấp: nên xem đây là bản nháp suy luận, không phải conviction."
    return "Chưa có đánh giá confidence rõ ràng."
