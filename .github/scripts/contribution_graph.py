"""Render a 31-day line graph from the public GitHub contribution calendar."""

import json
import os
from datetime import UTC, date, datetime, timedelta
from html import escape
from math import ceil, log10
from pathlib import Path
from urllib.request import Request, urlopen


DAYS = 31
OUTPUT = Path("assets/contribution-graph.svg")
QUERY = """
query($login: String!, $from: DateTime!, $to: DateTime!) {
  user(login: $login) {
    contributionsCollection(from: $from, to: $to) {
      contributionCalendar {
        weeks { contributionDays { date contributionCount } }
      }
    }
  }
}
"""


def fetch_days(username, token, end):
    start = end - timedelta(days=DAYS - 1)
    variables = {
        "login": username,
        "from": f"{start.isoformat()}T00:00:00Z",
        "to": f"{end.isoformat()}T23:59:59Z",
    }
    request = Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": variables}).encode(),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "profile-contribution-graph",
        },
    )
    with urlopen(request, timeout=30) as response:
        result = json.load(response)
    if result.get("errors") or not result.get("data", {}).get("user"):
        raise ValueError(f"GitHub could not return a contribution calendar for {username}")
    calendar = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = sorted(
        (date.fromisoformat(day["date"]), day["contributionCount"])
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    )
    expected = [start + timedelta(days=offset) for offset in range(DAYS)]
    if [day for day, _ in days] != expected:
        raise ValueError(f"GitHub did not return every day from {start} through {end}")
    return days


def render(username, days):
    left, right = 62, 958
    top, bottom = 48, 274
    peak = max(count for _, count in days)
    target_tick = max(1, peak / 10)
    magnitude = 10 ** int(log10(target_tick))
    tick = next(magnitude * step for step in (1, 2, 5, 10) if magnitude * step >= target_tick)
    scale_max = max(tick, ceil(peak / tick) * tick)
    day_width = (right - left) / (DAYS - 1)
    points = []
    grid = []
    labels = []
    dots = []

    for count in range(0, scale_max + 1, tick):
        y = bottom - count / scale_max * (bottom - top)
        grid.append(f"M{left} {y:.2f} H{right}")
        labels.append(f'<text class="axis-y" x="{left - 9}" y="{y:.2f}" dominant-baseline="middle">{count:,}</text>')

    for index, (day, count) in enumerate(days):
        x = left + index * day_width
        y = bottom - count / scale_max * (bottom - top)
        points.append((x, y))
        grid.append(f"M{x:.2f} {top} V{bottom}")
        labels.append(f'<text x="{x:.2f}" y="{bottom + 20}">{day.day}</text>')
        dots.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="4"><title>{day.isoformat()} · {count:,} contributions</title></circle>')

    x, y = points[0]
    curve = [f"M{x:.2f} {y:.2f}"]
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        # Horizontal handles keep every segment between its two daily values.
        handle = (x2 - x1) / 3
        curve.append(f"C{x1 + handle:.2f} {y1:.2f} {x2 - handle:.2f} {y2:.2f} {x2:.2f} {y2:.2f}")

    start, end = days[0][0], days[-1][0]
    period = f"{start:%b} {start.day} – {end:%b} {end.day}, {end.year}"
    if start.year != end.year:
        period = f"{start:%b} {start.day}, {start.year} – {end:%b} {end.day}, {end.year}"
    title = f"{escape(username)}’s Contribution Graph"
    total = sum(count for _, count in days)
    rows = "\n".join(labels)
    markers = "\n".join(dots)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1000 338" width="1000" height="338" role="img" aria-labelledby="title description">
<title id="title">{title}</title>
<desc id="description">{total:,} GitHub contributions over {DAYS} days, {period}. The highest daily count was {peak:,}.</desc>
<style>
text{{fill:#ffe300;font-family:system-ui,sans-serif;font-size:13px;font-weight:600;text-anchor:middle}}
.title{{font-size:19px}}
.axis-y{{text-anchor:end}}
</style>
<rect width="1000" height="338" fill="#070707"/>
<text class="title" x="500" y="25">{title}</text>
<path d="{' '.join(grid)}" fill="none" stroke="#665700" stroke-width="1" stroke-dasharray="2 2"/>
{rows}
<text x="510" y="319">Days · {period}</text>
<path d="{' '.join(curve)}" fill="none" stroke="#ffe300" stroke-width="3.5" stroke-linecap="round"/>
<g fill="#ed1743">
{markers}
</g>
</svg>
"""


def main():
    username = os.environ.get("PROFILE_USERNAME", "Antech-greyhat")
    days = fetch_days(username, os.environ["GITHUB_TOKEN"], datetime.now(UTC).date())
    OUTPUT.write_text(render(username, days), encoding="utf-8")


if __name__ == "__main__":
    main()
