#!/usr/bin/env python3
"""Pull new publications and citation counts into data/publications.json.

  1. Reads your public ORCID record (works list).
  2. Any work whose DOI/title is not yet in publications.json is added,
     with authors and venue from Crossref and the abstract from OpenAlex,
     marked "needs_review": true so you can tidy the venue/badges by hand.
     arXiv preprints of papers already listed only add an arXiv link.
  3. Refreshes "citations" for every paper with a DOI (OpenAlex), and fills
     in a missing abstract when OpenAlex has one.

Writes a Markdown summary to sync_summary.md (used as the PR description).
Works you never want on the site: add their DOI or title to
data/sync_ignore.json.

Optional: set the environment variable SYNC_MAILTO to a contact address;
OpenAlex and Crossref then serve requests from their faster "polite pool".

    python3 scripts/sync_orcid.py                            # live
    python3 scripts/sync_orcid.py --orcid-file works.json    # offline test
No third-party packages needed.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ORCID = "0000-0001-5588-2854"

ROOT = Path(__file__).resolve().parent.parent
PUBS = ROOT / "data" / "publications.json"
IGNORE = ROOT / "data" / "sync_ignore.json"
SUMMARY = ROOT / "sync_summary.md"

CONTACT = os.environ.get("SYNC_MAILTO", "").strip()
UA = "personal-site-sync/1.0" + (f" (mailto:{CONTACT})" if CONTACT else "")


def with_contact(url):
    if not CONTACT:
        return url
    return url + ("&" if "?" in url else "?") + urllib.parse.urlencode({"mailto": CONTACT})


def get_json(url, accept="application/json"):
    req = urllib.request.Request(url, headers={"Accept": accept, "User-Agent": UA})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if attempt == 2:
                raise
        except urllib.error.URLError:
            if attempt == 2:
                raise
        time.sleep(2 * (attempt + 1))


def norm_title(t):
    return re.sub(r"[^a-z0-9]", "", (t or "").lower())


def norm_doi(d):
    d = (d or "").strip().lower()
    return re.sub(r"^https?://(dx\.)?doi\.org/", "", d) or None


def is_arxiv(doi):
    return bool(doi) and doi.startswith("10.48550/arxiv.")


# ── ORCID ────────────────────────────────────────────────────
def orcid_works(data):
    works = []
    for g in (data or {}).get("group", []):
        summ = (g.get("work-summary") or [{}])[0]
        ids = {}
        for e in ((g.get("external-ids") or {}).get("external-id") or []):
            ids[e.get("external-id-type")] = e.get("external-id-value")
        title = (((summ.get("title") or {}).get("title")) or {}).get("value")
        year = ((((summ.get("publication-date") or {}).get("year")) or {}).get("value"))
        works.append({
            "title": title,
            "year": int(year) if year and year.isdigit() else None,
            "orcid_type": summ.get("type"),
            "doi": norm_doi(ids.get("doi")),
            "arxiv": ids.get("arxiv"),
            "journal": ((summ.get("journal-title") or {}).get("value")),
        })
    return works


# ── Crossref / OpenAlex ──────────────────────────────────────
def short_name(given, family):
    initials = " ".join(f"{p[0]}." for p in re.split(r"[\s\-]+", given or "") if p)
    return f"{initials} {family}".strip()


def crossref(doi):
    d = get_json(with_contact(f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"))
    return (d or {}).get("message")


def openalex(doi):
    return get_json(with_contact(f"https://api.openalex.org/works/doi:{urllib.parse.quote(doi)}"))


def openalex_abstract(w):
    inv = (w or {}).get("abstract_inverted_index")
    if not inv:
        return None
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


def new_entry(work):
    doi = work["doi"]
    entry = {
        "type": "journal" if work["orcid_type"] == "journal-article" else "conference",
        "year": work["year"],
        "title": work["title"],
        "authors": [],
        "venue": work.get("journal") or "",
        "badges": [],
        "open_access": False,
        "doi": doi,
        "links": {"DOI": f"https://doi.org/{doi}"} if doi else {},
        "abstract": "",
        "needs_review": True,
    }
    if doi:
        cr = crossref(doi)
        if cr:
            entry["authors"] = [short_name(a.get("given"), a.get("family", a.get("name", "")))
                                for a in cr.get("author", [])]
            venue = (cr.get("container-title") or [""])[0]
            bits = []
            if cr.get("volume"):
                bits.append(f"vol. {cr['volume']}")
            if cr.get("issue"):
                bits.append(f"no. {cr['issue']}")
            if cr.get("page"):
                bits.append(f"pp. {cr['page'].replace('-', '–')}")
            if cr.get("type") == "journal-article":
                entry["type"] = "journal"
                venue = f"<em>{venue}</em>" if venue else ""
            elif cr.get("type") in ("proceedings-article", "book-chapter"):
                entry["type"] = "conference"
            entry["venue"] = ", ".join([v for v in [venue] + bits if v])
            if not entry["year"]:
                dp = (cr.get("issued") or {}).get("date-parts") or [[None]]
                entry["year"] = dp[0][0]
        oa = openalex(doi)
        if oa:
            entry["abstract"] = openalex_abstract(oa) or ""
            entry["open_access"] = bool((oa.get("open_access") or {}).get("is_oa"))
            entry["citations"] = oa.get("cited_by_count") or 0
    if not entry["authors"]:
        entry["authors"] = ["T. Tavantzis"]
    return entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orcid-file", help="read ORCID works JSON from a file instead of the API")
    ap.add_argument("--skip-citations", action="store_true")
    args = ap.parse_args()

    pubs = json.loads(PUBS.read_text(encoding="utf-8"))
    ignore = json.loads(IGNORE.read_text(encoding="utf-8")) if IGNORE.exists() else []
    ignore_keys = {norm_doi(x) for x in ignore} | {norm_title(x) for x in ignore}

    by_doi = {norm_doi(p.get("doi")): p for p in pubs if p.get("doi")}
    by_title = {norm_title(p["title"]): p for p in pubs}

    added, linked, cite_changes, errors = [], [], [], []

    # 1. ORCID → new works
    try:
        if args.orcid_file:
            data = json.loads(Path(args.orcid_file).read_text(encoding="utf-8"))
        else:
            data = get_json(f"https://pub.orcid.org/v3.0/{ORCID}/works")
        for w in orcid_works(data):
            key_t = norm_title(w["title"])
            if not key_t or key_t in ignore_keys or (w["doi"] and w["doi"] in ignore_keys):
                continue
            existing = (w["doi"] and by_doi.get(w["doi"])) or by_title.get(key_t)
            arxiv_id = w["arxiv"] or (w["doi"][len("10.48550/arxiv."):] if is_arxiv(w["doi"]) else None)
            if w["orcid_type"] == "preprint" or is_arxiv(w["doi"]):
                # Preprints are not listed on their own; add an arXiv link to the paper if missing.
                if existing and arxiv_id and "arXiv" not in existing.get("links", {}):
                    existing.setdefault("links", {})
                    existing["links"].setdefault("PDF", f"https://arxiv.org/pdf/{arxiv_id}")
                    existing["links"]["arXiv"] = f"https://arxiv.org/abs/{arxiv_id}"
                    linked.append(f"{existing['title']} (arXiv link added)")
                continue
            if existing:
                continue
            entry = new_entry(w)
            pubs.append(entry)
            by_title[key_t] = entry
            if entry.get("doi"):
                by_doi[entry["doi"]] = entry
            added.append(entry)
    except Exception as e:  # keep going so citations still update
        errors.append(f"ORCID step failed: {e}")

    # 2. Citations + missing abstracts
    if not args.skip_citations:
        for p in pubs:
            doi = norm_doi(p.get("doi"))
            if not doi or any(p is a for a in added):
                continue
            try:
                w = openalex(doi)
            except Exception as e:
                errors.append(f"OpenAlex failed for {doi}: {e}")
                continue
            if not w:
                continue
            c = w.get("cited_by_count") or 0
            if c != (p.get("citations") or 0):
                cite_changes.append((p["title"], p.get("citations") or 0, c))
                p["citations"] = c
            if not p.get("abstract"):
                a = openalex_abstract(w)
                if a:
                    p["abstract"] = a
                    linked.append(f"{p['title']} (abstract filled in)")
            time.sleep(0.2)

    PUBS.write_text(json.dumps(pubs, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    lines = ["Automatic update from ORCID and OpenAlex.", ""]
    if added:
        lines += ["### New publications (check venue, badges and author names)", ""]
        lines += [f"- **{p['title']}** ({p['year']}), {', '.join(p['authors'])}" for p in added]
        lines += ["", "Once happy, you can delete their `\"needs_review\": true` line.", ""]
    if linked:
        lines += ["### Other updates", ""] + [f"- {t}" for t in linked] + [""]
    if cite_changes:
        lines += ["### Citation counts", ""]
        lines += [f"- {t}: {a} → {b}" for t, a, b in cite_changes] + [""]
    if errors:
        lines += ["### Problems", ""] + [f"- {e}" for e in errors] + [""]
    if not (added or linked or cite_changes):
        lines.append("No changes.")
    SUMMARY.write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    if errors and not (added or linked or cite_changes):
        sys.exit(1)


if __name__ == "__main__":
    main()
