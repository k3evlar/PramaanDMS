"""Build the Pramaan DMS project report PDF from the Markdown files in docs/report/src.

    python docs/report/build_report.py

Steps: render the Markdown (markdown-it) into one HTML page with the report style, number the
figures and tables per chapter, print it to PDF with headless Microsoft Edge (or Chrome), find the
page of every heading and caption in that PDF (pypdfium2), write the page numbers into the
contents, list of figures and list of tables, and print again. Needs: markdown-it-py, pypdfium2,
and Edge or Chrome on Windows.
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
from pathlib import Path

import pypdfium2 as pdfium
from markdown_it import MarkdownIt

HERE = Path(__file__).resolve().parent
SRC = HERE / "src"
OUT_HTML = HERE / "Pramaan_DMS_Project_Report.html"
OUT_PDF = HERE / "Pramaan_DMS_Project_Report.pdf"
BROWSERS = [
    Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
    Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
]
TITLE = "Pramaan DMS: Project Report"

COVER = """
<section class="cover">
  <div class="cover-band"></div>
  <div class="cover-top">BE, Artificial Intelligence and Machine Learning<br>BMSIT&amp;M, Bengaluru</div>
  <div class="cover-main">
    <div class="cover-kicker">Capstone Project Report</div>
    <div class="cover-title">Pramaan DMS</div>
    <div class="cover-sub">A secure digital document management system for legal and investigation
      documents, with a hybrid Legal Hash that tells an honest copy from a real edit</div>
    <div class="cover-sih">Based on Smart India Hackathon problem statement SIH26190<br>Ministry of Home Affairs</div>
  </div>
  <table class="cover-meta">
    <tr><td>Document</td><td>Complete project documentation</td></tr>
    <tr><td>Version</td><td>1.0, 5 December 2026</td></tr>
    <tr><td>Project status</td><td>Phases 1 to 27 of 28 built and measured</td></tr>
    <tr><td>Code reference</td><td>Branch <code>phase-27</code>, commit <code>b09437e</code></td></tr>
    <tr><td>Data</td><td>Synthetic documents only. No real person or case</td></tr>
  </table>
</section>
"""

CSS = """
@page { size: A4; margin: 20mm 18mm 18mm 18mm;
  @top-left { content: "Pramaan DMS: Project Report"; font: 8.5pt 'Segoe UI', Arial; color: #6b7280; }
  @top-right { content: "SIH26190 · BMSIT&M"; font: 8.5pt 'Segoe UI', Arial; color: #6b7280; }
  @bottom-center { content: "Page " counter(page) " of " counter(pages); font: 8.5pt 'Segoe UI', Arial; color: #6b7280; } }
@page :first { margin: 0; @top-left { content: none } @top-right { content: none } @bottom-center { content: none } }
html { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
body { font-family: Calibri, 'Segoe UI', Arial, sans-serif; font-size: 10.6pt; line-height: 1.45; color: #1f2937; margin: 0; }
p { margin: 0 0 7pt 0; text-align: justify; }
a { color: #1e3a8a; text-decoration: none; }
code { font-family: Consolas, 'Cascadia Mono', monospace; font-size: 9pt; background: #f1f5f9; padding: 0 2px; border-radius: 2px; }
pre { font-family: Consolas, monospace; font-size: 8.4pt; line-height: 1.3; background: #f8fafc; border: 1px solid #e2e8f0;
      border-left: 3px solid #1e3a8a; padding: 7pt 9pt; white-space: pre; overflow: hidden; break-inside: avoid; margin: 4pt 0 10pt; }
pre code { background: none; padding: 0; font-size: inherit; }
ul, ol { margin: 0 0 7pt 0; padding-left: 18pt; }
li { margin-bottom: 2pt; }
h1 { break-before: page; font-family: 'Segoe UI', Calibri, Arial; font-size: 20pt; color: #0f2a5f; margin: 0 0 12pt 0;
     padding-bottom: 6pt; border-bottom: 2.5px solid #0f2a5f; }
h1 .num { color: #b45309; margin-right: 6pt; }
h2 { font-family: 'Segoe UI', Calibri, Arial; font-size: 13.5pt; color: #0f2a5f; margin: 16pt 0 6pt; break-after: avoid; }
h3 { font-family: 'Segoe UI', Calibri, Arial; font-size: 11pt; color: #1e3a8a; margin: 11pt 0 4pt; break-after: avoid; }
h2 + p, h3 + p { break-before: avoid; }
table { border-collapse: collapse; width: 100%; margin: 2pt 0 11pt; font-size: 9.2pt; line-height: 1.32; }
thead { display: table-header-group; }
tr { break-inside: avoid; }
th { background: #0f2a5f; color: white; text-align: left; padding: 4pt 5pt; font-weight: 600; vertical-align: bottom; }
td { border-bottom: 1px solid #dbe2ea; padding: 3.5pt 5pt; vertical-align: top; text-align: left; }
tbody tr:nth-child(even) td { background: #f6f8fb; }
.tcap { font-weight: 600; color: #0f2a5f; font-size: 9.3pt; margin: 8pt 0 3pt; text-align: left; break-after: avoid; }
.tcap .lab, figcaption .lab { color: #b45309; }
figure { margin: 6pt 0 12pt; text-align: center; break-inside: avoid; }
figure img { max-width: 100%; max-height: 205mm; border: 1px solid #e5e7eb; }
figure.shot img { max-height: 150mm; box-shadow: 0 1px 4px rgba(0,0,0,.15); }
figcaption { font-weight: 600; color: #0f2a5f; font-size: 9.3pt; margin-top: 4pt; }
blockquote { margin: 4pt 0 10pt; padding: 6pt 10pt; background: #fff7ed; border-left: 3px solid #b45309; break-inside: avoid; }
blockquote p { margin: 0 0 3pt; text-align: left; }
.keybox { border: 1px solid #c7d2fe; background: #eef2ff; padding: 8pt 11pt; margin: 6pt 0 12pt; break-inside: avoid; }
.keybox p { margin: 0 0 4pt; }
.refs p { padding-left: 22pt; text-indent: -22pt; text-align: left; font-size: 9.6pt; margin-bottom: 5pt; word-break: break-word; }
hr { border: none; border-top: 1px solid #cbd5e1; margin: 10pt 0; }
/* cover */
.cover { height: 297mm; width: 210mm; position: relative; background: #0f2a5f; color: white; break-after: page; overflow: hidden; }
.cover-band { position: absolute; left: 0; top: 0; width: 12mm; height: 297mm; background: #b45309; }
.cover-top { position: absolute; top: 28mm; left: 30mm; right: 22mm; font: 12pt 'Segoe UI', Arial; color: #cbd5e1; line-height: 1.5; }
.cover-main { position: absolute; top: 78mm; left: 30mm; right: 22mm; }
.cover-kicker { font: 600 13pt 'Segoe UI', Arial; color: #fbbf24; letter-spacing: 1.5pt; text-transform: uppercase; }
.cover-title { font: 700 46pt 'Segoe UI', Arial; margin: 6mm 0 6mm; }
.cover-sub { font: 15pt 'Segoe UI', Arial; color: #e2e8f0; line-height: 1.4; }
.cover-sih { margin-top: 14mm; font: 12pt 'Segoe UI', Arial; color: #cbd5e1; line-height: 1.5; border-left: 3px solid #fbbf24; padding-left: 5mm; }
.cover-meta { position: absolute; bottom: 26mm; left: 30mm; width: 150mm; font: 10pt 'Segoe UI', Arial; color: #e2e8f0; }
.cover-meta td { border: none; border-top: 1px solid rgba(255,255,255,.2); padding: 2.2mm 0; background: none !important; }
.cover-meta td:first-child { width: 42mm; color: #fbbf24; }
.cover-meta code { background: rgba(255,255,255,.12); color: white; }
/* front matter */
.front h1 { break-before: page; }
.toc { list-style: none; padding: 0; margin: 0; }
.toc li { display: flex; align-items: baseline; margin: 0; }
.toc li.l1 { font-weight: 700; color: #0f2a5f; margin-top: 5pt; font-size: 10.5pt; }
.toc li.l2 { padding-left: 16pt; font-size: 9.8pt; }
.toc .t { flex: 0 1 auto; }
.toc .dots { flex: 1 1 auto; border-bottom: 1px dotted #94a3b8; margin: 0 4pt; transform: translateY(-3pt); }
.toc .p { flex: 0 0 auto; min-width: 16pt; text-align: right; }
.marker { color: white; font-size: 1pt; line-height: 1pt; }
"""


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def norm(text: str) -> str:
    """Text as compared with the PDF text: lower case, letters and digits only."""
    return re.sub(r"[^a-z0-9]", "", html.unescape(text).lower())


def render_body() -> tuple[str, str, list[dict], list[dict], list[dict]]:
    md = MarkdownIt("commonmark", {"html": True, "typographer": False}).enable("table")
    files = sorted(SRC.glob("*.md"))
    front_md = "\n\n".join(f.read_text(encoding="utf-8") for f in files if f.name.startswith("00_"))
    body_md = "\n\n".join(f.read_text(encoding="utf-8") for f in files if not f.name.startswith("00_"))
    front_html = md.render(front_md)
    body_html = md.render(body_md)

    headings: list[dict] = []
    figures: list[dict] = []
    tables: list[dict] = []
    state = {"chap": "0", "fig": 0, "tab": 0}

    def chapter_key(title: str) -> str:
        m = re.match(r"(\d+)\.\s", title)
        if m:
            return m.group(1)
        m = re.match(r"Appendix ([A-Z])", title)
        return m.group(1) if m else "R"

    def on_token(m: re.Match[str]) -> str:
        tag = m.group(0)
        if tag.startswith("<h1>") or tag.startswith("<h2>"):
            level = int(tag[2])
            inner = m.group("h")
            text = re.sub(r"<[^>]+>", "", inner)
            hid = "s-" + slug(text)
            if level == 1:
                state.update(chap=chapter_key(text), fig=0, tab=0)
                num = re.match(r"(\d+\.)\s+(.*)", inner)
                if num:
                    inner = f'<span class="num">{num.group(1)}</span>{num.group(2)}'
            headings.append({"level": level, "text": text, "id": hid})
            return f'<h{level} id="{hid}">{inner}</h{level}>'
        if m.group("img") is not None:
            alt, src = html.unescape(m.group("alt")), m.group("img")
            cap = re.sub(r"^Figure:\s*", "", alt)
            shot = cap.startswith("[shot]")
            cap = cap.replace("[shot]", "").strip()
            state["fig"] += 1
            label = f"Figure {state['chap']}.{state['fig']}"
            figures.append({"label": label, "text": cap})
            cls = ' class="shot"' if shot else ""
            return (f'<figure{cls}><img src="{src}" alt="{html.escape(cap)}">'
                    f'<figcaption><span class="lab">{label}:</span> {html.escape(cap)}</figcaption></figure>')
        cap = m.group("tab")
        state["tab"] += 1
        label = f"Table {state['chap']}.{state['tab']}"
        tables.append({"label": label, "text": re.sub(r"<[^>]+>", "", cap)})
        return f'<p class="tcap"><span class="lab">{label}:</span> {cap}</p>'

    pattern = re.compile(
        r"<h[12]>(?P<h>.*?)</h[12]>"
        r'|<p><img src="(?P<img>[^"]+)" alt="(?P<alt>[^"]*)"\s*/?></p>'
        r"|<p>Table:\s*(?P<tab>.*?)</p>",
        re.S,
    )
    body_html = pattern.sub(on_token, body_html)
    return front_html, body_html, headings, figures, tables


def toc_html(headings: list[dict], figures: list[dict], tables: list[dict], pages: dict[str, str]) -> str:
    def row(cls: str, text: str, href: str, key: str) -> str:
        return (f'<li class="{cls}"><a class="t" href="#{href}">{html.escape(text)}</a>'
                f'<span class="dots"></span><span class="p">{pages.get(key, "00")}</span></li>')

    out = ['<section class="front"><h1 id="contents">Contents</h1><ul class="toc">']
    for h in headings:
        out.append(row(f"l{h['level']}", h["text"], h["id"], "h:" + h["id"]))
    out.append('</ul><h1 id="list-of-figures">List of figures</h1><ul class="toc">')
    for f in figures:
        out.append(row("l2", f"{f['label']}: {f['text']}", "", "f:" + f["label"]))
    out.append('</ul><h1 id="list-of-tables">List of tables</h1><ul class="toc">')
    for t in tables:
        out.append(row("l2", f"{t['label']}: {t['text']}", "", "t:" + t["label"]))
    out.append('</ul><p class="marker">ZZBODYSTARTZZ</p></section>')
    return "\n".join(out)


def page_html(front: str, toc: str, body: str) -> str:
    return (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{TITLE}</title>'
            f"<style>{CSS}</style></head><body>{COVER}<section class=\"front\">{front}</section>"
            f"{toc}<main>{body}</main></body></html>")


def print_pdf(html_path: Path, pdf_path: Path) -> None:
    browser = next((b for b in BROWSERS if b.exists()), None)
    if browser is None:
        sys.exit("Microsoft Edge or Google Chrome was not found.")
    subprocess.run([str(browser), "--headless", "--disable-gpu", "--no-pdf-header-footer",
                    "--generate-pdf-document-outline", f"--print-to-pdf={pdf_path}",
                    html_path.resolve().as_uri()], check=True, capture_output=True)


def find_pages(pdf_path: Path, headings: list[dict], figures: list[dict], tables: list[dict]) -> dict[str, str]:
    doc = pdfium.PdfDocument(str(pdf_path))
    texts = [norm(doc[i].get_textpage().get_text_range()) for i in range(len(doc))]
    start = next(i for i, t in enumerate(texts) if "zzbodystartzz" in t) + 1
    pages: dict[str, str] = {}

    def locate(items: list[tuple[str, str]]) -> None:
        cur = start
        for key, needle in items:
            for i in range(cur, len(texts)):
                if needle in texts[i]:
                    pages[key] = str(i + 1)
                    cur = i
                    break
            else:
                print(f"  not found: {key}")

    locate([("h:" + h["id"], norm(h["text"])) for h in headings])
    locate([("f:" + f["label"], norm(f"{f['label']}: {f['text']}")[:60]) for f in figures])
    locate([("t:" + t["label"], norm(f"{t['label']}: {t['text']}")[:60]) for t in tables])
    doc.close()
    return pages


def main() -> None:
    front, body, headings, figures, tables = render_body()
    for dash in ("\u2014", "\u2013"):
        if dash in front + body:
            sys.exit("An em or en dash is in the report text. Use a colon or a comma.")
    pages: dict[str, str] = {}
    for _ in range(2):
        OUT_HTML.write_text(page_html(front, toc_html(headings, figures, tables, pages), body), encoding="utf-8")
        print_pdf(OUT_HTML, OUT_PDF)
        pages = find_pages(OUT_PDF, headings, figures, tables)
    OUT_HTML.write_text(page_html(front, toc_html(headings, figures, tables, pages), body), encoding="utf-8")
    print_pdf(OUT_HTML, OUT_PDF)
    n = len(pdfium.PdfDocument(str(OUT_PDF)))
    print(f"{OUT_PDF.name}: {n} pages, {len(headings)} headings, {len(figures)} figures, {len(tables)} tables")


if __name__ == "__main__":
    main()
