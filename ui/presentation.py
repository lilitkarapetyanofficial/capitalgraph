from datetime import datetime
from html import escape
from ui.summary import nodes_of


def greeting(name, hour=None):
    if name == "Guest":
        return "Hi, Guest"
    if hour is None:
        hour = datetime.now().hour
    part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
    return f"Good {part}, {name}"


def money(value):
    for unit, scale in [("T", 10**12), ("B", 10**9), ("M", 10**6), ("K", 1000)]:
        if abs(value) >= scale:
            return f"${value/scale:,.2f}{unit}"
    return f"${value:,.0f}"


def change(current, previous):
    if current is None or previous is None or previous == 0:
        return None
    return (current - previous) / previous * 100


def find_entities(db, text, limit=30):
    text = text.strip().casefold()
    if not text:
        return []
    matches = []
    for node in nodes_of(db):
        label = db.labels.get(node, str(node[1])).casefold()
        code = str(node[1]).casefold()
        if text in label or text in code:
            rank = 0 if text == label or text == code else 1 if label.startswith(text) else 2
            matches.append((rank, label, str(node[1]), node))
    matches.sort()
    return [item[-1] for item in matches[:limit]]


NAV = [
    ("Overview", "Dashboard", ":material/home:"),
    ("Institutions", "Institutions", ":material/account_balance:"),
    ("Securities", "Securities", ":material/layers:"),
    ("Holdings", "Holdings", ":material/work:"),
    ("AVL queries", "AVL queries", ":material/manage_search:"),
    ("Analytics", "Analytics", ":material/monitoring:"),
    ("Network", "Network", ":material/hub:"),
    ("Trends", "Trends", ":material/trending_up:"),
    ("Compare", "Compare", ":material/swap_horiz:"),
    ("Reports", "Reports", ":material/description:"),
    ("Settings", "Settings", ":material/settings:"),
]


def icon_svg(name):
    icons = {
        "bank": '<path d="M3 9L12 3l9 6H3zM5 10v8m5-8v8m4-8v8m5-8v8M3 19h18v2H3z"/>',
        "layers": '<path d="m12 3 9 5-9 5-9-5 9-5zm-9 9 9 5 9-5M3 16l9 5 9-5"/>',
        "briefcase": '<rect x="3" y="7" width="18" height="14" rx="2"/><path d="M8 7V4h8v3M3 12h18m-11 0v3h4v-3"/>',
        "network": '<circle cx="12" cy="4" r="2.5"/><circle cx="4" cy="19" r="2.5"/><circle cx="20" cy="19" r="2.5"/><path d="m11 7-6 9m8-9 6 9M7 19h10"/>',
        "sun": '<path d="M3 19h18M6 15a6 6 0 0 1 12 0M12 2v3M3 7l2 2m14 0 2-2M1 14h3m16 0h3"/>',
    }
    return f'<svg viewBox="0 0 24 24" width="27" height="27" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{icons.get(name, "")}</svg>'


def metric_card(label, value, detail="", tone="white", symbol="", delta=None):
    sign = (
        "up"
        if delta is not None and delta > 0
        else "down" if delta is not None and delta < 0 else "flat"
    )
    return f'<div class="cg-metric {tone}"><div class="cg-symbol">{icon_svg(symbol)}</div><div class="cg-metric-body"><div class="cg-metric-label">{escape(label)}</div><div class="cg-value">{escape(value)}</div><div class="cg-detail {sign}">{escape(detail)}</div></div></div>'


def history_timeline(periods, values, months):
    snapshots = {
        (p[:7] if len(p) == 10 and p[4] == "-" else p): (p, v) for p, v in zip(periods, values)
    }
    result = []
    date, value = None, None
    for month in months:
        reported = month in snapshots
        if reported:
            date, value = snapshots[month]
        result.append((month, value, reported and value is not None, date))
    return result


def history_spark(periods, history, months, color):
    points = history_timeline(periods, history, months)
    valid = [v for _, v, _, _ in points if v is not None]
    if not valid:
        return "—"
    lo, hi = min(valid), max(valid)
    width = 336 if len(months) > 4 else 140
    step = (width - 20) / max(1, len(months) - 1)
    coords = [
        (10 + i * step, 33 - 24 * (v - lo) / (hi - lo or 1)) if v is not None else None
        for i, (_, v, _, _) in enumerate(points)
    ]
    path = []
    last = None
    for point in coords:
        if point is None:
            last = None
            continue
        x, y = point
        path.append(f"M{x:.2f},{y:.2f}" if last is None else f"H{x:.2f} V{y:.2f}")
        last = point
    grid = "".join(
        f'<line x1="{10+i*step:.2f}" x2="{10+i*step:.2f}" y1="4" y2="38" stroke="#E3EBF2" stroke-width=".65"/>'
        for i in range(len(months))
    )
    dots = []
    for point, (month, value, reported, date) in zip(coords, points):
        if point is None:
            continue
        x, y = point
        detail = f"{month}: {money(value)} — " + (
            "actual quarter-end value"
            if reported
            else f"carried forward from {date}; no new monthly observation"
        )
        dots.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{3.1 if reported else 2.3}" fill="{color if reported else "white"}" stroke="{color}" stroke-width="1.3"><title>{escape(detail)}</title></circle>'
        )
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    labels = (
        "".join(
            f'<text x="{10+i*step:.2f}" y="49" text-anchor="middle" font-size="8" fill="#536777">{names[int(month[-2:])-1] if len(month)==7 and month[-2:].isdigit() else escape(month)}</text>'
            for i, month in enumerate(months)
        )
        if len(months) > 4
        else ""
    )
    ticks = "".join(
        f'<div><small>{escape(p[:7] if len(p)==10 else p)}</small><strong>{escape(money(v) if v is not None else "—")}</strong></div>'
        for p, v in zip(periods, history)
    )
    detail = "; ".join(
        f'{m}: {money(v) if v is not None else "not available"} ({"quarter end" if actual else "carried forward" if v is not None else "no value"})'
        for m, v, actual, _ in points
    )
    return f'<div class="cg-history-panel {"cg-history-year" if len(months)>4 else ""}"><svg viewBox="0 0 {width} {54 if labels else 40}" width="100%" role="img" aria-label="{escape(detail)}">{grid}<path d="{" ".join(path)}" fill="none" stroke="{color}" stroke-width="1.9" stroke-linejoin="round"/>{"".join(dots)}{labels}</svg><div class="cg-history-ticks" style="grid-template-columns:repeat({len(periods)},minmax(0,1fr))">{ticks}</div></div>'


def price_spark(months, values, ticker):
    valid = [v for v in values if v is not None]
    if not valid:
        return "Price history unavailable"
    color = "#388E3C"
    lo, hi = min(valid), max(valid)
    width = 336
    coords = [
        (
            (10 + i * (width - 20) / max(1, len(months) - 1), 33 - 24 * (v - lo) / (hi - lo or 1))
            if v is not None
            else None
        )
        for i, v in enumerate(values)
    ]
    path = []
    dots = []
    last = None
    for point, month, value in zip(coords, months, values):
        if point is None:
            last = None
            continue
        x, y = point
        path.append(f'{"M" if last is None else "L"}{x:.2f},{y:.2f}')
        dots.append(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="2.7" fill="{color}"><title>{escape(month)}: ${value:,.2f}</title></circle>'
        )
        last = point
    ticks = "".join(
        f'<div><small>{escape(m)}</small><strong>{"—" if v is None else f"${v:,.2f}"}</strong></div>'
        for m, v in zip(months, values)
    )
    return f'<div class="cg-history-panel cg-history-year"><small>{escape(ticker)} · USD per share</small><svg viewBox="0 0 {width} 40" width="100%" role="img" aria-label="Monthly closing stock prices"><path d="{" ".join(path)}" fill="none" stroke="{color}" stroke-width="2.1" stroke-linejoin="round"/>{"".join(dots)}</svg><div class="cg-history-ticks" style="grid-template-columns:repeat({min(6,len(months))},minmax(0,1fr));row-gap:6px">{ticks}</div></div>'


def holdings_table(rows, periods=None, months=None, prices=None):
    headings = [
        "Security / CUSIP",
        "Reported value",
        "Share of total",
        "Quarter change",
        "Baseline change",
        "Quarter history",
    ]
    if prices is not None:
        headings[-1] = (
            "12-month price history / quarterly fallback"
            if len(prices["months"]) == 12 else "Selected price history / quarterly fallback"
        )
    parts = ['<div class="cg-table-wrap"><table class="cg-table"><thead><tr>']
    parts.extend(f"<th>{escape(h)}</th>" for h in headings)
    parts.append("</tr></thead><tbody>")
    for row in rows:
        label, code, value, share, delta, history = row[:6]
        baseline = row[6] if len(row) > 6 else change(value, history[0]) if history else None
        baseline_sign = (
            "up"
            if baseline is not None and baseline > 0
            else "down" if baseline is not None and baseline < 0 else "flat"
        )
        baseline_text = "—" if baseline is None else f"{baseline:+.2f}%"
        sign = (
            "up"
            if delta is not None and delta > 0
            else "down" if delta is not None and delta < 0 else "flat"
        )
        delta_text = "—" if delta is None else f"{delta:+.2f}%"
        dates = periods or [f"Quarter {i+1}" for i in range(len(history))]
        spark = history_spark(
            dates,
            history,
            months or [p[:7] if len(p) == 10 and p[4] == "-" else p for p in dates],
            "#AB1717" if sign == "down" else "#388E3C",
        )
        if prices is not None:
            from data.market_prices import price_history

            match = price_history(prices, ("S", code))
            spark = (
                price_spark(prices["months"], match[1], match[0])
                if match
                else "<small>Price match unavailable · reported quarters only</small>"
                + history_spark(dates, history, [p[:7] for p in dates], "#388E3C")
            )
        parts.append(
            f'<tr><td><div class="cg-security"><span class="cg-issuer-icon">{escape(label[:1].upper())}</span><div><strong>{escape(label)}</strong><small>{escape(str(code))}</small></div></div></td><td>{escape(money(value))}</td><td>{share:.2f}%</td><td class="{sign}">{delta_text}</td><td class="{baseline_sign}">{baseline_text}</td><td>{spark}</td></tr>'
        )
    parts.append("</tbody></table></div>")
    return "".join(parts)


def traversal_rows(label, mode, result, start=0, size=100):
    if mode == "BFS traversal":
        order, distance, parent = result
        return [
            {
                "Order": i + 1,
                "Vertex": label(n),
                "Distance d": distance[n],
                "Predecessor π": label(parent[n]) if parent[n] is not None else "NIL",
                "Color": "Black",
            }
            for i, n in enumerate(order[start : start + size], start)
        ]
    discovery, finish, parent = result
    order = list(discovery)
    return [
        {
            "Order": i + 1,
            "Vertex": label(n),
            "Discovery d": discovery[n],
            "Finish f": finish[n],
            "Predecessor π": label(parent[n]) if parent[n] is not None else "NIL",
            "Color": "Black",
        }
        for i, n in enumerate(order[start : start + size], start)
    ]


def bfs_steps(graph, label, source, limit=10):
    queue = [source]
    seen = {source}
    front = 0
    rows = []
    while front < len(queue) and front < limit:
        u = queue[front]
        front += 1
        new = []
        for v in graph.adj[u]:
            if v not in seen:
                seen.add(v)
                queue.append(v)
                new.append(v)
        pending = queue[front:]
        rows.append(
            {
                "Step": front,
                "Explored (black)": label(u),
                "Newly discovered (gray)": len(new),
                "Queue size": len(pending),
                "Queue front (first 3)": " → ".join(label(v) for v in pending[:3]) or "Empty",
                "White remaining": len(graph.adj) - len(seen),
            }
        )
    return rows


def accept_welcome(state, guest=False):
    name = "Guest" if guest else state.get("welcome_input", "").strip()
    if not name:
        state["welcome_error"] = "Enter your name or continue as guest."
        return False
    state["display_name"] = name
    state["nav"] = "Overview"
    state.pop("welcome_error", None)
    return True
