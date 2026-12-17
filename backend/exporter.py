"""Ekspor transkrip ke dokumen Word."""
import io
from datetime import date

from docx import Document
from docx.shared import Pt


def build_docx(title, blocks):
    doc = Document()
    doc.styles['Normal'].font.name = 'Calibri'
    doc.styles['Normal'].font.size = Pt(11)
    doc.add_heading(title, 0)
    for label, value in [('Tanggal: ', date.today().strftime('%d-%m-%Y')),
                         ('Sumber: ', 'Transkrip otomatis (Whisper), perlu diperiksa ulang')]:
        p = doc.add_paragraph()
        p.add_run(label).bold = True
        p.add_run(value)
    doc.add_heading('Transkrip', 1)
    for block in blocks:
        if block.get('head'):
            p = doc.add_paragraph()
            p.add_run(block['head']).bold = True
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.keep_with_next = True
        doc.add_paragraph(block.get('text', ''))
    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf
