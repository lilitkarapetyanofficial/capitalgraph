from pathlib import Path
import sys
import time
import base64
import json
import gc
import gzip
from html import escape

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ui.presentation import (
    greeting,
    money,
    change,
    find_entities,
    metric_card,
    holdings_table,
    icon_svg,
    NAV,
    traversal_rows,
    bfs_steps,
    accept_welcome,
)
import streamlit as st
import pandas as pd
from core.storage import Holding, FIELDS, PERIODS, BUCKET_LABELS, bucket_label
from core.quarter_db import QuarterDB, DATA
from ui.summary import (
    QuarterSummary,
    read_totals,
    read_names,
    nodes_of,
    total_of,
    quarter_value,
    edge_count,
    read_activity,
    activity_series,
    neighbors_of,
)

SEC_PAGE = "https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets"
from data.market_prices import read_prices, price_history
from ui.periods import (
    ALL_PERIODS,
    quarter_label,
    selection_label,
    selected_quarters,
    selected_months,
    slice_activity,
    slice_prices,
    combined_counts,
)
from ui.charts import (
    market_figure,
    network_figure,
    bar_figure,
    period_figure,
    concentration_figure,
    allocation_figure,
    trend_figure,
    monthly_figure,
    quarterly_bars,
    history_figure,
    GREEN,
    RED,
    BLUE,
    INK,
    AQUA,
)

st.set_page_config(
    page_title="CapitalGraph | Investment Intelligence",
    page_icon=str(Path(__file__).parent / "assets" / "favicon.png"),
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(
    "<style>" + Path(__file__).with_name("theme.css").read_text() + "</style>",
    unsafe_allow_html=True,
)

CHART_CONFIG = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["select2d", "lasso2d"],
    "responsive": True,
}


def chart(fig):
    st.plotly_chart(fig, use_container_width=True, config=CHART_CONFIG, theme=None)


def heading(kicker, title, description):
    st.markdown(f'<div class="cg-kicker">{kicker}</div>', unsafe_allow_html=True)
    st.header(title)
    st.caption(description)


def table(records):
    frame = pd.DataFrame.from_records(records, columns=FIELDS)
    st.dataframe(
        frame,
        hide_index=True,
        use_container_width=True,
        column_config={
            "holding_id": st.column_config.NumberColumn("Holding ID", format="%d"),
            "manager_cik": st.column_config.NumberColumn("Manager CIK", format="%d"),
            "manager_name": "Institution",
            "issuer_name": "Security issuer",
            "cusip": "CUSIP",
            "value_bucket": "Value bucket",
            "shares": st.column_config.NumberColumn("Shares", format="%d"),
            "market_value": st.column_config.NumberColumn("Reported USD", format="$%d"),
        },
    )


@st.cache_data(show_spinner=False)
def logo_data():
    return base64.b64encode((Path(__file__).parent / "assets" / "logo.png").read_bytes()).decode(
        "ascii"
    )


def enter_dashboard(guest=False):
    accept_welcome(st.session_state, guest)


def welcome():
    st.markdown(
        '<style>[data-testid="stSidebar"],[data-testid="stSidebarCollapsedControl"], [data-testid="stSidebarCollapseButton"]{display:none!important}.block-container{padding-top:5vh;max-width:760px}</style>',
        unsafe_allow_html=True,
    )
    st.markdown(
        f'<div class="cg-welcome"><img src="data:image/png;base64,{logo_data()}" alt="CapitalGraph"><div class="cg-eyebrow">Institutional investment intelligence</div><h1>Hi, welcome to <span>CapitalGraph</span></h1><p>Explore the connections behind the capital.<br>Real institutional holdings, powerful queries and financial networks.</p></div>',
        unsafe_allow_html=True,
    )
    _, center, _ = st.columns([0.6, 4, 0.6])
    with center:
        with st.container(border=True):
            with st.form("welcome_name", border=False, enter_to_submit=True):
                st.text_input(
                    "Enter your name", max_chars=60, placeholder="Your name", key="welcome_input"
                )
                st.form_submit_button(
                    "Continue", type="primary", use_container_width=True, on_click=enter_dashboard
                )
            st.button(
                "Continue as guest",
                use_container_width=True,
                on_click=enter_dashboard,
                args=(True,),
            )
            if st.session_state.get("welcome_error"):
                st.warning(st.session_state.welcome_error)
            st.caption("No account required. Your name stays in this session.")
    st.markdown(
        '<div class="cg-welcome-foot">SEC FORM 13F <span>·</span> REAL DATA <span>·</span> DS115 MINIDB</div>',
        unsafe_allow_html=True,
    )


def entity_totals():
    if "entity_totals" not in st.session_state:
        st.session_state.entity_totals = read_totals(DATA)
    return st.session_state.entity_totals


def scope_periods():
    available = list(st.session_state.manifest["periods"])
    return selected_quarters(st.session_state.get("full_quarter", available[-1]), available)


def scope_months():
    available = list(st.session_state.manifest["periods"])
    return selected_months(st.session_state.get("full_quarter", available[-1]), available)


def scope_label():
    months = scope_months()
    return f"{months[0]} – {months[-1]}"


def filing_activity():
    if "filing_activity" not in st.session_state:
        st.session_state.filing_activity = read_activity(DATA)
    key = tuple(scope_months())
    if st.session_state.get("scoped_activity_key") != key:
        st.session_state.scoped_activity = slice_activity(st.session_state.filing_activity, key)
        st.session_state.scoped_activity_key = key
    return st.session_state.scoped_activity


def market_prices():
    if "market_prices" not in st.session_state:
        st.session_state.market_prices = read_prices(DATA)
    key = tuple(scope_months())
    if st.session_state.get("scoped_prices_key") != key:
        st.session_state.scoped_prices = slice_prices(st.session_state.market_prices, key)
        st.session_state.scoped_prices_key = key
    return st.session_state.scoped_prices


def historical_baseline():
    if "history_baseline" not in st.session_state:
        with gzip.open(DATA / "history_baseline.json.gz", "rt", encoding="utf-8") as f:
            st.session_state.history_baseline = json.load(f)
    return st.session_state.history_baseline


def security_history(db, node, total, periods):
    return periods, entity_history(db, node, total, periods)


def entity_activity_chart(db, node):
    activity = filing_activity()
    unit = "Filings" if node[0] == "M" else "Holding lines"
    chart(
        monthly_figure(
            activity["months"],
            [(db.label(node), activity_series(activity, node))],
            f"Monthly filing activity · {scope_label()}",
            unit,
        )
    )
    st.caption(
        (
            "Counts of filed holdings reports for this manager"
            if node[0] == "M"
            else "Counts of original reported share lines for this CUSIP"
        )
        + " by filing date, including amendments; not monthly portfolio values or session edits."
    )


def entity_history(db, node, total, periods):
    totals = entity_totals()
    return [total if p == db.period else totals[p][node[0]].get(str(node[1])) for p in periods]


def topbar(db, info, page, heading_slot):
    left, right = st.columns([1.2, 1.8], vertical_alignment="center")
    with left:
        st.markdown(
            f'<div class="cg-header-brand"><img src="data:image/png;base64,{logo_data()}" alt=""><span>Capital<b>Graph</b></span></div>',
            unsafe_allow_html=True,
        )
    with right:
        term = st.text_input(
            "Search institutions or securities",
            placeholder="Search institutions, companies or CUSIPs…",
            label_visibility="collapsed",
            key="global_search",
        )
    if term.strip():
        matches = find_entities(db, term)
        with st.container(border=True):
            if not matches:
                st.info("No matching institution or security in the active quarter.")
            else:
                a, b = st.columns([4, 1], vertical_alignment="bottom")
                if st.session_state.get("search_match") not in matches:
                    st.session_state.search_match = matches[0]
                selected = a.selectbox(
                    "Matching entities", matches, format_func=db.label, key="search_match"
                )

                def open_entity():
                    st.session_state.search_entity = selected
                    st.session_state.nav = "Institutions" if selected[0] == "M" else "Securities"
                    st.session_state.global_search = ""

                b.button("Explore", type="primary", on_click=open_entity, use_container_width=True)
                st.caption("Matches names, CIKs and CUSIPs.")
    if page == "Overview":
        heading_slot.markdown(
            f'<div class="cg-hello"><div class="cg-hello-icon">{icon_svg("sun")}</div><div><div class="cg-greeting">{escape(greeting(st.session_state.display_name))}</div><div class="cg-sub">Here is your institutional investment intelligence at a glance.</div></div></div>',
            unsafe_allow_html=True,
        )


def overview(db):
    available = scope_periods()
    quarter = db.period
    manifest = st.session_state.manifest
    all_selected = st.session_state.get("full_quarter") == ALL_PERIODS
    all_quarters = list(manifest["periods"])
    idx = all_quarters.index(quarter)
    previous = all_quarters[idx - 1] if idx > 0 else None
    prev = manifest["periods"][previous] if previous else {}
    cache = st.session_state.get("overview_cache")
    key = (id(db), db.revision, quarter)
    if cache is None or cache[0] != key:
        cache = (
            key,
            db.top_nodes(quarter, "M", 8),
            db.top_nodes(quarter, "S", 10),
            sum(n[0] == "M" for n in nodes_of(db)),
            sum(n[0] == "S" for n in nodes_of(db)),
        )
        st.session_state.overview_cache = cache
    _, top_managers, top_securities, managers, securities = cache
    a, b, c, d = st.columns(4)
    cards = [
        ("Institutions", f"{managers:,}", prev.get("managers"), managers, "navy", "bank"),
        ("Securities", f"{securities:,}", prev.get("securities"), securities, "aqua", "layers"),
        ("Holdings", f"{len(db):,}", prev.get("rows"), len(db), "white", "briefcase"),
        (
            "Connections",
            f"{edge_count(db):,}",
            prev.get("edges"),
            edge_count(db),
            "rose",
            "network",
        ),
    ]
    if all_selected:
        managers, securities, rows, edges = combined_counts(
            available, manifest["periods"], entity_totals(), quarter,
            nodes_of(db), len(db), edge_count(db),
        )
        cards = [
            ("Institutions", f"{managers:,}", None, managers, "navy", "bank"),
            ("Securities", f"{securities:,}", None, securities, "aqua", "layers"),
            ("Holdings", f"{rows:,}", None, rows, "white", "briefcase"),
            ("Quarterly connections", f"{edges:,}", None, edges, "rose", "network"),
        ]
    for col, (label, value, old, new, tone, symbol) in zip((a, b, c, d), cards):
        delta = change(new, old)
        col.markdown(
            metric_card(
                label,
                value,
                (
                    "All selected quarters" if all_selected else "Selected quarter"
                ) if delta is None else f"{delta:+.2f}% vs prior quarter",
                tone,
                symbol,
                delta,
            ),
            unsafe_allow_html=True,
        )
    if all_selected:
        st.caption("Institutions and securities are distinct identifiers across the three snapshots. Holding lines and quarterly connections count observations across quarters, not unique lifetime positions. Valuations below remain quarter-specific.")
    st.markdown('<div class="cg-dashboard-gap" aria-hidden="true"></div>', unsafe_allow_html=True)
    left, right = st.columns([1.55, 1], gap="medium")
    with left:
        with st.container(border=True, height=600, key="cg_history_card"):
            st.markdown(
                '<h3 class="cg-panel-title">Market & institutional history</h3>',
                unsafe_allow_html=True,
            )
            with st.container(key="cg_history_controls"):
                measure = st.radio(
                    "Trend measure",
                    ["Monthly stock prices", "Monthly filings", "Quarterly value"],
                    horizontal=True,
                    label_visibility="collapsed",
                    key="monthly_measure",
                )
                activity = filing_activity()
                if measure == "Monthly stock prices":
                    prices = market_prices()
                    tickers = {
                        price_history(prices, n)[0]: n
                        for _, n in top_securities
                        if price_history(prices, n)
                    }
                    ticker = (
                        st.selectbox(
                            "Security",
                            list(tickers),
                            format_func=lambda t: f"{prices['stocks'][t]['name']} ({t})",
                            key="dashboard_market",
                        )
                        if tickers
                        else None
                    )
            if measure == "Monthly stock prices":
                if ticker is not None:
                    fig = market_figure(
                        prices["months"],
                        [(ticker, prices["stocks"][ticker]["close"])],
                        compact=True,
                    )
                    note = f"Actual last-trading-day closing prices · USD per share · {scope_label()}. Not monthly institutional holding values."
                else:
                    fig = market_figure(prices["months"], [], compact=True)
                    fig.add_annotation(
                        text="No reliable stock-price match for the leading securities.",
                        showarrow=False,
                        x=0.5,
                        y=0.5,
                        xref="paper",
                        yref="paper",
                    )
                    note = "No reliable stock-price match in this quarter."
            elif measure == "Monthly filings":
                fig = monthly_figure(
                    activity["months"],
                    [("Holdings reports", activity["filings"])],
                    unit="Filings",
                    compact=True,
                )
                note = f"{scope_label()} · filing dates include amendments, not trades. Reports are generally due within 45 days of quarter-end."
            else:
                values = [
                    quarter_value(db) if p == quarter else manifest["periods"][p]["total_value"]
                    for p in available
                ]
                fig = quarterly_bars(available, values, quarter, compact=True)
                note = "Actual quarter-end disclosed holdings; not investment returns."
            chart(fig.update_layout(height=300))
            st.markdown(
                f'<div class="cg-aligned-caption">{escape(note)}</div>', unsafe_allow_html=True
            )
    with right:
        with st.container(border=True, height=600, key="cg_allocation_card"):
            st.markdown(
                '<h3 class="cg-panel-title">Security allocation</h3>', unsafe_allow_html=True
            )
            top = top_securities[:3]
            labels = [db.labels[n] for v, n in top]
            values = [v for v, n in top]
            total = quarter_value(db)
            with st.container(key="cg_allocation_controls"):
                share = f"{100*sum(values)/total:.2f}%" if total > 0 else "—"
                st.markdown(
                    f'<div class="cg-allocation-insight"><div class="cg-allocation-kicker">TOP THREE SECURITY GROUPS</div><div class="cg-allocation-share">{share}</div><div class="cg-allocation-explanation">Combined share of reported holding value · {escape(quarter_label(quarter))}.</div></div>',
                    unsafe_allow_html=True,
                )
            chart(allocation_figure(labels, values, total).update_layout(height=300))
            st.markdown(
                '<div class="cg-aligned-caption">Share of reported value in the active quarter. Top three securities and all others.</div>',
                unsafe_allow_html=True,
            )
    st.markdown('<div class="cg-dashboard-gap" aria-hidden="true"></div>', unsafe_allow_html=True)
    with st.container(border=True):
        title, view = st.columns([4, 1], vertical_alignment="center")
        title.subheader("Top holdings" + (f" · {quarter_label(quarter)}" if all_selected else ""))

        def view_holdings():
            st.session_state.nav = "Holdings"

        view.button("View all holdings →", on_click=view_holdings, use_container_width=True)
        rows = []
        months = filing_activity()["months"]
        history_periods = available
        for value, node in top_securities:
            history = entity_history(db, node, value, available)
            old = entity_history(db, node, value, [previous])[0] if previous else None
            baseline = entity_history(db, node, value, [all_quarters[0]])[0]
            rows.append(
                (
                    db.labels[node],
                    node[1],
                    value,
                    100 * value / quarter_value(db) if quarter_value(db) else 0,
                    change(value, old),
                    history,
                    change(value, baseline),
                )
            )
        st.markdown(
            holdings_table(rows, history_periods, months, market_prices()),
            unsafe_allow_html=True,
        )
        st.caption(
            "Monthly price charts use actual closing prices in USD per share. Unmatched securities show only real reported quarter-end values within the selected periods. Change columns compare the detail quarter with its prior quarter and December 2025."
        )
        if top_securities and st.checkbox(
            "Explore a holding’s selected price and quarter history", key="show_holding_history"
        ):
            if top_securities:
                choices = {n: v for v, n in top_securities}
                node = st.selectbox(
                    "Security history",
                    list(choices),
                    format_func=db.label,
                    key="history_security_" + quarter,
                )
                dates, history = security_history(db, node, choices[node], available)
                prices = market_prices()
                match = price_history(prices, node)
                if match:
                    chart(market_figure(prices["months"], [match]))
                    st.dataframe(
                        pd.DataFrame(
                            {
                                "Month": prices["months"],
                                "Last trading date": prices["stocks"][match[0]]["dates"],
                                "Closing USD per share": match[1],
                            }
                        ),
                        hide_index=True,
                        use_container_width=True,
                    )
                chart(quarterly_bars(dates, history, quarter))
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Quarter end": p,
                                "Reported value (USD)": v,
                                "Change vs previous quarter (%)": (
                                    change(v, history[i - 1]) if i else None
                                ),
                            }
                            for i, (p, v) in enumerate(zip(dates, history))
                        ]
                    ),
                    hide_index=True,
                    use_container_width=True,
                )
        st.caption(
            "Aggregated by CUSIP. Holdings can overlap across managers. Unmatched securities show actual selected quarter-end values; matched securities show separate market prices, not institutional position values."
        )
    if st.checkbox("Show leading reporting institutions", key="show_leaders"):
        chart(
            bar_figure(
                [db.label(n) for v, n in top_managers],
                [v for v, n in top_managers],
                "Leading reporting managers",
                GREEN,
            )
        )
    st.caption(
        "All figures are reported SEC holdings, not live prices, net capital flows or complete assets under management. Inactive quarters show original filings; active quarter includes session edits."
    )


def form(record, key, period, edit=False):
    with st.form(key):
        a, b = st.columns(2)
        i = a.number_input(
            "Holding ID", min_value=1, value=record.holding_id, step=1, disabled=edit
        )
        cik = b.number_input("Manager CIK", min_value=1, value=record.manager_cik, step=1)
        a, b = st.columns(2)
        name = a.text_input("Manager name", record.manager_name)
        issuer = b.text_input("Issuer name", record.issuer_name)
        a, b = st.columns(2)
        cusip = a.text_input("CUSIP", record.cusip)
        b.caption(f"Active quarter: {period} · bucket derived from reported value")
        a, b = st.columns(2)

        shares = a.text_input("Shares", str(record.shares))
        value = b.text_input("Reported value (USD)", str(record.market_value))
        submit = st.form_submit_button("Save holding", type="primary")
    if submit:
        return Holding(
            int(i),
            int(cik),
            name.strip(),
            issuer.strip(),
            cusip.strip().upper(),
            bucket_label(int(value)),
            int(shares),
            int(value),
        )
    return None


def records_page(db):
    heading(
        "Research terminal / 02",
        "Holdings database",
        "Browse, search, insert, modify and delete individual reported holding lines.",
    )
    mode = st.radio(
        "Operation", ["Browse", "Search", "Insert", "Modify", "Delete"], horizontal=True
    )
    if mode == "Browse":
        a, b = st.columns(2)
        size = a.selectbox("Page size", [20, 50, 100])
        bucket = st.selectbox("Value bucket", ["All", *BUCKET_LABELS.values()])
        count = len(db) if bucket == "All" else db.bucket_query(bucket, limit=0)[0]
        page = b.number_input(
            "Page",
            min_value=1,
            max_value=max(1, (count + size - 1) // size),
            step=1,
            key=f"page_{size}_{db.revision}_{bucket}",
        )
        order = "holding ID" if bucket == "All" else "reported value, then holding ID"
        st.caption(f"{count:,} records; ordered by {order}.")
        rows = (
            db.browse((page - 1) * size, size)
            if bucket == "All"
            else db.bucket_query(bucket, (page - 1) * size, size)[1]
        )
        table(rows)
        return
    if mode == "Insert":
        i = (
            max(
                st.session_state.manifest["rows"],
                db.primary.select(len(db) - 1)[0] if len(db) else 0,
            )
            + 1
        )
        record = Holding(i, 1, "", "", "000000000", "Micro", 0, 0)
        try:
            updated = form(record, f"new_{db.revision}", db.period)
            if updated:
                if updated.holding_id <= st.session_state.manifest["rows"] and not db.storage.base(
                    updated.holding_id
                ):
                    raise ValueError("ID belongs to another quarter; choose a new ID.")
                db.insert(updated)
                st.success("Inserted; all indexes and the graph updated.")
        except ValueError as e:
            st.error(str(e))
        return
    i = st.number_input(
        "Holding ID",
        min_value=1,
        step=1,
        value=db.primary.select(0)[0] if len(db) else 1,
        key=f"lookup_{mode}",
    )
    record = db.search(int(i))
    if record is None:
        st.info("No holding with this ID.")
        return
    a, b = st.columns(2)
    a.metric("Reported value", money(record.market_value))
    b.metric("Shares", f"{record.shares:,}")
    table([record])
    provenance = db.storage.provenance(int(i))
    if provenance:
        st.caption(
            f"SEC accession: {provenance['accession']} | Information-table ID: {provenance['information_table_id']} | {provenance['filing_type']}"
        )
    else:
        st.caption("Session-created or modified record; not an original SEC filing.")
    if mode == "Modify":
        try:
            updated = form(record, f"edit_{i}_{db.revision}", db.period, True)
            if updated:
                db.modify(i, updated)
                st.rerun()
        except ValueError as e:
            st.error(str(e))
    if mode == "Delete":
        if st.checkbox("Confirm deletion of this holding", key=f"confirm_{i}") and st.button(
            "Delete holding", type="primary"
        ):
            db.delete(i)
            st.rerun()


def range_page(db):
    heading(
        "Research terminal / 03",
        "AVL query terminal",
        "Query indexed share quantities and reported values without scanning all records.",
    )
    with st.form("range"):
        field = st.selectbox("Index", db.numeric_fields)
        a, b, c = st.columns(3)
        low = a.text_input("Minimum (inclusive)", "0")
        high = b.text_input("Maximum (inclusive)", "1000000")
        limit = c.number_input("Rows to return", 1, 1000, 50)
        submit = st.form_submit_button("Execute query", type="primary")
    if submit:
        try:
            start = time.perf_counter()
            count, records = db.range_query(field, int(low), int(high), limit)
            elapsed = time.perf_counter() - start
            history = st.session_state.setdefault("query_history", [])
            history.insert(
                0,
                {
                    "Quarter": db.period,
                    "Index": field,
                    "Minimum": int(low),
                    "Maximum": int(high),
                    "Matches": count,
                    "Returned": len(records),
                    "Backend (ms)": round(elapsed * 1000, 4),
                },
            )
            del history[30:]
            st.session_state.last_query = (db.period, db.revision, count, records, elapsed)
        except ValueError as e:
            st.error(str(e))
    result = st.session_state.get("last_query")
    if result and result[:2] == (db.period, db.revision):
        _, _, count, records, elapsed = result
        a, b = st.columns(2)
        a.metric("Matching records", f"{count:,}")
        b.metric("Backend query", f"{elapsed*1000:.3f} ms")
        table(records)
    st.subheader("Query history")
    if st.session_state.get("query_history"):
        st.dataframe(
            pd.DataFrame(st.session_state.query_history), hide_index=True, use_container_width=True
        )
        if st.button("Clear query history"):
            st.session_state.pop("query_history", None)
            st.rerun()
    else:
        st.caption(
            "Completed AVL queries will appear here with their bounds, result counts and measured times."
        )


def choose_entity(db, label, key, kind=None, preferred=None):
    q = st.text_input(
        "Filter " + label.lower(), key=key + "_filter", placeholder="Name, CIK or CUSIP"
    )
    cache = st.session_state.setdefault("entity_choices", {})
    cache_key = (db.period, db.revision, kind, type(db).__name__)
    if cache_key not in cache:
        for old in list(cache):
            if old[:2] != cache_key[:2]:
                del cache[old]
        cache[cache_key] = sorted(
            (n for n in nodes_of(db) if kind is None or n[0] == kind),
            key=lambda n: (
                n == ("S", "000000000"),
                db.labels.get(n, str(n[1])).casefold(),
                str(n[1]),
            ),
        )
    nodes = cache[cache_key]
    term = q.strip().casefold()
    if term:
        nodes = [
            n
            for n in nodes
            if term in db.labels.get(n, "").casefold() or term in str(n[1]).casefold()
        ]
        nodes.sort(
            key=lambda n: (
                (
                    0
                    if term in (db.labels.get(n, "").casefold(), str(n[1]).casefold())
                    else 1 if db.labels.get(n, "").casefold().startswith(term) else 2
                ),
                db.labels.get(n, "").casefold(),
                str(n[1]),
            )
        )
    choices = nodes[:100]
    if (
        preferred in nodes_of(db)
        and preferred not in choices
        and (kind is None or preferred[0] == kind)
    ):
        choices = [preferred] + choices
    current = st.session_state.get(key)
    if (
        current in nodes_of(db)
        and current not in choices
        and not term
        and (kind is None or current[0] == kind)
    ):
        choices = [current] + choices
    if not choices:
        st.info("No matching entities.")
        return None
    if preferred in choices:
        st.session_state[key] = preferred
    elif current not in choices:
        st.session_state[key] = choices[0]
    st.caption(f"{len(nodes):,} matches · up to 100 options shown; filter by name or identifier.")
    return st.selectbox(label, choices, format_func=db.label, key=key)


def graph_page(db):
    heading(
        "Research terminal / 05",
        "Investment network",
        "Explore reporting managers and the securities they hold.",
    )
    st.caption(
        "Undirected adjacency map (Section 25). A manager–security edge is a reported holding relationship, not a transfer of money."
    )
    g = db.graph
    if not g.adj:
        st.info("No records in this quarter.")
        return
    mode = st.radio(
        "Graph operation",
        [
            "Local network",
            "BFS path",
            "BFS traversal",
            "DFS traversal",
            "Connected components",
            "Shared securities",
        ],
        horizontal=True,
    )
    source = target = None
    if mode != "Connected components":
        a, b = st.columns(2)
        with a:
            source = choose_entity(
                db, "Start vertex", "graph_source", "M" if mode == "Shared securities" else None
            )
        if source is None:
            return
        if mode == "BFS path":
            with b:
                target = choose_entity(db, "Destination vertex", "graph_target")
            if target is None:
                return
    limit = st.slider("Maximum vertices to visualize", 5, 50, 15)
    key = (db.period, db.revision, mode, source, target)
    if mode == "Shared securities":
        st.caption(
            "Rank other reporting managers by the number of distinct securities shared with the selected manager. Multiple holding lines for the same security count once."
        )
        if st.button("Run algorithm", type="primary"):
            started = time.perf_counter()
            result = g.shared_managers(source, limit)
            st.session_state.shared_result = (key, limit, result, time.perf_counter() - started)
        saved = st.session_state.get("shared_result")
        if not saved or saved[:2] != (key, limit):
            return
        _, _, result, elapsed = saved
        st.caption(f"Calculated in {elapsed:.3f} seconds on the full active graph.")
        if not result:
            st.info("No other manager shares these securities.")
            return
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Rank": i + 1,
                        "Institution": db.label(n),
                        "Shared securities": count,
                        "Share of selected holdings (%)": round(
                            100 * count / len(g.adj[source]), 2
                        ),
                    }
                    for i, (count, n) in enumerate(result)
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )
        selected = st.selectbox(
            "Inspect shared securities with", [n for _, n in result], format_func=db.label
        )
        common = sorted(
            set(g.adj[source]) & set(g.adj[selected]),
            key=lambda n: g.adj[source][n].value,
            reverse=True,
        )
        shown = common[: max(1, limit - 2)]
        chart(
            network_figure(
                db,
                [source, selected] + shown,
                [(m, n) for m in (source, selected) for n in shown],
                "Common holdings · two-hop relationships",
            )
        )
        st.caption(
            f"Showing {len(shown)} of {len(common):,} common securities. This measures shared holdings, not transactions."
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Security": db.label(n),
                        "Selected manager USD": g.adj[source][n].value,
                        "Other manager USD": g.adj[selected][n].value,
                    }
                    for n in common
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )
        return
    if mode == "Local network":
        neighbors = sorted(g.adj[source], key=lambda n: g.adj[source][n].value, reverse=True)[
            : limit - 1
        ]
        chart(
            network_figure(
                db,
                [source] + neighbors,
                [(source, n) for n in neighbors],
                "Largest direct relationships",
                layout="local",
            )
        )
        st.caption(
            f"{db.label(source)} is connected to {len(g.adj[source]):,} distinct entities. Showing {len(neighbors)} largest relationships."
        )
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Neighbor": db.label(n),
                        "Reported USD": g.adj[source][n].value,
                        "Lines": g.adj[source][n].count,
                    }
                    for n in neighbors
                ]
            ),
            hide_index=True,
            use_container_width=True,
        )
        return
    if st.button("Run algorithm", type="primary"):
        with st.spinner("Traversing the active quarter adjacency map…"):
            started = time.perf_counter()
            if mode == "BFS path":
                result = g.shortest_path(source, target)
            elif mode == "BFS traversal":
                result = g.bfs(source)
            elif mode == "DFS traversal":
                result = g.dfs(source)
            else:
                result = sorted(g.components(), key=len, reverse=True)
            st.session_state.graph_result = (key, result, time.perf_counter() - started)
    saved = st.session_state.get("graph_result")
    if not saved or saved[0] != key:
        st.info(
            "Choose the vertices and run the algorithm. Results remain visible until the selection changes."
        )
        return
    _, result, elapsed = saved
    st.caption(
        f"Backend traversal: {elapsed:.3f} seconds. Visualizations show a bounded excerpt; the algorithm runs on the complete active graph."
    )
    if mode == "BFS path":
        path = result
        if not path:
            st.info("No connection in this quarter.")
            return
        st.metric("Minimum hops", len(path) - 1)
        st.write(" → ".join(db.label(n) for n in path))
        chart(
            network_figure(
                db, path, list(zip(path, path[1:])), "Shortest path · BFS", layout="path"
            )
        )
        st.caption(
            "Each consecutive pair is an observed holding relationship; the path minimizes the number of edges."
        )
    elif mode in ("BFS traversal", "DFS traversal"):
        if mode == "BFS traversal":
            order, dist, parent = result
            st.caption(
                "Section 26.1: FIFO queue, distance d and predecessor π. White = undiscovered, gray = discovered and pending, black = fully explored."
            )
            from collections import Counter

            levels = Counter(dist.values())
            st.dataframe(
                pd.DataFrame([{"Distance d": d, "Vertices": n} for d, n in sorted(levels.items())]),
                hide_index=True,
            )
            with st.expander("Queue progression · first 10 vertex expansions"):
                st.dataframe(
                    pd.DataFrame(bfs_steps(g, db.label, source, 10)),
                    hide_index=True,
                    use_container_width=True,
                )
        else:
            discovery, finish, parent = result
            order = list(discovery)
            st.caption(
                "Section 26.2: depth-first exploration from the selected source, backtracking, discovery d, finish f and predecessor π. Only reachable vertices are included in this traversal."
            )
            with st.expander("Discovery and finish events · first 20 timestamps"):
                events = [
                    {
                        "Time": t,
                        "Vertex": db.label(n),
                        "Event": "Discover (gray)" if kind == "d" else "Finish (black)",
                    }
                    for kind, items in [("d", discovery), ("f", finish)]
                    for n, t in items.items()
                    if t <= 20
                ]
                st.dataframe(
                    pd.DataFrame(sorted(events, key=lambda r: r["Time"])),
                    hide_index=True,
                    use_container_width=True,
                )
        a, b = st.columns(2)
        a.metric("Visited vertices", len(order))
        b.metric("Unreachable vertices", len(g.adj) - len(order))
        shown = order[:limit]
        chart(
            network_figure(
                db,
                shown,
                [(parent[n], n) for n in shown if parent[n] is not None],
                mode + " · predecessor tree",
                layout="tree",
            )
        )
        st.caption(
            f"First {len(shown)} vertices in discovery order; use the paginated result below for full traversal details."
        )
        size = 100
        page = st.number_input(
            "Traversal result page",
            1,
            max(1, (len(order) + size - 1) // size),
            key="traversal_page_"
            + mode
            + "_"
            + str(source)
            + "_"
            + db.period
            + "_"
            + str(db.revision),
        )
        start = (int(page) - 1) * size
        rows = traversal_rows(db.label, mode, result, start, size)
        st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    else:
        groups = result
        st.metric("Connected components", len(groups))
        if groups:
            chart(
                bar_figure(
                    [f"Component {i+1}" for i in range(min(15, len(groups)))],
                    [len(x) for x in groups[:15]],
                    "Largest connected components",
                    BLUE,
                    unit="vertices",
                )
            )
            group = groups[0][:limit]
            chosen = set(group)
            edges = [(u, v) for u in group if u[0] == "M" for v in g.adj[u] if v in chosen]
            chart(network_figure(db, group, edges, "Largest component excerpt"))
        st.dataframe(
            pd.DataFrame(
                [{"Component": i + 1, "Vertices": len(group)} for i, group in enumerate(groups)]
            ),
            hide_index=True,
        )


def explorer(db, preferred=None):
    heading(
        "Research terminal / 04",
        (
            "Institution explorer"
            if preferred == "Managers"
            else (
                "Security explorer"
                if preferred == "Securities"
                else "Institution & security explorer"
            )
        ),
        "Inspect the reported holdings relationships for an individual manager or security.",
    )
    period = db.period
    selected = st.session_state.pop("search_entity", None)
    entity_key = "explorer_entity_" + str(preferred)
    if preferred is not None:
        kind = preferred
    else:
        kind = st.radio("Explore", ["Managers", "Securities"], horizontal=True, key="explorer_kind")
    if (
        kind == "Securities"
        and selected is None
        and entity_key not in st.session_state
        and not st.session_state.get(entity_key + "_filter")
    ):
        selected = next(
            (n for _, n in db.top_nodes(period, "S", 10) if n != ("S", "000000000")), None
        )
    node = choose_entity(db, "Entity", entity_key, "M" if kind == "Managers" else "S", selected)
    if node is None:
        return
    if node == ("S", "000000000"):
        st.warning(
            "Placeholder CUSIP 000000000 groups multiple issuer names in the source filings. The amounts and relationships below are totals for that identifier, not a single identifiable security."
        )
    neighbors = neighbors_of(db, node)
    total = sum(e.value for e in neighbors.values())
    a, b = st.columns(2)
    a.metric("Reported share value", money(total))
    b.metric("Distinct connections", len(neighbors))
    top = sorted(neighbors, key=lambda n: neighbors[n].value, reverse=True)[:15]
    chart(
        bar_figure(
            [db.label(n) for n in top], [neighbors[n].value for n in top], "Top relationships", BLUE
        )
    )
    if top and total > 0 and neighbors[top[0]].value / total >= 0.9:
        st.caption(
            f"The largest relationship accounts for {neighbors[top[0]].value/total:.2%} of the reported total. The chart uses a linear USD scale; exact values for small bars are in the table below."
        )
    chart(
        network_figure(
            db,
            [node] + top,
            [(node, n) for n in top],
            "Entity neighborhood",
            layout="local",
            local_edges=neighbors,
        )
    )
    st.caption(
        "One selected manager connects to securities it reports holding, or one selected security connects to its reporting managers. Showing the largest direct relationships, not the entire network. Wider connections indicate larger reported values; hover for exact amounts and identifiers."
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Connected entity": db.label(n),
                    "Reported USD": neighbors[n].value,
                    "Holding lines": neighbors[n].count,
                }
                for n in top
            ]
        ),
        hide_index=True,
        use_container_width=True,
    )
    st.subheader("Reported value for selected periods")
    quarters = scope_periods()
    values = entity_history(db, node, total, quarters)
    chart(period_figure(quarters, values, db.period))
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Quarter": p,
                    "Reported value (USD)": (
                        f"{v:,}" if v is not None else "Not reported in included holdings"
                    ),
                }
                for p, v in zip(quarters, values)
            ]
        ),
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        "Missing observations are not zero. Changes reflect reported position values, not returns or net flows. Other quarters show original records."
    )
    match = price_history(market_prices(), node)
    if match:
        prices = market_prices()
        st.subheader("Monthly closing stock price")
        chart(market_figure(prices["months"], [match]))
        st.caption("Market price per share; not the manager’s monthly position value.")
    elif node[0] == "S":
        st.caption("No reliable price match; quarterly SEC history is shown above.")
    entity_activity_chart(db, node)


def analytics(db):
    heading(
        "Research terminal / 06",
        "Analytics & performance",
        "Order statistics, custom heap rankings and measured search timings.",
    )
    counts = db.bucket_counts()
    st.subheader("Holding lines by value bucket")
    chart(
        bar_figure(
            list(counts), list(counts.values()), "Value bucket counts", GREEN, unit="Holding lines"
        )
    )
    st.dataframe(
        pd.DataFrame(
            [{"Value bucket": label, "Holding lines": count} for label, count in counts.items()]
        ),
        hide_index=True,
        use_container_width=True,
    )
    field = st.selectbox("Measure", db.numeric_fields)
    stats = db.statistics(field)
    if not stats:
        st.info("Empty database.")
        return
    for col, (key, val) in zip(st.columns(4), stats.items()):
        col.metric(key.title(), f"{val:,.2f}")
    k = st.slider("Top K holding lines", 1, 100, 10)
    table(db.top_holdings(field, k))
    st.caption(
        "Median uses AVL subtree sizes; top managers and securities use a custom bounded min-heap."
    )
    if st.button("Compare AVL with linear search"):
        target = db.primary.select(len(db) - 1)[0]
        start = time.perf_counter()
        indexed = db.search(target)
        t1 = time.perf_counter() - start
        start = time.perf_counter()
        linear = next((r for r in db.storage.records() if r.holding_id == target), None)
        t2 = time.perf_counter() - start
        st.write(
            f"AVL: {t1*1000:.4f} ms | Linear: {t2*1000:.4f} ms | Same result: {indexed==linear}"
        )
        st.caption("One measured lookup, not a general speed guarantee.")


def data_source(db, info):
    heading(
        "Research terminal / 07",
        "Dataset and provenance",
        "Complete eligible share lines from the available bulk archives. All prepared data files are included.",
    )
    a, b, c = st.columns(3)
    a.metric("Bundled holding lines", f"{info['rows']:,}")
    b.metric("Available quarter ends", len(info["periods"]))
    c.metric("Active quarter records", f"{len(db):,}")
    st.caption("Dataset provenance covers the full bundled dataset, regardless of the selected period.")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Quarter end": p,
                    "Original rows": v["rows"],
                    "Reported share value (USD)": v["total_value"],
                    "Reporting managers": v["managers"],
                }
                for p, v in info["periods"].items()
            ]
        ),
        hide_index=True,
        use_container_width=True,
    )
    st.subheader("Filing amendments")
    st.json(info["amendments"])
    st.caption(info["scope"])
    st.subheader("Original SEC archives")
    st.dataframe(pd.DataFrame(info["archives"]), hide_index=True, use_container_width=True)
    st.markdown(f"[SEC Form 13F data and documentation]({SEC_PAGE})")
    if info["missing_periods"]:
        st.info(
            "Not included in the bundled archives: "
            + ", ".join(info["missing_periods"])
            + ". The supplied archives end in August 2026; subsequent filings and amendments are outside this dataset."
        )
    st.caption(
        "NPZ stores compact numeric columns; JSON stores manager, security and accession dictionaries. Original information-table IDs are recoverable exactly. No synthetic records are included. Session edits are not SEC filings."
    )


def trends(db):
    heading(
        "Research terminal",
        "Reporting activity & quarterly trends",
        "Explore filing activity and actual quarter-end values for the selected periods.",
    )
    info = st.session_state.manifest
    periods = scope_periods()
    activity = filing_activity()
    months = activity["months"]
    prices = market_prices()
    ticker = st.selectbox(
        "Monthly stock price",
        sorted(prices["stocks"]),
        index=sorted(prices["stocks"]).index("AAPL"),
        format_func=lambda t: f"{t} · {prices['stocks'][t]['name']}",
    )
    chart(market_figure(prices["months"], [(ticker, prices["stocks"][ticker]["close"])]))
    st.caption(
        "Last trading day of each month. Missing source prices remain missing; USD per share."
    )
    options = {
        "Holdings reports": ("filings", "Filings"),
        "Reporting managers": ("distinct_managers", "Managers"),
        "Reported securities": ("distinct_securities", "Securities"),
        "Share holding lines": ("security_lines", "Holding lines"),
        "Amendments": ("amendments", "Filings"),
    }
    mode = st.selectbox("Monthly measure", list(options))
    key, unit = options[mode]
    with st.container(border=True):
        chart(monthly_figure(months, [(mode, activity[key])], mode + " by filing month", unit))
    st.dataframe(
        pd.DataFrame(
            {
                "Filing month": months,
                "Reports": activity["filings"],
                "Managers": activity["distinct_managers"],
                "Securities": activity["distinct_securities"],
                "Share lines": activity["security_lines"],
                "Amendments": activity["amendments"],
                "Restatements": activity["restatements"],
                "New holdings amendments": activity["new_holdings"],
            }
        ),
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        "As-filed activity includes superseded reports and amendments. Share lines use valid CUSIPs, SH and no put/call; this is not the cleaned quarter database."
    )
    values = [
        quarter_value(db) if p == db.period else info["periods"][p]["total_value"] for p in periods
    ]
    counts = [len(db) if p == db.period else info["periods"][p]["rows"] for p in periods]
    with st.container(border=True):
        chart(quarterly_bars(periods, values, db.period))
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Quarter end": p,
                    "Holding lines": n,
                    "Reported USD": v,
                    "Change vs prior quarter (%)": change(v, values[i - 1]) if i else None,
                }
                for i, (p, n, v) in enumerate(zip(periods, counts, values))
            ]
        ),
        hide_index=True,
        use_container_width=True,
    )
    st.caption(
        "Values reflect reported positions and may overlap across managers."
    )


def compare(db):
    heading(
        "Research terminal",
        "Compare institutions or securities",
        "Compare two entities using the original quarterly disclosures and active-quarter edits.",
    )
    kind = st.radio(
        "Entity type", ["Securities", "Institutions"], horizontal=True, key="compare_kind"
    )
    st.caption(
        "Securities = investments issued by companies (e.g. Apple or NVIDIA). Institutions = managers reporting their own holdings. Select the exact name and identifier below."
    )
    a, b = st.columns(2)
    with a:
        one = choose_entity(db, "First entity", "compare_a", "M" if kind == "Institutions" else "S")
    with b:
        two = choose_entity(
            db, "Second entity", "compare_b", "M" if kind == "Institutions" else "S"
        )
    if one is None or two is None:
        return
    st.caption(f"Comparing {db.label(one)} with {db.label(two)}.")
    if one == two:
        st.info("Select two different entities to compare.")
        return
    periods = scope_periods()
    series = [entity_history(db, node, total_of(db, node), periods) for node in (one, two)]
    from ui.charts import comparison_figures

    names = [db.label(one), db.label(two)]
    for col, name, values in zip(st.columns(2), names, series):
        with col:
            col.markdown(
                metric_card(
                    name,
                    money(values[-1]) if values[-1] is not None else "Not reported",
                    f"Latest included quarter · {periods[-1]}",
                    "white",
                    "layers",
                ),
                unsafe_allow_html=True,
            )
    absolute, relative = comparison_figures(periods, names, series)
    with st.container(border=True):
        chart(absolute)
    if len(periods) > 1:
        with st.container(border=True):
            chart(relative)
    if kind == "Securities":
        prices = market_prices()
        matches = [price_history(prices, n) for n in (one, two)]
        if all(matches):
            with st.container(border=True):
                chart(
                    market_figure(prices["months"], matches, "Monthly closing prices · comparison")
                )
            st.dataframe(
                pd.DataFrame(
                    {"Month": prices["months"], **{ticker: values for ticker, values in matches}}
                ),
                hide_index=True,
                use_container_width=True,
            )
            st.caption(
                "Actual last-trading-day closing price in USD per share, not investment returns or aggregate holdings."
            )
        else:
            st.caption("Monthly price comparison unavailable for one or both selected CUSIPs.")
    activity = filing_activity()
    unit = "Filings" if one[0] == "M" else "Holding lines"
    with st.container(border=True):
        chart(
            monthly_figure(
                activity["months"],
                [(name, activity_series(activity, node)) for name, node in zip(names, (one, two))],
                f"Filing activity comparison · {scope_label()}",
                unit,
            )
        )
    st.caption(
        "Monthly counts reflect original filings, including amendments, not investment values or returns."
    )
    st.dataframe(
        pd.DataFrame(
            {
                "Filing month": activity["months"],
                names[0]: activity_series(activity, one),
                names[1]: activity_series(activity, two),
            }
        ),
        hide_index=True,
        use_container_width=True,
    )
    rows = []
    for i, p in enumerate(periods):
        a, b = series[0][i], series[1][i]
        rows.append(
            {
                "Quarter": p,
                names[0] + " (USD)": a,
                names[0] + " QoQ (%)": change(a, series[0][i - 1]) if i else None,
                names[1] + " (USD)": b,
                names[1] + " QoQ (%)": change(b, series[1][i - 1]) if i else None,
                "Difference (USD)": a - b if a is not None and b is not None else None,
            }
        )
    st.dataframe(pd.DataFrame(rows), hide_index=True, use_container_width=True)
    st.caption(
        "Security display names use the most frequent reported issuer name for each CUSIP in the active detail quarter. Missing observations are not zero. Relative changes, when shown, use the first included quarter, not investment returns."
    )


def reports(db, info):
    heading(
        "Research terminal",
        "Reports & data sources",
        "Technical documentation, measured results and the provenance of the included SEC data.",
    )
    root = Path(__file__).resolve().parents[1]
    st.download_button(
        "Download technical report (PDF)",
        (root / "report.pdf").read_bytes(),
        file_name="CapitalGraph_Report.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
    data_source(db, info)
    activity = filing_activity()
    st.subheader("Filing activity for selected periods")
    st.caption(
        f"{scope_label()} · unique holdings-report accessions, including amendments. Separate from quarter-end records."
    )
    st.dataframe(
        pd.DataFrame(
            {
                "Month": activity["months"],
                "Reports": activity["filings"],
                "Amendments": activity["amendments"],
            }
        ),
        hide_index=True,
        use_container_width=True,
    )


def settings():
    heading("Research terminal", "Settings", "Your display name is stored only for this session.")
    with st.form("settings_name"):
        name = st.text_input("Display name", st.session_state.display_name, max_chars=60)
        save = st.form_submit_button("Save name", type="primary")
    if save:
        st.session_state.display_name = name.strip() or "Guest"
        st.rerun()
    if st.button("Return to welcome screen"):
        st.session_state.pop("display_name", None)
        st.rerun()


def main():
    if not st.session_state.get("display_name"):
        welcome()
        return
    try:
        info = json.loads((DATA / "manifest.json").read_text())
        available = list(info["periods"])
        if not available or info["sampling"]:
            raise ValueError("Invalid full-data manifest.")
    except Exception as e:
        st.error(f"Unable to read bundled data: {e}")
        return
    st.session_state.manifest = info
    if "nav" not in st.session_state:
        st.session_state.nav = "Overview"
    with st.sidebar:
        st.markdown(
            f'<div class="cg-logo"><img src="data:image/png;base64,{logo_data()}" alt=""><div class="cg-brand">CapitalGraph</div></div>',
            unsafe_allow_html=True,
        )
        st.markdown(
            '<div class="cg-sidebar-caption">INSTITUTIONAL INVESTMENT INTELLIGENCE</div>',
            unsafe_allow_html=True,
        )
        for key, label, icon in NAV:
            if key == "Reports":
                st.divider()

            def select_page(target=key):
                st.session_state.nav = target

            st.button(
                label,
                icon=icon,
                key="nav_" + key,
                type="primary" if st.session_state.nav == key else "secondary",
                use_container_width=True,
                on_click=select_page,
            )
        st.divider()
        st.caption(f"Official SEC · {info['rows']:,} bundled lines")
        active = st.session_state.get("quarter_db")
        reset = st.button(
            "Restore original quarter data",
            use_container_width=True,
            disabled=active is None or active.revision == 0,
            help="Discard session-only insertions, modifications and deletions. Original SEC files are never changed.",
        )
    header_slot = st.container()
    a, b = st.columns([2.1, 1], vertical_alignment="center")
    with a:
        heading_slot = st.empty()
    with b:
        selection = st.selectbox(
            "Reporting period",
            [ALL_PERIODS, *available],
            index=0,
            key="full_quarter",
            format_func=lambda x: selection_label(x, available),
        )
        quarter = selection
        if selection == ALL_PERIODS:
            quarter = st.selectbox(
                "Quarter for allocation, entities and database operations",
                available,
                index=len(available) - 1,
                key="all_detail_quarter",
                format_func=quarter_label,
                help="Reported values and editable records belong to one quarter. History charts include all selected periods.",
            )
    page = st.session_state.nav
    if selection == ALL_PERIODS and page != "Overview":
        st.caption(f"Quarter-specific records and relationships: {quarter_label(quarter)}. History charts: all available periods.")
    if reset or (
        st.session_state.get("quarter_db") is not None
        and st.session_state.quarter_db.period != quarter
    ):
        st.session_state.pop("quarter_db", None)
        st.session_state.pop("overview_cache", None)
        st.session_state.pop("entity_choices", None)
        st.session_state.pop("graph_result", None)
        st.session_state.pop("shared_result", None)
        st.session_state.pop("last_query", None)
    light_pages = {
        "Overview",
        "Institutions",
        "Securities",
        "Trends",
        "Compare",
        "Reports",
        "Settings",
    }
    if page not in light_pages and st.session_state.get("quarter_db") is None:
        st.session_state.pop("quarter_db", None)
        st.session_state.pop("overview_cache", None)
        st.session_state.pop("entity_choices", None)
        st.session_state.pop("graph_result", None)
        st.session_state.pop("shared_result", None)
        st.session_state.pop("last_query", None)
        gc.collect()
        try:
            with st.spinner(f"Loading real SEC holdings and building AVL indexes for {quarter}…"):
                start = time.perf_counter()
                db = QuarterDB(quarter)
                if (
                    len(db) != info["periods"][quarter]["rows"]
                    or db.graph.total_value != info["periods"][quarter]["total_value"]
                ):
                    raise ValueError("Bundled quarter does not match manifest.")
                db.labels.update({("S", k): v for k, v in read_names(DATA)[quarter].items()})
                st.session_state.quarter_db = db
                st.session_state.elapsed = time.perf_counter() - start
        except Exception as e:
            st.error(f"Unable to load the bundled quarter: {e}")
            return
    db = st.session_state.get("quarter_db")
    if db is None or (page in light_pages and db.revision == 0):
        cached = st.session_state.get("quarter_summary")
        if cached is None or cached.period != quarter:
            cached = QuarterSummary(quarter, info, entity_totals(), DATA)
            st.session_state.quarter_summary = cached
        db = cached
        if st.session_state.get("quarter_db") is None:
            st.sidebar.caption(
                f"{len(db):,} quarter lines · indexes load on first database operation"
            )
        else:
            st.sidebar.caption(f"{len(db):,} active lines · indexes ready")
    else:
        st.sidebar.caption(
            f"{len(db):,} active lines · {st.session_state.elapsed:.1f} s initial build"
        )
    if ("S", "000000000") in db.labels:
        db.labels[("S", "000000000")] = "Unidentified securities · placeholder CUSIP"
    st.sidebar.markdown(
        '<div class="cg-sidebar-note">Changing quarters discards session edits. Restore reloads original records.</div><div class="cg-credit">© 2026 Lilit Karapetyan</div>',
        unsafe_allow_html=True,
    )
    with header_slot:
        topbar(db, info, page, heading_slot)
    if page != "Overview":
        heading_slot.markdown(
            '<div class="cg-status"><i class="cg-dot"></i>SEC Form 13F · Real disclosed holdings</div>',
            unsafe_allow_html=True,
        )
    if page == "Reports":
        reports(db, info)
    elif page == "Settings":
        settings()
    elif page == "Institutions":
        explorer(db, "Managers")
    elif page == "Securities":
        explorer(db, "Securities")
    else:
        {
            "Overview": overview,
            "Holdings": records_page,
            "AVL queries": range_page,
            "Network": graph_page,
            "Analytics": analytics,
            "Trends": trends,
            "Compare": compare,
        }[page](db)


if __name__ == "__main__":
    main()
