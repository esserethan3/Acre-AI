"""Title report v3 (A-776, A-82), 10 Nov 2026: v2 (after the NL review of 4 Nov) plus
  - Exhibit C, the lease schedule: every recorded lease read clause by clause (royalty, term, Pugh, depth terms, status);
  - a depth-terms section from the lease words (no RRC well depths), with readings the text cannot settle as open items;
  - Exhibit D, document readings: the instruments behind the open items, read with the Claude API and quoted (when present).

Usage (from db/title/report):  python3 title_report_v3.py <runsheet.tsv> <leases.tsv> <depthex.tsv> <out_dir> [A_776|A_82 ...]
TSVs come from db/_q/v3_export.sql; readings from v3_readings/*.json (pipeline.title_doc_read).
"""
import csv, io, sys, os, re
from datetime import date
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import (BaseDocTemplate, PageTemplate, Frame, Paragraph, Spacer, Table,
                                TableStyle, NextPageTemplate, PageBreak, KeepTogether, Image)
from pypdf import PdfReader, PdfWriter
import tract_facts as TF

INK = colors.HexColor('#1c2321'); MUTED = colors.HexColor('#5d6763'); LINE = colors.HexColor('#c9cfcb')
ACC = colors.HexColor('#1f5c53'); SOFT = colors.HexColor('#eef3f1'); WARN = colors.HexColor('#8a4b0f')
PREP = '10 Nov 2026'
VER = 'v3'
import json, glob

ss = {
 'h1': ParagraphStyle('h1', fontName='Helvetica-Bold', fontSize=16, leading=20, textColor=INK, spaceAfter=4),
 'eyebrow': ParagraphStyle('e', fontName='Helvetica-Bold', fontSize=8, leading=10, textColor=MUTED),
 'h2': ParagraphStyle('h2', fontName='Helvetica-Bold', fontSize=11.5, leading=14, textColor=ACC, spaceBefore=10, spaceAfter=4),
 'body': ParagraphStyle('b', fontName='Helvetica', fontSize=9, leading=12, textColor=INK, spaceAfter=4),
 'small': ParagraphStyle('s', fontName='Helvetica', fontSize=7.8, leading=10, textColor=MUTED, spaceAfter=3),
 'bul': ParagraphStyle('bul', fontName='Helvetica', fontSize=9, leading=12, textColor=INK, leftIndent=10, bulletIndent=0, spaceAfter=3),
 'cell': ParagraphStyle('c', fontName='Helvetica', fontSize=7.8, leading=9.6, textColor=INK),
 'cellb': ParagraphStyle('cb', fontName='Helvetica-Bold', fontSize=7.8, leading=9.6, textColor=INK),
 'th': ParagraphStyle('th', fontName='Helvetica-Bold', fontSize=7.4, leading=9, textColor=MUTED),
 'rs': ParagraphStyle('rs', fontName='Helvetica', fontSize=6.4, leading=7.8, textColor=INK),
 'rsb': ParagraphStyle('rsb', fontName='Helvetica-Bold', fontSize=6.6, leading=8, textColor=ACC),
 'box': ParagraphStyle('box', fontName='Helvetica', fontSize=8.4, leading=11, textColor=INK),
}

def esc(s):
    return (str(s or '')).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

def P(t, st='cell'): return Paragraph(esc(t), ss[st])

def table(head, rows, widths, st='cell', bold_first=False):
    data = [[P(h, 'th') for h in head]]
    for r in rows:
        data.append([P(c, 'cellb' if (bold_first and j == 0) else st) for j, c in enumerate(r)])
    t = Table(data, colWidths=widths, repeatRows=1)
    t.setStyle(TableStyle([
        ('LINEBELOW', (0, 0), (-1, 0), 0.8, INK), ('LINEBELOW', (0, 1), (-1, -1), 0.3, LINE),
        ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 3), ('BOTTOMPADDING', (0, 0), (-1, -1), 3),
        ('LEFTPADDING', (0, 0), (-1, -1), 3), ('RIGHTPADDING', (0, 0), (-1, -1), 3)]))
    return t

def boxed(text):
    t = Table([[Paragraph(text, ss['box'])]], colWidths=[7.0 * inch])
    t.setStyle(TableStyle([('BACKGROUND', (0, 0), (-1, -1), SOFT), ('LINEBEFORE', (0, 0), (0, -1), 3, ACC),
                           ('LEFTPADDING', (0, 0), (-1, -1), 8), ('TOPPADDING', (0, 0), (-1, -1), 6), ('BOTTOMPADDING', (0, 0), (-1, -1), 6)]))
    return t

def cite_of(r):
    v, p = r['volume'], r['page']
    c = f"{r['series']} {v}/{p}" if v and p else f"{r['series']} {r['inst_number']}"
    if r['series'] == 'OPR' and r['inst_number']:
        c += f" ({r['inst_number']})"
    return c

def short(s, n=170):
    s = (s or '').strip()
    if len(s) <= n: return s
    parts = s.split('; '); out = ''
    for i, p in enumerate(parts):
        if len(out) + len(p) > n:
            return out.rstrip('; ') + f'; +{len(parts) - i} more'
        out += p + '; '
    return out.rstrip('; ')

STATUS = {"HELD": "Held by production", "HELD_DEPTH": "Held, depth-limited", "HELD_PUGH": "Held, Pugh-limited",
          "PRIMARY_TERM": "In primary term", "OPTION_WINDOW": "In option period", "CESSATION_WINDOW": "Production stopped; in cessation window",
          "TERMS_UNKNOWN": "Status not settled", "LIKELY_TERMINATED": "Likely ended", "PUGH_RELEASED": "Released in part (Pugh)",
          "RELEASED": "Released", "AMENDMENT": "Amendment"}
LIVE = ("HELD", "HELD_DEPTH", "HELD_PUGH", "PRIMARY_TERM", "OPTION_WINDOW", "CESSATION_WINDOW")
LEASE_DEF = [("Held by production", "Past its primary term and kept alive by production on the lease or a unit that includes it."),
  ("Held, depth-limited", "Held by production, but a depth clause releases (or will release) the rights below a stated depth."),
  ("Held, Pugh-limited", "Held by production only on the acreage in producing units; a Pugh clause released the rest."),
  ("In primary term", "Within its fixed primary term."), ("In option period", "Primary term ended; an extension option in the lease may still be exercised."),
  ("Production stopped; in cessation window", "Production stopped and the lease's cessation or shut-in allowance has not yet run."),
  ("Status not settled", "The recorded instrument does not settle the status (often a memorandum, or no production can be tied to it)."),
  ("Likely ended", "Past its term with no production or savings clause found to hold it. Not a release of record."),
  ("Released in part (Pugh)", "A release or Pugh clause took part of the lands out of the lease."), ("Released", "A release of record cites this lease."),
  ("Amendment", "Amends, ratifies or extends another lease; no status of its own.")]


def fnum(x):
    try:
        f = float(x)
        return str(int(f)) if f == int(f) else str(f)
    except Exception:
        return x or ''


def lcite(l):
    return f"{l['series']} {l['volume']}/{l['page']}" if l.get('volume') else ''


def depth_txt(l):
    if l['depth_status'] == 'granted':
        top = l['grant_top_fm'] or (fnum(l['grant_top_ft']) + ' ft' if l['grant_top_ft'] else 'surface')
        bot = l['grant_bottom_fm'] or (fnum(l['grant_bottom_ft']) + ' ft' if l['grant_bottom_ft'] else 'not stated')
        return f"Granted: {top} to {bot}"
    if l['depth_status'] == 'severance':
        ref = (l['sev_ref'] or 'reference not read').replace('_', ' ')
        off = f" plus {fnum(l['sev_offset_ft'])} ft" if l['sev_offset_ft'] else ''
        TRG = {'unstated': 'not stated in the text read', 'primary_term': 'at the end of the primary term', 'end_of_cd': 'when continuous development ends',
               'later_of_term_or_cd': 'at the later of the primary term and continuous development', 'years_after_term': 'years after the primary term',
               'years_after_date': 'years after the lease date'}
        trg = TRG.get(l['sev_trigger'] or 'unstated', (l['sev_trigger'] or '').replace('_', ' '))
        return f"Depth clause: rights below the {ref}{off} are released; takes effect {trg}"
    return ''


def load_tsv(path, ab, F=None, aliq=None):
    rows = [r for r in csv.DictReader(open(path, encoding='utf-8'), delimiter='\t') if r['ab'] == ab]
    for r in rows:
        for k, v in list(r.items()):
            if v == '':
                r[k] = None
    if F is not None and aliq is not None:
        rows = [r for r in rows if not F['is_outside'](aliq.get(r['instrument_id'], '') or '')]
    return rows


def runsheet_rows(F, tsv):
    rows = [r for r in csv.DictReader(open(tsv), delimiter='\t') if r['ab'] == F['ab']]
    keep, dropped_out = [], 0
    for r in rows:
        k = (r['series'], r['volume'], r['page'])
        if k in F['exclude']: continue
        if F['is_outside'](r['aliquot'] or ''):
            dropped_out += 1; continue
        keep.append(r)
    keep.sort(key=lambda r: (r['recorded_date'] or r['instrument_date'] or '9999'))
    return keep, dropped_out

def footer_fn(F, label):
    def f(c, d):
        c.saveState(); c.setFont('Helvetica', 7); c.setFillColor(MUTED)
        w, h = d.pagesize
        c.drawString(0.6 * inch, 0.45 * inch, f"{F['ab']} · {label} · {VER}, prepared {PREP} from Texas Mineral Desk records · title report, not a title opinion")
        c.drawRightString(w - 0.6 * inch, 0.45 * inch, f"Page {d.page}")
        c.restoreState()
    return f

def build(F, tsv, outdir, overview_png=None, leases=None, depthex=None, readings=None):
    leases, depthex, readings = leases or [], depthex or [], readings or []
    buf = io.BytesIO()
    doc = BaseDocTemplate(buf, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch,
                          topMargin=0.65 * inch, bottomMargin=0.7 * inch, title=f"{F['ab']} Title Report {VER}")
    fp = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id='p')
    lw, lh = landscape(letter)
    fl = Frame(0.45 * inch, 0.65 * inch, lw - 0.9 * inch, lh - 1.2 * inch, id='l')
    doc.addPageTemplates([PageTemplate('port', [fp], onPage=footer_fn(F, 'Title report')),
                          PageTemplate('land', [fl], pagesize=landscape(letter), onPage=footer_fn(F, 'Exhibits'))])
    s = []
    s.append(Paragraph(f"TITLE REPORT · {F['ab']} · MARTIN COUNTY, TEXAS", ss['eyebrow']))
    s.append(Paragraph(esc(F['title']), ss['h1']))
    s.append(P(F['lands'], 'body'))
    s.append(P(f"Version 3, prepared {PREP}. Builds on v2 (4 Nov 2026, revised for the reviewer's comments) with a full lease schedule (Exhibit C), the depth terms read from each lease, and readings of the instruments behind the open items (Exhibit D, when present).", 'small'))
    s.append(Spacer(1, 4))
    s.append(boxed("<b>What this is.</b> A title report: a factual summary of the recorded instruments examined, with each statement cited to the record. "
                   "It is not a title opinion, states no legal conclusions and makes no title requirements. Fractions are stated only where an instrument states them. "
                   "Appraisal-district (tax roll) data is not used for ownership. A Texas-licensed attorney must examine title before any purchase, lease or payment."))
    s.append(Paragraph('1. Summary', ss['h2']))
    for b in F['summary']:
        head, _, rest = b.partition('. ')
        s.append(Paragraph(f"<b>{esc(head)}.</b> {esc(rest)}", ss['bul'], bulletText='•'))
    fnd = (globals().get('FND') or {}).get(F['ab'], [])
    if fnd:
        s.append(Paragraph('1A. What reading the documents changed (10 Nov 2026)', ss['h2']))
        s.append(P('The instruments behind the open items were read for this version (Exhibit D). These points correct or add to v2. '
                   'They are readings of the recorded words, to be verified by the examiner; they draw no legal conclusions.', 'body'))
        for it, head, text, cites in fnd:
            s.append(Paragraph(f"<b>{esc(head)}.</b> {esc(text)} <font color='#5d6763'>[{esc(cites)}; item {it}]</font>", ss['bul'], bulletText='•'))
    if overview_png:
        s.append(Spacer(1, 4)); s.append(Image(overview_png, width=4.6 * inch, height=4.6 * inch * 511 / 800))
        s.append(P('The lands outlined in red, with wells and horizontal laterals (app Overview tab, 30 Oct 2026).', 'small'))
    s.append(Paragraph('2. Lands and title tracts', ss['h2']))
    s.append(P('Ownership differs across the lands, so it is stated by title tract. Acreage is from the section call and the recorded field notes; it has not been surveyed.', 'body'))
    s.append(table(['Tract', 'Description', 'Acres'], F['tracts'], [0.8 * inch, 5.3 * inch, 0.9 * inch], bold_first=True))
    s.append(Paragraph('3. Surface ownership', ss['h2']))
    s.append(table(['Tract', 'Owner of record', 'Acres', 'Record basis'], F['surface'], [1.05 * inch, 1.75 * inch, 0.7 * inch, 3.5 * inch], bold_first=True))
    s.append(Paragraph('4. Mineral estate and executive rights', ss['h2']))
    s.append(P('The executive right is shown with the mineral owners unless an instrument severs it.', 'body'))
    s.append(table(['Tract', 'Mineral owners of record', 'Burdens', 'Record basis'], F['minerals'], [1.0 * inch, 1.9 * inch, 1.25 * inch, 2.85 * inch], bold_first=True))
    s.append(Paragraph('5. Royalty and NPRI burdens', ss['h2']))
    s.append(table(['Interest', 'Quantum as stated', 'Instrument', 'Notes'], F['npri'], [1.25 * inch, 2.0 * inch, 1.5 * inch, 2.25 * inch], bold_first=True))
    s.append(Spacer(1, 3)); s.append(Paragraph(f"<b>Other conveyances.</b> {esc(F['unplaced'])}", ss['body']))
    s.append(Paragraph('6. Production on the lands', ss['h2']))
    s.append(P(F['leases_note'], 'body'))
    s.append(table(['Unit or lease (RRC name)', 'Operator', 'RRC lease ID', 'Recorded lease or unit instrument', 'Depth limits of record'], F['leases'],
                   [1.25 * inch, 0.85 * inch, 0.7 * inch, 2.35 * inch, 1.85 * inch], bold_first=True))
    for b in F['leases_after']:
        s.append(Paragraph(esc(b), ss['bul'], bulletText='•'))
    # ---- v3: leases of record and their depth terms
    s.append(Paragraph('6A. Leases of record (summary of Exhibit C)', ss['h2']))
    live = [l for l in leases if l['verdict'] in LIVE]
    roy = sorted({l['roy_text'] for l in leases if l['roy_text']}, key=lambda x: (len(x), x))
    s.append(P(f"{len(leases)} recorded leases and memorandums on these lands were read clause by clause (rule version {leases[0]['rule_version'] if leases else '-'}). "
               f"{len(live)} read as live on the record (held by production, depth- or Pugh-limited, or in term). Royalty as written: {', '.join(roy) or 'none stated'}. "
               f"{sum(1 for l in leases if l['doc_kind'] == 'memorandum')} are memorandums, which do not state the royalty. Royalty is listed lease by lease and never averaged.", 'body'))
    dl = [l for l in leases if l['depth_status'] in ('granted', 'severance')]
    if dl:
        s.append(Paragraph('6B. Depth terms written in the leases', ss['h2']))
        s.append(P('Depth limits are taken from the words of each lease. RRC well depths are not used: for horizontal wells they are measured depths, not true vertical depths. '
                   'Where the text does not settle when a clause takes effect or what it is measured from, the point is listed as an open item below.', 'body'))
        s.append(table(['Lease', 'Lessee', 'Depth terms as read', 'Words of the lease'],
                       [(f"{l['lease_date'] or ''} · {lcite(l)}", l['lessee'] or '', depth_txt(l), (l['sev_quote'] or l['grant_quote'] or '')[:260]) for l in dl],
                       [1.25 * inch, 1.2 * inch, 2.0 * inch, 2.55 * inch]))
    s.append(Paragraph('7. Encumbrances of record', ss['h2']))
    s.append(table(['Kind', 'Encumbrance', 'Instrument'], F['encumbrances'], [0.9 * inch, 4.2 * inch, 1.9 * inch], bold_first=True))
    rs, dropped = runsheet_rows(F, tsv)
    surf = [r for r in rs if r['category'] == 'SURFACE']
    if surf:
        s.append(P(f"Also of record: {len(surf)} easements, rights-of-way and surface agreements, listed in Exhibit A (kind SURFACE): " +
                   ', '.join(sorted({cite_of(r).split(' (')[0] for r in surf})) + '.', 'small'))
    if F['enc_note']:
        s.append(Paragraph(f"<b>Note.</b> {esc(F['enc_note'])}", ss['small']))
    s.append(Paragraph('8. Open items', ss['h2']))
    s.append(P('Points still to be run down in the record. These are research items, not title requirements.', 'body'))
    read_items = {}
    for rd in readings:
        for it in rd.get('items', []):
            read_items.setdefault(it, []).append(rd['cite'])
    items = []
    for a, b, c, d in F['items']:
        if a in read_items:
            cs = sorted(set(read_items[a]))
            c = c + f" Read for this report: {', '.join(cs[:8])}{' and more' if len(cs) > 8 else ''} (Exhibit D)."
            d = 'Reviewed, open' if d in ('On file, not reviewed', 'Not obtained') else d
        items.append((str(a), b, c, d))
    nxt = len(F['items'])
    for x in depthex:
        nxt += 1
        items.append((str(nxt), f"Depth reading: {x['lessee'] or 'lease'} {str(x['lease_date'] or '')[:4]}",
                      f"{x['detail']} Confirm from the lease" + (f": \"{x['quote'][:160]}...\"" if x['quote'] else '.'), 'On file, not reviewed'))
    s.append(table(['No.', 'Item', 'What to do', 'Status'], items, [0.35 * inch, 1.45 * inch, 3.9 * inch, 1.3 * inch]))
    s.append(Spacer(1, 3))
    s.append(P('Status: ' + '  '.join(f'{k}: {v}' for k, v in TF.STATUS_KEY), 'small'))
    s.append(Paragraph('9. Records examined', ss['h2']))
    for b in ["Martin County Deed Records 1883-1990 through the handwritten grantor/grantee index and the volume scans; Official Public Records 1991 to March 2026 (index and images); Oil & Gas Lease and Deed of Trust volumes; Probate Minutes.",
              "GLO land-grant record for the abstract; Railroad Commission well and production data for the production table only.",
              "Not examined: district-court and judgment records beyond the clerk index; tax and UCC liens; division orders and pay decks; possession and anything not of record."]:
        s.append(Paragraph(esc(b), ss['bul'], bulletText='•'))
    s.append(Paragraph('10. Definitions', ss['h2']))
    s.append(table(['Term', 'Meaning in this report'], TF.GLOSSARY + [('Lease status: ' + k, v) for k, v in LEASE_DEF], [1.35 * inch, 5.65 * inch], bold_first=True))

    # Exhibit A run sheet
    s.append(NextPageTemplate('land')); s.append(PageBreak())
    s.append(Paragraph(f"EXHIBIT A · RUN SHEET · {esc(F['lands_short'])}", ss['eyebrow']))
    s.append(P(f"{len(rs) + (1 if F['patent_row'] else 0)} entries in recording order: the patent and every recorded instrument tied to the lands in the county records held. "
               "Lands is the part of the section the index or instrument describes (blank = all of the section or not stated). "
               + F['exclude_note'] + (f" ({dropped} SW/4-only instruments.)" if dropped else ''), 'small'))
    head = ['No.', 'Filed', 'Dated', 'Instrument', 'Vol/Page (Inst. No.)', 'Grantor', 'Grantee', 'Lands', 'Kind', 'Notes']
    data = [[Paragraph(esc(h), ss['th']) for h in head]]
    pr = F['patent_row'] or ('0000-00-00',) * 7
    data.append([Paragraph('1', ss['rs']), Paragraph(esc(pr[0]), ss['rs']), Paragraph('', ss['rs']), Paragraph(esc(pr[1]), ss['rs']),
                 Paragraph(esc(pr[5]), ss['rs']), Paragraph(esc(pr[2]), ss['rs']), Paragraph(esc(pr[3]), ss['rs']),
                 Paragraph(esc(pr[4]), ss['rs']), Paragraph('PATENT', ss['rs']), Paragraph(esc(pr[6]), ss['rsb'])])
    n = 1
    pdate = pr[0] if len(pr[0]) == 10 else pr[0] + '-01-01'
    if F['patent_row'] is None:
        data.pop(); n = 0
    elif pdate > (rs[0]['recorded_date'] or '0'):
        data.pop()          # patent row goes in date order instead
        n = 0
    placed = n == 1 or F['patent_row'] is None
    for r in rs:
        if not placed and (r['recorded_date'] or '9999') > pdate:
            n += 1; placed = True
            data.append([Paragraph(str(n), ss['rs']), Paragraph(esc(pr[0]), ss['rs']), Paragraph('', ss['rs']), Paragraph(esc(pr[1]), ss['rs']),
                         Paragraph(esc(pr[5]), ss['rs']), Paragraph(esc(pr[2]), ss['rs']), Paragraph(esc(pr[3]), ss['rs']),
                         Paragraph(esc(pr[4]), ss['rs']), Paragraph('PATENT', ss['rs']), Paragraph(esc(pr[6]), ss['rsb'])])
        n += 1
        k = (r['series'], r['volume'], r['page'])
        note = F['notes'].get(k, '')
        data.append([Paragraph(str(n), ss['rs']), Paragraph(esc(r['recorded_date']), ss['rs']), Paragraph(esc(r['instrument_date']), ss['rs']),
                     Paragraph(esc(r['inst_type_raw']), ss['rs']), Paragraph(esc(cite_of(r)), ss['rs']),
                     Paragraph(esc(short(r['grantors'])), ss['rs']), Paragraph(esc(short(r['grantees'])), ss['rs']),
                     Paragraph(esc(r['aliquot']), ss['rs']), Paragraph(esc(r['category'].title()), ss['rs']),
                     Paragraph(esc(note), ss['rsb'] if note else ss['rs'])])
    w = [0.33, 0.62, 0.62, 0.72, 1.05, 1.75, 1.75, 0.75, 0.68, 1.83]
    t = Table(data, colWidths=[x * inch for x in w], repeatRows=1)
    t.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, 0), 0.8, INK), ('LINEBELOW', (0, 1), (-1, -1), 0.25, LINE),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                           ('LEFTPADDING', (0, 0), (-1, -1), 2), ('RIGHTPADDING', (0, 0), (-1, -1), 2),
                           ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f6f8f7')])]))
    s.append(t)
    s.append(Spacer(1, 6))
    s.append(P('Instrument abbreviations are the clerk\'s index codes (for example WD warranty deed, MD or MIN DEED mineral deed, RD royalty deed, QCD quitclaim deed, OGL/OGML oil and gas lease, ASG assignment, ROW right-of-way, EASE easement, DESIGN_POO unit designation). Exhibit B is the document package from 30 Oct 2026: its contents page, then every document image.', 'small'))
    # ---- Exhibit C: lease schedule
    s.append(PageBreak())
    s.append(Paragraph(f"EXHIBIT C · LEASE SCHEDULE · {esc(F['lands_short'])}", ss['eyebrow']))
    s.append(P('Every recorded oil and gas lease and memorandum on these lands, read clause by clause from the recorded pages. Status is defined in section 10. '
               '"Lease" means a recorded lease instrument; RRC lease IDs are in section 6.', 'small'))
    head = ['No.', 'Dated', 'Recorded', 'Vol/Page', 'Lessor', 'Lessee', 'Royalty', 'Term', 'Pugh', 'Depth terms', 'Status']
    data = [[Paragraph(esc(h), ss['th']) for h in head]]
    for i, l in enumerate(leases, 1):
        term = (f"{fnum(l['primary_term_years'])} yr" if l['primary_term_years'] else '') + (f", ends {l['term_end_max'] or l['term_end']}" if (l['term_end'] or l['term_end_max']) else '')
        royal = l['roy_text'] or ('not stated (memorandum)' if l['doc_kind'] == 'memorandum' else 'not found')
        if l['roy_oil'] and l['roy_gas'] and l['roy_oil'] != l['roy_gas']:
            royal += f" (oil {l['roy_oil']}, gas {l['roy_gas']})"
        data.append([Paragraph(str(i), ss['rs']), Paragraph(esc(l['lease_date']), ss['rs']), Paragraph(esc(l['recorded_date']), ss['rs']),
                     Paragraph(esc(lcite(l)), ss['rs']), Paragraph(esc(short(l['lessors'], 90)), ss['rs']), Paragraph(esc(short(l['lessee'], 60)), ss['rs']),
                     Paragraph(esc(royal), ss['rs']), Paragraph(esc(term), ss['rs']), Paragraph('Yes' if l['pugh_clause'] == 't' else '', ss['rs']),
                     Paragraph(esc(depth_txt(l)), ss['rs']), Paragraph(esc(STATUS.get(l['verdict'], l['verdict'] or '')), ss['rsb'] if l['verdict'] in LIVE else ss['rs'])])
    w = [0.3, 0.62, 0.62, 0.75, 1.55, 1.3, 0.75, 0.85, 0.35, 1.6, 1.1]
    t = Table(data, colWidths=[x * inch for x in w], repeatRows=1)
    t.setStyle(TableStyle([('LINEBELOW', (0, 0), (-1, 0), 0.8, INK), ('LINEBELOW', (0, 1), (-1, -1), 0.25, LINE),
                           ('VALIGN', (0, 0), (-1, -1), 'TOP'), ('TOPPADDING', (0, 0), (-1, -1), 2), ('BOTTOMPADDING', (0, 0), (-1, -1), 2),
                           ('LEFTPADDING', (0, 0), (-1, -1), 2), ('RIGHTPADDING', (0, 0), (-1, -1), 2),
                           ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#f6f8f7')])]))
    s.append(t)
    # ---- Exhibit D: document readings
    if readings:
        s.append(PageBreak())
        s.append(Paragraph(f"EXHIBIT D · DOCUMENT READINGS · {esc(F['lands_short'])}", ss['eyebrow']))
        s.append(P(f"{len(readings)} recorded instruments behind the open items, read from the recorded pages with an AI reader ({esc(readings[0].get('model', ''))}) "
                   'and quoted with the page of the PDF. These are research notes for the examiner: verify each against the instrument before relying on it.', 'small'))
        for rd in readings:
            R = rd.get('reading') or {}
            lines = [f"<b>{esc(rd['cite'])}</b> · {esc(R.get('doc_type') or '')} · {esc(R.get('execution_date') or '')} · items {', '.join(map(str, rd.get('items', [])))} · legibility {esc(R.get('legibility') or '?')}",
                     f"<b>Parties:</b> {esc('; '.join(R.get('grantors') or []))} <i>to</i> {esc('; '.join(R.get('grantees') or []))}"]
            for ld in (R.get('lands') or [])[:3]:
                lines.append(f"<b>Lands:</b> {esc(ld.get('aliquot') or '')} {esc((ld.get('description') or '')[:260])}")
            ic = R.get('interest_conveyed') or {}
            if ic.get('fraction_as_written') or ic.get('quote'):
                lines.append(f"<b>Interest:</b> {esc(ic.get('fraction_as_written') or '')} {esc(ic.get('of_what') or '')} - \"{esc((ic.get('quote') or '')[:220])}\" (p. {esc(ic.get('page'))})")
            for rv in (R.get('reservations') or [])[:4]:
                lines.append(f"<b>Reservation:</b> {esc(rv.get('what') or '')} {esc(rv.get('fraction_as_written') or '')} ({esc(rv.get('fixed_or_floating') or 'unclear')} as worded) to {esc(rv.get('reserved_to') or '?')} - \"{esc((rv.get('quote') or '')[:200])}\" (p. {esc(rv.get('page'))})")
            u = R.get('unit') or {}
            if u.get('name') or u.get('interval_top'):
                lines.append(f"<b>Unit:</b> {esc(u.get('name') or '')}; effective {esc(u.get('effective_date') or '?')}; interval {esc(u.get('interval_top') or '?')} to {esc(u.get('interval_bottom') or '?')} - \"{esc((u.get('quote') or '')[:200])}\"")
            for an in (R.get('answers') or []):
                q1 = (an.get('quotes') or [{}])[0] or {}
                lines.append(f"<b>Answer ({esc(an.get('confidence') or '?')}):</b> {esc(an.get('answer') or '')}" + (f" - \"{esc((q1.get('text') or '')[:200])}\" (p. {esc(q1.get('page'))})" if q1.get('text') else ''))
            if R.get('notes'):
                lines.append(f"<i>{esc(R['notes'])}</i>")
            s.append(KeepTogether([Paragraph('<br/>'.join(lines), ss['cell']), Spacer(1, 6)]))
    doc.build(s)
    return buf.getvalue(), rs

def main():
    rs_tsv, le_tsv, dx_tsv, outdir = sys.argv[1:5]
    keys = sys.argv[5:] or ['A_776', 'A_82']
    title_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'exports', 'title')
    rdir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v3_readings')
    for key in keys:
        F = TF.A776 if key == 'A_776' else TF.A82
        aliq = {r['id']: r['aliquot'] for r in csv.DictReader(open(rs_tsv, encoding='utf-8'), delimiter='\t') if r['ab'] == F['ab']}
        leases = load_tsv(le_tsv, F['ab'], F, aliq)
        dx = [x for x in load_tsv(dx_tsv, F['ab']) if not F['is_outside'](aliq.get(x['instrument_id'], '') or '')]
        import copy
        F = copy.deepcopy(F)
        try:
            import v3_findings as VF
        except Exception:
            VF = None
        globals()['FND'] = VF.FINDINGS if VF else {}
        if VF:
            for sec, idx, col, new in VF.EDITS.get(F['ab'], []):
                if col is None:
                    F[sec][idx] = new
                else:
                    row = list(F[sec][idx]); row[col] = new; F[sec][idx] = tuple(row)
            ov = VF.ITEMS.get(F['ab'], {})
            F['items'] = [(a, b, ov[a][0], ov[a][1]) if a in ov else (a, b, c, d) for a, b, c, d in F['items']]
        readings = []
        for fn in sorted(glob.glob(os.path.join(rdir, '*.json'))):
            j = json.load(open(fn, encoding='utf-8'))
            if j.get('tract') == F['ab']:
                readings.append(j)
        readings.sort(key=lambda j: (min(j.get('items') or [99]), (j.get('reading') or {}).get('execution_date') or '9999', j['cite']))
        v1 = PdfReader(os.path.join(title_dir, f'{key}_Title_Report_20261030.pdf'))
        png = None
        try:
            im = v1.pages[2].images[0]; png = os.path.join(outdir, f'{key}_overview.png')
            open(png, 'wb').write(im.data)
        except Exception as e:
            print('no overview image', e)
        body, rs = build(F, rs_tsv, outdir, png, leases, dx, readings)
        w = PdfWriter()
        w.append(PdfReader(io.BytesIO(body)), outline_item='Title report; Exhibits A (run sheet), C (leases)' + (', D (readings)' if readings else ''))
        pk = PdfReader(os.path.join(title_dir, f'{key}_chain_package_20261030.pdf'))
        w.append(pk, pages=(3, len(pk.pages)), outline_item='Exhibit B: document package (30 Oct 2026)')
        stamp = '20261110'
        out = os.path.join(outdir, f'{key}_Title_Report_v3_{stamp}.pdf')
        with open(out, 'wb') as fh:
            w.write(fh)
        import openpyxl
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = 'Run sheet'
        ws.append(['No.', 'Filed', 'Dated', 'Instrument', 'Vol/Page (Inst. No.)', 'Grantor', 'Grantee', 'Lands', 'Kind', 'Notes'])
        pr = F['patent_row']; rows_x = [(r['recorded_date'] or '9999', r) for r in rs]
        if pr:
            rows_x.append((pr[0] if len(pr[0]) == 10 else pr[0] + '-01-01', None))
        rows_x.sort(key=lambda x: x[0])
        for i, (_, r) in enumerate(rows_x, 1):
            if r is None:
                ws.append([i, pr[0], '', pr[1], pr[5], pr[2], pr[3], pr[4], 'PATENT', pr[6]]); continue
            ws.append([i, r['recorded_date'], r['instrument_date'], r['inst_type_raw'], cite_of(r), r['grantors'], r['grantees'],
                       r['aliquot'], r['category'].title(), F['notes'].get((r['series'], r['volume'], r['page']), '')])
        for col, wd in zip('ABCDEFGHIJ', (5, 11, 11, 12, 20, 45, 45, 14, 12, 50)):
            ws.column_dimensions[col].width = wd
        ws.freeze_panes = 'A2'
        wl = wb.create_sheet('Leases')
        wl.append(['No.', 'Dated', 'Recorded', 'Vol/Page', 'Lessor', 'Lessee', 'Royalty', 'Primary term (yr)', 'Term ends', 'Pugh', 'Shut-in',
                   'Depth terms', 'Words of the lease', 'Status'])
        for i, l in enumerate(leases, 1):
            wl.append([i, l['lease_date'], l['recorded_date'], lcite(l), l['lessors'], l['lessee'],
                       l['roy_text'] or ('not stated (memorandum)' if l['doc_kind'] == 'memorandum' else ''),
                       fnum(l['primary_term_years']), l['term_end_max'] or l['term_end'], 'Yes' if l['pugh_clause'] == 't' else '',
                       'Yes' if l['shut_in_clause'] == 't' else '', depth_txt(l), l['sev_quote'] or l['grant_quote'] or '',
                       STATUS.get(l['verdict'], l['verdict'] or '')])
        for col, wd in zip('ABCDEFGHIJKLMN', (5, 11, 11, 12, 40, 30, 14, 10, 11, 6, 7, 45, 60, 26)):
            wl.column_dimensions[col].width = wd
        wl.freeze_panes = 'A2'
        wb.save(os.path.join(outdir, f'{key}_RunSheet_v3_{stamp}.xlsx'))
        print(out, len(w.pages), 'pages;', len(rs) + 1, 'run sheet rows;', len(leases), 'leases;', len(dx), 'depth items;', len(readings), 'readings')


if __name__ == '__main__':
    main()
