"""Build the DE-053 "Playback Control" hackathon deck as a fully editable PPTX.

Usage (from the repo root):
    python -m pip install -r docs/requirements-docs.txt
    python docs/build_deck.py

Every element is a native PowerPoint shape, text box, connector or table.
"""

from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

OUT = Path(__file__).resolve().parent / "DE-053-Playback-Control.pptx"

# ---------------------------------------------------------------- palette
NAVY = RGBColor(0x0B, 0x1F, 0x33)
NAVY2 = RGBColor(0x16, 0x32, 0x4F)
BG = RGBColor(0xF7, 0xFA, 0xFC)
TEAL = RGBColor(0x0D, 0x94, 0x88)
TEAL2 = RGBColor(0x14, 0xB8, 0xA6)
TEAL_LT = RGBColor(0xE6, 0xF6, 0xF4)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_LT = RGBColor(0xFE, 0xF3, 0xC7)
AMBER_ON_DARK = RGBColor(0xFB, 0xBF, 0x24)
AMBER_DK = RGBColor(0x92, 0x40, 0x0E)
RED = RGBColor(0xDC, 0x26, 0x26)
RED_LT = RGBColor(0xFE, 0xE2, 0xE2)
GREEN = RGBColor(0x16, 0xA3, 0x4A)
GREEN_LT = RGBColor(0xDC, 0xFC, 0xE7)
SLATE = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x47, 0x55, 0x69)
GREY = RGBColor(0x94, 0xA3, 0xB8)
BORDER = RGBColor(0xE2, 0xE8, 0xF0)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
NAVY_LT = RGBColor(0xE8, 0xEE, 0xF5)
BRONZE = RGBColor(0xA8, 0x5A, 0x1C)
BRONZE_LT = RGBColor(0xFB, 0xEF, 0xE3)
SILVER = RGBColor(0x5B, 0x6B, 0x80)
SILVER_LT = RGBColor(0xEE, 0xF1, 0xF5)
GOLD = RGBColor(0xB4, 0x83, 0x05)
GOLD_LT = RGBColor(0xFD, 0xF6, 0xDC)
ICE = RGBColor(0xCC, 0xFB, 0xF1)

FONT = "Segoe UI"
FONT_SB = "Segoe UI Semibold"
FOOTER = "DE-053 | Playback Control | Media IoT Telemetry Lakehouse"
TOTAL_SLIDES = 15


# ---------------------------------------------------------------- helpers
def _no_shadow(shape):
    spPr = shape._element.spPr
    if spPr.find(qn("a:effectLst")) is None:
        etree.SubElement(spPr, qn("a:effectLst"))


def box(slide, x, y, w, h, fill=WHITE, line=None, line_w=1.0, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08):
    shp = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(line_w)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        shp.adjustments[0] = radius
    _no_shadow(shp)
    shp.text_frame.text = ""
    return shp


def _apply_run(run, size, color, bold, font, italic):
    f = run.font
    f.size = Pt(size)
    f.color.rgb = color
    f.bold = bold
    f.italic = italic
    f.name = font


def _set_bullet(p, char, color, indent):
    pPr = p._p.get_or_add_pPr()
    pPr.set("marL", str(Emu(Inches(indent))))
    pPr.set("indent", str(-Emu(Inches(indent))))
    clr = etree.SubElement(pPr, qn("a:buClr"))
    srgb = etree.SubElement(clr, qn("a:srgbClr"))
    srgb.set("val", str(color))
    bf = etree.SubElement(pPr, qn("a:buFont"))
    bf.set("typeface", "Segoe UI Symbol")
    bc = etree.SubElement(pPr, qn("a:buChar"))
    bc.set("char", char)


def fill_text(tf, paras, size=16, color=SLATE, bold=False, font=FONT, align=PP_ALIGN.LEFT,
              anchor=MSO_ANCHOR.TOP, margins=(0.08, 0.05, 0.08, 0.05), space_after=0,
              italic=False, line_spacing=None):
    """paras: str or list of str/dict. dict keys: t, size, color, bold, font, bullet,
    bullet_color, align, after, before, italic, runs=[(text, {overrides})]."""
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.vertical_anchor = anchor
    tf.margin_left, tf.margin_top, tf.margin_right, tf.margin_bottom = (Inches(m) for m in margins)
    if isinstance(paras, (str, dict)):
        paras = [paras]
    for i, spec in enumerate(paras):
        if isinstance(spec, str):
            spec = {"t": spec}
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = spec.get("align", align)
        p.space_after = Pt(spec.get("after", space_after))
        if "before" in spec:
            p.space_before = Pt(spec["before"])
        if line_spacing or spec.get("ls"):
            p.line_spacing = spec.get("ls", line_spacing)
        base = dict(size=spec.get("size", size), color=spec.get("color", color),
                    bold=spec.get("bold", bold), font=spec.get("font", font),
                    italic=spec.get("italic", italic))
        runs = spec.get("runs") or [(spec.get("t", ""), {})]
        for text, ov in runs:
            r = p.add_run()
            r.text = text
            opts = dict(base)
            opts.update(ov)
            _apply_run(r, **opts)
        if spec.get("bullet"):
            _set_bullet(p, spec["bullet"], spec.get("bullet_color", TEAL), spec.get("indent", 0.28))
    return tf


def text(slide, x, y, w, h, paras, **kw):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    fill_text(tb.text_frame, paras, **kw)
    return tb


def label_box(slide, x, y, w, h, paras, fill=WHITE, line=None, radius=0.08, shape=MSO_SHAPE.ROUNDED_RECTANGLE,
              line_w=1.0, **kw):
    shp = box(slide, x, y, w, h, fill=fill, line=line, radius=radius, shape=shape, line_w=line_w)
    kw.setdefault("anchor", MSO_ANCHOR.MIDDLE)
    kw.setdefault("align", PP_ALIGN.CENTER)
    fill_text(shp.text_frame, paras, **kw)
    return shp


def arrow(slide, x1, y1, x2, y2, color=TEAL, width=2.0, dash=False):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(width)
    ln = c.line._get_or_add_ln()
    if dash:
        pd = etree.SubElement(ln, qn("a:prstDash"))
        pd.set("val", "dash")
    tail = etree.SubElement(ln, qn("a:tailEnd"))
    tail.set("type", "triangle")
    tail.set("w", "med")
    tail.set("len", "med")
    return c


def circle_num(slide, x, y, d, label, fill=TEAL, size=16):
    return label_box(slide, x, y, d, d, {"t": label, "bold": True, "font": FONT_SB}, fill=fill,
                     shape=MSO_SHAPE.OVAL, size=size, color=WHITE, margins=(0, 0, 0, 0))


def chevron(slide, x, y, w, h, label, fill=TEAL, first=False, size=14, color=WHITE):
    adj = 0.32 if first else 0.38
    shp = box(slide, x, y, w, h, fill=fill, shape=MSO_SHAPE.PENTAGON if first else MSO_SHAPE.CHEVRON)
    shp.adjustments[0] = adj
    # Separate text box over the chevron body: the chevron's own text area is too narrow.
    d = adj * h
    left = x + (0.06 if first else d)
    text(slide, left, y, x + w - d - left + 0.05, h, {"t": label, "bold": True, "font": FONT_SB}, size=size,
         color=color, align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, margins=(0.02, 0.02, 0.02, 0.02))
    return shp


def table(slide, x, y, col_w, row_h, rows, header_fill=NAVY, size=14, zebra=True, header_size=None,
          cell_colors=None, bold_first_col=True):
    nrows, ncols = len(rows), len(rows[0])
    gs = slide.shapes.add_table(nrows, ncols, Inches(x), Inches(y), Inches(sum(col_w)), Inches(row_h * nrows))
    tbl = gs.table
    tbl.first_row = True
    tbl.horz_banding = False
    for j, w in enumerate(col_w):
        tbl.columns[j].width = Inches(w)
    for i in range(nrows):
        tbl.rows[i].height = Inches(row_h)
        for j in range(ncols):
            cell = tbl.cell(i, j)
            val = rows[i][j]
            cell.fill.solid()
            if i == 0:
                cell.fill.fore_color.rgb = header_fill
            else:
                cell.fill.fore_color.rgb = (SILVER_LT if (zebra and i % 2 == 0) else WHITE)
            col = WHITE if i == 0 else SLATE
            bold = i == 0 or (j == 0 and bold_first_col)
            spec = val if isinstance(val, dict) else {"t": val}
            if cell_colors and (i, j) in cell_colors:
                spec = dict(spec)
                spec.setdefault("color", cell_colors[(i, j)])
                spec.setdefault("bold", True)
            cell.margin_left = cell.margin_right = Inches(0.1)
            cell.margin_top = cell.margin_bottom = Inches(0.04)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            for rtext, ov in spec.get("runs") or [(spec["t"], {})]:
                r = p.add_run()
                r.text = rtext
                rb = ov.get("bold", spec.get("bold", bold))
                _apply_run(r, size=(header_size or size) if i == 0 else spec.get("size", size),
                           color=ov.get("color", spec.get("color", col)), bold=rb,
                           font=FONT_SB if rb else FONT, italic=False)
            p.alignment = spec.get("align", PP_ALIGN.LEFT)
    return tbl


def set_bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_notes(slide, notes):
    words = len(notes.split())
    assert 60 <= words <= 120, f"notes have {words} words: {notes[:60]}"
    slide.notes_slide.notes_text_frame.text = notes


def content_slide(prs, title, n):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(s, BG)
    box(s, 0, 0, 13.333, 1.0, fill=NAVY, shape=MSO_SHAPE.RECTANGLE)
    box(s, 0, 1.0, 13.333, 0.06, fill=TEAL, shape=MSO_SHAPE.RECTANGLE)
    box(s, 0.5, 0.3, 0.08, 0.42, fill=TEAL2, shape=MSO_SHAPE.RECTANGLE)
    text(s, 0.72, 0.12, 12.0, 0.78, {"t": title}, size=30, color=WHITE, font=FONT_SB, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 0.5, 6.98, 12.33, 0.015, fill=BORDER, shape=MSO_SHAPE.RECTANGLE)
    text(s, 0.5, 7.02, 9.0, 0.36, FOOTER, size=12, color=MUTED, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 11.83, 7.02, 1.0, 0.36, f"{n}", size=12, color=MUTED, align=PP_ALIGN.RIGHT,
         anchor=MSO_ANCHOR.MIDDLE, font=FONT_SB)
    return s


def card(slide, x, y, w, h, fill=WHITE, line=BORDER, accent=None):
    c = box(slide, x, y, w, h, fill=fill, line=line, radius=0.06)
    if accent is not None:
        box(slide, x, y + 0.18, 0.07, h - 0.36, fill=accent, shape=MSO_SHAPE.RECTANGLE)
    return c


# ---------------------------------------------------------------- slides
def slide_title(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(s, NAVY)
    box(s, 0, 0, 0.22, 7.5, fill=TEAL, shape=MSO_SHAPE.RECTANGLE)
    # medallion motif (bronze / silver / gold)
    for i, (c, lbl) in enumerate([(BRONZE, "Bronze"), (SILVER, "Silver"), (GOLD, "Gold")]):
        label_box(s, 9.55 + i * 1.12, 1.05 + i * 0.0, 0.95, 0.95, {"t": lbl, "bold": True, "font": FONT_SB},
                  fill=c, shape=MSO_SHAPE.OVAL, size=13, color=WHITE, margins=(0, 0, 0, 0))
    for i in range(2):
        arrow(s, 10.52 + i * 1.12, 1.525, 10.65 + i * 1.12, 1.525, color=TEAL2, width=2.0)
    text(s, 0.9, 2.0, 11.0, 1.3, "Playback Control", size=60, color=WHITE, font=FONT_SB,
         anchor=MSO_ANCHOR.BOTTOM)
    box(s, 0.95, 3.4, 1.6, 0.07, fill=TEAL2, shape=MSO_SHAPE.RECTANGLE)
    text(s, 0.9, 3.6, 11.0, 0.9, "A trusted IoT telemetry lakehouse for a media streaming business",
         size=26, color=ICE)
    text(s, 0.9, 4.65, 11.0, 0.55, "DE-053 | Diggibyte AI Day Hackathon | Gurram Charan", size=20, color=WHITE)
    label_box(s, 0.95, 5.5, 2.8, 0.5, {"t": "All data is synthetic", "bold": True, "font": FONT_SB},
              fill=NAVY, line=AMBER_ON_DARK, line_w=1.5, radius=0.5, size=15, color=AMBER_ON_DARK)
    text(s, 0.9, 6.6, 11.5, 0.45,
         "Built on Databricks: Unity Catalog \u00b7 Lakeflow \u00b7 Delta \u00b7 Asset Bundles \u00b7 AI/BI \u00b7 Apps",
         size=14, color=GREY)
    add_notes(s, (
        "Hi, I'm Gurram Charan, and this is my submission for problem DE-053 at the Diggibyte AI Day Hackathon, "
        "the IoT telemetry data platform, media edition. I call the product Playback Control. It is a trusted "
        "telemetry lakehouse for a media streaming business, built end to end on Databricks with Unity Catalog, "
        "Lakeflow, Delta, Asset Bundles, an AI/BI dashboard and a Databricks App. Everything you will see uses "
        "synthetic data only. In the next few minutes I'll explain the problem, the design, the results, and "
        "then show the live demo."))


def slide_problem(prs):
    s = content_slide(prs, "The business problem", 2)
    text(s, 0.5, 1.3, 6.2, 0.45, "Today", size=20, color=SLATE, font=FONT_SB)
    pains = [
        "Device playback readings arrive from two providers: CSV files and JSON Lines",
        "Checks are manual, in spreadsheets",
        "Teams can't tell a technical glitch from bad source data or a failed dependency",
        "Leaders do not trust the published numbers",
    ]
    for i, p in enumerate(pains):
        y = 1.85 + i * 1.18
        card(s, 0.5, y, 6.2, 1.03, accent=RED)
        circle_num(s, 0.78, y + 0.25, 0.52, "!", fill=RED, size=18)
        text(s, 1.5, y + 0.06, 5.05, 0.91, p, size=17, color=SLATE, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 7.1, 1.3, 5.73, 5.45, fill=NAVY, radius=0.05)
    text(s, 7.45, 1.5, 5.1, 0.5, "Goal: a platform that leaders can trust", size=20, color=WHITE, font=FONT_SB)
    goals = ["Retain raw evidence", "No silent data loss", "Safe retries", "Explain issues in plain English",
             "Show business impact"]
    for i, g in enumerate(goals):
        y = 2.3 + i * 0.86
        label_box(s, 7.5, y, 0.5, 0.5, {"t": "\u2713", "bold": True}, fill=TEAL2, shape=MSO_SHAPE.OVAL,
                  size=18, color=NAVY, margins=(0, 0, 0, 0))
        text(s, 8.2, y - 0.04, 4.4, 0.58, g, size=19, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    add_notes(s, (
        "Here is the problem. A streaming business gets device playback readings from two providers. Provider A "
        "sends CSV files and Provider B sends JSON Lines. Today people check these by hand in spreadsheets. When "
        "a number looks wrong, nobody can quickly tell whether it is a real technical glitch, bad data from the "
        "source, or a pipeline that simply failed. So leaders stop trusting the published numbers. My goal was a "
        "platform that keeps the raw evidence, never loses data silently, can be retried safely, explains issues "
        "in plain English, and shows the business impact."))


def slide_solution(prs):
    s = content_slide(prs, "Solution at a glance", 3)
    cards = [
        ("Lakehouse", "Bronze, Silver and Gold Delta tables in Unity Catalog, built by a Lakeflow pipeline", TEAL),
        ("Quality gate & reconciliation", "9 checks; Gold is published only when the numbers add up", NAVY2),
        ("Anomaly detection (DS)", "Explainable z-score against each provider's own latency baseline", TEAL),
        ("AI incident brief + AI assistant", "Grounded in stored run evidence; advisory only", NAVY2),
        ("Operations dashboard (BI)", "AI/BI dashboard for leaders and the operations team", TEAL),
        ("Exception desk app", "Databricks App with human approval, dry-run reviews and an audit trail", NAVY2),
    ]
    w, gap = 3.95, 0.24
    for i, (t, d, c) in enumerate(cards):
        col, row = i % 3, i // 3
        x, y = 0.5 + col * (w + gap), 1.35 + row * 2.75
        card(s, x, y, w, 2.5)
        box(s, x + 0.25, y + 0.0, 1.0, 0.07, fill=c, shape=MSO_SHAPE.RECTANGLE)
        circle_num(s, x + 0.25, y + 0.35, 0.62, str(i + 1), fill=c, size=18)
        text(s, x + 1.02, y + 0.28, w - 1.17, 0.8, t, size=18, color=SLATE, font=FONT_SB,
             anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.25, y + 1.2, w - 0.45, 1.2, d, size=15, color=MUTED)
    add_notes(s, (
        "This is the solution on one page. First, a lakehouse with Bronze, Silver and Gold layers built by a "
        "Lakeflow pipeline. Second, a quality gate with reconciliation, so Gold is only published when the "
        "numbers add up. Third, a simple and explainable anomaly score for latency. Fourth, an AI incident brief "
        "and an AI assistant, both grounded in stored evidence. Fifth, an operations dashboard for leaders. "
        "And sixth, an exception desk app where a human reviews held-back records, with every action recorded "
        "as a dry run in an audit table."))


def slide_architecture(prs):
    s = content_slide(prs, "Architecture", 4)
    bands = [("SOURCES", 0.22, 1.31, NAVY_LT, NAVY), ("BRONZE", 1.67, 4.51, BRONZE_LT, BRONZE),
             ("SILVER", 6.32, 3.26, SILVER_LT, SILVER), ("GOLD", 9.72, 1.76, GOLD_LT, GOLD),
             ("CONSUMERS", 11.62, 1.49, TEAL_LT, TEAL)]
    for name, x, w, f, c in bands:
        box(s, x, 1.22, w, 3.25, fill=f, radius=0.04)
        text(s, x, 1.26, w, 0.4, {"t": name, "bold": True}, size=13, color=c, font=FONT_SB, align=PP_ALIGN.CENTER)

    def node(x, y, w, h, name, cap, color, cap_size=12):
        paras = [{"t": name, "bold": True, "font": FONT_SB, "size": 13, "color": SLATE}]
        if cap:
            paras.append({"t": cap, "size": cap_size, "color": MUTED, "before": 3})
        label_box(s, x, y, w, h, paras, fill=WHITE, line=color, line_w=1.5, radius=0.08,
                  margins=(0.05, 0.03, 0.05, 0.03))

    top, bot, th = 1.75, 3.25, 1.1
    tall_h = bot + th - top
    node(0.32, top, 1.11, th, "Provider A", "CSV files", NAVY)
    node(0.32, bot, 1.11, th, "Provider B", "JSON Lines", NAVY)
    node(1.77, top, 1.2, tall_h, "landing_\ninbox", "files as delivered", BRONZE)
    node(3.27, top, 1.2, tall_h, "raw_files", "append-only\nregister,\nSHA\u2011256 id", BRONZE)
    node(4.77, top, 1.33, th, "csv_feed_\nlines", "Provider A", BRONZE)
    node(4.77, bot, 1.33, th, "json_feed_\nlines", "Provider B", BRONZE)
    node(6.42, top, 1.45, tall_h, "record_\nquality_\noutcomes", "every line + outcome and reason", SILVER)
    node(8.17, top, 1.33, tall_h, "playback_\nevents", "trusted, typed, de-duplicated, with source", SILVER)
    node(9.8, top, 1.6, th, "playback_\nhealth_hourly", "region x hour", GOLD)
    node(9.8, bot, 1.6, th, "latency_\nanomaly_scores", "z-score", GOLD)
    node(11.7, top, 1.33, th, "AI/BI\ndashboard", None, TEAL)
    node(11.7, bot, 1.33, th, "App +\nAI assistant", None, TEAL)

    yt, yb, ym = top + th / 2, bot + th / 2, top + tall_h / 2
    for x1, x2 in [(1.43, 1.77), (4.47, 4.77), (6.1, 6.42), (9.5, 9.8), (11.4, 11.7)]:
        arrow(s, x1, yt, x2, yt, color=TEAL)
        arrow(s, x1, yb, x2, yb, color=TEAL)
    arrow(s, 2.97, ym, 3.27, ym, color=TEAL)
    arrow(s, 7.87, ym, 8.17, ym, color=TEAL)

    # ops layer
    box(s, 0.22, 4.6, 12.89, 1.0, fill=NAVY, radius=0.06)
    text(s, 0.32, 4.62, 1.55, 0.96, [{"t": "OPS", "bold": True, "font": FONT_SB, "size": 15, "color": TEAL2},
                                     {"t": "control &\nevidence", "size": 12, "color": WHITE}],
         anchor=MSO_ANCHOR.MIDDLE)
    pills = ["Run log", "File\nreconciliation", "DQ checks", "Exception queue", "AI evidence\n+ briefs",
             "Operator audit", "Pipeline\nevent log", "Config: sources\n+ DQ rules"]
    pw, pg = 1.3, 0.1
    for i, p in enumerate(pills):
        label_box(s, 1.95 + i * (pw + pg), 4.75, pw, 0.7, p, fill=NAVY2, line=TEAL, line_w=0.75, radius=0.15,
                  size=12, color=WHITE, margins=(0.03, 0.02, 0.03, 0.02))

    # job strip
    text(s, 0.22, 5.68, 10.5, 0.36,
         {"runs": [("Lakeflow Job  ", {"bold": True, "font": FONT_SB, "color": SLATE}),
                   ("\u201cDE-053 | Playback Control | Job\u201d  \u00b7  batch = baseline | incident | missing",
                    {"color": MUTED})]}, size=13)
    steps = ["ingest", "transform", "publish (quality gate)", "explain"]
    widths = [1.75, 1.95, 2.75, 1.75]
    x = 0.22
    for i, (st, w) in enumerate(zip(steps, widths)):
        chevron(s, x, 6.08, w, 0.68, st, fill=TEAL if i != 2 else NAVY, first=(i == 0), size=14)
        x += w - 0.12
    label_box(s, x + 0.25, 6.08, 2.05, 0.68,
              [{"t": "failure handler", "bold": True, "font": FONT_SB, "color": RED, "size": 13},
               {"t": "runs only if a task fails", "size": 12, "color": MUTED}],
              fill=WHITE, line=RED, line_w=1.25, radius=0.15, margins=(0.04, 0.01, 0.04, 0.01))
    label_box(s, 10.92, 6.08, 2.19, 0.68,
              [{"t": "Deployed with", "size": 12, "color": WHITE},
               {"t": "Databricks Asset Bundles", "size": 12, "bold": True, "font": FONT_SB, "color": TEAL2}],
              fill=NAVY, radius=0.15, margins=(0.04, 0.01, 0.04, 0.01))
    add_notes(s, (
        "Here is the architecture, left to right. Two providers drop files into a landing inbox. The ingest step "
        "registers each file once in raw_files, keyed by a SHA-256 hash. The Lakeflow pipeline then splits raw "
        "lines into one Bronze table per provider, validates every line into record_quality_outcomes, and keeps "
        "only trusted readings in playback_events. Gold holds the hourly health scorecard and the anomaly scores, "
        "which feed the dashboard and the app. Underneath, the ops schema stores run logs, checks, exceptions, AI "
        "evidence, audit and config. The job runs ingest, transform, publish and explain, and everything is "
        "deployed with Asset Bundles."))


def slide_medallion(prs):
    s = content_slide(prs, "Why two Bronze tables but one Silver table?", 5)
    cols = [
        ("BRONZE", "Source-aligned", BRONZE, BRONZE_LT, [
            "One table per provider: csv_feed_lines, json_feed_lines",
            "Different formats, contracts, owners and failure modes",
            "Raw kept exactly as received",
            "A schema change in one provider cannot break the other",
        ]),
        ("SILVER", "Entity-aligned", SILVER, SILVER_LT, [
            "A playback reading is the same business thing, whichever provider sent it",
            "Own parser per provider, then one conformed shape",
            "source column keeps lineage",
            "De-dup key: (source, event_id)",
            "One place for quality rules",
        ]),
        ("GOLD", "Business-aligned", GOLD, GOLD_LT, [
            "Region \u00d7 UTC-hour health scorecard",
            "Still shows csv_events vs json_events",
            "Published only after the quality gate passes",
        ]),
    ]
    w, gap = 3.85, 0.39
    for i, (name, sub, c, lt, bullets) in enumerate(cols):
        x = 0.5 + i * (w + gap)
        card(s, x, 1.35, w, 4.75)
        box(s, x, 1.35, w, 1.05, fill=c, radius=0.12)
        box(s, x, 1.95, w, 0.45, fill=c, shape=MSO_SHAPE.RECTANGLE)
        text(s, x + 0.25, 1.42, w - 0.5, 0.92,
             [{"t": name, "size": 20, "bold": True, "font": FONT_SB, "color": WHITE},
              {"t": sub, "size": 15, "color": WHITE}], anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.22, 2.6, w - 0.4, 3.4,
             [{"t": b, "bullet": "\u25AA", "bullet_color": c, "after": 9} for b in bullets],
             size=16, color=SLATE)
        if i < 2:
            box(s, x + w + 0.06, 3.55, 0.27, 0.42, fill=TEAL, shape=MSO_SHAPE.CHEVRON)
    label_box(s, 0.5, 6.25, 12.33, 0.55,
              {"runs": [("Industry medallion practice: ", {"bold": True, "font": FONT_SB, "color": TEAL}),
                        ("keep evidence per source, model the business entity once, serve business views.",
                         {"color": SLATE})]},
              fill=TEAL_LT, radius=0.2, size=15)
    add_notes(s, (
        "A question I expect is why Bronze has two tables but Silver has one. Bronze is source-aligned. The two "
        "providers have different formats, contracts, owners and failure modes, so each gets its own raw table, "
        "kept exactly as received. A schema change at one provider cannot break the other. Silver is "
        "entity-aligned. A playback reading means the same thing whoever sent it, so each provider has its own "
        "parser and then both conform to one shape, with a source column for lineage. Gold is business-aligned, "
        "a region by hour scorecard that still shows events per provider."))


def slide_quality(prs):
    s = content_slide(prs, "Data quality: 9 metadata-driven checks", 6)
    def res(*parts):
        runs = []
        for k, (word, n) in enumerate(parts):
            if k:
                runs.append(("  \u00b7  ", {"color": MUTED, "bold": False}))
            runs.append((f"{word} {n}".strip(), {"color": GREEN if word == "PASS" else AMBER_DK, "bold": True}))
        return {"t": "", "runs": runs}

    rows = [
        ["Check type", "Example rule", "This run"],
        ["Schema", "Line parses and matches the provider contract; new optional fields allowed",
         res(("WARN", "1"))],
        ["Completeness", "Device id must be present", res(("WARN", "2"))],
        ["Validity", "Latency must be a valid, in-range number", res(("WARN", "2"))],
        ["Uniqueness \u00d72", "Repeats on (source, event_id) held back; Silver key unique",
         res(("WARN", "6"), ("PASS", ""))],
        ["Freshness", "Late arrivals accepted and counted in their event hour", res(("WARN", "2"))],
        ["Reconciliation \u00d73", "Every file line accounted for; Gold includes every file; Gold = Silver",
         res(("PASS", ""), ("PASS", ""), ("PASS", ""))],
    ]
    table(s, 0.5, 1.35, [2.3, 4.25, 2.25], 0.66, rows, size=14, header_size=15)

    legend = [("PASS", GREEN, GREEN_LT, "Check met. Nothing to act on."),
              ("WARN", AMBER, AMBER_LT, "Bad records caught and held back. Trusted data is safe."),
              ("FAIL", RED, RED_LT, "Quality gate blocks publication. Last-good Gold stays.")]
    for i, (k, c, lt, d) in enumerate(legend):
        y = 1.35 + i * 1.5
        box(s, 9.6, y, 3.23, 1.32, fill=lt, radius=0.08)
        label_box(s, 9.8, y + 0.2, 1.0, 0.42, {"t": k, "bold": True, "font": FONT_SB}, fill=c, radius=0.3,
                  size=14, color=WHITE, margins=(0, 0, 0, 0))
        text(s, 9.75, y + 0.66, 2.98, 0.62, d, size=14, color=SLATE)
    label_box(s, 0.5, 6.12, 12.33, 0.72,
              {"runs": [("Metadata-driven: ", {"bold": True, "font": FONT_SB, "color": TEAL}),
                        ("ops.source_registry", {"bold": True, "font": FONT_SB}),
                        (" holds each provider's contract and thresholds; ", {}),
                        ("ops.dq_rule_catalog", {"bold": True, "font": FONT_SB}),
                        (" turns every reason code into plain English, severity, action and owner.", {})]},
              fill=TEAL_LT, radius=0.15, size=14, color=SLATE, align=PP_ALIGN.LEFT,
              margins=(0.2, 0.04, 0.2, 0.04))
    add_notes(s, (
        "Data quality is metadata-driven. Nine checks cover schema, completeness, validity, uniqueness, "
        "freshness and reconciliation. In the incident run, the WARN results add up to the eleven held-back "
        "records plus two late arrivals, while key uniqueness, every-file and Gold equals Silver checks all "
        "PASS. WARN means bad records were caught and held back, but trusted data is safe. FAIL means the gate "
        "blocks publication and last-good Gold stays. The rules are not hard-coded: the source registry holds "
        "each provider's contract and allowed fields, and the rule catalog explains every reason code."))


def slide_results(prs):
    s = content_slide(prs, "Results: happy path + injected faults", 7)
    tiles = [("1,451", "source lines in", NAVY), ("1,440", "trusted readings (720 per provider)", GREEN),
             ("11", "held back, each with a reason", AMBER), ("4/4", "files reconciled", GREEN),
             ("2", "late arrivals accepted, counted in their event hour", TEAL),
             ("124", "JSON rows with new firmware_version field", TEAL)]
    w, gap = 2.6, 0.2
    for i, (num, lbl, c) in enumerate(tiles):
        col, row = i % 3, i // 3
        x, y = 0.5 + col * (w + gap), 1.35 + row * 2.15
        card(s, x, y, w, 1.95)
        box(s, x, y, w, 0.08, fill=c, shape=MSO_SHAPE.RECTANGLE)
        text(s, x + 0.15, y + 0.2, w - 0.3, 0.8, num, size=40, color=c, font=FONT_SB)
        text(s, x + 0.15, y + 1.03, w - 0.3, 0.85, lbl, size=14, color=SLATE)

    px = 9.0
    card(s, px, 1.35, 3.83, 4.1)
    text(s, px + 0.25, 1.45, 3.4, 0.5, "The 11 held back", size=18, color=SLATE, font=FONT_SB)
    # stacked bar 5 / 4 / 2
    bw = 3.33
    seg = [(5, RED), (4, AMBER), (2, NAVY2)]
    bx = px + 0.25
    for n, c in seg:
        sw = bw * n / 11
        label_box(s, bx, 2.0, sw, 0.42, {"t": str(n), "bold": True}, fill=c, shape=MSO_SHAPE.RECTANGLE,
                  size=14, color=WHITE, margins=(0, 0, 0, 0))
        bx += sw
    items = [("5 quarantined", "2 INVALID_LATENCY\n2 MISSING_DEVICE_ID\n1 MALFORMED_JSON", RED, 2.52, 1.05),
             ("4 exact repeats", "same key, same content:\nheld back as duplicates", AMBER, 3.6, 0.8),
             ("2 conflicting repeats", "same key, different content:\noriginal kept, never overwritten", NAVY2,
              4.45, 0.85)]
    for h, d, c, y, ih in items:
        box(s, px + 0.25, y + 0.1, 0.16, 0.16, fill=c, shape=MSO_SHAPE.RECTANGLE)
        text(s, px + 0.5, y, 3.25, ih, [{"t": h, "bold": True, "font": FONT_SB, "size": 15},
                                        {"t": d, "size": 14, "color": MUTED}])
    pills = [("Baseline run", "2 files \u00b7 1,200 readings \u00b7 all accepted"),
             ("Incident run", "251 lines \u2192 240 accepted \u00b7 11 held back"),
             ("Total buffering", "27,220 ms across trusted readings")]
    for i, (h, d) in enumerate(pills):
        x = 0.5 + i * 4.18
        label_box(s, x, 5.75, 3.97, 1.0,
                  [{"t": h, "bold": True, "font": FONT_SB, "color": TEAL, "size": 15},
                   {"t": d, "size": 14, "color": SLATE}],
                  fill=TEAL_LT, radius=0.12)
    add_notes(s, (
        "These are verified numbers. The baseline run loads two files with 1,200 readings, all accepted. The "
        "incident batch adds 251 lines with faults I injected on purpose. 240 are accepted and 11 are held back: "
        "five quarantined for invalid latency, missing device id or malformed JSON, four exact repeats, and two "
        "conflicting repeats where the original is kept and never overwritten. Two late arrivals are accepted "
        "and counted in their original hour. 124 JSON rows carry a new firmware field, which the registry allows. "
        "In total 1,451 lines become 1,440 trusted readings, and all four files reconcile."))


def slide_recovery(prs):
    s = content_slide(prs, "Failure & recovery", 8)
    # left panel
    card(s, 0.5, 1.35, 6.05, 4.25, accent=RED)
    text(s, 0.8, 1.45, 5.6, 0.5, "Missing delivery  (batch = missing)", size=19, color=SLATE, font=FONT_SB)
    rows = [("ingest", "FAILED: source contract", RED, WHITE),
            ("transform \u00b7 publish \u00b7 explain", "UPSTREAM_FAILED", SILVER_LT, MUTED),
            ("failure task", "SUCCESS", GREEN, WHITE)]
    for i, (task, st, f, tc) in enumerate(rows):
        y = 2.1 + i * 0.68
        text(s, 0.8, y, 3.0, 0.52, task, size=15, color=SLATE, anchor=MSO_ANCHOR.MIDDLE)
        label_box(s, 3.75, y + 0.04, 2.6, 0.44, {"t": st, "bold": True, "font": FONT_SB}, fill=f, radius=0.3,
                  size=13, color=tc, margins=(0.04, 0, 0.04, 0))
    text(s, 0.8, 4.2, 5.6, 1.3,
         [{"runs": [("Run log: ", {"bold": True, "font": FONT_SB}), ("FAILED \u00b7 category MISSING_INPUT", {})],
           "bullet": "\u25AA", "bullet_color": RED, "after": 6},
          {"runs": [("Gold unchanged: ", {"bold": True, "font": FONT_SB}),
                    ("last-good numbers stay published", {})], "bullet": "\u25AA", "bullet_color": RED}],
         size=15, color=SLATE)
    # right panel
    card(s, 6.78, 1.35, 6.05, 4.25, accent=GREEN)
    text(s, 7.08, 1.45, 5.6, 0.5, "Safe replay  (incident batch again)", size=19, color=SLATE, font=FONT_SB)
    facts = [("0", "new files copied"), ("1,440", "Gold events, unchanged"),
             ("1", "AI brief, reused: no second model call")]
    for i, (n, d) in enumerate(facts):
        y = 2.1 + i * 0.9
        text(s, 7.08, y, 1.55, 0.75, n, size=30, color=GREEN, font=FONT_SB, anchor=MSO_ANCHOR.MIDDLE)
        text(s, 8.65, y, 4.0, 0.75, d, size=16, color=SLATE, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 7.08, 4.85, 5.6, 0.55, {"runs": [("Result: ", {"bold": True, "font": FONT_SB, "color": GREEN}),
                                             ("no double counting", {})]}, size=16, color=SLATE)
    guards = ["SHA-256 file id \u2192 idempotent copy", "Append-only Bronze", "Checkpointed streaming",
              "Last-good Gold"]
    gw = [3.6, 2.6, 3.0, 2.6]
    x = 0.5
    for g, w in zip(guards, gw):
        label_box(s, x, 5.85, w, 0.82, {"t": g, "bold": True, "font": FONT_SB}, fill=NAVY, radius=0.15,
                  size=15, color=WHITE)
        x += w + 0.177
    add_notes(s, (
        "Now failure and recovery. In the missing-delivery run, the ingest step fails its source contract check. "
        "Transform, publish and explain are marked upstream failed, and the failure task succeeds and writes "
        "FAILED with the category MISSING_INPUT to the run log. Gold is not touched, so the last good numbers "
        "stay published. Then I replay the incident batch. Because each file is identified by its SHA-256 hash, "
        "zero new files are copied, Gold still shows 1,440 events, and the AI brief is reused without a second "
        "model call. Append-only Bronze and checkpointed streaming make retries safe."))


def slide_ds(prs):
    s = content_slide(prs, "Data science: an explainable anomaly score", 9)
    box(s, 0.5, 1.35, 5.4, 1.55, fill=NAVY, radius=0.08)
    text(s, 0.75, 1.42, 5.0, 0.4, "Score", size=14, color=TEAL2, font=FONT_SB)
    text(s, 0.75, 1.8, 5.0, 1.05,
         {"runs": [("z = ", {"bold": True, "font": FONT_SB}),
                   ("(latency \u2212 provider baseline mean) \u00f7 provider baseline std dev", {})]},
         size=18, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
    rules = [("HIGH", " if z > 3"), ("Unscored", " if < 30 training rows or zero variance"),
             ("Per provider", " baseline, so CSV and JSON are judged fairly"),
             ("Synthetic labels", " used only for evaluation, never for scoring")]
    text(s, 0.5, 3.1, 5.4, 2.5,
         [{"runs": [(a, {"bold": True, "font": FONT_SB}), (b, {})], "bullet": "\u25AA", "after": 8}
          for a, b in rules], size=15, color=SLATE)

    text(s, 6.2, 1.35, 3.6, 0.45, "Held-out 240 readings", size=16, color=SLATE, font=FONT_SB)
    rows = [["", "Pred. HIGH", "Pred. normal"],
            ["Actual anomaly", {"t": "TP 10", "align": PP_ALIGN.CENTER},
             {"t": "FN 0", "align": PP_ALIGN.CENTER}],
            ["Actual normal", {"t": "FP 1", "align": PP_ALIGN.CENTER},
             {"t": "TN 229", "align": PP_ALIGN.CENTER}]]
    tbl = table(s, 6.2, 1.85, [1.5, 1.08, 1.17], 0.78, rows, size=15, header_size=13, zebra=False,
                cell_colors={(1, 1): GREEN, (2, 2): GREEN, (1, 2): RED, (2, 1): AMBER_DK})
    for (i, j), f in {(1, 1): GREEN_LT, (2, 2): GREEN_LT, (1, 2): RED_LT, (2, 1): AMBER_LT}.items():
        tbl.cell(i, j).fill.fore_color.rgb = f
    for j in (1, 2):
        tbl.cell(0, j).text_frame.paragraphs[0].alignment = PP_ALIGN.CENTER
    label_box(s, 6.2, 4.4, 3.75, 1.2,
              [{"t": "11 HIGH alerts \u00b7 max z 17.68", "bold": True, "font": FONT_SB, "color": RED, "size": 14},
               {"t": "Chennai and Mumbai. Latest hour: Chennai had all 10 stalled devices.", "size": 14}],
              fill=RED_LT, radius=0.1, color=SLATE, align=PP_ALIGN.LEFT, margins=(0.15, 0.05, 0.15, 0.05))

    tiles = [("90.9%", "precision"), ("100%", "recall"), ("17.68", "max z-score")]
    for i, (n, l) in enumerate(tiles):
        y = 1.35 + i * 1.45
        card(s, 10.25, y, 2.58, 1.3)
        text(s, 10.4, y + 0.08, 2.3, 0.7, n, size=32, color=TEAL, font=FONT_SB, align=PP_ALIGN.CENTER)
        text(s, 10.4, y + 0.78, 2.3, 0.42, l, size=15, color=MUTED, align=PP_ALIGN.CENTER)
    label_box(s, 0.5, 5.85, 12.33, 0.88,
              {"runs": [("Honest limitation: ", {"bold": True, "font": FONT_SB, "color": AMBER_DK}),
                        ("synthetic spikes are easier to catch than real-world drift. Next step: calibrate the "
                         "baseline and threshold on real traffic.", {})]},
              fill=AMBER_LT, line=AMBER, line_w=1.0, radius=0.12, size=15, color=SLATE, align=PP_ALIGN.LEFT,
              margins=(0.2, 0.04, 0.2, 0.04))
    add_notes(s, (
        "For the data science part I chose a score that anyone can explain. For each reading, z is the latency "
        "minus the provider's baseline mean, divided by the provider's baseline standard deviation. Above three "
        "is HIGH. If there are fewer than thirty training rows or no variance, I leave it unscored rather than "
        "guess. Synthetic labels are used only to evaluate. On 240 held-out readings it found all ten real "
        "anomalies with one false alarm, so precision is 90.9 percent and recall 100 percent. Honestly, synthetic "
        "spikes are easier than real drift, so I would calibrate on real traffic."))


def slide_ai(prs):
    s = content_slide(prs, "Responsible AI", 10)
    panels = [
        ("AI incident brief", "ai_query \u00b7 system.ai.claude-haiku-5-5", [
            "Grounded in stored evidence JSON",
            "Counts only: no raw payloads or identities",
            "One model call per new evidence; replays reuse it",
            "Advisory only: never changes data",
            "Stored next to its evidence",
        ]),
        ("AI assistant in the app", "Databricks App \u00b7 system.ai.claude-sonnet-5-5", [
            "Plain-English answers from live run evidence",
            "Cannot run SQL or change data",
            "Says clearly when evidence is missing",
            "Runs as the signed-in user",
        ]),
    ]
    for i, (h, sub, items) in enumerate(panels):
        x = 0.5 + i * 6.28
        card(s, x, 1.3, 6.05, 3.35, accent=TEAL)
        text(s, x + 0.35, 1.4, 5.5, 0.5, h, size=20, color=SLATE, font=FONT_SB)
        text(s, x + 0.35, 1.88, 5.5, 0.4, sub, size=14, color=TEAL, font=FONT_SB)
        text(s, x + 0.35, 2.4, 5.55, 2.2,
             [{"t": it, "bullet": "\u2713", "bullet_color": GREEN, "after": 5, "indent": 0.34} for it in items],
             size=16, color=SLATE)
    card(s, 0.5, 4.82, 12.33, 1.22, fill=WHITE, accent=NAVY)
    text(s, 0.8, 4.86, 11.85, 1.15,
         [{"t": "\u201c251 records were received. 240 were accepted and 11 were held back (5 quarantined, "
                "4 duplicates, 2 conflicts)\u2026 Recommended next action: An analyst should review the 11 "
                "held-back records, starting with the 2 conflicts.\u201d", "italic": True, "size": 14},
          {"t": "AI incident brief, incident run (excerpt)", "size": 14, "color": MUTED, "before": 3}],
         color=SLATE, anchor=MSO_ANCHOR.MIDDLE)
    label_box(s, 0.5, 6.2, 12.33, 0.6,
              {"t": "AI explains. People decide. Data changes only through the governed pipeline.",
               "bold": True, "font": FONT_SB}, fill=NAVY, radius=0.15, size=16, color=WHITE)
    add_notes(s, (
        "I used AI in two places, with clear guardrails. The incident brief is generated with ai_query and the "
        "Claude Haiku model. It reads only a stored evidence JSON with counts, never raw payloads or identities. "
        "There is one model call per new piece of evidence, so a replay reuses the brief, and the brief is stored "
        "next to its evidence. It is advisory only. The AI assistant in the app answers plain-English questions "
        "from live run evidence. It cannot run SQL or change data, and when evidence is missing it says so "
        "instead of guessing."))


def slide_business(prs):
    s = content_slide(prs, "For business users", 11)
    groups = [
        ("AI/BI dashboard", [("Executive overview", "Trusted events, health by region"),
                             ("Pipeline health", "Runs, tasks and failures"),
                             ("Data quality", "Checks and held-back records"),
                             ("Anomalies & AI", "Alerts and the AI brief")]),
        ("Playback Control app", [("Overview", "Latest run at a glance"),
                                  ("Exception desk", "Held-back records, owner, action"),
                                  ("AI assistant", "Ask about the run in plain English"),
                                  ("How it works", "A plain-English guide")]),
    ]
    for g, (h, tiles) in enumerate(groups):
        x0 = 0.5 + g * 6.28
        card(s, x0, 1.3, 6.05, 3.15)
        text(s, x0 + 0.25, 1.36, 5.6, 0.45, h, size=18, color=TEAL, font=FONT_SB)
        for i, (t, d) in enumerate(tiles):
            cx, cy = x0 + 0.2 + (i % 2) * 2.88, 1.88 + (i // 2) * 1.25
            box(s, cx, cy, 2.77, 1.12, fill=SILVER_LT, radius=0.1)
            text(s, cx + 0.12, cy + 0.05, 2.55, 1.02,
                 [{"t": t, "bold": True, "font": FONT_SB, "size": 15}, {"t": d, "size": 14, "color": MUTED}],
                 anchor=MSO_ANCHOR.MIDDLE, color=SLATE)
    text(s, 0.5, 4.62, 8.0, 0.4, "Human in the loop", size=17, color=SLATE, font=FONT_SB)
    steps = ["Find", "Understand", "Ask AI", "Record dry-run review", "Audit receipt"]
    widths = [2.1, 2.45, 2.1, 3.3, 2.75]
    x = 0.5
    for i, (st, w) in enumerate(zip(steps, widths)):
        chevron(s, x, 5.08, w, 0.78, st, fill=TEAL if i < 4 else NAVY, first=(i == 0), size=15)
        x += w - 0.12
    text(s, 0.5, 6.05, 12.33, 0.75,
         {"runs": [("Dry run writes only an audit row. ", {"bold": True, "font": FONT_SB}),
                   ("No telemetry is changed, deleted or retried by the app.", {})]},
         size=15, color=SLATE, anchor=MSO_ANCHOR.MIDDLE)
    add_notes(s, (
        "This is what business users actually see. The dashboard has four pages: an executive overview, "
        "pipeline health, data quality, and anomalies with the AI brief. The app has four tabs: an overview, "
        "the exception desk, the AI assistant, and a plain-English guide on how it works. The workflow keeps a "
        "human in the loop. You find a held-back record, understand why it was held, ask the AI if you need "
        "help, and record a dry-run review. That writes only an audit receipt. The app never changes, deletes "
        "or retries telemetry."))


def slide_trace(prs):
    s = content_slide(prs, "Traceability: one reading, end to end", 12)
    text(s, 0.5, 1.22, 12.33, 0.45,
         {"runs": [("Event ", {}), ("csv-incident-0004", {"bold": True, "font": FONT_SB, "color": TEAL})]},
         size=17, color=SLATE)
    steps = [("SOURCE FILE", NAVY, "incident.csv", "line 6"),
             ("BRONZE", BRONZE, "csv_feed_lines", "raw line, kept as received"),
             ("SILVER", SILVER, "playback_events", "trusted reading\nwith source lineage"),
             ("GOLD", GOLD, "playback_health_\nhourly", "Chennai \u00b7 06:00 UTC hour")]
    w, gap = 2.75, 0.42
    for i, (layer, c, tname, d) in enumerate(steps):
        x = 0.5 + i * (w + gap)
        card(s, x, 1.8, w, 2.35)
        box(s, x, 1.8, w, 0.55, fill=c, radius=0.18)
        box(s, x, 2.1, w, 0.25, fill=c, shape=MSO_SHAPE.RECTANGLE)
        text(s, x, 1.83, w, 0.5, layer, size=14, color=WHITE, font=FONT_SB, align=PP_ALIGN.CENTER,
             anchor=MSO_ANCHOR.MIDDLE)
        circle_num(s, x + w / 2 - 0.24, 2.48, 0.48, str(i + 1), fill=c, size=15)
        text(s, x + 0.1, 3.0, w - 0.2, 1.1,
             [{"t": tname, "bold": True, "font": FONT_SB, "size": 16},
              {"t": d, "size": 14, "color": MUTED, "before": 2}], color=SLATE, align=PP_ALIGN.CENTER)
        if i < 3:
            box(s, x + w + 0.05, 2.78, gap - 0.1, 0.4, fill=TEAL, shape=MSO_SHAPE.RIGHT_ARROW)
    label_box(s, 0.5, 4.35, 12.33, 0.62,
              {"runs": [("record_id", {"bold": True, "font": FONT_SB, "color": TEAL}),
                        (" is the join key across every layer: any Gold number traces back to a file and line.",
                         {})]},
              fill=TEAL_LT, radius=0.2, size=15, color=SLATE)
    card(s, 0.5, 5.15, 12.33, 1.65, accent=NAVY)
    text(s, 0.8, 5.22, 11.8, 0.42,
         {"runs": [("Audit receipt  ", {"bold": True, "font": FONT_SB}),
                   ("ops.operator_action_audit", {"color": MUTED})]}, size=16, color=SLATE)
    kv = [("mode", "DRY_RUN", 2.6), ("outcome", "RECORDED_NO_TELEMETRY_CHANGE", 4.7),
          ("requested_by", "signed-in user (on-behalf-of-user)", 4.3)]
    x = 0.8
    for k, v, wk in kv:
        box(s, x, 5.72, wk, 0.9, fill=SILVER_LT, radius=0.12)
        text(s, x + 0.12, 5.74, wk - 0.24, 0.86,
             [{"t": k, "size": 13, "color": MUTED}, {"t": v, "size": 14, "bold": True, "font": FONT_SB}],
             color=SLATE, anchor=MSO_ANCHOR.MIDDLE)
        x += wk + 0.15
    add_notes(s, (
        "Every number can be traced. Take event csv-incident-0004. It starts as line 6 of incident.csv. In "
        "Bronze it is the raw line in csv_feed_lines, exactly as received. In Silver it becomes a trusted "
        "reading in playback_events with source set to csv. In Gold it is counted in the Chennai row for the "
        "06:00 UTC hour. The record id is the join key that links all of these. And when an operator reviews "
        "something in the app, the audit receipt shows a dry run, no telemetry change, and the signed-in user "
        "who asked."))


def slide_engineering(prs):
    s = content_slide(prs, "Engineering practices", 13)
    items = [
        ("Unity Catalog", "4 schemas: bronze, silver, gold, ops. Table and column comments"),
        ("Asset Bundles", "Job and pipeline as code; environments by catalog"),
        ("Idempotency & retries", "SHA-256 file ids, checkpoints, atomic Gold publish"),
        ("Structured logs", "Run log plus the Lakeflow pipeline event log"),
        ("On-behalf-of-user auth", "The app reads and writes as the signed-in user, with their permissions"),
        ("Tests", "Unit tests plus an end-to-end verifier of the numbers"),
        ("GitHub repo", "Code, bundle config and tests versioned together"),
    ]
    for i, (h, d) in enumerate(items):
        if i < 4:
            w, x, y = 2.95, 0.5 + i * 3.13, 1.35
        else:
            w, x, y = 3.99, 0.5 + (i - 4) * 4.17, 4.1
        card(s, x, y, w, 2.5)
        box(s, x, y, w, 0.08, fill=TEAL if i % 2 == 0 else NAVY2, shape=MSO_SHAPE.RECTANGLE)
        circle_num(s, x + 0.22, y + 0.3, 0.5, str(i + 1), fill=TEAL if i % 2 == 0 else NAVY2, size=15)
        text(s, x + 0.85, y + 0.25, w - 1.0, 0.62, h, size=17, color=SLATE, font=FONT_SB,
             anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.22, y + 1.0, w - 0.4, 1.4, d, size=16, color=MUTED)
    add_notes(s, (
        "On engineering practice: everything lives in Unity Catalog in four schemas, with table and column "
        "comments so the catalog documents itself. The job and pipeline are defined as code in a Databricks "
        "Asset Bundle, and environments are separated by catalog. Ingestion is idempotent, streaming is "
        "checkpointed and Gold is published atomically, so retries are safe. Runs write structured logs, "
        "alongside the Lakeflow event log. The app uses on-behalf-of-user auth, so it works with the signed-in "
        "user's own permissions. There are unit tests and an end-to-end verifier, all in a GitHub repo."))


def slide_next(prs):
    s = content_slide(prs, "Limitations & next steps", 14)
    rows = [
        ["Area", "Today (hackathon scope)", "Next step"],
        ["Landing", "Simulated drop-folder table", "UC Volume + Auto Loader"],
        ["Operations", "Job started by hand", "Schedule + alerts on WARN / FAIL"],
        ["Detector", "Evaluated on synthetic spikes", "Calibrate on real traffic"],
        ["Delivery", "Bundle deployed by hand with the CLI", "CI/CD with GitHub Actions to dev / test / prod catalogs"],
        ["Audit", "Written by the signed-in user", "Separate audit write identity"],
        ["Scale", "Functional tests only", "Load and throughput testing"],
        ["Actions", "Dry-run reviews only", "Approval workflow for real corrective actions"],
        ["Run log", "Cancelled runs need a manual note", "Log cancelled runs automatically"],
    ]
    table(s, 0.5, 1.35, [2.2, 4.3, 5.83], 0.56, rows, size=15, header_size=15,
          cell_colors={(i, 2): TEAL for i in range(1, len(rows))})
    text(s, 0.5, 6.6, 12.33, 0.35, "Each next step builds on what is already in place; none needs a redesign.",
         size=14, color=MUTED, italic=True)
    add_notes(s, (
        "I want to be honest about limits. Landing is a simulated drop-folder table; in production I would use "
        "a Unity Catalog volume with Auto Loader. The job is started by hand today; next it should run on a "
        "schedule with alerts on WARN and FAIL. The detector should be calibrated on real traffic. Deployment "
        "should move to GitHub Actions across dev, test and prod catalogs. Audit writes should use a separate "
        "identity, I need load testing, real corrective actions would need an approval workflow, and cancelled "
        "runs should be logged automatically. None of these needs a redesign."))


def slide_close(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(s, NAVY)
    box(s, 0, 0, 0.22, 7.5, fill=TEAL, shape=MSO_SHAPE.RECTANGLE)
    text(s, 0.9, 0.9, 11.8, 1.5, "Trusted numbers. Explainable issues.\nSafe actions.", size=40, color=WHITE,
         font=FONT_SB, anchor=MSO_ANCHOR.MIDDLE)
    box(s, 0.95, 2.55, 1.6, 0.07, fill=TEAL2, shape=MSO_SHAPE.RECTANGLE)
    text(s, 0.9, 2.95, 6.0, 0.45, "Demo order", size=18, color=TEAL2, font=FONT_SB)
    steps = ["1  Job run", "2  Dashboard", "3  App + AI assistant", "4  Trace notebook"]
    widths = [2.6, 2.75, 3.6, 3.2]
    x = 0.9
    for i, (st, w) in enumerate(zip(steps, widths)):
        chevron(s, x, 3.5, w, 0.85, st, fill=TEAL if i % 2 == 0 else TEAL2, first=(i == 0), size=17,
                color=WHITE if i % 2 == 0 else NAVY)
        x += w - 0.12
    text(s, 0.9, 4.95, 11.0, 0.95, "Thank you", size=44, color=WHITE, font=FONT_SB)
    text(s, 0.9, 5.95, 11.5, 0.5, "Gurram Charan  \u00b7  DE-053  \u00b7  Diggibyte AI Day Hackathon", size=18,
         color=ICE)
    text(s, 0.9, 6.5, 11.5, 0.45, "All data is synthetic", size=16, color=AMBER_ON_DARK, font=FONT_SB)
    add_notes(s, (
        "To sum up, Playback Control gives trusted numbers, explainable issues and safe actions. In the demo I "
        "will go in this order. First I run the job and show the baseline, incident and missing-input runs. "
        "Then the dashboard, to show what leaders see. Then the app, with the exception desk, a dry-run review "
        "and the AI assistant. Finally the trace notebook, following one reading from its source line all the "
        "way to Gold. Thank you for watching, and remember that all the data here is synthetic."))


def build():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    prs.core_properties.title = "Playback Control - DE-053"
    prs.core_properties.author = "Gurram Charan"
    for fn in (slide_title, slide_problem, slide_solution, slide_architecture, slide_medallion, slide_quality,
               slide_results, slide_recovery, slide_ds, slide_ai, slide_business, slide_trace,
               slide_engineering, slide_next, slide_close):
        fn(prs)
    assert len(prs.slides) == TOTAL_SLIDES
    prs.save(OUT)
    print(f"Saved {OUT} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    build()
