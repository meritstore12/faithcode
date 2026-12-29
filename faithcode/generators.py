"""Generate real files with stdlib only: Markdown/HTML docs, CSV + XLSX
sheets, PPTX + HTML slide decks, SVG/HTML design mockups, whiteboards.

XLSX/PPTX are minimal-but-valid Office Open XML packages (zip + XML) written
by hand - they open in Excel/PowerPoint/LibreOffice/Google Sheets/Slides.
"""
import csv
import html
import io
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape


def _write(path, data, mode="w"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode == "wb":
        path.write_bytes(data)
    else:
        path.write_text(data, encoding="utf-8")
    return str(path)


# ---------------------------------------------------------------- documents
def create_document(path, title, body_markdown):
    """Write a .md doc, or a standalone .html doc if path ends .html."""
    if str(path).endswith((".html", ".htm")):
        paragraphs = "".join(
            f"<p>{html.escape(p)}</p>" for p in body_markdown.split("\n\n") if p.strip())
        doc = (f"<!DOCTYPE html>\n<html><head><meta charset='utf-8'>"
               f"<title>{html.escape(title)}</title>"
               "<style>body{font-family:system-ui,sans-serif;max-width:760px;"
               "margin:2rem auto;padding:0 1rem;line-height:1.6}</style></head>"
               f"<body><h1>{html.escape(title)}</h1>{paragraphs}</body></html>\n")
        return _write(path, doc)
    return _write(path, f"# {title}\n\n{body_markdown.strip()}\n")


# ------------------------------------------------------------------- sheets
def _col_letter(i):
    letters = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def create_sheet(path, rows):
    """rows: list of lists. .csv writes CSV; .xlsx writes a real workbook."""
    rows = [[("" if c is None else c) for c in row] for row in rows]
    if str(path).endswith(".xlsx"):
        cells = []
        for r, row in enumerate(rows, start=1):
            row_cells = []
            for c, value in enumerate(row):
                ref = f"{_col_letter(c)}{r}"
                try:
                    num = float(value)
                    if str(value).strip() not in ("",):
                        row_cells.append(f'<c r="{ref}"><v>{num}</v></c>')
                        continue
                except (TypeError, ValueError):
                    pass
                row_cells.append(
                    f'<c r="{ref}" t="inlineStr"><is><t>{xml_escape(str(value))}</t></is></c>')
            cells.append(f'<row r="{r}">' + "".join(row_cells) + "</row>")
        sheet_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<worksheet xmlns="http://schemas.openxmlformats.org/'
                     'spreadsheetml/2006/main"><sheetData>'
                     + "".join(cells) + "</sheetData></worksheet>")
        workbook_xml = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                        '<workbook xmlns="http://schemas.openxmlformats.org/'
                        'spreadsheetml/2006/main" xmlns:r="http://schemas.'
                        'openxmlformats.org/officeDocument/2006/relationships">'
                        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/>'
                        "</sheets></workbook>")
        content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                         '<Types xmlns="http://schemas.openxmlformats.org/package/'
                         '2006/content-types">'
                         '<Default Extension="rels" ContentType="application/vnd.'
                         'openxmlformats-package.relationships+xml"/>'
                         '<Default Extension="xml" ContentType="application/xml"/>'
                         '<Override PartName="/xl/workbook.xml" ContentType='
                         '"application/vnd.openxmlformats-officedocument.'
                         'spreadsheetml.sheet.main+xml"/>'
                         '<Override PartName="/xl/worksheets/sheet1.xml" '
                         'ContentType="application/vnd.openxmlformats-officedocument.'
                         'spreadsheetml.worksheet+xml"/></Types>')
        rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/'
                'package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
                'officeDocument/2006/relationships/officeDocument" '
                'Target="xl/workbook.xml"/></Relationships>')
        wb_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.'
                   'org/officeDocument/2006/relationships/worksheet" '
                   'Target="worksheets/sheet1.xml"/></Relationships>')
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", content_types)
            z.writestr("_rels/.rels", rels)
            z.writestr("xl/workbook.xml", workbook_xml)
            z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
            z.writestr("xl/worksheets/sheet1.xml", sheet_xml)
        return _write(path, buf.getvalue(), "wb")
    buf = io.StringIO()
    csv.writer(buf).writerows(rows)
    return _write(path, buf.getvalue())


# ------------------------------------------------------------------- slides
def _slide_xml(title, bullets):
    paras = [f'<a:p><a:r><a:rPr lang="en" sz="3200" b="1"/>'
             f'<a:t>{xml_escape(title)}</a:t></a:r></a:p>']
    for b in bullets:
        paras.append(f'<a:p><a:r><a:rPr lang="en" sz="2000"/>'
                     f'<a:t>- {xml_escape(str(b))}</a:t></a:r></a:p>')
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree><p:sp><p:txBody><a:bodyPr/><a:lstStyle/>'
            + "".join(paras) + "</p:txBody></p:sp></p:spTree></p:cSld></p:sld>")


def create_slides(path, title, slides):
    """slides: [{title, bullets:[...]}]. .pptx real deck; .html HTML deck."""
    slides = slides or [{"title": title, "bullets": []}]
    if str(path).endswith((".html", ".htm")):
        sections = "".join(
            f"<section><h2>{html.escape(s.get('title',''))}</h2><ul>"
            + "".join(f"<li>{html.escape(str(b))}</li>" for b in s.get("bullets", []))
            + "</ul></section>" for s in slides)
        doc = (f"<!DOCTYPE html>\n<html><head><meta charset='utf-8'>"
               f"<title>{html.escape(title)}</title><style>"
               "body{font-family:system-ui,sans-serif;background:#111;color:#eee}"
               "section{min-height:90vh;display:flex;flex-direction:column;"
               "justify-content:center;padding:2rem 4rem;border-bottom:2px solid #333}"
               "h2{font-size:2.4rem}li{font-size:1.3rem;margin:.4rem 0}</style></head>"
               f"<body>{sections}</body></html>\n")
        return _write(path, doc)
    n = len(slides)
    slide_ids = "".join(
        f'<p:sldId id="{256 + i}" r:id="rId{2 + i}"/>' for i in range(n))
    presentation = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                    '<p:presentation xmlns:a="http://schemas.openxmlformats.org/'
                    'drawingml/2006/main" xmlns:p="http://schemas.openxmlformats.'
                    'org/presentationml/2006/main" xmlns:r="http://schemas.'
                    'openxmlformats.org/officeDocument/2006/relationships">'
                    f"<p:sldIdLst>{slide_ids}</p:sldIdLst>"
                    '<p:sldSz cx="12192000" cy="6858000"/></p:presentation>')
    pres_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/'
                 'package/2006/relationships">'
                 + "".join(
                     f'<Relationship Id="rId{2 + i}" Type="http://schemas.'
                     'openxmlformats.org/officeDocument/2006/relationships/slide" '
                     f'Target="slides/slide{i + 1}.xml"/>' for i in range(n))
                 + "</Relationships>")
    overrides = "".join(
        f'<Override PartName="/ppt/slides/slide{i + 1}.xml" ContentType='
        '"application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(n))
    content_types = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/'
                     '2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.'
                     'openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '<Override PartName="/ppt/presentation.xml" ContentType='
                     '"application/vnd.openxmlformats-officedocument.'
                     'presentationml.presentation.main+xml"/>'
                     + overrides + "</Types>")
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/'
            'package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/'
            'officeDocument/2006/relationships/officeDocument" '
            'Target="ppt/presentation.xml"/></Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", content_types)
        z.writestr("_rels/.rels", rels)
        z.writestr("ppt/presentation.xml", presentation)
        z.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        for i, s in enumerate(slides):
            z.writestr(f"ppt/slides/slide{i + 1}.xml",
                       _slide_xml(s.get("title", ""), s.get("bullets", [])))
    return _write(path, buf.getvalue(), "wb")


# ------------------------------------------------------- design / whiteboard
def create_design(path, title, body_text=""):
    """SVG mockup (or HTML page) - a starting point the user can edit."""
    if str(path).endswith((".html", ".htm")):
        return create_document(path, title, body_text or "Design mockup")
    lines = [ln for ln in (body_text or "").splitlines() if ln.strip()][:8]
    texts = "".join(
        f'<text x="60" y="{150 + i * 34}" font-size="20" fill="#333">'
        f'{xml_escape(ln[:70])}</text>' for i, ln in enumerate(lines))
    svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="960" height="540" '
           'viewBox="0 0 960 540">'
           '<rect width="960" height="540" fill="#f7f7fa"/>'
           '<rect x="40" y="40" width="880" height="460" rx="16" fill="#ffffff" '
           'stroke="#ddd"/>'
           f'<text x="60" y="105" font-size="36" font-weight="bold" '
           f'font-family="sans-serif" fill="#111">{xml_escape(title[:60])}</text>'
           + texts + "</svg>\n")
    return _write(path, svg)


def create_whiteboard(path, title, items=None):
    """Editable HTML canvas whiteboard (draw with mouse/touch, no CDN)."""
    notes = "".join(f"<li>{html.escape(str(i))}</li>" for i in (items or []))
    doc = f"""<!DOCTYPE html>
<html><head><meta charset='utf-8'><title>{html.escape(title)}</title>
<style>body{{font-family:system-ui,sans-serif;margin:1rem}}
canvas{{border:2px solid #888;background:#fff;touch-action:none;max-width:100%}}</style>
</head><body><h1>{html.escape(title)}</h1><ul>{notes}</ul>
<canvas id='b' width='960' height='540'></canvas>
<p><button onclick="c.clearRect(0,0,960,540)">Clear</button></p>
<script>
var cv=document.getElementById('b'),c=cv.getContext('2d'),down=false;
c.lineWidth=3;c.lineCap='round';
function pos(e){{var r=cv.getBoundingClientRect();
 return [(e.clientX-r.left)*960/r.width,(e.clientY-r.top)*540/r.height];}}
cv.addEventListener('pointerdown',function(e){{down=true;var p=pos(e);
 c.beginPath();c.moveTo(p[0],p[1]);}});
cv.addEventListener('pointermove',function(e){{if(!down)return;var p=pos(e);
 c.lineTo(p[0],p[1]);c.stroke();}});
addEventListener('pointerup',function(){{down=false;}});
</script></body></html>
"""
    return _write(path, doc)
