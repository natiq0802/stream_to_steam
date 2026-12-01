"""Page styling and the small HTML pieces Streamlit has no widget for.

Everything here is static markup built from our own data (game names, numbers),
escaped before it goes into the page.
"""

from html import escape

import streamlit as st

from data import INK_MUTED, NAVY, STEAM, TWITCH, game_art

CSS = f"""
<style>
/* Top navigation: centre the two page tabs in the header bar. */
header[data-testid="stHeader"] {{ background: #171a21; border-bottom: 1px solid #2a3f54; }}
header[data-testid="stHeader"] > div:has([data-testid="stTopNavLink"]),
[data-testid="stTopNav"] {{ justify-content: center; flex: 1; }}
[data-testid="stTopNavLink"] {{ font-weight: 600; letter-spacing: .02em; }}

.block-container {{ padding-top: 4.5rem; max-width: 1200px; }}

.s2s-eyebrow {{ color: {TWITCH}; font-weight: 700; letter-spacing: .14em;
               font-size: .78rem; text-transform: uppercase; margin-bottom: .25rem; }}
[data-testid="stHeading"] h1, [data-testid="stHeading"] h2, [data-testid="stHeading"] h3,
.s2s-hero h1, .s2s-banner .label .title {{ font-family: Montserrat, Arial, sans-serif; }}
.s2s-hero h1 {{ font-size: clamp(1.9rem, 5vw, 2.6rem); line-height: 1.1; margin: 0 0 .6rem; color: #fff; }}
.s2s-hero p {{ font-size: 1.02rem; line-height: 1.6; max-width: 820px; margin: 0 0 .9rem; }}
.s2s-chips {{ display: flex; gap: .6rem; flex-wrap: wrap; margin: .2rem 0 1.4rem; }}
.s2s-chip {{ display: inline-flex; align-items: center; gap: .45rem; font-size: .85rem;
            padding: .3rem .75rem; border-radius: 0; background: #233447;
            border: 1px solid #2f4458; }}
.s2s-dot {{ width: .7rem; height: .7rem; border-radius: 0; display: inline-block; }}
.s2s-chip a {{ color: inherit; text-decoration: none; }}

.s2s-games {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr));
             gap: .8rem; margin: .2rem 0 1.6rem; }}
.s2s-card {{ background: #16202d; border: 1px solid #2a3f54; border-radius: 0;
            overflow: hidden; }}
.s2s-card img {{ width: 100%; aspect-ratio: 460 / 215; object-fit: cover; display: block; }}
.s2s-card .body {{ padding: .5rem .65rem .6rem; }}
.s2s-card .name {{ color: #fff; font-weight: 600; font-size: .88rem; white-space: nowrap;
                  overflow: hidden; text-overflow: ellipsis; }}
.s2s-card .nums {{ font-size: .78rem; margin-top: .2rem; display: flex; gap: .7rem;
                  color: {INK_MUTED}; }}
.s2s-card .nums b {{ color: #c7d5e0; font-weight: 600; }}

.s2s-banner {{ position: relative; border-radius: 0; overflow: hidden; height: 190px;
              margin: .4rem 0 1rem; background-size: cover; background-position: center; }}
.s2s-banner::after {{ content: ""; position: absolute; inset: 0;
                     background: linear-gradient(90deg, {NAVY} 0%, rgba(27,40,56,.75) 38%,
                                                 rgba(27,40,56,0) 75%); }}
.s2s-banner .label {{ position: absolute; z-index: 1; left: 1.4rem; bottom: 1.1rem; }}
.s2s-banner .label .title {{ color: #fff; font-size: 2rem; font-weight: 800; line-height: 1.15;
                            text-shadow: 0 2px 12px rgba(0,0,0,.5); }}
.s2s-banner .label span {{ font-size: .9rem; }}

.s2s-flow {{ display: flex; flex-wrap: wrap; align-items: center; gap: .4rem;
            margin: .4rem 0 1.2rem; font-size: .85rem; }}
.s2s-step {{ background: #233447; border: 1px solid #2f4458; border-radius: 0;
            padding: .35rem .65rem; }}
.s2s-step small {{ display: block; color: {INK_MUTED}; font-size: .72rem; }}
.s2s-arrow {{ color: {INK_MUTED}; }}

[data-testid="stMetricValue"], [data-testid="stMetricValue"] * {{ font-size: clamp(1.35rem, 2.4vw, 2rem); font-weight: 700;
                                 color: #fff; }}
[data-testid="stMetricLabel"] {{ color: {INK_MUTED}; }}

.s2s-credit {{ color: {INK_MUTED}; font-size: .78rem; margin-top: 2rem; }}
</style>
"""


def apply_style() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def legend_chip(color: str, label: str) -> str:
    return (
        f'<span class="s2s-chip"><span class="s2s-dot" style="background:{color}"></span>'
        f"{escape(label)}</span>"
    )


def link_chip(label: str, url: str) -> str:
    return (
        f'<span class="s2s-chip"><a href="{escape(url)}" target="_blank">{escape(label)}</a></span>'
    )


def hero(eyebrow: str, title: str, intro: str, chips: list[str]) -> None:
    st.markdown(
        f'<div class="s2s-hero"><div class="s2s-eyebrow">{escape(eyebrow)}</div>'
        f"<h1>{escape(title)}</h1><p>{intro}</p>"
        f'<div class="s2s-chips">{"".join(chips)}</div></div>',
        unsafe_allow_html=True,
    )


def game_cards(games: list[dict]) -> None:
    """One card per game: Steam artwork plus its players and viewers in the latest hour."""
    cards = []
    for g in games:
        players = "–" if g["players"] is None else f"{g['players']:,.0f}"
        viewers = "–" if g["viewers"] is None else f"{g['viewers']:,.0f}"
        cards.append(
            f'<div class="s2s-card"><img src="{game_art(g["appid"])}" alt="" loading="lazy">'
            f'<div class="body"><div class="name" title="{escape(g["name"])}">'
            f'{escape(g["name"])}</div><div class="nums">'
            f'<span><span class="s2s-dot" style="background:{STEAM}"></span> <b>{players}</b></span>'
            f'<span><span class="s2s-dot" style="background:{TWITCH}"></span> <b>{viewers}</b></span>'
            "</div></div></div>"
        )
    st.markdown(f'<div class="s2s-games">{"".join(cards)}</div>', unsafe_allow_html=True)


def game_banner(appid: int, name: str, subtitle: str) -> None:
    st.markdown(
        f'<div class="s2s-banner" style="background-image:url({game_art(appid, "library_hero")})">'
        f'<div class="label"><div class="title">{escape(name)}</div><span>{escape(subtitle)}</span></div></div>',
        unsafe_allow_html=True,
    )


def pipeline_flow(steps: list[tuple[str, str]]) -> None:
    parts = []
    for n, (name, detail) in enumerate(steps):
        if n:
            parts.append('<span class="s2s-arrow">→</span>')
        parts.append(f'<span class="s2s-step">{escape(name)}<small>{escape(detail)}</small></span>')
    st.markdown(f'<div class="s2s-flow">{"".join(parts)}</div>', unsafe_allow_html=True)


def credit() -> None:
    st.markdown(
        '<div class="s2s-credit">Game artwork © its publishers, from the Steam store. '
        "Data from the Steam Web API and the Twitch API. Not affiliated with Valve or Twitch.</div>",
        unsafe_allow_html=True,
    )
