"""Prepares historical readings and draws the charts."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go

from . import config as c
from .readings import Reading
from .ui import CARD, CYAN, MUTED, ORANGE, PANEL, RED, TEXT

COLUMNS = {
    "level": "Water level (%)",
    "temperature": "Temperature (°C)",
    "humidity": "Humidity (%)",
    "water_sensor": "Water sensor (analog value)",
    "distance": "Distance (cm)",
}
MAX_POINTS = 1500
# A pause longer than this is drawn as a gap, not bridged by a line.
GAP = pd.Timedelta(seconds=c.STALE_AFTER_S)


def to_frame(readings: list[Reading], tz) -> pd.DataFrame:
    """One row per entry, indexed by local time. Invalid values stay empty."""
    frame = pd.DataFrame(
        [[getattr(r, name) for name in COLUMNS] for r in readings],
        columns=list(COLUMNS),
        index=pd.DatetimeIndex([r.at for r in readings], tz="UTC", name="time"),
        dtype="float64",
    )
    return frame[~frame.index.duplicated(keep="last")].sort_index().tz_convert(tz)


def for_plot(frame: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    """Shortens long histories to medians and marks gaps. Returns the data and a caption."""
    if len(frame) > MAX_POINTS:
        span = (frame.index[-1] - frame.index[0]).total_seconds()
        minutes = max(1, -(-int(span) // (60 * MAX_POINTS)))
        # Intervals without data stay empty and appear as gaps.
        bins = frame.resample(f"{minutes}min")
        binned = bins.median()
        # The highest value, so that a short leak stays visible.
        binned["water_sensor"] = bins["water_sensor"].max()
        return binned, (
            f"Each point covers {minutes} min of readings: the median, or the highest value for the water sensor."
        )
    pauses = frame.index.to_series().diff() > GAP
    if pauses.any():
        breaks = pd.DataFrame(
            float("nan"), index=frame.index[pauses] - pd.Timedelta(seconds=1), columns=frame.columns
        )
        frame = pd.concat([frame, breaks]).sort_index()
    return frame, "Each point is one reading."


def line_chart(data: pd.Series, title: str, unit: str, digits: int, height: int = 290) -> go.Figure:
    name = data.name
    figure = go.Figure(
        go.Scatter(
            x=data.index.tz_localize(None),
            y=data,
            mode="lines+markers" if data.count() <= 150 else "lines",
            line={"color": CYAN, "width": 2},
            marker={"size": 5},
            connectgaps=False,
            hovertemplate=f"<b>%{{y:.{digits}f}}{unit}</b><br>%{{x|%d %b %Y, %H:%M:%S}}<extra></extra>",
        )
    )
    limits = {
        "level": ((c.HIGH_LEVEL, "High", ORANGE), (c.LOW_LEVEL, "Low", RED)),
        "water_sensor": ((c.WATER_THRESHOLD, "Possible leak", RED),),
    }.get(name, ())
    for value, label, color in limits:
        figure.add_hline(
            y=value,
            line={"color": color, "width": 1.5, "dash": "dash"},
            annotation={"text": f"{label} {value:g}{unit}", "font": {"color": TEXT, "size": 12}},
            annotation_position="top left",
        )
    axis = {"gridcolor": PANEL, "linecolor": PANEL, "zeroline": False, "tickfont": {"color": MUTED}, "automargin": True}
    figure.update_layout(
        title={"text": title, "font": {"size": 16, "color": TEXT}, "x": 0.02, "xanchor": "left"},
        height=height,
        margin={"l": 64, "r": 20, "t": 48, "b": 64},
        font={"family": "Source Sans, Source Sans Pro, sans-serif"},
        paper_bgcolor=CARD,
        plot_bgcolor=CARD,
        showlegend=False,
        hovermode="x",
        hoverlabel={"bgcolor": PANEL, "font": {"color": TEXT}},
        xaxis={**axis, "title": {"text": "Time", "font": {"color": MUTED}}, "nticks": 6, "tickformat": "%H:%M<br>%d %b"},
        yaxis={**axis, "title": {"text": COLUMNS[name], "font": {"color": MUTED}}},
    )
    if name == "level":
        figure.update_yaxes(range=[0, 104])
    elif name == "water_sensor":
        top = max(data.max() if data.notna().any() else 0, c.WATER_THRESHOLD)
        figure.update_yaxes(range=[0, top * 1.2])
    return figure
