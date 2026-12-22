"""HTML for the dashboard: styles, header, tank drawing and cards."""

from __future__ import annotations

from base64 import b64encode
from html import escape

from . import config as c
from .readings import Reading, level_status, water_sensor_status

CYAN, BLUE = "#08BDEB", "#087FC5"
GREEN, ORANGE, RED = "#21C77A", "#F5A623", "#F04452"
TEXT, MUTED = "#F2F6FC", "#A9BACB"
CARD, PANEL = "#1D2B40", "#24364D"

NO_READING = "Invalid / No Reading"
STATUS_COLOR = {
    "Low": RED,
    "Normal": GREEN,
    "High": ORANGE,
    "Dry": GREEN,
    "Water Detected": ORANGE,
    "Possible Leak": RED,
    NO_READING: MUTED,
}
STATUS_ICON = {
    "Low": "▼",
    "Normal": "●",
    "High": "▲",
    "Dry": "●",
    "Water Detected": "◆",
    "Possible Leak": "▲",
    NO_READING: "–",
}

STYLES = f"""<style>
.block-container {{ max-width: 1280px; padding-top: 2rem; padding-bottom: 3rem; }}
.wt {{ color: {TEXT}; }}
.wt-header {{ display:flex; flex-wrap:wrap; gap:16px; justify-content:space-between; align-items:flex-end; }}
.wt-header h1 {{ font-size:clamp(1.35rem,3.2vw,2rem); font-weight:700; letter-spacing:.02em; line-height:1.2; margin:0; padding:0; color:{TEXT}; }}
.wt-header p {{ margin:6px 0 0; color:{MUTED}; }}
.wt-bar {{ display:flex; flex-wrap:wrap; gap:8px 28px; background:{CARD}; border-radius:12px; padding:14px 20px; margin-bottom:16px; }}
.wt-bar div {{ font-size:.92rem; }}
.wt-bar span {{ color:{MUTED}; margin-right:6px; }}
.wt-note {{ background:{CARD}; border-left:4px solid; border-radius:8px; padding:12px 16px; margin-bottom:16px; font-size:.95rem; }}
.wt-grid {{ display:grid; grid-template-columns:minmax(280px,1fr) 2fr; gap:16px; }}
.wt-cards {{ display:grid; grid-template-columns:repeat(2,minmax(0,1fr)); gap:16px; }}
.wt-card {{ background:{CARD}; border-radius:12px; padding:18px 20px; display:flex; flex-direction:column; gap:8px; }}
.wt-title {{ display:flex; align-items:center; gap:9px; color:{MUTED}; font-size:.92rem; font-weight:600; }}
.wt-icon {{ width:20px; height:20px; flex:none; }}
.wt-value {{ font-size:2.1rem; font-weight:700; line-height:1.15; }}
.wt-value small {{ font-size:1.05rem; font-weight:500; color:{MUTED}; margin-left:4px; }}
.wt-value.none {{ font-size:1.2rem; color:{MUTED}; line-height:2; }}
.wt-value.words {{ font-size:1.35rem; line-height:1.6; }}
.wt-sub {{ color:{MUTED}; font-size:.88rem; line-height:1.5; }}
.wt-status {{ font-weight:600; font-size:.95rem; }}
.wt-status i {{ font-style:normal; margin-right:6px; }}
.wt-track {{ height:10px; border-radius:5px; background:{PANEL}; overflow:hidden; }}
.wt-fill {{ height:100%; border-radius:5px; background:{CYAN}; }}
.wt-tank {{ align-items:center; }}
.wt-tank .wt-title {{ align-self:flex-start; }}
.wt-drawing {{ width:100%; max-width:330px; height:auto; }}
.wt-rules {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:16px; }}
@media (max-width:820px) {{ .wt-grid {{ grid-template-columns:1fr; }} }}
@media (max-width:480px) {{
  .wt-cards {{ grid-template-columns:1fr; }}
  .block-container {{ padding-left:1rem; padding-right:1rem; }}
}}
</style>"""

_PATHS = {
    "drop": '<path d="M12 3s6.5 7 6.5 11.5a6.5 6.5 0 0 1-13 0C5.5 10 12 3 12 3z"/>',
    "thermometer": '<path d="M14 14.500V5a2 2 0 0 0-4 0v9.500a4 4 0 1 0 4 0z"/><path d="M12 9v8"/>',
    "humidity": '<path d="M8 4s4 4.3 4 7.200a4 4 0 0 1-8 0C4 8.3 8 4 8 4z"/>'
    '<path d="M17 11s3.5 3.7 3.5 6.200a3.5 3.5 0 0 1-7 0C13.5 14.7 17 11 17 11z"/>',
    "sensor": '<rect x="5" y="3" width="14" height="7" rx="1.5"/><path d="M8 10v11M12 10v11M16 10v11"/>',
    "distance": '<path d="M12 3v18M8 7l4-4 4 4M8 17l4 4 4-4"/>',
    "pump": '<circle cx="11" cy="14" r="6"/><path d="M11 8V3h8M11 14l3-2M11 14l-3-2M11 14v3.5"/>',
}


def _image(svg: str, css_class: str, description: str) -> str:
    """Streamlit removes inline SVG from st.html, so drawings are embedded as images."""
    data = b64encode(svg.encode()).decode()
    return f'<img class="{css_class}" alt="{escape(description)}" src="data:image/svg+xml;base64,{data}">'


def icon(name: str) -> str:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="{CYAN}" stroke-width="1.8" '
        f'stroke-linecap="round" stroke-linejoin="round">{_PATHS[name]}</svg>'
    )
    return _image(svg, "wt-icon", "")


def header() -> str:
    return (
        '<div class="wt wt-header"><div><h1>SMART WATER TANK MONITORING SYSTEM</h1>'
        "<p>Real-Time IoT Monitoring Dashboard</p></div></div>"
    )


def status_bar(label: str, color: str, last_update: str, refresh: str) -> str:
    return (
        '<div class="wt wt-bar">'
        f'<div><span>System</span><b><i style="color:{color};font-style:normal;margin-right:3px">●</i> {escape(label)}</b></div>'
        f"<div><span>Last data</span><b>{escape(last_update)}</b></div>"
        f"<div><span>Auto-refresh</span><b>{escape(refresh)}</b></div></div>"
    )


def note(text: str, color: str) -> str:
    return f'<div class="wt wt-note" style="border-color:{color}" role="status">{escape(text)}</div>'


def _status(text: str) -> str:
    if text == NO_READING:  # the value above already says so
        return ""
    return (
        f'<div class="wt-status"><i style="color:{STATUS_COLOR[text]}">{STATUS_ICON[text]}</i>{escape(text)}</div>'
    )


def _card(icon_name: str, title: str, body: str) -> str:
    return f'<div class="wt-card"><div class="wt-title">{icon(icon_name)}{escape(title)}</div>{body}</div>'


def _value(value: float | None, unit: str, digits: int = 1) -> str:
    if value is None:
        return f'<div class="wt-value none">{NO_READING}</div>'
    return f'<div class="wt-value">{value:.{digits}f}<small>{unit}</small></div>'


def tank(level: float | None) -> str:
    """One cylinder drawn to the real tank's proportions (16 cm wide, 16.5 cm high)."""
    left, width, top = 40, 190, 58
    height = width * c.TANK_HEIGHT_CM / c.TANK_DIAMETER_CM
    right, bottom, rx, ry = left + width, top + height, width / 2, 18
    cx = left + rx

    def y(percent: float) -> float:
        return bottom - height * percent / 100

    def body(y_top: float) -> str:
        return (
            f"M{left} {y_top:.1f}V{bottom:.1f}A{rx} {ry} 0 0 0 {right} {bottom:.1f}V{y_top:.1f}"
        )

    water = ""
    if level is None:
        label = (
            f'<text x="{cx}" y="{y(50):.0f}" text-anchor="middle" fill="{MUTED}" '
            'font-size="17" font-weight="600">No valid reading</text>'
        )
        description = "Water tank, no valid reading"
    else:
        surface = y(level)
        if level > 0:
            water = (
                f'<path d="{body(surface)}A{rx} {ry} 0 0 1 {left} {surface:.1f}Z" fill="{BLUE}"/>'
                f'<ellipse cx="{cx}" cy="{surface:.1f}" rx="{rx}" ry="{ry}" fill="{CYAN}"/>'
            )
        # A dark outline keeps the figure readable over both water and empty tank.
        label = (
            f'<text x="{cx}" y="{y(42):.0f}" text-anchor="middle" fill="{TEXT}" font-size="38" '
            f'font-weight="700" stroke="#071629" stroke-width="5" paint-order="stroke">{level:.1f}%</text>'
        )
        description = f"Water tank {level:.1f}% full, status {level_status(level)}"

    marks = ""
    for percent, name in ((c.HIGH_LEVEL, "High"), (c.LOW_LEVEL, "Low")):
        marks += (
            f'<path d="M{right - 14} {y(percent):.1f}H{right + 10}" stroke="{STATUS_COLOR[name]}" stroke-width="2.5"/>'
            f'<text x="{right + 15}" y="{y(percent) + 5:.1f}" fill="{TEXT}" font-size="13">{name} {percent:g}%</text>'
        )
    marks += (
        f'<text x="{right + 15}" y="{y((c.HIGH_LEVEL + c.LOW_LEVEL) / 2) + 5:.1f}" fill="{MUTED}" '
        'font-size="13">Normal</text>'
    )

    svg_height = round(bottom + ry + 12)
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="318" height="{svg_height}" '
        f'viewBox="0 0 318 {svg_height}" font-family="Source Sans Pro, Segoe UI, Roboto, sans-serif">'
        f'<path d="{body(top)}" fill="{PANEL}"/>'
        f"{water}"
        f'<ellipse cx="{cx}" cy="{top}" rx="{rx}" ry="{ry}" fill="none" stroke="{MUTED}" stroke-width="2"/>'
        f'<path d="{body(top)}" fill="none" stroke="{MUTED}" stroke-width="2"/>'
        f'<rect x="{cx - 24}" y="{top - 30}" width="48" height="16" rx="3" fill="{MUTED}"/>'
        f'<circle cx="{cx - 11}" cy="{top - 14}" r="6" fill="{TEXT}"/><circle cx="{cx + 11}" cy="{top - 14}" r="6" fill="{TEXT}"/>'
        f'<text x="{cx}" y="{top - 37}" text-anchor="middle" fill="{MUTED}" font-size="12">HC-SR04 sensor</text>'
        f"{marks}{label}</svg>"
    )
    return _image(svg, "wt-drawing", description)


def overview(r: Reading | None) -> str:
    """Tank and the six cards. With no reading at all, every value shows as unavailable."""
    level = r.level if r else None
    sensor = r.water_sensor if r else None
    fill = (
        f'<div class="wt-track"><div class="wt-fill" style="width:{level:.1f}%"></div></div>'
        if level is not None
        else '<div class="wt-track"></div>'
    )
    cards = [
        _card("drop", "Water Level", _value(level, "%") + fill + _status(level_status(level))),
        _card(
            "distance",
            "Ultrasonic Distance",
            _value(r.distance if r else None, "cm")
            + '<div class="wt-sub">From the sensor at the top down to the water surface. '
            f"Tank height: {c.TANK_HEIGHT_CM:g} cm.</div>",
        ),
        _card("thermometer", "Temperature", _value(r.temperature if r else None, "°C") + '<div class="wt-sub">DHT22</div>'),
        _card("humidity", "Humidity", _value(r.humidity if r else None, "%") + '<div class="wt-sub">Air humidity, DHT22</div>'),
        _card(
            "sensor",
            "Water Sensor",
            _value(sensor, "analog value", 0) + _status(water_sensor_status(sensor)),
        ),
        _card(
            "pump",
            "Pump Status",
            '<div class="wt-value words">Manual Control</div>'
            '<div class="wt-sub">Not Connected to ESP32<br>Automatic Control: Not Available</div>',
        ),
    ]
    return (
        '<div class="wt wt-grid">'
        f'<div class="wt-card wt-tank"><div class="wt-title">{icon("drop")}Water Tank</div>{tank(level)}'
        f'<div class="wt-sub">Cylindrical, {c.TANK_HEIGHT_CM:g} cm high, {c.TANK_DIAMETER_CM:g} cm diameter</div></div>'
        f'<div class="wt-cards">{"".join(cards)}</div></div>'
    )


def rules(rows: list[tuple[str, str, bool | None]]) -> str:
    """Alert conditions: (name, rule, met now). None means that it cannot be checked."""
    look = {
        True: (RED, "▲", "Condition met"),
        False: (GREEN, "●", "Normal"),
        None: (MUTED, "–", "No current reading"),
    }
    html = ""
    for name, rule, met in rows:
        color, symbol, text = look[met]
        html += (
            f'<div class="wt-card"><div class="wt-title">{escape(name)}</div>'
            f'<div class="wt-status"><i style="color:{color}">{symbol}</i>{text}</div>'
            f'<div class="wt-sub">{escape(rule)}</div></div>'
        )
    return f'<div class="wt wt-rules">{html}</div>'
