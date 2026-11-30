"""Colors, CSS, and small HTML pieces shared by the dashboard pages."""

from html import escape

import pandas as pd
from pandas.io.formats.style import Styler
import streamlit as st

STATE_COLOR = {
    "running": "blue",
    "succeeded": "green",
    "failed": "red",
    "no status": "gray",
}
STATE_ICON = {
    "running": ":material/autorenew:",
    "succeeded": ":material/check_circle:",
    "failed": ":material/error:",
    "no status": ":material/help:",
}

VALIDATION_COLOR = {
    "passed": "green",
    "failed": "red",
    "skipped": "gray",
    "unverified": "orange",
}
VALIDATION_ICON = {
    "passed": ":material/verified:",
    "failed": ":material/gpp_bad:",
    "skipped": ":material/skip_next:",
    "unverified": ":material/pending:",
}

STEP_COLOR = {
    "done": "green",
    "active": "blue",
    "failed": "red",
    "pending": "gray",
    "skipped": "gray",
}
STEP_ICON = {
    "done": ":material/check:",
    "active": ":material/play_arrow:",
    "failed": ":material/close:",
    "pending": ":material/radio_button_unchecked:",
    "skipped": ":material/remove:",
}

PALETTE = {
    "green": ("#6EE7B7", "#153B35"),
    "blue": ("#7DD3FC", "#16334C"),
    "amber": ("#FCD34D", "#3D311C"),
    "red": ("#FDA4AF", "#412332"),
    "violet": ("#C4B5FD", "#302747"),
    "gray": ("#A5B4C9", "#202D42"),
}
STATUS_TONES = {
    "passed": "green",
    "succeeded": "green",
    "done": "green",
    "matches": "green",
    "hashes match": "green",
    "reviewed for this revision": "green",
    "ok": "green",
    "running": "blue",
    "active": "blue",
    "planned": "blue",
    "unverified": "amber",
    "pending": "amber",
    "needs inspection": "amber",
    "changed": "red",
    "missing": "red",
    "failed": "red",
    "unreadable": "red",
    "skipped": "gray",
    "unavailable": "gray",
    "no status": "gray",
    "not hashed": "gray",
    "not generated yet": "amber",
    "business": "blue",
    "application": "violet",
    "world artifacts": "blue",
    "tasks": "violet",
    "environment data": "blue",
    "verifiers": "amber",
    "evaluations": "green",
    "yes": "amber",
}

WORDMARK = """<svg xmlns="http://www.w3.org/2000/svg" width="185" height="32" viewBox="0 0 185 32">
<rect x="0" y="6" width="3" height="20" rx="1" fill="#38BDF8"/>
<text x="11" y="21" fill="#F1F5F9" font-family="Arial, sans-serif"
font-size="15" font-weight="700">Agent World Studio</text>
</svg>"""

_CSS = """
<style>
.stApp { background: #0B1120; }
.stMainBlockContainer { padding-top: 1.8rem; padding-bottom: 2rem; max-width: 1600px; }
[data-testid="stHeader"] { background: #0B1120; }
[data-testid="stSidebar"] { background: #0E1729; border-right: 1px solid #25334B; }
[data-testid="stSidebarUserContent"] { padding-top: .3rem; }
[data-testid="stSidebarCollapseButton"] { visibility: visible; opacity: 1; }
h1 { font-size: 1.85rem !important; letter-spacing: -.035em; padding-bottom: .2rem !important; color: #F1F5F9; }
h2 { font-size: 1.4rem !important; letter-spacing: -.02em; }
h3 { font-size: 1.2rem !important; }
h4 { font-size: 1rem !important; color: #B7C9E3; }
[data-testid="stSidebar"] hr { margin: .8rem 0; border-color: #25334B; }
[data-testid="stSidebar"] [role="radiogroup"] { gap: .3rem; }
[data-testid="stSidebar"] [role="radiogroup"] label { padding: .45rem .65rem; border-radius: 6px; }
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
    background: #17334D; box-shadow: inset 3px 0 #38BDF8; color: #7DD3FC; }
[data-testid="stSidebar"] [role="radiogroup"] label:hover { background: #19283E; }
[data-testid="stVerticalBlockBorderWrapper"] { border-color: #26364F; }
[data-testid="stExpander"] { border-color: #26364F; background: #111C2E; }
[role="tab"][aria-selected="true"] { color: #7DD3FC; }
.stat-card { border: 1px solid #26364F; border-top: 3px solid var(--tone);
    background: #131F32; padding: .85rem 1rem; border-radius: 7px; margin: .15rem 0 .6rem; }
.stat-value { font: 650 1.9rem/1.2 ui-monospace, SFMono-Regular, Menlo, monospace; color: var(--tone); }
.stat-label { color: #B7C9E3; font-size: .77rem; margin-top: .35rem; }
.state-pill { display: inline-flex; align-items: center; gap: .4rem; padding: .25rem .65rem;
    border: 1px solid var(--tone); border-radius: 5px; background: var(--tint); color: var(--tone);
    font: 500 .75rem/1.5 ui-monospace, SFMono-Regular, Menlo, monospace; }
.state-dot { width: 6px; height: 6px; border-radius: 50%; background: var(--tone); }
.state-legend { display: flex; gap: 1rem; flex-wrap: wrap; margin: .4rem 0 .9rem; }
.state-legend span { display: inline-flex; gap: .4rem; align-items: center; font-size: .73rem; color: #A5B4C9; }
.world-card { display: block; padding: 1.15rem 1.3rem; margin: .35rem 0 .85rem;
    background: #131F32; border: 1px solid #26364F; border-radius: 8px;
    text-decoration: none !important; color: #E2E8F0 !important;
    transition: border-color .15s, background .15s; }
.world-card:hover { background: #17273D; border-color: #38BDF8; }
.world-card:focus-visible { outline: 2px solid #38BDF8; outline-offset: 3px; }
.world-card-top { display: flex; align-items: center; justify-content: space-between; gap: 1rem; }
.world-card-title { display: block; font-size: 1.15rem; font-weight: 650; color: #F1F5F9; }
.world-card-path { color: #94A3B8; font: .75rem/1.6 ui-monospace, monospace;
    margin-top: .35rem; overflow-wrap: anywhere; }
.world-card-states { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: .5rem; }
.world-card-bottom { display: flex; align-items: center; justify-content: space-between; gap: 1rem;
    margin-top: 1rem; padding-top: .75rem; border-top: 1px solid #26364F; }
.world-card-facts { display: flex; flex-wrap: wrap; column-gap: 1.3rem; row-gap: .4rem;
    font-size: .8rem; color: #B7C9E3; }
.world-card-open { color: #7DD3FC; font-size: .8rem; white-space: nowrap; }
.world-progress { margin-top: .9rem; }
.world-progress-label { font-size: .75rem; color: var(--tone); margin-bottom: .4rem; }
.world-progress-track { height: 5px; border-radius: 3px; background: #26364F; overflow: hidden; }
.world-progress-fill { height: 100%; background: var(--tone); transition: width .3s; }
.back-link { display: inline-block; color: #7DD3FC !important; font-size: .85rem;
    margin-bottom: .65rem; text-decoration: none !important; }
.back-link:hover { text-decoration: underline !important; }
@media (max-width: 700px) {
    .world-card-top { align-items: flex-start; flex-direction: column; }
    .world-card-states { justify-content: flex-start; }
    .world-card-bottom { align-items: flex-start; }
}
</style>
"""


def inject_css() -> None:
    st.markdown(_CSS, unsafe_allow_html=True)


def stat_row(tiles: list[tuple[str, int, str]]) -> None:
    for column, (label, value, tone) in zip(st.columns(len(tiles)), tiles, strict=True):
        color, _ = PALETTE[tone]
        column.markdown(
            f'<div class="stat-card" style="--tone:{color}">'
            f'<div class="stat-value">{value:,}</div>'
            f'<div class="stat-label">{escape(label)}</div></div>',
            unsafe_allow_html=True,
        )


def kpi_row(tiles: list[tuple[str, int]]) -> None:
    colors = ("blue", "violet", "green", "amber")
    stat_row(
        [
            (label, value, colors[index % len(colors)])
            for index, (label, value) in enumerate(tiles)
        ]
    )


def pill(label: str, tone: str) -> None:
    st.markdown(pill_html(label, tone), unsafe_allow_html=True)


def pill_html(label: str, tone: str) -> str:
    color, background = PALETTE[tone]
    return (
        f'<span class="state-pill" style="--tone:{color};--tint:{background}">'
        f'<span class="state-dot"></span>{escape(label)}</span>'
    )


def world_card(
    title: str,
    directory: str,
    href: str,
    metadata: list[str],
    states: list[tuple[str, str]],
    progress: tuple[float, str, str] | None = None,
) -> None:
    badges = "".join(pill_html(label, tone) for label, tone in states)
    facts = "".join(f"<span>{escape(value)}</span>" for value in metadata)
    progress_html = ""
    if progress is not None:
        value, label, tone = progress
        color, _ = PALETTE[tone]
        percent = value * 100
        progress_html = (
            f'<div class="world-progress" style="--tone:{color}">'
            f'<div class="world-progress-label">{escape(label)}</div>'
            '<div class="world-progress-track" role="progressbar" aria-label="Generation stage progress" '
            f'aria-valuemin="0" aria-valuemax="100" aria-valuenow="{percent:.1f}">'
            f'<div class="world-progress-fill" style="width:{percent:.1f}%"></div></div></div>'
        )
    st.html(
        f'<a class="world-card" href="{escape(href, quote=True)}" target="_self">'
        f'<div class="world-card-top"><div><span class="world-card-title">{escape(title)}</span>'
        f'<div class="world-card-path">{escape(directory)}</div></div>'
        f'<div class="world-card-states">{badges}</div></div>'
        f"{progress_html}"
        f'<div class="world-card-bottom"><div class="world-card-facts">{facts}</div>'
        '<span class="world-card-open">Open world →</span></div></a>',
    )


def legend() -> None:
    labels = [
        ("green", "Passed / intact"),
        ("blue", "Running"),
        ("amber", "Pending / unverified"),
        ("red", "Failed / changed"),
        ("gray", "Unavailable"),
    ]
    items = "".join(
        f'<span><i class="state-dot" style="--tone:{PALETTE[tone][0]}"></i>{escape(label)}</span>'
        for tone, label in labels
    )
    st.markdown(f'<div class="state-legend">{items}</div>', unsafe_allow_html=True)


def styled_rows(rows: list[dict[str, object]], columns: list[str]) -> Styler:
    frame = pd.DataFrame(rows)
    selected = [column for column in columns if column in frame.columns]
    return frame.style.map(_cell_style, subset=selected)


def _cell_style(value: object) -> str:
    text = str(value).casefold()
    tone = STATUS_TONES.get(text)
    if text.endswith(" issues"):
        tone = "red"
    if tone is None:
        return ""
    color, background = PALETTE[tone]
    return f"color: {color}; background-color: {background}; font-weight: 600"
