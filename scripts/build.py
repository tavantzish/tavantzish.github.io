#!/usr/bin/env python3
"""Render the data/*.json files into index.html.

index.html stays a normal hand-editable page. Only the parts between
<!-- BEGIN:name --> and <!-- END:name --> markers are generated:

    news          data/news.json          (list + pop-up data)
    publications  data/publications.json
    awards        data/awards.json
    committees    data/committees.json

Run from the repository root:   python3 scripts/build.py
No third-party packages needed.
"""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
INDEX = ROOT / "index.html"

ME = "Tavantzis"  # author entries containing this are shown in bold

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
          "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def esc(s):
    return html.escape(str(s), quote=True)


def load(name, default):
    p = DATA / name
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def ind(text, n):
    pad = " " * n
    return "\n".join(pad + line if line.strip() else line for line in text.splitlines())


def fmt_date(d):
    """'2026-10' or '2026-10-08' -> 'Oct 2026'."""
    parts = str(d).split("-")
    if len(parts) >= 2 and parts[1].isdigit():
        return f"{MONTHS[int(parts[1]) - 1]} {parts[0]}"
    return parts[0]


# ── Publications ─────────────────────────────────────────────
def render_pub(p):
    authors = ", ".join(
        f"<b>{esc(a)}</b>" if ME in a else esc(a) for a in p.get("authors", [])
    )
    badges = [f'<span class="badge">{esc(b)}</span>' for b in p.get("badges", [])]
    if p.get("award"):
        badges.append(f'<span class="badge badge-award">{esc(p["award"])}</span>')
    if p.get("open_access"):
        badges.append('<span class="badge badge-oa">Open access</span>')

    out = [f'<li>', f'  <span class="year">{esc(p["year"])}</span>', '  <div>']
    if badges:
        if len(badges) == 1:
            out.append(f'    <p class="badges">{badges[0]}</p>')
        else:
            out.append('    <p class="badges">')
            out += [f"      {b}" for b in badges]
            out.append("    </p>")
    out.append(f'    <h3>{esc(p["title"])}</h3>')
    out.append(f'    <p class="authors">{authors}</p>')
    if p.get("venue"):
        # venue may contain <em> for journal names; it is written by hand
        out.append(f'    <p class="venue">{p["venue"]}</p>')
    if p.get("abstract"):
        out.append('    <details class="abstract">')
        out.append("      <summary>Abstract</summary>")
        out.append(f'      <p>{esc(p["abstract"])}</p>')
        out.append("    </details>")
    links = p.get("links") or {}
    cites = p.get("citations") or 0
    if links or cites:
        out.append('    <p class="pub-links">')
        for label, url in links.items():
            out.append(f'      <a href="{esc(url)}">{esc(label)}</a>')
        if cites:
            out.append(f'      <span class="oa">Cited by {int(cites)}</span>')
        out.append("    </p>")
    out += ["  </div>", "</li>"]
    return "\n".join(out)


def render_publications(pubs):
    pubs = sorted(pubs, key=lambda p: -int(p["year"]))  # stable: keeps file order within a year
    journals = [p for p in pubs if p.get("type") == "journal"]
    confs = [p for p in pubs if p.get("type") not in ("journal", "preprint")]
    preprints = [p for p in pubs if p.get("type") == "preprint"]
    total_cites = sum(int(p.get("citations") or 0) for p in pubs)

    out = ['<div class="counts">',
           f'  <div><b>{len(journals)}</b><span>journal article{"s" if len(journals) != 1 else ""}</span></div>',
           f'  <div><b>{len(confs)}</b><span>conference &amp; workshop paper{"s" if len(confs) != 1 else ""}</span></div>']
    if preprints:
        out.append(f'  <div><b>{len(preprints)}</b><span>preprint{"s" if len(preprints) != 1 else ""}</span></div>')
    if total_cites:
        out.append(f'  <div><b>{total_cites}</b><span>citations</span></div>')
    out.append("</div>")
    out.append("")
    out.append('<p class="section-note">')
    out.append('  Newest first. Citation counts from <a href="https://openalex.org">OpenAlex</a>;')
    out.append('  see <a href="https://scholar.google.com/citations?user=us_8HDgAAAAJ&amp;hl=en">Google&nbsp;Scholar</a> for its counts.')
    out.append("</p>")
    for title, group in (("Journal articles", journals),
                         ("Conference &amp; workshop papers", confs),
                         ("Preprints", preprints)):
        if not group:
            continue
        out.append("")
        out.append(f'<h2 class="group">{title}</h2>')
        out.append('<ol class="pubs">')
        out += [ind(render_pub(p), 2) for p in group]
        out.append("</ol>")
    return "\n".join(out)


# ── Awards ───────────────────────────────────────────────────
def render_awards(awards):
    out = ['<ul class="service">']
    for a in sorted(awards, key=lambda a: -int(a["year"])):
        out.append("  <li>")
        out.append(f'    <span class="year">{esc(a["year"])}</span>')
        out.append("    <div>")
        line = f'<b>{esc(a["title"])}</b>'
        if a.get("event"):
            line += f' — {esc(a["event"])}'
        out.append(f"      {line}")
        if a.get("paper"):
            out.append(f'      <br><span class="muted">For “{esc(a["paper"])}”'
                       + (f' with {esc(a["with"])}' if a.get("with") else "") + "</span>")
        if a.get("links"):
            out.append('      <p class="pub-links">'
                       + " ".join(f'<a href="{esc(u)}">{esc(l)}</a>' for l, u in a["links"].items())
                       + "</p>")
        out.append("    </div>")
        out.append("  </li>")
    out.append("</ul>")
    return "\n".join(out)


# ── Committees ───────────────────────────────────────────────
def render_committee_list(items):
    out = ['<ul class="service">']
    for c in sorted(items, key=lambda c: -int(c["year"])):
        out.append("  <li>")
        out.append(f'    <span class="year">{esc(c["year"])}</span>')
        out.append("    <div>")
        text = esc(c["name"])
        if c.get("role"):
            text = f'<b>{esc(c["role"])}</b> — {text}'
        out.append(f"      {text}")
        if c.get("url"):
            label = c.get("url_label") or "Track page"
            out.append(f'      <p class="pub-links"><a href="{esc(c["url"])}">{esc(label)}</a></p>')
        out.append("    </div>")
        out.append("  </li>")
    out.append("</ul>")
    return "\n".join(out)


def render_committees(c):
    return "\n".join([
        '<div class="cols">',
        "  <div>",
        '    <h2 class="group">Organizing committees</h2>',
        ind(render_committee_list(c.get("organizing", [])), 4),
        "  </div>",
        "",
        "  <div>",
        '    <h2 class="group">Program committees</h2>',
        ind(render_committee_list(c.get("program", [])), 4),
        "  </div>",
        "</div>",
    ])


# ── News ─────────────────────────────────────────────────────
def render_news(news):
    news = sorted(news, key=lambda n: str(n["date"]), reverse=True)
    shown = news[:6]
    out = ['<ul class="news">']
    for n in shown:
        out.append("  <li>")
        out.append(f'    <span class="year">{esc(fmt_date(n["date"]))}</span>')
        body = esc(n["text"])
        if n.get("link"):
            body += f' <a href="{esc(n["link"])}">{esc(n.get("link_text") or "More")}</a>'
        out.append(f"    <p>{body}</p>")
        out.append("  </li>")
    out.append("</ul>")
    # Data for the pop-up (index.html script reads this).
    popup = [
        {k: n.get(k) for k in ("id", "date", "title", "text", "link", "link_text", "popup_until")}
        for n in news if n.get("popup")
    ]
    data = json.dumps(popup, ensure_ascii=False).replace("</", "<\\/")
    out.append(f'<script type="application/json" id="news-data">{data}</script>')
    return "\n".join(out)


# ── Main ─────────────────────────────────────────────────────
def replace_block(src, name, content):
    pat = re.compile(
        rf"([ \t]*)<!-- BEGIN:{name}\b[^>]*-->.*?<!-- END:{name} -->", re.S)
    m = pat.search(src)
    if not m:
        sys.exit(f"index.html is missing the <!-- BEGIN:{name} --> / <!-- END:{name} --> markers")
    pad = m.group(1)
    block = (f"{pad}<!-- BEGIN:{name} (generated by scripts/build.py from data/; edit the JSON, not this) -->\n"
             + ind(content, len(pad)) + f"\n{pad}<!-- END:{name} -->")
    return src[:m.start()] + block + src[m.end():]


def main():
    src = INDEX.read_text(encoding="utf-8")
    new = src
    new = replace_block(new, "news", render_news(load("news.json", [])))
    new = replace_block(new, "publications", render_publications(load("publications.json", [])))
    new = replace_block(new, "awards", render_awards(load("awards.json", [])))
    new = replace_block(new, "committees", render_committees(load("committees.json", {})))
    if new != src:
        INDEX.write_text(new, encoding="utf-8")
        print("index.html updated")
    else:
        print("index.html already up to date")


if __name__ == "__main__":
    main()
