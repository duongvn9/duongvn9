"""Build profile-card.svg: profile summary + all-time monthly contributions chart.

Usage: GITHUB_TOKEN=... python scripts/profile_card.py <username> <out.svg>
"""
import json
import os
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from html import escape

BG, ACCENT, TEXT = "#2c2f33", "#7289da", "#ffffff"
ICONS = {  # GitHub Octicons (MIT)
    "github": "M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z",
    "repo": "M2 2.5A2.5 2.5 0 014.5 0h8.75a.75.75 0 01.75.75v12.5a.75.75 0 01-.75.75h-2.5a.75.75 0 110-1.5h1.75v-2h-8a1 1 0 00-.714 1.7.75.75 0 01-1.072 1.05A2.495 2.495 0 012 11.5v-9zm10.5-1V9h-8c-.356 0-.694.074-1 .208V2.5a1 1 0 011-1h8zM5 12.25v3.25a.25.25 0 00.4.2l1.45-1.087a.25.25 0 01.3 0L8.6 15.7a.25.25 0 00.4-.2v-3.25a.25.25 0 00-.25-.25h-3.5a.25.25 0 00-.25.25z",
    "clock": "M1.5 8a6.5 6.5 0 1113 0 6.5 6.5 0 01-13 0zM8 0a8 8 0 100 16A8 8 0 008 0zm.5 4.75a.75.75 0 00-1.5 0v3.5a.75.75 0 00.471.696l2.5 1a.75.75 0 00.557-1.392L8.5 7.742V4.75z",
    "location": "M11.536 3.464a5 5 0 010 7.072L8 14.07l-3.536-3.535a5 5 0 117.072-7.072v.001zm1.06 8.132a6.5 6.5 0 10-9.192 0l3.535 3.536a1.5 1.5 0 002.122 0l3.535-3.536zM8 9a2 2 0 100-4 2 2 0 000 4z",
}


def gql(query, **variables):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {os.environ['GITHUB_TOKEN']}"},
    )
    data = json.load(urllib.request.urlopen(req, timeout=30))
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    return data["data"]["user"]


def fetch(login):
    user = gql("""query($login:String!){user(login:$login){name login location createdAt
        repositories(privacy:PUBLIC, ownerAffiliations:OWNER, isFork:false){totalCount}}}""", login=login)
    created = datetime.fromisoformat(user["createdAt"].replace("Z", "+00:00"))
    now = datetime.now(timezone.utc)
    days, start = {}, created
    while start < now:  # the API allows at most one year per query
        end = min(start + timedelta(days=365), now)
        cal = gql("""query($login:String!,$from:DateTime!,$to:DateTime!){user(login:$login){
            contributionsCollection(from:$from,to:$to){contributionCalendar{
            weeks{contributionDays{date contributionCount}}}}}}""",
                  login=login, **{"from": start.isoformat(), "to": end.isoformat()})
        for week in cal["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for day in week["contributionDays"]:  # keyed by date: windows share their boundary day
                days[day["date"]] = day["contributionCount"]
        start = end
    months = {}
    for date, count in days.items():
        months[date[:7]] = months.get(date[:7], 0) + count
    return user, created, now, sum(days.values()), sorted(months.items())


def monotone_path(pts):
    """Fritsch-Carlson monotone cubic through pts, so the curve never dips below zero."""
    n = len(pts)
    if n < 2:
        return f"M{pts[0][0]:.2f},{pts[0][1]:.2f}"
    d = [(pts[i + 1][1] - pts[i][1]) / (pts[i + 1][0] - pts[i][0]) for i in range(n - 1)]
    m = [d[0]] + [0 if d[i - 1] * d[i] <= 0 else (d[i - 1] + d[i]) / 2 for i in range(1, n - 1)] + [d[-1]]
    for i in range(n - 1):
        if d[i] == 0:
            m[i] = m[i + 1] = 0
        else:
            a, b = m[i] / d[i], m[i + 1] / d[i]
            if a * a + b * b > 9:
                t = 3 / (a * a + b * b) ** 0.5
                m[i], m[i + 1] = t * a * d[i], t * b * d[i]
    out = f"M{pts[0][0]:.2f},{pts[0][1]:.2f}"
    for i in range(n - 1):
        (x0, y0), (x1, y1), h = pts[i], pts[i + 1], (pts[i + 1][0] - pts[i][0]) / 3
        out += f"C{x0 + h:.2f},{y0 + m[i] * h:.2f},{x1 - h:.2f},{y1 - m[i + 1] * h:.2f},{x1:.2f},{y1:.2f}"
    return out


def render(user, created, now, total, months):
    W, H = 380, 110  # chart area, same as the original card
    vals = [v for _, v in months]
    top = max(10, -(-max(vals) // 10) * 10)
    step = W / max(1, len(vals) - 1)
    pts = [(i * step, H - v / top * H) for i, v in enumerate(vals)]
    area = monotone_path(pts) + f"L{pts[-1][0]:.2f},{H}L0,{H}Z"

    every = max(1, -(-len(months) // 7))  # at most ~8 x labels
    xticks = "".join(
        f'<g transform="translate({i * step + .5:.2f},0)"><line stroke="currentColor" y2="6"/>'
        f'<text fill="currentColor" y="9" dy="0.71em">{k[2:4]}/{k[5:]}</text></g>'
        for i, (k, _) in enumerate(months) if i % every == 0 or i == len(months) - 1)
    ystep = top // 10 if top <= 100 else -(-top // 50) * 10
    yticks = "".join(
        f'<g transform="translate(0,{H - y / top * H + .5:.2f})"><line stroke="currentColor" x2="6"/>'
        f'<text fill="currentColor" x="9" dy="0.32em">{y}</text></g>'
        for y in range(0, top + 1, ystep))

    years = (now - created).days // 365
    joined = f"Joined GitHub {years} year{'s' if years != 1 else ''} ago"
    name = user["login"] + (f" ({user['name']})" if user["name"] else "")
    name = name if len(name) <= 22 else name[:21] + "…"
    lines = [("github", f"{total} Contributions on GitHub"),
             ("repo", f"{user['repositories']['totalCount']} Public Repos"),
             ("clock", joined)]
    if user["location"]:
        lines.append(("location", user["location"]))
    rows = "".join(
        f'<g transform="translate(0,{i * 28})" fill="{ACCENT}"><path fill-rule="evenodd" d="{ICONS[icon]}"/></g>'
        f'<text x="21" y="{14 + i * 28}" style="fill:{TEXT};font-size:14px">{escape(text)}</text>'
        for i, (icon, text) in enumerate(lines))

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="700" height="200" viewBox="0 0 700 200">
<style>* {{ font-family: 'Segoe UI', Ubuntu, "Helvetica Neue", Sans-Serif }}</style>
<rect x="1" y="1" rx="5" ry="5" height="198" width="698" fill="{BG}"/>
<text x="30" y="40" style="font-size:22px;fill:{ACCENT}">{escape(name)}</text>
<g transform="translate(30,70)">{rows}</g>
<g transform="translate(265,50)">
<text x="{W}" y="-14" text-anchor="end" style="fill:{TEXT};font-size:10px">contributions since joining</text>
<path fill="{ACCENT}" stroke="{ACCENT}" d="{area}"/>
<g color="{TEXT}" transform="translate(0,{H})" fill="none" font-size="10" font-family="sans-serif" text-anchor="middle">
<path stroke="currentColor" d="M0.5,6V0.5H{W + .5}V6"/>{xticks}</g>
<g color="{TEXT}" transform="translate({W},0)" fill="none" font-size="10" font-family="sans-serif" text-anchor="start">
<path stroke="currentColor" d="M6,0.5H0.5V{H + .5}H6"/>{yticks}</g>
</g>
</svg>
'''


if __name__ == "__main__":
    login, out = sys.argv[1], sys.argv[2]
    data = fetch(login)
    with open(out, "w", encoding="utf-8") as f:
        f.write(render(*data))
    print(f"wrote {out}: {data[3]} contributions over {len(data[4])} months")
