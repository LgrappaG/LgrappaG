#!/usr/bin/env python3
"""Generate Night Watch dark-melt profile SVGs and rotate Spotify selection."""

import argparse
import base64
import html
import json
import math
import os
import re
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
TRACKS_JSON = ROOT / "scripts" / "tracks.json"
README_PATH = ROOT / "README.md"

GITHUB_LOGIN = "LgrappaG"
ACCENT = "#5eead4"
RING_TRACK = "#152b29"
IR_PALETTE = ("#161b22", "#123836", "#165c57", "#238d83", "#5eead4")

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, privacy: PUBLIC, isFork: false, ownerAffiliations: OWNER, orderBy: {field: PUSHED_AT, direction: DESC}) {
      nodes {
        name
        stargazerCount
        pushedAt
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
}
""".strip()


def fetch_github_data(token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": GITHUB_LOGIN}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "LgrappaG-NightWatch-Updater",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL error: {data['errors']}")
    return data["data"]["user"]


def format_age(iso_ts: str) -> str:
    if not iso_ts:
        return "recent"
    dt = datetime.fromisoformat(iso_ts.replace("Z", "+00:00"))
    days = max(0, int((datetime.now(timezone.utc) - dt).total_seconds() // 86400))
    if days == 0:
        return "today"
    return f"{days}d"


def summarize_user_stats(user: dict) -> dict:
    all_repos = user["repositories"]["nodes"]
    code_repos = [r for r in all_repos if r["name"].lower() != GITHUB_LOGIN.lower()]
    if not code_repos:
        code_repos = all_repos

    total_stars = sum(r["stargazerCount"] for r in all_repos)
    public_repos = len(code_repos)

    latest = code_repos[0] if code_repos else {"name": GITHUB_LOGIN, "pushedAt": ""}
    last_push_repo = latest["name"]
    last_push_age = format_age(latest.get("pushedAt", ""))

    lang_bytes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in code_repos:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_bytes[name] = lang_bytes.get(name, 0) + edge["size"]
            if edge["node"].get("color"):
                lang_colors[name] = edge["node"]["color"]

    tot_bytes = sum(lang_bytes.values()) or 1
    top_langs = [
        (name, round(size * 100.0 / tot_bytes, 1), lang_colors.get(name, "#8b949e"))
        for name, size in sorted(lang_bytes.items(), key=lambda x: -x[1])[:5]
    ]

    cal = user["contributionsCollection"]["contributionCalendar"]
    weeks = cal["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]

    def fmt_d(iso: str) -> str:
        return datetime.fromisoformat(iso).strftime("%b %d, %y")

    cal_range = f"{fmt_d(days[0]['date'])} - {fmt_d(days[-1]['date'])}" if days else ""
    return {
        "stars": total_stars,
        "repos": public_repos,
        "total_contrib": cal["totalContributions"],
        "top_langs": top_langs,
        "weeks": weeks,
        "cal_range": cal_range,
        "last_push_repo": last_push_repo,
        "last_push_age": last_push_age,
    }


def make_stats_svg(stats: dict, width: int = 410, height: int = 162) -> str:
    pct = 0.72
    r = 31
    c = 2 * math.pi * r
    dash = c * pct
    val_x = width - 116
    repo_disp = html.escape(stats["last_push_repo"][:22])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <style>
    .t {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .m {{ font-family: ui-monospace, SFMono-Regular, "Cascadia Code", Consolas, monospace; }}
  </style>
  <rect width="{width}" height="{height}" rx="6" fill="#0d1117" stroke="#21262d" stroke-width="1"/>
  <text x="18" y="27" class="t" font-size="13.5" font-weight="600" fill="{ACCENT}">{GITHUB_LOGIN}'s GitHub Stats</text>

  <g class="t" font-size="12" fill="#c9d1d9">
    <text x="18" y="54">&#9733;  Total Stars Earned:</text>
    <text x="{val_x}" y="54" class="m" font-weight="700" fill="#e6edf3" text-anchor="end">{stats['stars']}</text>

    <text x="18" y="78">&#9719;  Contributions (12m):</text>
    <text x="{val_x}" y="78" class="m" font-weight="700" fill="#e6edf3" text-anchor="end">{stats['total_contrib']}</text>

    <text x="18" y="102">&#9635;  Public Repositories:</text>
    <text x="{val_x}" y="102" class="m" font-weight="700" fill="#e6edf3" text-anchor="end">{stats['repos']}</text>

    <text x="18" y="126">&#9881;  Primary Stack:</text>
    <text x="{val_x}" y="126" class="m" font-size="10.5" font-weight="700" fill="{ACCENT}" text-anchor="end">Rust / Sys / AI / GameDev</text>
  </g>

  <text x="18" y="148" class="m" font-size="9.5" fill="#6e7681">last push: {repo_disp} &#183; {stats['last_push_age']}</text>

  <g transform="translate({width - 66}, 84)">
    <circle r="{r}" fill="none" stroke="{RING_TRACK}" stroke-width="6"/>
    <circle r="{r}" fill="none" stroke="{ACCENT}" stroke-width="6" stroke-linecap="round"
            stroke-dasharray="{dash:.1f} {c:.1f}" transform="rotate(-90)"/>
    <text y="-1" class="m" font-size="15" font-weight="700" fill="#e6edf3" text-anchor="middle">{stats['total_contrib']}</text>
    <text y="13" class="m" font-size="8.5" fill="#8b949e" text-anchor="middle">12M</text>
  </g>
</svg>"""


def make_langs_svg(stats: dict, width: int = 410, height: int = 162) -> str:
    langs = stats["top_langs"]
    bar_x, bar_y, bar_w, bar_h = 18, 44, width - 36, 9
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        '<style>.t { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; } '
        '.m { font-family: ui-monospace, SFMono-Regular, "Cascadia Code", Consolas, monospace; }</style>',
        f'<rect width="{width}" height="{height}" rx="6" fill="#0d1117" stroke="#21262d" stroke-width="1"/>',
        f'<text x="18" y="27" class="t" font-size="13.5" font-weight="600" fill="{ACCENT}">Most Used Languages</text>',
        f'<clipPath id="bar-clip"><rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="4.5"/></clipPath>',
        '<g clip-path="url(#bar-clip)">',
    ]
    cx = float(bar_x)
    tot_pct = sum(p for _, p, _ in langs) or 100.0
    for i, (_, pct, col) in enumerate(langs):
        seg_w = (bar_w - (cx - bar_x)) if i == len(langs) - 1 else bar_w * (pct / tot_pct)
        parts.append(f'<rect x="{cx:.1f}" y="{bar_y}" width="{seg_w + 0.5:.1f}" height="{bar_h}" fill="{col}"/>')
        cx += seg_w
    parts.append("</g>")

    for i, (name, pct, col) in enumerate(langs):
        col_i = i % 2
        row_i = i // 2
        lx = 18 + col_i * ((width - 36) / 2)
        ly = 78 + row_i * 25
        parts.append(f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{col}"/>')
        parts.append(f'<text x="{lx + 15}" y="{ly}" class="t" font-size="11.5" fill="#c9d1d9">{html.escape(name)}</text>')
        parts.append(f'<text x="{lx + (width - 52) / 2:.1f}" y="{ly}" class="m" font-size="11" fill="#8b949e" text-anchor="end">{pct:.1f}%</text>')

    parts.append("</svg>")
    return "\n".join(parts)


def make_iso3d_svg(stats: dict, width: int = 840, height: int = 240) -> str:
    weeks = stats["weeks"]
    dx, dy = 8.4, 4.2
    ox, oy = 84.0, 76.0

    def shade(hex_col: str, mult: float) -> str:
        hc = hex_col.lstrip("#")
        r, g, b = int(hc[0:2], 16), int(hc[2:4], 16), int(hc[4:6], 16)
        return f"#{max(0, min(255, int(r * mult))):02x}{max(0, min(255, int(g * mult))):02x}{max(0, min(255, int(b * mult))):02x}"

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">',
        '<style>.t { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; } '
        '.m { font-family: ui-monospace, SFMono-Regular, "Cascadia Code", Consolas, monospace; }</style>',
        f'<rect width="{width}" height="{height}" rx="6" fill="#0d1117" stroke="#21262d" stroke-width="1"/>',
        f'<text x="20" y="26" class="t" font-size="13" font-weight="600" fill="{ACCENT}">3D Contribution Landscape</text>',
        f'<text x="20" y="42" class="m" font-size="9.5" fill="#8b949e">{stats["total_contrib"]} contributions &#183; {html.escape(stats["cal_range"])}</text>',
        f'<text x="{width - 20}" y="26" class="m" font-size="10" fill="#8b949e" text-anchor="end">github-profile-3d-contrib</text>',
    ]

    for w_i, w in enumerate(weeks):
        for d_i, day in enumerate(w["contributionDays"]):
            cnt = day["contributionCount"]
            if cnt == 0:
                base, ch = "#1e2631", 3.5
            elif cnt == 1:
                base, ch = IR_PALETTE[1], 11.0
            elif cnt <= 3:
                base, ch = IR_PALETTE[2], 19.0
            elif cnt <= 6:
                base, ch = IR_PALETTE[3], 28.0
            else:
                base, ch = IR_PALETTE[4], min(46.0, 30.0 + cnt * 1.4)

            cx = ox + w_i * 12.2 + (6 - d_i) * 6.8
            cy = oy + w_i * 1.9 + d_i * 5.8

            top_pts = f"{cx:.1f},{cy-ch-dy:.1f} {cx+dx:.1f},{cy-ch:.1f} {cx:.1f},{cy-ch+dy:.1f} {cx-dx:.1f},{cy-ch:.1f}"
            left_pts = f"{cx-dx:.1f},{cy-ch:.1f} {cx:.1f},{cy-ch+dy:.1f} {cx:.1f},{cy+dy:.1f} {cx-dx:.1f},{cy:.1f}"
            right_pts = f"{cx:.1f},{cy-ch+dy:.1f} {cx+dx:.1f},{cy-ch:.1f} {cx+dx:.1f},{cy:.1f} {cx:.1f},{cy+dy:.1f}"

            parts.append(f'<polygon points="{left_pts}" fill="{shade(base, 0.78)}"/>')
            parts.append(f'<polygon points="{right_pts}" fill="{shade(base, 0.56)}"/>')
            parts.append(f'<polygon points="{top_pts}" fill="{base}"/>')

    parts.append("</svg>")
    return "\n".join(parts)


def make_spotify_svg(track: dict, idx: int, total: int, width: int = 410, height: int = 64) -> str:
    cover_bytes = (ROOT / track["cover"]).read_bytes()
    b64 = base64.b64encode(cover_bytes).decode("ascii")
    title = html.escape(track["title"])
    artist = html.escape(track["artist"])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <style>
    .t {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Helvetica, Arial, sans-serif; }}
    .m {{ font-family: ui-monospace, SFMono-Regular, "Cascadia Code", Consolas, monospace; }}
  </style>
  <defs>
    <clipPath id="cov-clip">
      <rect x="11" y="11" width="42" height="42" rx="4"/>
    </clipPath>
  </defs>
  <rect width="{width}" height="{height}" rx="6" fill="#0d1117" stroke="#21262d" stroke-width="1"/>
  <image href="data:image/jpeg;base64,{b64}" x="11" y="11" width="42" height="42"
         clip-path="url(#cov-clip)" preserveAspectRatio="xMidYMid slice"/>
  <rect x="11" y="11" width="42" height="42" rx="4" fill="none" stroke="#26303b" stroke-width="1"/>

  <text x="64" y="21" class="m" font-size="9" font-weight="700" fill="#1db954" letter-spacing="0.06em">&#9835; SPOTIFY &#183; ON ROTATION {idx + 1:02d} / {total:02d}</text>
  <text x="64" y="38" class="t" font-size="12.5" font-weight="600" fill="#e6edf3">{title}</text>
  <text x="64" y="52" class="t" font-size="10.5" fill="#8b949e">{artist}</text>

  <rect x="{width - 42}" y="26" width="3" height="14" rx="1" fill="#1db954" fill-opacity="0.85"/>
  <rect x="{width - 36}" y="20" width="3" height="20" rx="1" fill="#1db954" fill-opacity="0.95"/>
  <rect x="{width - 30}" y="29" width="3" height="11" rx="1" fill="#1db954" fill-opacity="0.75"/>
  <rect x="{width - 24}" y="23" width="3" height="17" rx="1" fill="#1db954" fill-opacity="0.9"/>
</svg>"""


def make_status_svg(stats: dict, width: int = 410, height: int = 64) -> str:
    repo_disp = html.escape(stats["last_push_repo"][:18])
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}">
  <style>.m {{ font-family: ui-monospace, SFMono-Regular, "Cascadia Code", Consolas, monospace; }}</style>
  <rect width="{width}" height="{height}" rx="6" fill="#0d1117" stroke="#21262d" stroke-width="1"/>
  <circle cx="18" cy="24" r="3.5" fill="{ACCENT}"/>
  <text x="29" y="27.5" class="m" font-size="10.5" fill="#c9d1d9">last push: <tspan fill="#e6edf3" font-weight="700">{repo_disp}</tspan> ({stats['last_push_age']})</text>
  <text x="{width - 16}" y="27.5" class="m" font-size="10" fill="#8b949e" text-anchor="end">{stats['total_contrib']} commits &#183; {stats['repos']} public</text>
  <text x="18" y="47" class="m" font-size="10" fill="#6e7681">portfolio</text>
  <text x="{width - 16}" y="47" class="m" font-size="10.5" font-weight="600" fill="#58a6ff" text-anchor="end">&#8599; lgrappag.github.io/portfolio</text>
</svg>"""


def update_readme_spotify_link(track_url: str) -> None:
    content = README_PATH.read_text(encoding="utf-8")
    replacement = (
        f'<!-- SPOTIFY_LINK_START --><a href="{track_url}">'
        '<img src="./assets/spotify.svg" alt="Spotify On Rotation" width="49%" /></a>'
        "<!-- SPOTIFY_LINK_END -->"
    )
    updated = re.sub(
        r"<!-- SPOTIFY_LINK_START -->.*?<!-- SPOTIFY_LINK_END -->",
        replacement,
        content,
        flags=re.DOTALL,
    )
    README_PATH.write_text(updated, encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stats-json", type=Path, default=None)
    parser.add_argument("--track-index", type=int, default=None)
    args = parser.parse_args()

    if args.stats_json:
        raw_user = json.loads(args.stats_json.read_text(encoding="utf-8-sig"))["data"]["user"]
    else:
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        if not token:
            raise RuntimeError("GITHUB_TOKEN is required when --stats-json is not set")
        raw_user = fetch_github_data(token)

    stats = summarize_user_stats(raw_user)
    tracks = json.loads(TRACKS_JSON.read_text(encoding="utf-8"))
    slot = (int(time.time()) // (6 * 3600)) % len(tracks) if args.track_index is None else args.track_index % len(tracks)
    track = tracks[slot]

    (ASSETS / "stats.svg").write_text(make_stats_svg(stats), encoding="utf-8")
    (ASSETS / "langs.svg").write_text(make_langs_svg(stats), encoding="utf-8")
    (ASSETS / "contrib3d.svg").write_text(make_iso3d_svg(stats), encoding="utf-8")
    (ASSETS / "spotify.svg").write_text(make_spotify_svg(track, slot, len(tracks)), encoding="utf-8")
    (ASSETS / "status.svg").write_text(make_status_svg(stats), encoding="utf-8")
    update_readme_spotify_link(track["url"])
    print(f"Updated Night Watch SVGs (track {slot + 1}/{len(tracks)}: {track['title']} - {track['artist']})")


if __name__ == "__main__":
    main()
