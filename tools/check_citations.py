"""Check docs/LITERATURE.md citations against the official registries (Phase 1 test aid).

For every entry with a DOI the Crossref record is fetched; for arXiv entries the arXiv API.
The script compares the title (fuzzy) and the year with what the entry says and lists the
registry's first authors so a person can confirm them. Entries without a DOI or arXiv ID are
checked only for a reachable link. It never edits LITERATURE.md.

Usage:  python tools/check_citations.py [--out docs/CITATION_CHECK.md]
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "PramaanDMS-citation-check/1.0 (academic project; mailto:developer7gence@gmail.com)"}


def get(url: str, timeout: int = 20) -> tuple[int, bytes]:
    if not url.startswith(("https://", "http://")):
        raise ValueError(f"only web links are checked, not {url[:20]!r}")  # no file: or other schemes
    req = urllib.request.Request(url, headers=UA)
    try:
        # The scheme is checked above, so urlopen cannot read local files.
        with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310  # nosec B310
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, b""
    except Exception:  # noqa: BLE001 - network failure is a result, not a crash
        return 0, b""


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", " ", s.lower()).split().__str__()


def similarity(a: str, b: str) -> float:
    a2 = " ".join(re.sub(r"[^a-z0-9 ]", " ", a.lower()).split())
    b2 = " ".join(re.sub(r"[^a-z0-9 ]", " ", b.lower()).split())
    if not a2 or not b2:
        return 0.0
    if a2 in b2 or b2 in a2:
        return 1.0
    return difflib.SequenceMatcher(a=a2, b=b2).ratio()


def parse(text: str) -> list[dict]:
    entries = []
    for block in re.split(r"\n(?=\*\*\d+\.\d+ )", text):
        m = re.match(r"\*\*(\d+\.\d+) (.+?)\*\*", block)
        if not m:
            continue
        cit = re.search(r"- Citation: (.+)", block)
        link = re.search(r"Link: (\S+)", block)
        year = re.search(r"- Year: (\d{4})", block)
        title = ""
        if cit:
            t = re.search(r'"(.+?)"', cit.group(1))
            title = t.group(1).rstrip(".") if t else ""
        entries.append({"id": m.group(1), "label": m.group(2), "title": title,
                        "year": year.group(1) if year else "", "link": link.group(1) if link else "",
                        "todo": "TODO: verify" in block})
    return entries


def check(e: dict) -> dict:
    link = e["link"]
    doi = re.search(r"doi\.org/(10\.[^\s|)]+)", link)
    arx = re.search(r"arxiv\.org/(?:abs|pdf)/([0-9]{4}\.[0-9]{4,5})|arXiv\.(\d{4}\.\d{4,5})", link, re.I)
    res = {"source": "", "title": "", "year": "", "authors": "", "title_sim": None, "status": "not checked"}
    if arx and (arx.group(1) or arx.group(2)):
        aid = arx.group(1) or arx.group(2)
        code, body = get(f"https://export.arxiv.org/api/query?id_list={aid}")
        if code == 200 and b"<entry>" in body:
            txt = body.decode("utf-8", "replace")
            ent = txt.split("<entry>", 1)[1]
            res["source"] = f"arXiv {aid}"
            res["title"] = " ".join(re.search(r"<title>(.*?)</title>", ent, re.S).group(1).split())
            res["year"] = re.search(r"<published>(\d{4})", ent).group(1)
            res["authors"] = ", ".join(re.findall(r"<name>(.*?)</name>", ent)[:4])
    elif doi:
        d = doi.group(1).rstrip(".")
        code, body = get("https://api.crossref.org/works/" + urllib.parse.quote(d, safe="/"))
        if code == 200:
            msg = json.loads(body)["message"]
            res["source"] = f"Crossref {d}"
            res["title"] = (msg.get("title") or [""])[0]
            parts = (msg.get("issued") or {}).get("date-parts") or [[None]]
            res["year"] = str(parts[0][0] or "")
            res["authors"] = ", ".join(f"{a.get('given', '')} {a.get('family', '')}".strip()
                                       for a in (msg.get("author") or [])[:4])
        else:
            code2, _ = get(f"https://doi.org/api/handles/{urllib.parse.quote(d, safe='/')}")
            res["source"] = f"DOI {d} (not in Crossref; handle lookup HTTP {code2})"
            res["status"] = "DOI resolves (DataCite or other)" if code2 == 200 else "DOI NOT FOUND"
            return res
    elif link.startswith("http"):
        code, _ = get(link)
        res["source"] = link
        res["status"] = f"link HTTP {code}" if code else "link unreachable"
        return res
    else:
        res["status"] = "no link"
        return res
    if not res["title"]:
        res["status"] = "registry lookup failed"
        return res
    res["title_sim"] = round(similarity(e["title"] or e["label"], res["title"]), 2)
    year_ok = not e["year"] or not res["year"] or abs(int(e["year"]) - int(res["year"])) <= 1
    res["status"] = "MATCH" if res["title_sim"] >= 0.8 and year_ok else "CHECK BY HAND"
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "CITATION_CHECK.md")
    a = ap.parse_args()
    entries = parse((ROOT / "docs" / "LITERATURE.md").read_text(encoding="utf-8"))
    rows = []
    for e in entries:
        r = check(e)
        rows.append((e, r))
        print(f"{e['id']:6s} {r['status']:22s} {e['label'][:60]}", flush=True)
        time.sleep(0.3)  # be polite to the public APIs
    lines = ["# Citation check (automated aid for the Phase 1 spot-check)", "",
             f"Generated by `tools/check_citations.py` on {time.strftime('%Y-%m-%d')}. It compares each entry in "
             "`docs/LITERATURE.md` with the Crossref record (DOI) or the arXiv API. It does not replace the human "
             "spot-check: a team member confirms the list below and signs at the end.", "",
             "| Entry | Status | Title similarity | Registry year | Entry year | Registry first authors | Source |",
             "|---|---|---|---|---|---|---|"]
    for e, r in rows:
        lines.append(f"| {e['id']} {e['label']} | {r['status']} | {r['title_sim'] if r['title_sim'] is not None else '-'} | "
                     f"{r['year'] or '-'} | {e['year'] or '-'} | {r['authors'] or '-'} | {r['source'] or '-'} |")
    counts: dict[str, int] = {}
    for _, r in rows:
        key = r["status"].split(" (")[0]
        counts[key] = counts.get(key, 0) + 1
    lines += ["", "**Totals:** " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())), "",
              "Human confirmation: ______________________ (name), date ____________"]
    a.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("wrote", a.out.relative_to(ROOT), counts)


if __name__ == "__main__":
    sys.exit(main())
