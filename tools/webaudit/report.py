from __future__ import annotations

from datetime import datetime, timezone

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

INK = RGBColor(0x1A, 0x1A, 0x1A)
GRAPHITE = RGBColor(0x44, 0x44, 0x44)
MUTED = RGBColor(0x6B, 0x6B, 0x6B)
RULE = "1A1A1A"
HAIRLINE = "BFBFBF"
FILL_LABEL = "F2F2F2"
FILL_HEADER = "E6E6E6"
MONO = "Consolas"
SANS = "Calibri"

SEV_LABEL = {
    "Critical": "Kritis",
    "High": "Tinggi",
    "Medium": "Sedang",
    "Low": "Rendah",
    "Info": "Informasi",
}
PRIORITY = {
    "Critical": "Segera",
    "High": "Prioritas Tinggi",
    "Medium": "Jangka Pendek",
    "Low": "Jangka Menengah",
    "Info": "Opsional",
}

PPR_SEQUENCE = (
    "w:pStyle", "w:keepNext", "w:keepLines", "w:pageBreakBefore", "w:framePr",
    "w:widowControl", "w:numPr", "w:suppressLineNumbers", "w:pBdr", "w:shd",
    "w:tabs", "w:suppressAutoHyphens", "w:kinsoku", "w:wordWrap",
    "w:overflowPunct", "w:topLinePunct", "w:autoSpaceDE", "w:autoSpaceDN",
    "w:bidi", "w:adjustRightInd", "w:snapToGrid", "w:spacing", "w:ind",
    "w:contextualSpacing", "w:mirrorIndents", "w:suppressOverlap", "w:jc",
    "w:textDirection", "w:textAlignment", "w:textboxTightWrap", "w:outlineLvl",
    "w:divId", "w:cnfStyle", "w:rPr", "w:sectPr", "w:pPrChange",
)
TCPR_SEQUENCE = (
    "w:cnfStyle", "w:tcW", "w:gridSpan", "w:hMerge", "w:vMerge", "w:tcBorders",
    "w:shd", "w:noWrap", "w:tcMar", "w:textDirection", "w:tcFitText",
    "w:vAlign", "w:hideMark",
)
TBLPR_SEQUENCE = (
    "w:tblStyle", "w:tblpPr", "w:tblOverlap", "w:bidiVisual",
    "w:tblStyleRowBandSize", "w:tblStyleColBandSize", "w:tblW", "w:jc",
    "w:tblCellSpacing", "w:tblInd", "w:tblBorders", "w:shd", "w:tblLayout",
    "w:tblCellMar", "w:tblLook", "w:tblCaption", "w:tblDescription",
)
TRPR_SEQUENCE = (
    "w:cnfStyle", "w:divId", "w:gridBefore", "w:gridAfter", "w:wBefore",
    "w:wAfter", "w:cantSplit", "w:trHeight", "w:tblHeader", "w:tblCellSpacing",
    "w:jc", "w:hidden",
)


def _insert_ordered(parent, element, sequence) -> None:
    """Sisipkan elemen XML pada urutan skema OOXML yang benar."""
    local = element.tag.split("}")[-1]
    tag = f"w:{local}"
    if tag not in sequence:
        parent.append(element)
        return
    for name in sequence[sequence.index(tag) + 1:]:
        following = parent.find(qn(name))
        if following is not None:
            following.addprevious(element)
            return
    parent.append(element)


# --- Primitif dokumen ------------------------------------------------------


def _set_font(style, name: str) -> None:
    style.font.name = name
    fonts = style.element.get_or_add_rPr().get_or_add_rFonts()
    for attribute in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        fonts.set(qn(attribute), name)


def _strip_theme_decorations(style) -> None:
    """Hapus warna dan garis bawaan tema Word agar dokumen tetap monokrom."""
    rpr = style.element.get_or_add_rPr()
    for tag in ("w:color", "w:u"):
        for element in rpr.findall(qn(tag)):
            rpr.remove(element)


def _neutralize_theme_styles(doc) -> None:
    """Style bawaan Word yang tidak dipakai tetap dibersihkan agar tidak membawa warna tema."""
    for name in (
        "Title", "Subtitle", "Quote", "Intense Quote", "Intense Emphasis",
        "Subtle Emphasis", "Subtle Reference", "Intense Reference", "Caption",
        "Heading 4", "Heading 5", "Heading 6", "Heading 7", "Heading 8", "Heading 9",
    ):
        try:
            style = doc.styles[name]
        except KeyError:
            continue
        try:
            _strip_theme_decorations(style)
            style.font.color.rgb = INK if name.startswith("Heading") else MUTED
        except (AttributeError, ValueError, TypeError):
            continue
        ppr = style.element.find(qn("w:pPr"))
        if ppr is not None:
            for borders in ppr.findall(qn("w:pBdr")):
                ppr.remove(borders)


def _strip_theme_colors(path: str) -> None:
    """Hapus atribut themeColor dari styles.xml agar seluruh template memakai warna eksplisit."""
    import os
    import re
    import zipfile

    temporary = f"{path}.tmp"
    with zipfile.ZipFile(path) as source, zipfile.ZipFile(
        temporary, "w", zipfile.ZIP_DEFLATED
    ) as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename == "word/styles.xml":
                text = data.decode("utf-8")
                text = re.sub(r'\s+w:themeColor="[^"]*"', "", text)
                data = text.encode("utf-8")
            target.writestr(item, data)
    os.replace(temporary, path)


def _field(paragraph, instruction: str) -> None:
    run = paragraph.add_run()
    run.font.size = Pt(8)
    run.font.color.rgb = MUTED
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    instruction_element = OxmlElement("w:instrText")
    instruction_element.set(qn("xml:space"), "preserve")
    instruction_element.text = instruction
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for element in (begin, instruction_element, separate, end):
        run._r.append(element)


def _paragraph_rule(paragraph, *, color: str = RULE, size: int = 8) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    borders = OxmlElement("w:pBdr")
    line = OxmlElement("w:bottom")
    line.set(qn("w:val"), "single")
    line.set(qn("w:sz"), str(size))
    line.set(qn("w:space"), "4")
    line.set(qn("w:color"), color)
    borders.append(line)
    _insert_ordered(ppr, borders, PPR_SEQUENCE)


def _shade_paragraph(paragraph, fill: str = FILL_LABEL) -> None:
    ppr = paragraph._p.get_or_add_pPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    _insert_ordered(ppr, shading, PPR_SEQUENCE)


def _shade_cell(cell, fill: str) -> None:
    tcpr = cell._tc.get_or_add_tcPr()
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), fill)
    _insert_ordered(tcpr, shading, TCPR_SEQUENCE)


def _table_borders(table, color: str = HAIRLINE, size: int = 4) -> None:
    tblpr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), str(size))
        element.set(qn("w:space"), "0")
        element.set(qn("w:color"), color)
        borders.append(element)
    _insert_ordered(tblpr, borders, TBLPR_SEQUENCE)


def _table_margins(table, top=50, bottom=50, left=85, right=85) -> None:
    tblpr = table._tbl.tblPr
    margins = OxmlElement("w:tblCellMar")
    for name, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        element = OxmlElement(f"w:{name}")
        element.set(qn("w:w"), str(value))
        element.set(qn("w:type"), "dxa")
        margins.append(element)
    _insert_ordered(tblpr, margins, TBLPR_SEQUENCE)


def _repeat_header(row) -> None:
    trpr = row._tr.get_or_add_trPr()
    element = OxmlElement("w:tblHeader")
    element.set(qn("w:val"), "true")
    _insert_ordered(trpr, element, TRPR_SEQUENCE)


def _cell(cell, text, *, bold=False, size=9, color=INK, mono=False, align=None) -> None:
    cell.text = ""
    paragraph = cell.paragraphs[0]
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    if align is not None:
        paragraph.alignment = align
    run = paragraph.add_run("" if text is None else str(text))
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.bold = bold
    if mono:
        run.font.name = MONO
    cell.vertical_alignment = WD_ALIGN_VERTICAL.TOP


def _add_table(container, rows, cols, total_width_cm):
    """python-docx memakai signature berbeda untuk Document dan header/footer."""
    width = Cm(total_width_cm)
    try:
        return container.add_table(rows=rows, cols=cols, width=width)
    except TypeError:
        return container.add_table(rows=rows, cols=cols)


def _table(doc, headers, rows, widths=None, font_size=9):
    table = _add_table(doc, 1, len(headers), sum(widths) if widths else 16.6)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _table_borders(table)
    _table_margins(table)
    header_row = table.rows[0]
    _repeat_header(header_row)
    for index, title in enumerate(headers):
        _cell(header_row.cells[index], title, bold=True, size=8.5)
        _shade_cell(header_row.cells[index], FILL_HEADER)
    for values in rows:
        cells = table.add_row().cells
        for index, value in enumerate(values):
            _cell(cells[index], value, size=font_size)
    if widths:
        for row in table.rows:
            for index, width in enumerate(widths):
                row.cells[index].width = Cm(width)
    return table


def _key_value_table(doc, rows, widths=(5.2, 11.4), font_size=9):
    table = _add_table(doc, 0, 2, sum(widths))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    _table_borders(table)
    _table_margins(table)
    for label, value in rows:
        cells = table.add_row().cells
        _cell(cells[0], label, bold=True, size=font_size, color=GRAPHITE)
        _shade_cell(cells[0], FILL_LABEL)
        _cell(cells[1], value, size=font_size)
        cells[0].width = Cm(widths[0])
        cells[1].width = Cm(widths[1])
    return table


def _spacer(doc, points: int = 6) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_before = Pt(0)
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.add_run("").font.size = Pt(points)


def _body(doc, text, *, size=10, color=INK, italic=False, space_after=6):
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(space_after)
    run = paragraph.add_run(str(text))
    run.font.size = Pt(size)
    run.font.color.rgb = color
    run.italic = italic
    return paragraph


def _note(doc, text) -> None:
    _body(doc, text, size=8.5, color=MUTED, italic=True, space_after=8)


def _label(doc, label: str, value: str, *, mono=False) -> None:
    paragraph = doc.add_paragraph()
    paragraph.paragraph_format.space_after = Pt(5)
    heading = paragraph.add_run(f"{label}. ")
    heading.bold = True
    heading.font.size = Pt(9.5)
    heading.font.color.rgb = GRAPHITE
    run = paragraph.add_run(value)
    if mono:
        run.font.name = MONO
        run.font.size = Pt(8.5)
        _shade_paragraph(paragraph)
    else:
        run.font.size = Pt(9.5)


def _bullets(doc, items, size=9.5) -> None:
    for item in items:
        paragraph = doc.add_paragraph(str(item), style="List Bullet")
        paragraph.paragraph_format.space_after = Pt(3)
        for run in paragraph.runs:
            run.font.size = Pt(size)
            run.font.color.rgb = INK


# --- Kerangka halaman ------------------------------------------------------


def _setup_styles(doc) -> None:
    normal = doc.styles["Normal"]
    _set_font(normal, SANS)
    normal.font.size = Pt(10)
    normal.font.color.rgb = INK
    normal.paragraph_format.space_after = Pt(6)
    normal.paragraph_format.line_spacing = 1.15

    for name, size, before, after in (
        ("Heading 1", 13.5, 18, 8),
        ("Heading 2", 11, 12, 4),
        ("Heading 3", 10, 10, 3),
    ):
        style = doc.styles[name]
        _set_font(style, SANS)
        _strip_theme_decorations(style)
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.italic = False
        style.font.color.rgb = INK
        style.paragraph_format.space_before = Pt(before)
        style.paragraph_format.space_after = Pt(after)
        style.paragraph_format.keep_with_next = True
        style.paragraph_format.line_spacing = 1.1

    _neutralize_theme_styles(doc)


def _frameless_table(container, columns, widths):
    table = _add_table(container, 1, columns, sum(widths))
    table.autofit = False
    for index, width in enumerate(widths):
        table.rows[0].cells[index].width = Cm(width)
    return table


def _setup_page(doc) -> None:
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.3)
    section.bottom_margin = Cm(2.1)
    section.left_margin = Cm(2.3)
    section.right_margin = Cm(2.1)
    section.header_distance = Cm(1.0)
    section.footer_distance = Cm(1.0)

    header = section.header
    header_table = _frameless_table(header, 2, (11.4, 5.2))
    left, right = header_table.rows[0].cells
    _cell(left, "Laporan Audit Keamanan Website", size=8, color=MUTED)
    _cell(right, "DOKUMEN RAHASIA", size=8, color=MUTED, align=WD_ALIGN_PARAGRAPH.RIGHT)
    rule = header.add_paragraph()
    rule.paragraph_format.space_before = Pt(2)
    rule.paragraph_format.space_after = Pt(0)
    _paragraph_rule(rule, color=HAIRLINE, size=6)

    footer = section.footer
    footer_table = _frameless_table(footer, 3, (5.4, 5.2, 6.0))
    left, center, right = footer_table.rows[0].cells
    _cell(left, "AI-TOOLS", size=8, color=MUTED)

    center.text = ""
    center_paragraph = center.paragraphs[0]
    center_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    center_paragraph.paragraph_format.space_after = Pt(0)
    run = center_paragraph.add_run("Halaman ")
    run.font.size = Pt(8)
    run.font.color.rgb = MUTED
    _field(center_paragraph, "PAGE")
    run = center_paragraph.add_run(" dari ")
    run.font.size = Pt(8)
    run.font.color.rgb = MUTED
    _field(center_paragraph, "NUMPAGES")

    _cell(right, "Hanya untuk pihak berwenang", size=8, color=MUTED, align=WD_ALIGN_PARAGRAPH.RIGHT)


# --- Bagian dokumen --------------------------------------------------------


def _format_datetime(value) -> str:
    if not value:
        return "-"
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return parsed.strftime("%d %B %Y, %H:%M UTC")
    except ValueError:
        return str(value)


def _document_number(data) -> str:
    scanned = str(data.get("scanned_at") or "")[:10].replace("-", "") or "DRAFT"
    host = str(data.get("target", "")).split("//", 1)[-1].split("/", 1)[0]
    slug = "".join(character.upper() if character.isalnum() else "" for character in host)[:12]
    return f"AUD-{scanned}-{slug or 'TARGET'}"


def _cover(doc, data, meta) -> None:
    for _ in range(3):
        _spacer(doc, 18)

    eyebrow = doc.add_paragraph()
    eyebrow.paragraph_format.space_after = Pt(8)
    run = eyebrow.add_run("LAPORAN AUDIT KEAMANAN")
    run.font.size = Pt(9)
    run.font.bold = True
    run.font.color.rgb = GRAPHITE

    title = doc.add_paragraph()
    title.paragraph_format.space_after = Pt(2)
    run = title.add_run("Audit Keamanan Website")
    run.font.size = Pt(25)
    run.font.bold = True
    run.font.color.rgb = INK

    subject = doc.add_paragraph()
    subject.paragraph_format.space_after = Pt(12)
    run = subject.add_run(data["target"])
    run.font.size = Pt(11.5)
    run.font.color.rgb = GRAPHITE

    rule = doc.add_paragraph()
    rule.paragraph_format.space_after = Pt(12)
    _paragraph_rule(rule, color=RULE, size=8)

    summary = data["summary"]
    _key_value_table(
        doc,
        [
            ("Nomor Dokumen", _document_number(data)),
            ("Organisasi / Klien", meta.get("client") or "-"),
            ("Target Pemeriksaan", data["target"]),
            ("Tanggal Pemeriksaan", _format_datetime(data.get("scanned_at"))),
            ("Status Respons", f"HTTP {data.get('status', '-')}"),
            ("Peringkat Risiko", f"{summary['rating']} — skor {summary['score']}/100 (grade {summary['grade']})"),
            ("Klasifikasi", meta.get("classification", "CONFIDENTIAL")),
            ("Disusun oleh", meta.get("author", "Tim Keamanan Informasi")),
            ("Versi", "1.0"),
        ],
        widths=(5.0, 11.6),
        font_size=9.5,
    )

    _spacer(doc, 14)
    _note(
        doc,
        "Dokumen ini disusun berdasarkan pemeriksaan pasif atas aset yang diuji. Isinya bersifat "
        "rahasia dan hanya boleh disebarluaskan kepada pihak yang berwenang.",
    )
    doc.add_page_break()


def _document_control(doc, data, meta) -> None:
    doc.add_heading("Kontrol Dokumen", level=1)
    _key_value_table(
        doc,
        [
            ("Judul Dokumen", meta.get("title", "Laporan Audit Keamanan Website")),
            ("Nomor Dokumen", _document_number(data)),
            ("Klasifikasi", meta.get("classification", "CONFIDENTIAL")),
            ("Penyusun", meta.get("author", "Tim Keamanan Informasi")),
            ("Tanggal Terbit", datetime.now(timezone.utc).strftime("%d %B %Y")),
            ("Status", "Final"),
        ],
    )

    doc.add_heading("Riwayat Revisi", level=2)
    _table(
        doc,
        ["Versi", "Tanggal", "Keterangan", "Penanggung Jawab"],
        [
            [
                "1.0",
                datetime.now(timezone.utc).strftime("%d %B %Y"),
                "Laporan awal hasil pemeriksaan pasif",
                meta.get("author", "Tim Keamanan Informasi"),
            ]
        ],
        widths=(1.8, 3.6, 7.2, 4.0),
    )

    doc.add_heading("Daftar Isi", level=1)
    toc = doc.add_paragraph()
    _field(toc, 'TOC \\o "1-2" \\h \\z \\u')
    doc.add_page_break()


def _executive_summary(doc, data) -> None:
    doc.add_heading("1. Ringkasan Eksekutif", level=1)
    summary = data["summary"]
    counts = summary["counts"]
    denominator = max(summary["total"], 1)

    _body(
        doc,
        f"Pemeriksaan keamanan pasif dilakukan terhadap {data['target']} pada "
        f"{_format_datetime(data.get('scanned_at'))}. Pemeriksaan ini menghasilkan "
        f"{summary['total']} temuan dengan peringkat risiko keseluruhan {summary['rating']} "
        f"(skor {summary['score']}/100, grade {summary['grade']}).",
    )

    doc.add_heading("1.1 Sebaran Temuan", level=2)
    rows = [
        [SEV_LABEL[level], str(counts[level]), f"{counts[level] / denominator * 100:.0f}%"]
        for level in ("Critical", "High", "Medium", "Low", "Info")
    ]
    rows.append(["Total", str(summary["total"]), "100%"])
    _table(doc, ["Tingkat Keparahan", "Jumlah", "Proporsi"], rows, widths=(6.6, 5.0, 5.0))
    _note(
        doc,
        "Peringkat risiko dihitung dari pembobotan temuan: Kritis 30, Tinggi 15, Sedang 7, "
        "Rendah 3, dan Informasi 0. Temuan Kritis dan Tinggi perlu ditangani sebelum layanan "
        "dinyatakan siap produksi.",
    )

    ai = data.get("ai") or {}
    if ai.get("executive_summary"):
        doc.add_heading("1.2 Analisis Tambahan", level=2)
        _note(
            doc,
            "Uraian pada bagian ini merupakan interpretasi tambahan yang dihasilkan oleh model "
            "bahasa. Bagian ini bukan bukti teknis dan tidak menambah, mengubah, atau menggantikan "
            "temuan yang disajikan pada Bagian 3 dan 4.",
        )
        for paragraph in str(ai["executive_summary"]).split("\n\n"):
            if paragraph.strip():
                _body(doc, paragraph.strip())

    if ai.get("key_risks"):
        doc.add_heading("1.3 Risiko Utama", level=2)
        _note(doc, "Disusun berdasarkan analisis tambahan; rujukan utama tetap temuan teknis pada Bagian 4.")
        _bullets(doc, ai["key_risks"])


def _scope(doc) -> None:
    doc.add_heading("2. Ruang Lingkup dan Metodologi", level=1)
    _body(
        doc,
        "Pemeriksaan dilakukan secara black-box dan pasif tanpa kredensial, tanpa upaya "
        "eksploitasi, dan tanpa pengiriman data pengguna. Fokus pemeriksaan adalah konfigurasi "
        "transport, header keamanan HTTP, atribut cookie sesi, formulir otentikasi, alur OAuth, "
        "dan keterpaparan berkas sensitif pada permukaan aplikasi.",
    )

    doc.add_heading("2.1 Metodologi", level=2)
    _bullets(
        doc,
        [
            "Pemeriksaan respons HTTP dan rantai pengalihan (redirect).",
            "Verifikasi negosiasi TLS, cipher, dan validitas sertifikat.",
            "Analisis header keamanan: HSTS, CSP, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy.",
            "Pemeriksaan atribut cookie: Secure, HttpOnly, SameSite, dan cakupan Domain.",
            "Deteksi token anti-CSRF pada formulir POST dan parameter state pada alur OAuth.",
            "Probe non-intrusif terhadap berkas atau endpoint sensitif yang lazim terekspos, bila dipilih.",
        ],
    )

    doc.add_heading("2.2 Batasan Pemeriksaan", level=2)
    _body(
        doc,
        "Pemeriksaan tidak mencakup pengujian autentikasi aktif, brute force, injeksi, kontrol "
        "akses per peran, logika bisnis, maupun pengujian sisi klien yang memerlukan interaksi. "
        "Temuan perlu diverifikasi lebih lanjut pada pengujian terkontrol. Hasil pemeriksaan "
        "mencerminkan kondisi konfigurasi pada saat pemeriksaan dan dapat berubah seiring "
        "perubahan lingkungan.",
    )

    doc.add_heading("2.3 Dasar Pelaksanaan", level=2)
    _body(
        doc,
        "Pemeriksaan dilaksanakan atas dasar kepemilikan aset atau izin tertulis dari pemilik "
        "sistem yang diuji. Dokumen ini tidak menggantikan pengujian penetrasi menyeluruh dan "
        "tidak dimaksudkan sebagai jaminan atas keamanan sistem.",
    )


def _findings_summary(doc, data) -> None:
    doc.add_heading("3. Ringkasan Temuan", level=1)
    if not data["findings"]:
        _body(doc, "Tidak ada temuan keamanan pada pemeriksaan ini.")
        return
    rows = [
        [finding["id"], finding["title"], SEV_LABEL[finding["severity"]], finding["category"]]
        for finding in data["findings"]
    ]
    _table(doc, ["ID", "Temuan", "Keparahan", "Kategori"], rows, widths=(2.0, 8.6, 2.6, 3.4))
    _note(doc, "Bukti, dampak, dan rekomendasi untuk setiap temuan disajikan pada Bagian 4.")


def _detailed(doc, data) -> None:
    doc.add_heading("4. Temuan Rinci", level=1)
    if not data["findings"]:
        _body(doc, "Tidak ada temuan rinci.")
        return
    _note(doc, "Temuan disajikan berurutan menurut tingkat keparahan. Bukti teknis ditampilkan apa adanya.")
    for finding in data["findings"]:
        doc.add_heading(f"{finding['id']} — {finding['title']}", level=2)
        _key_value_table(
            doc,
            [
                ("Tingkat Keparahan", SEV_LABEL[finding["severity"]]),
                ("Kategori", finding["category"]),
            ],
            widths=(4.3, 12.3),
        )
        _label(doc, "Deskripsi", finding["description"])
        _label(doc, "Bukti", finding["evidence"], mono=True)
        _label(doc, "Dampak", finding["impact"])
        _label(doc, "Rekomendasi", finding["remediation"])
        if finding.get("references"):
            _label(doc, "Referensi", "; ".join(finding["references"]))
        _spacer(doc, 10)


def _roadmap(doc, data) -> None:
    doc.add_heading("5. Rencana Perbaikan Berprioritas", level=1)
    rows = []
    index = 1
    for level in ("Critical", "High", "Medium", "Low", "Info"):
        for finding in data["findings"]:
            if finding["severity"] == level:
                rows.append([str(index), PRIORITY[level], finding["title"], finding["remediation"]])
                index += 1
    if rows:
        _table(doc, ["No.", "Prioritas", "Temuan", "Tindakan"], rows, widths=(1.2, 3.0, 5.6, 6.8))
    else:
        _body(doc, "Tidak diperlukan tindakan perbaikan.")

    ai = data.get("ai") or {}
    if ai.get("recommendations"):
        doc.add_heading("5.1 Rekomendasi Tambahan", level=2)
        _note(
            doc,
            "Rekomendasi berikut berasal dari analisis tambahan oleh model bahasa dan bersifat "
            "suplemen. Rekomendasi teknis per temuan pada tabel di atas tetap menjadi acuan utama.",
        )
        for item in ai["recommendations"]:
            paragraph = doc.add_paragraph(str(item), style="List Number")
            paragraph.paragraph_format.space_after = Pt(3)
            for run in paragraph.runs:
                run.font.size = Pt(9.5)


def _appendix(doc, data) -> None:
    doc.add_heading("6. Lampiran Teknis", level=1)

    doc.add_heading("6.1 Informasi Target", level=2)
    summary = data["summary"]
    _key_value_table(
        doc,
        [
            ("Target", data["target"]),
            ("URL Akhir", data.get("final_url") or "-"),
            ("Status HTTP", str(data.get("status", "-"))),
            ("Judul Halaman", data.get("body_title") or "-"),
            ("Waktu Pemeriksaan", _format_datetime(data.get("scanned_at"))),
            ("Skor / Grade", f"{summary['score']}/100 — {summary['grade']}"),
        ],
    )

    chain = data.get("redirect_chain") or []
    if chain:
        doc.add_heading("6.2 Rantai Pengalihan", level=2)
        rows = [
            [
                str(index + 1),
                str(step.get("status", "-")),
                step.get("url") or "-",
                step.get("location") or "-",
            ]
            for index, step in enumerate(chain)
        ]
        _table(doc, ["No.", "Status", "URL", "Location"], rows, widths=(1.2, 2.0, 8.2, 5.2))

    doc.add_heading("6.3 Header HTTP", level=2)
    headers = data.get("headers") or {}
    if headers:
        rows = [[name, "; ".join(values)] for name, values in sorted(headers.items())]
        _table(doc, ["Header", "Nilai"], rows, widths=(4.6, 12.0), font_size=8.5)
    else:
        _body(doc, "Tidak ada header yang tercatat.")

    doc.add_heading("6.4 Detail TLS", level=2)
    tls = data.get("tls") or {}
    certificate = tls.get("certificate") or {}
    rows = [
        ("Versi Dinegosiasikan", tls.get("negotiated") or "-"),
        ("Cipher", (tls.get("cipher") or {}).get("name") or "-"),
        ("TLS 1.0", str((tls.get("legacy") or {}).get("TLSv1.0", "-"))),
        ("TLS 1.1", str((tls.get("legacy") or {}).get("TLSv1.1", "-"))),
        ("Subjek", ", ".join(f"{key}={value}" for key, value in (certificate.get("subject") or {}).items()) or "-"),
        ("Penerbit", ", ".join(f"{key}={value}" for key, value in (certificate.get("issuer") or {}).items()) or "-"),
        ("Berlaku Mulai", certificate.get("not_before") or "-"),
        ("Berlaku Hingga", certificate.get("not_after") or "-"),
        ("Subject Alternative Name", ", ".join(certificate.get("san") or []) or "-"),
    ]
    if tls.get("error"):
        rows.append(("Catatan", tls["error"]))
    _key_value_table(doc, rows, widths=(4.4, 12.2), font_size=8.5)

    doc.add_heading("6.5 Cookie", level=2)
    cookies = data.get("cookies") or []
    if cookies:
        rows = []
        for cookie in cookies:
            attributes = cookie.get("attrs") or {}
            rows.append(
                [
                    cookie.get("name") or "-",
                    attributes.get("samesite", "-"),
                    "Ya" if "secure" in attributes else "Tidak",
                    "Ya" if "httponly" in attributes else "Tidak",
                    attributes.get("domain", "-"),
                ]
            )
        _table(
            doc,
            ["Cookie", "SameSite", "Secure", "HttpOnly", "Domain"],
            rows,
            widths=(4.2, 2.6, 2.2, 2.2, 5.4),
            font_size=8.5,
        )
    else:
        _body(doc, "Tidak ada cookie yang diset pada respons utama.")

    doc.add_heading("6.6 Formulir dan OAuth", level=2)
    forms = data.get("forms") or []
    if forms:
        rows = [
            [
                form.get("action") or "(kosong)",
                str(form.get("method", "-")),
                "Ya" if form.get("has_password") else "Tidak",
                "Ada" if form.get("has_csrf") else "Tidak",
            ]
            for form in forms
        ]
        _table(
            doc,
            ["Action", "Method", "Password", "Token CSRF"],
            rows,
            widths=(7.8, 2.4, 3.0, 3.4),
            font_size=8.5,
        )
    else:
        _body(doc, "Tidak ditemukan formulir pada halaman utama.")

    for link in data.get("oauth") or []:
        _body(
            doc,
            f"OAuth {link.get('provider', '-')}: redirect_uri={link.get('redirect_uri') or '-'}; "
            f"state={'ada' if link.get('state') else 'tidak ada'}.",
            size=8.5,
        )

    doc.add_heading("6.7 Probe Berkas Sensitif", level=2)
    probes = data.get("path_probes") or []
    if probes:
        rows = [
            [probe.get("path") or "-", str(probe.get("status", "-")), probe.get("note") or "-"]
            for probe in probes
        ]
        _table(doc, ["Path", "Status", "Catatan"], rows, widths=(4.4, 2.2, 10.0), font_size=8.5)
    else:
        _body(doc, "Probe berkas sensitif tidak diaktifkan pada pemeriksaan ini.")

    doc.add_heading("6.8 Hal Baik yang Ditemukan", level=2)
    positives = data.get("positives") or []
    if positives:
        _bullets(doc, positives, size=9)
    else:
        _body(doc, "Tidak ada catatan positif yang dapat disimpulkan dari data pemeriksaan.")

    doc.add_heading("6.9 Pernyataan Batasan", level=2)
    _body(
        doc,
        "Pemeriksaan ini bersifat pasif dan tidak menggantikan pengujian penetrasi menyeluruh. "
        "Temuan dapat berubah seiring perubahan konfigurasi, pembaruan perangkat lunak, atau "
        "perubahan lingkungan. Pengujian aktif hanya boleh dilakukan dengan otorisasi tertulis "
        "dari pemilik sistem.",
        size=9,
    )


def build_report(data: dict, out_path: str, meta: dict | None = None) -> str:
    meta = meta or {}
    document = Document()
    _setup_styles(document)
    _setup_page(document)
    _cover(document, data, meta)
    _document_control(document, data, meta)
    _executive_summary(document, data)
    _scope(document)
    _findings_summary(document, data)
    _detailed(document, data)
    _roadmap(document, data)
    _appendix(document, data)
    document.save(out_path)
    _strip_theme_colors(out_path)
    return out_path
