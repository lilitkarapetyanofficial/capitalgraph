import math
import plotly.graph_objects as go
from ui.presentation import money, history_timeline

GREEN, RED, BLUE, INK = "#388E3C", "#AB1717", "#001F3F", "#FFFFFF"
AQUA = "#A9CCD7"
VIOLET = GREEN
GOLD = RED
GRID = "#E5ECEA"


def style(fig, title, height=350):
    fig.update_layout(
        title=dict(
            text=title, x=0.03, y=0.96, font=dict(size=19, family="Georgia, serif", color="#102D43")
        ),
        template="plotly_white",
        paper_bgcolor=INK,
        plot_bgcolor=INK,
        height=height,
        font=dict(color="#102D43", size=12, family="Arial, sans-serif"),
        margin=dict(l=24, r=26, t=60, b=45),
        legend=dict(orientation="h", y=-0.15),
    )
    fig.update_xaxes(
        gridcolor=GRID, automargin=True, zerolinecolor=GRID, tickfont=dict(color="#536777", size=11)
    )
    fig.update_yaxes(
        gridcolor=GRID, automargin=True, zerolinecolor=GRID, tickfont=dict(color="#536777", size=11)
    )
    return fig


def network_figure(db, nodes, edges, title, layout="network", local_edges=None):
    from html import escape

    nodes = list(dict.fromkeys(nodes))
    chosen = set(nodes)
    edges = [(u, v) for u, v in edges if u in chosen and v in chosen]
    pos = {}
    if layout == "path":
        pos = {n: (i, 0) for i, n in enumerate(nodes)}
    elif layout == "tree":
        depth = {nodes[0]: 0} if nodes else {}
        for u, v in edges:
            depth[v] = depth.get(u, 0) + 1
        groups = {}
        for n in nodes:
            groups.setdefault(depth.get(n, 0), []).append(n)
        for d, group in groups.items():
            for i, n in enumerate(group):
                pos[n] = ((i + 1) / (len(group) + 1), -d)
    elif layout == "local":
        if nodes:
            pos[nodes[0]] = (0, 0)
        for i, n in enumerate(nodes[1:]):
            angle = math.pi / 2 - 2 * math.pi * i / max(1, len(nodes) - 1)
            pos[n] = (math.cos(angle), math.sin(angle))
    else:
        for kind, x in [("M", 0), ("S", 1)]:
            group = [n for n in nodes if n[0] == kind]
            for i, n in enumerate(group):
                pos[n] = (x, 1 - (i + 1) / (len(group) + 1))
    if layout == "local" and nodes and local_edges is None:
        local_edges = db.graph.adj[nodes[0]]
    x, y = [], []
    for u, v in edges:
        x.extend([pos[u][0], pos[v][0], None])
        y.extend([pos[u][1], pos[v][1], None])
    fig = go.Figure()
    if layout == "local" and local_edges:
        maximum = max((local_edges[n].value for n in nodes[1:] if n in local_edges), default=0)
        for u, v in edges:
            edge = local_edges[v if u == nodes[0] else u]
            ratio = math.log1p(edge.value) / math.log1p(maximum) if maximum else 0
            fig.add_trace(
                go.Scatter(
                    x=[pos[u][0], pos[v][0]],
                    y=[pos[u][1], pos[v][1]],
                    mode="lines",
                    line=dict(color="rgba(89,137,151,.56)", width=1.8 + 3.2 * ratio),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )
    else:
        fig.add_trace(
            go.Scatter(
                x=x,
                y=y,
                mode="lines",
                line=dict(color="#87AAB9", width=2.5),
                hoverinfo="skip",
                showlegend=False,
            )
        )
    for kind, color, name in [("M", GREEN, "Managers"), ("S", BLUE, "Securities")]:
        group = [n for n in nodes if n[0] == kind]
        labels = []
        hover = []
        positions = []
        for n in group:
            label = db.label(n)
            short = label.rsplit(" (", 1)[0]
            labels.append(
                escape(short if len(short) <= 23 else short[:21] + "…")
                if len(nodes) <= 20 or n == nodes[0]
                else ""
            )
            details = escape(label)
            if layout == "local" and n != nodes[0]:
                edge = local_edges[n]
                details += (
                    f"<br>Reported value: {money(edge.value)}<br>Holding lines: {edge.count:,}"
                )
            hover.append(details)
            positions.append(
                ("middle right" if pos[n][0] >= 0 else "middle left")
                if layout == "local" and n != nodes[0]
                else (
                    "top center"
                    if layout in ("local", "path", "tree")
                    else "middle left" if kind == "M" else "middle right"
                )
            )
        fig.add_trace(
            go.Scatter(
                x=[pos[n][0] for n in group],
                y=[pos[n][1] for n in group],
                mode="markers+text",
                text=labels,
                textposition=positions,
                textfont=dict(size=12, color="#102D43"),
                hovertext=hover,
                hoverinfo="text",
                name=name,
                marker=dict(
                    size=[
                        (
                            42
                            if layout == "local" and n == nodes[0]
                            else 24 if len(nodes) <= 20 else 17
                        )
                        for n in group
                    ],
                    color=color,
                    opacity=1,
                    line=dict(width=3, color="#E1EDF0" if kind == "S" else "#CBE6CC"),
                ),
            )
        )
    height = (
        530
        if layout == "local"
        else (
            max(350, min(800, 95 + 38 * len(set(y) - {None})))
            if layout == "tree"
            else 330 if layout == "path" else max(390, min(760, 24 * len(nodes)))
        )
    )
    style(fig, title, height)
    fig.update_xaxes(
        visible=False,
        range=(
            [-1.65, 1.65]
            if layout == "local"
            else (
                [-0.5, 1.5]
                if layout == "network"
                else [-0.18, 1.18] if layout == "tree" else [-0.65, max(1, len(nodes) - 1) + 0.65]
            )
        ),
    )
    fig.update_yaxes(
        visible=False,
        range=[-1.23, 1.25] if layout == "local" else [-0.5, 0.5] if layout == "path" else None,
    )
    fig.update_layout(
        margin=dict(l=45, r=45, t=70, b=55), dragmode="pan", legend=dict(orientation="h", y=-0.06)
    )
    return fig


def bar_figure(labels, values, title, color=VIOLET, percent=False, unit=None):
    names = list(reversed(labels))
    vals = list(reversed(values))
    keys = [str(i) for i in range(len(names))]
    shortened = [name if len(name) <= 25 else name[:22] + "…" for name in names]
    fig = go.Figure(
        go.Bar(
            x=vals,
            y=keys,
            customdata=names,
            orientation="h",
            marker_color=color,
            hovertemplate=(
                "%{customdata}<br>%{x:,.0f} vertices<extra></extra>"
                if unit == "vertices"
                else (
                    "%{customdata}<br>%{x:,.0f} holding lines<extra></extra>"
                    if unit == "Holding lines"
                    else (
                        "%{customdata}<br>%{x:.4f}%<extra></extra>"
                        if percent
                        else "%{customdata}<br>$%{x:,.0f}<extra></extra>"
                    )
                )
            ),
        )
    )
    style(fig, title, max(350, 105 + 30 * len(names)))
    fig.update_layout(bargap=0.35)
    fig.update_xaxes(
        title=(
            "Vertices"
            if unit == "vertices"
            else (
                "Holding lines"
                if unit == "Holding lines"
                else "Share of quarter total" if percent else "Reported USD"
            )
        ),
        rangemode="tozero",
        ticksuffix="%" if percent else "",
        tickformat=".2f" if percent else "~s",
    )
    fig.update_yaxes(
        type="category", showgrid=False, tickmode="array", tickvals=keys, ticktext=shortened
    )
    return fig


def period_figure(periods, values, selected=None):
    fig = go.Figure(
        go.Scatter(
            x=periods,
            y=values,
            mode="lines+markers",
            line=dict(color=GREEN, width=3),
            marker=dict(
                size=[10 if p == selected else 7 for p in periods],
                color=GREEN,
                line=dict(color="white", width=1),
            ),
            fill="tozeroy",
            fillcolor="rgba(56,142,60,0.11)",
            connectgaps=False,
            hovertemplate="%{x}<br>$%{y:,.0f}<extra></extra>",
        )
    )
    style(fig, "Reported share value by quarter", 350)
    fig.update_yaxes(title="Reported USD", rangemode="tozero", tickformat="~s", tickprefix="$")
    fig.update_xaxes(type="category", showgrid=False)
    return fig


def trend_figure(periods, values, counts, selected=None, measure="Change"):
    if measure == "Value":
        fig = period_figure(periods, values, selected)
        fig.update_layout(title=None, height=275, margin=dict(l=15, r=14, t=12, b=36))
        return fig
    fig = go.Figure()
    for series, label, color, fill in [
        (values, "Reported value", GREEN, "rgba(56,142,60,.12)"),
        (counts, "Holding lines", AQUA, "rgba(169,204,215,.24)"),
    ]:
        baseline = series[0] if series else None
        y = [
            (v - baseline) / baseline * 100 if baseline and v is not None else None for v in series
        ]
        fig.add_trace(
            go.Scatter(
                x=periods,
                y=y,
                name=label,
                mode="lines+markers",
                line=dict(color=color, width=3),
                marker=dict(size=7),
                fill="tozeroy",
                fillcolor=fill,
                connectgaps=False,
                hovertemplate="%{x}<br>%{y:+.2f}%<extra>" + label + "</extra>",
            )
        )
    style(fig, "", 275)
    fig.update_layout(
        margin=dict(l=15, r=14, t=12, b=44),
        legend=dict(orientation="h", y=-0.25, x=0),
        hovermode="x unified",
    )
    fig.update_yaxes(ticksuffix="%", title=None, zeroline=True)
    fig.update_xaxes(
        type="category", showgrid=False, tickvals=periods, ticktext=[p[:7] for p in periods]
    )
    return fig


def allocation_figure(labels, values, total):
    from html import escape

    if total <= 0 or not values:
        return style(go.Figure(), "Security allocation", 300)
    pairs = sorted(zip(labels, values), key=lambda item: item[1], reverse=True)[:3]
    other = total - sum(v for _, v in pairs)
    if other > 0:
        pairs.append(("All other securities", other))
    pairs.sort(key=lambda item: item[1], reverse=True)
    labels = [label for label, value in pairs]
    values = [value for label, value in pairs]
    colors = [GREEN, BLUE, RED, AQUA][: len(pairs)]
    fig = go.Figure(
        go.Pie(
            labels=labels,
            values=values,
            hole=0.68,
            sort=False,
            textinfo="none",
            direction="clockwise",
            rotation=0,
            marker=dict(colors=colors, line=dict(color="white", width=2)),
            hovertemplate="%{label}<br>$%{value:,.0f}<br>%{percent:.2%}<extra></extra>",
            showlegend=False,
            domain=dict(x=[0.02, 0.60], y=[0.08, 0.92]),
        )
    )
    style(fig, "", 300)
    annotations = [
        dict(
            text=f'<b>{money(total)}</b><br><span style="font-size:10px;color:#536777">Reported value</span>',
            x=0.31,
            y=0.5,
            xanchor="center",
            yanchor="middle",
            align="center",
            showarrow=False,
            font=dict(size=19, color=GREEN),
            xref="paper",
            yref="paper",
        )
    ]
    for i, (label, value, color) in enumerate(zip(labels, values, colors)):
        short = escape(label if len(label) <= 24 else label[:22] + "…")
        annotations.append(
            dict(
                text=f'<span style="color:{color}">●</span> {short}<br><b>{value/total:.2%}</b>',
                x=0.63,
                y=0.85 - i * 0.23,
                showarrow=False,
                xanchor="left",
                align="left",
                font=dict(size=11, color=BLUE),
                xref="paper",
                yref="paper",
            )
        )
    fig.update_layout(margin=dict(l=4, r=4, t=10, b=10), annotations=annotations)
    return fig


def concentration_figure(labels, values, total):

    if total <= 0 or not values:
        fig = style(go.Figure(), "Security concentration", 365)
        fig.add_annotation(
            text="No positive reported value",
            showarrow=False,
            x=0.5,
            y=0.5,
            xref="paper",
            yref="paper",
        )
        return fig, 0.0
    shares = [100 * v / total for v in values]
    return (
        bar_figure(labels, shares, "Top securities · share of quarter total", GOLD, percent=True),
        100 * sum(values) / total,
    )


def comparison_figures(periods, names, series):
    absolute = go.Figure()
    relative = go.Figure()
    for name, values, color in zip(names, series, (GREEN, BLUE)):
        absolute.add_trace(
            go.Bar(
                x=periods,
                y=values,
                name=name,
                marker_color=color,
                hovertemplate="%{x}<br>$%{y:,.0f}<extra>%{fullData.name}</extra>",
            )
        )
        baseline = values[0] if values else None
        changes = [
            100 * (v - baseline) / baseline if baseline and v is not None else None for v in values
        ]
        relative.add_trace(
            go.Scatter(
                x=periods,
                y=changes,
                name=name,
                mode="lines+markers",
                line=dict(color=color, width=3),
                marker=dict(size=9),
                connectgaps=False,
                hovertemplate="%{x}<br>%{y:+.2f}%<extra>%{fullData.name}</extra>",
            )
        )
    style(absolute, "Reported values · absolute comparison", 365)
    absolute.update_layout(
        barmode="group", hovermode="x unified", legend=dict(orientation="h", y=-0.20)
    )
    absolute.update_yaxes(tickprefix="$", tickformat="~s", rangemode="tozero")
    style(relative, "Relative change from December 2025", 340)
    relative.update_layout(hovermode="x unified", legend=dict(orientation="h", y=-0.20))
    relative.update_yaxes(ticksuffix="%", zeroline=True, zerolinecolor="#A9CCD7")
    for fig in (absolute, relative):
        fig.update_xaxes(type="category", showgrid=False)
    return absolute, relative


def monthly_figure(months, series, title="", unit="Filings", compact=False):
    from datetime import datetime

    ticks = [datetime.strptime(m, "%Y-%m").strftime("%b %y") for m in months]
    fig = go.Figure()
    colors = [GREEN, BLUE, RED, AQUA]
    for i, (name, values) in enumerate(series):
        fig.add_trace(
            go.Bar(
                x=months,
                y=values,
                name=name,
                marker_color=(
                    [BLUE if m.startswith("2025") else GREEN for m in months]
                    if len(series) == 1
                    else colors[i % 4]
                ),
                marker_line_width=0,
                text=(
                    [f"{v:,}" if v is not None else "" for v in values]
                    if len(series) == 1
                    else None
                ),
                textposition="outside",
                cliponaxis=False,
                hovertemplate="%{x}<br>%{y:,} " + unit.lower() + "<extra>%{fullData.name}</extra>",
            )
        )
    style(fig, title, 275 if compact else 350)
    fig.update_layout(
        barmode="group",
        bargap=0.26,
        barcornerradius=4,
        showlegend=len(series) > 1,
        hovermode="x unified",
    )
    if compact:
        fig.update_layout(margin=dict(l=15, r=14, t=12, b=36))
    fig.update_xaxes(
        type="category",
        categoryorder="array",
        categoryarray=months,
        tickvals=months,
        ticktext=ticks,
        showgrid=False,
        tickangle=-40,
    )
    fig.update_yaxes(rangemode="tozero", title=None if compact else unit, tickformat=",d")
    maximum = max((v for _, values in series for v in values if v is not None), default=0)
    if maximum > 0:
        fig.update_yaxes(range=[0, maximum * 1.18])
    return fig


def quarterly_bars(periods, values, selected=None, compact=False):
    colors = [
        (
            BLUE
            if i == 0
            else RED if v is not None and values[i - 1] is not None and v < values[i - 1] else GREEN
        )
        for i, v in enumerate(values)
    ]
    fig = go.Figure(
        go.Bar(
            x=periods,
            y=values,
            marker_color=colors,
            text=[money(v) if v is not None else "" for v in values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="%{x}<br>$%{y:,.0f}<extra></extra>",
        )
    )
    style(fig, "" if compact else "Reported share value by quarter", 275 if compact else 350)
    fig.update_layout(barcornerradius=5)
    if compact:
        fig.update_layout(margin=dict(l=15, r=14, t=12, b=36))
    fig.update_xaxes(
        type="category", showgrid=False, tickvals=periods, ticktext=[p[:7] for p in periods]
    )
    fig.update_yaxes(
        rangemode="tozero",
        tickprefix="$",
        tickformat="~s",
        range=[0, max([v for v in values if v is not None] + [1]) * 1.2],
    )
    return fig


def history_figure(periods, values, months):
    points = history_timeline(periods, values, months)
    labels = [
        (
            (
                "Actual quarter end"
                if actual
                else f"Carried forward from {date}; not a monthly valuation"
            )
            if v is not None
            else "No value available"
        )
        for _, v, actual, date in points
    ]
    fig = go.Figure(
        go.Scatter(
            x=months,
            y=[v for _, v, _, _ in points],
            mode="lines+markers",
            line=dict(color=GREEN, width=2.6, shape="hv"),
            marker=dict(
                size=[10 if actual else 7 for _, _, actual, _ in points],
                symbol=["circle" if actual else "circle-open" for _, _, actual, _ in points],
                color=GREEN,
            ),
            customdata=labels,
            hovertemplate="%{x}<br>$%{y:,.0f}<br>%{customdata}<extra></extra>",
            connectgaps=False,
        )
    )
    style(fig, "Quarter history · monthly timeline", 340)
    fig.update_xaxes(
        type="category", tickmode="array", tickvals=months, ticktext=months, tickangle=-30
    )
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    return fig


def market_figure(months, series, title="Monthly closing stock price", compact=False):
    fig = go.Figure()
    for (name, values), color in zip(series, (GREEN, BLUE, RED, AQUA)):
        if compact:
            fig.add_trace(
                go.Bar(
                    x=months,
                    y=values,
                    name=name,
                    marker_color=[BLUE if m.startswith("2025") else GREEN for m in months],
                    hovertemplate="%{x}<br>$%{y:,.2f} per share<extra>%{fullData.name}</extra>",
                )
            )
            continue
        fig.add_trace(
            go.Scatter(
                x=months,
                y=values,
                name=name,
                mode="lines+markers",
                line=dict(color=color, width=2.8),
                marker=dict(size=7),
                connectgaps=False,
                fill="tozeroy" if len(series) == 1 else None,
                fillcolor="rgba(56,142,60,.10)",
                hovertemplate="%{x}<br>$%{y:,.2f} per share<extra>%{fullData.name}</extra>",
            )
        )
    style(fig, "" if compact else title, 275 if compact else 350)
    fig.update_layout(
        hovermode="x unified",
        showlegend=len(series) > 1,
        barcornerradius=4,
        margin=dict(l=18, r=16, t=12 if compact else 60, b=48),
    )
    fig.update_xaxes(
        type="category",
        tickvals=months,
        ticktext=[m[5:] + "/" + m[2:4] for m in months],
        showgrid=False,
    )
    fig.update_yaxes(
        tickprefix="$",
        title=None if compact else "USD per share",
        rangemode="tozero" if len(series) == 1 else "normal",
    )
    return fig
