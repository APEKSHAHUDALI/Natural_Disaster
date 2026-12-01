"""
PDF Documentation Styles & Numbered Canvas Helper
for BDA Natural Disaster Analytics Lakehouse & Intelligence Platform.
"""
from reportlab.pdfgen import canvas
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import Paragraph, Table, TableStyle, Spacer, KeepTogether, HRFlowable

class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas to dynamically compute and print 'Page X of Y'
    along with professional running headers and footers.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_decorations(self, page_count):
        # Omit headers and footers on the cover page (Page 1)
        if self._pageNumber > 1:
            self.saveState()
            self.setFont("Helvetica-Bold", 7.5)
            self.setFillColor(colors.HexColor("#2B6CB0"))
            
            # Running Header
            self.drawString(54, 755, "BIG DATA ANALYTICS (BDA) — NATURAL DISASTER INTELLIGENCE PLATFORM")
            self.setFont("Helvetica", 7.5)
            self.setFillColor(colors.HexColor("#718096"))
            self.drawRightString(558, 755, "TECHNICAL ARCHITECTURE & IMPLEMENTATION GUIDE")
            
            self.setStrokeColor(colors.HexColor("#CBD5E0"))
            self.setLineWidth(0.6)
            self.line(54, 748, 558, 748)
            
            # Running Footer
            self.line(54, 45, 558, 45)
            self.setFont("Helvetica", 7.5)
            self.setFillColor(colors.HexColor("#718096"))
            self.drawString(54, 34, "Ground-Truth Lakehouse (246,611 Events) • DuckDB • Polars • Parquet • Semantic NLU")
            
            page_text = f"Page {self._pageNumber} of {page_count}"
            self.drawRightString(558, 34, page_text)
            self.restoreState()


def get_doc_styles():
    """Build and return custom typography styles."""
    styles = getSampleStyleSheet()
    
    # Primary Palette
    C_PRIMARY   = colors.HexColor("#1A365D")  # Deep Navy
    C_SECONDARY = colors.HexColor("#2B6CB0")  # Slate Blue
    C_BODY      = colors.HexColor("#2D3748")  # Charcoal
    C_MUTED     = colors.HexColor("#718096")  # Slate Muted
    
    styles.add(ParagraphStyle(
        'CoverTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=26,
        leading=32,
        textColor=C_PRIMARY,
        alignment=0, # Left-aligned
        spaceAfter=12
    ))

    styles.add(ParagraphStyle(
        'CoverSubtitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=13,
        leading=18,
        textColor=C_SECONDARY,
        spaceAfter=24
    ))

    styles.add(ParagraphStyle(
        'CoverMeta',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9.5,
        leading=15,
        textColor=C_BODY,
        spaceAfter=6
    ))

    styles.add(ParagraphStyle(
        'DocH1',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=17,
        leading=22,
        textColor=C_PRIMARY,
        spaceBefore=16,
        spaceAfter=10,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        'DocH2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12.5,
        leading=17,
        textColor=C_SECONDARY,
        spaceBefore=12,
        spaceAfter=6,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        'DocH3',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10.5,
        leading=15,
        textColor=colors.HexColor("#2C5282"),
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        'DocBody',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13.5,
        textColor=C_BODY,
        spaceAfter=6
    ))

    styles.add(ParagraphStyle(
        'DocBullet',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13.5,
        textColor=C_BODY,
        leftIndent=15,
        firstLineIndent=-10,
        spaceAfter=4
    ))

    styles.add(ParagraphStyle(
        'DocCode',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=7.5,
        leading=10.5,
        textColor=colors.HexColor("#1A202C")
    ))

    styles.add(ParagraphStyle(
        'DocCalloutText',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12.5,
        textColor=colors.HexColor("#1A365D")
    ))

    styles.add(ParagraphStyle(
        'DocCalloutBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8.5,
        leading=12.5,
        textColor=colors.HexColor("#2B6CB0")
    ))

    styles.add(ParagraphStyle(
        'TableCell',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8,
        leading=11,
        textColor=C_BODY
    ))

    styles.add(ParagraphStyle(
        'TableCellBold',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        textColor=C_PRIMARY
    ))

    styles.add(ParagraphStyle(
        'TableCellHeader',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=8,
        leading=11,
        textColor=colors.white
    ))

    styles.add(ParagraphStyle(
        'QAQuestion',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9.5,
        leading=13.5,
        textColor=C_PRIMARY,
        spaceBefore=8,
        spaceAfter=3,
        keepWithNext=True
    ))

    styles.add(ParagraphStyle(
        'QABeginner',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12.5,
        textColor=colors.HexColor("#276749"),  # Forest Green
        spaceAfter=3
    ))

    styles.add(ParagraphStyle(
        'QATechnical',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12.5,
        textColor=colors.HexColor("#2C5282"),  # Navy Blue
        spaceAfter=3
    ))

    styles.add(ParagraphStyle(
        'QAExample',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=8.5,
        leading=12.5,
        textColor=colors.HexColor("#4A5568"),  # Slate Grey
        spaceAfter=6
    ))

    return styles


def make_callout(text, title=None, border_color="#3182CE", bg_color="#EBF8FF", styles=None):
    """Create a professional full-width callout box with a tinted background and thick left border."""
    if styles is None:
        styles = get_doc_styles()
    
    content = []
    if title:
        content.append(Paragraph(f"<b>{title}</b>", styles['DocCalloutBold']))
        content.append(Spacer(1, 3))
    content.append(Paragraph(text, styles['DocCalloutText']))
    
    t = Table([[content]], colWidths=[504])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor(bg_color)),
        ('LEFTPADDING', (0,0), (-1,-1), 12),
        ('RIGHTPADDING', (0,0), (-1,-1), 12),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
        ('LINELEFT', (0,0), (0,0), 3.5, colors.HexColor(border_color)),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E0")),
    ]))
    return t


def make_code_block(code_text, styles=None):
    """Render a code snippet block with subtle background and monospace styling."""
    if styles is None:
        styles = get_doc_styles()
    
    # Replace tabs and wrap in Paragraph
    clean_lines = [line.replace(' ', '&nbsp;').replace('<', '&lt;').replace('>', '&gt;') for line in code_text.strip().split('\n')]
    formatted_html = "<br/>".join(clean_lines)
    p = Paragraph(formatted_html, styles['DocCode'])
    
    t = Table([[p]], colWidths=[504])
    t.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), colors.HexColor("#F7FAFC")),
        ('LEFTPADDING', (0,0), (-1,-1), 10),
        ('RIGHTPADDING', (0,0), (-1,-1), 10),
        ('TOPPADDING', (0,0), (-1,-1), 7),
        ('BOTTOMPADDING', (0,0), (-1,-1), 7),
        ('BOX', (0,0), (-1,-1), 0.5, colors.HexColor("#E2E8F0")),
    ]))
    return t


def make_table(header_row, data_rows, col_widths, styles=None):
    """
    Build a beautifully styled, auto-wrapped table.
    Guarantees no text clipping because every cell contains a Flowable Paragraph.
    """
    if styles is None:
        styles = get_doc_styles()
    
    table_content = []
    
    # Header
    hdr_cells = [Paragraph(f"<b>{col}</b>", styles['TableCellHeader']) for col in header_row]
    table_content.append(hdr_cells)
    
    # Data Rows
    for r_idx, row in enumerate(data_rows):
        row_cells = []
        for c_idx, val in enumerate(row):
            if c_idx == 0:
                cell_p = Paragraph(str(val), styles['TableCellBold'])
            else:
                cell_p = Paragraph(str(val), styles['TableCell'])
            row_cells.append(cell_p)
        table_content.append(row_cells)
    
    t = Table(table_content, colWidths=col_widths, repeatRows=1)
    
    t_style = [
        ('BACKGROUND', (0,0), (-1,0), colors.HexColor("#1A365D")),
        ('ALIGN', (0,0), (-1,-1), 'LEFT'),
        ('VALIGN', (0,0), (-1,-1), 'TOP'),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 5),
        ('RIGHTPADDING', (0,0), (-1,-1), 5),
        ('GRID', (0,0), (-1,-1), 0.5, colors.HexColor("#CBD5E0")),
    ]
    
    # Alternating row colors
    for i in range(1, len(table_content)):
        bg = colors.HexColor("#FFFFFF") if i % 2 == 1 else colors.HexColor("#F7FAFC")
        t_style.append(('BACKGROUND', (0, i), (-1, i), bg))
        
    t.setStyle(TableStyle(t_style))
    return t
