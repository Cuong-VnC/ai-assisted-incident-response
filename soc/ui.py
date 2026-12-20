import html

import streamlit as st

from .intake import LEVELS

S = st.session_state


def h(x):
    return html.escape(str(x))


def block(s):
    st.markdown(s, unsafe_allow_html=True)


def chip(s, tone=""):
    return f'<span class="pill {tone}">{h(s)}</span>'


def level(n):
    return chip(LEVELS[n], ("", "blue", "amber", "red", "red")[n])


def title(eyebrow, name, meta="", extra=""):
    block(
        f'<div class="titlebar"><div><div class="kicker">{h(eyebrow)}</div><h1>{h(name)}</h1><div class="mute">{h(meta)}</div></div>{extra}</div>'
    )


def section(name, extra=""):
    block(f'<div class="split"><div class="section">{h(name)}</div>{extra}</div>')


def stats(*items):
    out = ""
    for label, n, *rest in items:
        color = rest[0] if rest else ""
        out += f'<div class="stat"><small>{h(label)}</small><strong class="{color}">{h(n)}</strong></div>'
    block('<div class="stats">' + out + "</div>")


def note(head, body, warm=False):
    block(f'<div class="note {"warm" if warm else ""}"><b>{h(head)}</b>{h(body)}</div>')


def details(items):
    block(
        "".join(f'<div class="info-row"><span>{h(a)}</span><b>{h(b)}</b></div>' for a, b in items)
    )


def card(name):
    return st.container(key="card" + str(name))


def go(page, cid=None):
    S.page = page
    if cid is not None:
        S.cid = cid
    st.rerun()


def success(message):
    S.pop(f"read_version_{S.get('cid')}", None)
    S.flash = message
    st.rerun()


def number(n):
    return f"{n:,}".replace(",", ".")


def pct(x):
    return "—" if x is None else f"{x * 100:.3f}%".replace(".", ",")


def table(headers, lines):
    block(
        '<div style="overflow-x:auto"><table class="compact"><thead><tr>'
        + "".join(f"<th>{h(s)}</th>" for s in headers)
        + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join(f"<td>{h(v)}</td>" for v in line) + "</tr>" for line in lines)
        + "</tbody></table></div>"
    )


def logo():
    block("""<div class="brand"><svg viewBox="0 0 48 48" fill="none">
    <rect width="48" height="48" rx="14" fill="#153f49"/>
    <path d="M24 7 39 13v10c0 8-6 14-15 18C15 37 9 31 9 23V13Z" stroke="#69e7c6" stroke-width="2.7" stroke-linejoin="round"/>
    <path d="M13 24h6l4-8 4 14 3-6h5" stroke="#d9fff4" stroke-width="2.7" stroke-linejoin="round" stroke-linecap="round"/>
    </svg><div>Ca trực</div></div>""")
