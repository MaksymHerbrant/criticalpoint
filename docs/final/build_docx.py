"""report.md → «CriticalPoint — звіт.docx» (Times New Roman 14, 1,5 інтервалу, зміст, нумерація розділів).

    python docs/final/build_report.py && python docs/final/build_docx.py
"""
import subprocess
import sys
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

FINAL = Path(__file__).resolve().parent
MD = FINAL / "report.md"
TMP_MD = FINAL / "_report_for_docx.md"
OUT = Path(sys.argv[1]) if len(sys.argv) > 1 else FINAL / "CriticalPoint - звіт.docx"
FONT = "Times New Roman"

TOC_XML = """<w:p><w:pPr><w:pStyle w:val="TOCHeading"/></w:pPr><w:r><w:t>ЗМІСТ</w:t></w:r></w:p>
<w:p><w:r><w:fldChar w:fldCharType="begin" w:dirty="true"/></w:r><w:r><w:instrText xml:space="preserve"> TOC \\o "1-2" \\h \\z \\u </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r><w:r><w:t>Зміст оновиться автоматично під час відкриття (або натисніть F9).</w:t></w:r><w:r><w:fldChar w:fldCharType="end"/></w:r></w:p>"""


TEXT_WIDTH_CM = 17.0


def fit_columns(table):
    """Ширини колонок за вмістом: кожна не вужча за найдовше слово, решту ділимо пропорційно обсягу тексту."""
    rows = [[c.text for c in r.cells] for r in table.rows]
    ncols = max(len(r) for r in rows)
    longest, volume = [0] * ncols, [0] * ncols
    for r in rows:
        for j, text in enumerate(r[:ncols]):
            words = text.split()
            longest[j] = max(longest[j], max((len(w) for w in words), default=0))
            volume[j] += len(text)
    char_cm = 0.2  # ширина символу 11 pt Times New Roman
    minw = [min(4.5, max(1.2, l * char_cm + 0.3)) for l in longest]
    if sum(minw) > TEXT_WIDTH_CM:
        minw = [w * TEXT_WIDTH_CM / sum(minw) for w in minw]
    rest = TEXT_WIDTH_CM - sum(minw)
    weights = [max(v, 1) ** 0.8 for v in volume]
    widths = [m + rest * w / sum(weights) for m, w in zip(minw, weights)]
    tbl_pr = table._tbl.tblPr
    for el in tbl_pr.findall(qn("w:tblW")) + tbl_pr.findall(qn("w:tblLayout")):
        tbl_pr.remove(el)
    tw = OxmlElement("w:tblW")
    tw.set(qn("w:w"), str(int(TEXT_WIDTH_CM * 567)))
    tw.set(qn("w:type"), "dxa")
    tbl_pr.append(tw)
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    tbl_pr.append(layout)
    for gc, w in zip(table._tbl.tblGrid.findall(qn("w:gridCol")), widths):
        gc.set(qn("w:w"), str(int(w * 567)))
    for r in table.rows:
        for c, w in zip(r.cells, widths):
            c.width = Cm(w)


def set_font(style_or_run, size=None, bold=None, color=None):
    font = style_or_run.font
    font.name = FONT
    element = style_or_run.element
    rpr = element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), FONT)
    for attr in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        if rfonts.get(qn(attr)) is not None:
            del rfonts.attrib[qn(attr)]
    if size:
        font.size = Pt(size)
    if bold is not None:
        font.bold = bold
    if color is not None:
        font.color.rgb = color


def page_number_footer(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    for kind, text in (("begin", None), (None, " PAGE "), ("end", None)):
        if kind:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), kind)
        else:
            el = OxmlElement("w:instrText")
            el.set(qn("xml:space"), "preserve")
            el.text = text
        run._r.append(el)
    set_font(run, 12)


def main():
    md = MD.read_text(encoding="utf-8").replace("TOC_PLACEHOLDER", TOC_XML)
    TMP_MD.write_text(md, encoding="utf-8")
    subprocess.run(["pandoc", str(TMP_MD), "-o", str(OUT), "--number-sections", "--resource-path", str(FINAL)], check=True)
    TMP_MD.unlink()

    doc = Document(str(OUT))
    for section in doc.sections:
        section.page_width, section.page_height = Cm(21), Cm(29.7)
        section.left_margin, section.right_margin = Cm(2.5), Cm(1.5)
        section.top_margin, section.bottom_margin = Cm(2), Cm(2)
        page_number_footer(section)
        section.different_first_page_header_footer = True  # без номера на титулці

    for style in doc.styles:
        if style.type != 1:
            continue
        name = style.name.lower()
        set_font(style)
        pf = style.paragraph_format
        if name.startswith("heading") or name in ("title", "subtitle", "toc heading"):
            set_font(style, 16 if name in ("heading 1", "toc heading") else 14, True, RGBColor(0, 0, 0))
            style.font.italic = False
            pf.space_before, pf.space_after = Pt(12), Pt(6)
            pf.keep_with_next = True
            if name in ("heading 1", "toc heading"):
                pf.page_break_before = True
                pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif name in ("normal", "body text", "first paragraph", "block text"):
            set_font(style, 14)
            pf.line_spacing = 1.5
            pf.first_line_indent = Cm(1.25)
            pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            pf.space_after = Pt(0)
        elif name == "compact":
            set_font(style, 14)
            pf.line_spacing = 1.5
        elif name in ("image caption", "caption", "captioned figure"):
            set_font(style, 12)
            style.font.italic = False
            pf.alignment = WD_ALIGN_PARAGRAPH.CENTER
            pf.first_line_indent = Cm(0)
            pf.space_after = Pt(12)
        elif name in ("source code", "verbatim char"):
            style.font.name = "Consolas"
            style.font.size = Pt(10)
        elif name.startswith("toc "):
            set_font(style, 14)

    for p in doc.paragraphs:
        sname = p.style.name.lower()
        if p._p.xpath(".//w:drawing"):
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.keep_with_next = True
        if sname in ("center", "centertitle", "right"):
            p.paragraph_format.first_line_indent = Cm(0)
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if sname == "right" else WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            for run in p.runs:
                set_font(run, 20 if sname == "centertitle" else 14, True if sname == "centertitle" else None)
        if sname == "source code":
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.first_line_indent = Cm(0)
            p.paragraph_format.line_spacing = 1.0
        if sname.startswith("heading"):
            for run in p.runs:
                set_font(run)  # заголовки з кодом у назві

    for table in doc.tables:
        table.alignment = WD_TABLE_ALIGNMENT.CENTER
        fit_columns(table)
        borders = OxmlElement("w:tblBorders")
        for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
            el = OxmlElement(f"w:{edge}")
            el.set(qn("w:val"), "single")
            el.set(qn("w:sz"), "4")
            el.set(qn("w:color"), "000000")
            borders.append(el)
        table._tbl.tblPr.append(borders)
        for i, row in enumerate(table.rows):
            for cell in row.cells:
                for p in cell.paragraphs:
                    p.paragraph_format.first_line_indent = Cm(0)
                    p.paragraph_format.line_spacing = 1.0
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    for run in p.runs:
                        set_font(run, 11, True if i == 0 else None)

    # Широкі діаграми — на всю ширину тексту (pandoc обмежує 14,8 см), висота не більше 24 см.
    emu_cm = 360000
    for inline in doc.element.body.iter(qn("wp:inline")):
        ext = inline.find(qn("wp:extent"))
        cx, cy = int(ext.get("cx")), int(ext.get("cy"))
        scale = min(TEXT_WIDTH_CM * emu_cm / cx, 24 * emu_cm / cy)
        if scale > 1.01 and cx >= 14.5 * emu_cm:  # лише ті, що впираються в обмеження pandoc
            cx, cy = int(cx * scale), int(cy * scale)
            ext.set("cx", str(cx)); ext.set("cy", str(cy))
            for a_ext in inline.iter(qn("a:ext")):
                a_ext.set("cx", str(cx)); a_ext.set("cy", str(cy))

    # Word оновлює поля (зміст) під час відкриття.
    settings = doc.settings.element
    upd = OxmlElement("w:updateFields")
    upd.set(qn("w:val"), "true")
    settings.append(upd)
    doc.save(str(OUT))
    print(OUT)


if __name__ == "__main__":
    main()
