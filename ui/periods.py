from datetime import date
from calendar import month_abbr

ALL_PERIODS = "all"


def quarter_label(period):
    end = date.fromisoformat(period)
    first = end.month - 2
    return f"Q{(end.month + 2) // 3} {end.year}  ·  {month_abbr[first]} – {month_abbr[end.month]} {end.year}"


def selected_quarters(selection, available):
    return list(available) if selection == ALL_PERIODS else [selection]


def selected_months(selection, available):
    months = []
    for period in selected_quarters(selection, available):
        end = date.fromisoformat(period)
        months.extend(
            f"{end.year:04d}-{month:02d}" for month in range(end.month - 2, end.month + 1)
        )
    return months


def selection_label(selection, available):
    if selection != ALL_PERIODS:
        return quarter_label(selection)
    months = selected_months(selection, available)
    start = date.fromisoformat(months[0] + "-01")
    end = date.fromisoformat(months[-1] + "-01")
    return (
        f"All available periods  ·  {month_abbr[start.month]} {start.year}"
        f" – {month_abbr[end.month]} {end.year}"
    )


def combined_counts(periods, info, totals, active_period, active_nodes, active_rows, active_edges):
    nodes = list(active_nodes)
    entities = {
        kind: len(
            {key for p in periods if p != active_period for key in totals[p][kind]}
            | {str(n[1]) for n in nodes if n[0] == kind}
        )
        for kind in ("M", "S")
    }
    rows = sum(active_rows if p == active_period else info[p]["rows"] for p in periods)
    edges = sum(active_edges if p == active_period else info[p]["edges"] for p in periods)
    return entities["M"], entities["S"], rows, edges


def month_positions(source_months, months):
    allowed = set(months)
    return [i for i, month in enumerate(source_months) if month in allowed]


def slice_activity(activity, months):
    positions = month_positions(activity["months"], months)
    result = dict(activity)
    for key, values in activity.items():
        if isinstance(values, list) and len(values) == len(activity["months"]):
            result[key] = [values[i] for i in positions]
    for key in ("managers", "securities"):
        result[key] = {name: [values[i] for i in positions] for name, values in activity[key].items()}
    return result


def slice_prices(prices, months):
    positions = month_positions(prices["months"], months)
    return {
        **prices,
        "months": [prices["months"][i] for i in positions],
        "stocks": {
            ticker: {
                **stock,
                "close": [stock["close"][i] for i in positions],
                "dates": [stock["dates"][i] for i in positions],
            }
            for ticker, stock in prices["stocks"].items()
        },
    }
