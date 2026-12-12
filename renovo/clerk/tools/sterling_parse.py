"""Parse OCR'd Sterling County GRANTOR / GRANTEE INDEX pages (tesseract TSV) and their legal descriptions."""
import re, csv, io

DATE = re.compile(r'^\d{1,2}/\d{1,2}/\d{4}$')
NUM = re.compile(r'^\d{1,6}$')

def _lines(tsv_text):
    """Words grouped into printed lines. Tesseract's own block/paragraph/line ids follow a tilted scan, which a
    plain y-coordinate grouping does not (a 0.5 degree tilt moves the right end of a row by a line height)."""
    rows = list(csv.DictReader(io.StringIO(tsv_text), delimiter='\t', quoting=csv.QUOTE_NONE))
    groups = {}
    for r in rows:
        t = (r.get('text') or '').strip()
        if r.get('level') != '5' or not t:
            continue
        k = (int(r['block_num']), int(r['par_num']), int(r['line_num']))
        groups.setdefault(k, []).append(dict(t=t, x=int(r['left']), y=int(r['top']), h=int(r['height']), w=int(r['width'])))
    lines = [sorted(g, key=lambda w: w['x']) for g in groups.values()]
    lines.sort(key=lambda ln: min(w['y'] for w in ln))
    return lines


_HEAD_WORDS = {'REFER', 'NUMBR', 'INDEXED', 'PARTY', 'GRANTEE', 'GRANTOR', 'VOL/', 'VOL', 'PAGE', 'TYPE', 'RECORDED',
               'INST', 'INSTRUMENT', 'DATE', 'SUBDIVISION', 'ACREAGE', 'LOT', 'BLOCK'}


def _is_header(ln):
    us = [w['t'].upper().strip('.,:') for w in ln]
    return sum(1 for u in us if u in _HEAD_WORDS) >= 2


def _cols(lines):
    """x positions of the PARTY / GRANTEE / VOL / TYPE columns, from whichever header lines carry them
    (the header is printed on two lines and OCR may split it further)."""
    c = {}
    for ln in lines[:16]:
        if not _is_header(ln):
            continue
        for w in ln:
            u = w['t'].upper()
            if u == 'PARTY' and 'party' not in c: c['party'] = w['x']
            elif u in ('GRANTEE', 'GRANTOR') and 'grantee' not in c and w['x'] > 600: c['grantee'] = w['x']
            elif u.startswith('VOL') and 'vol' not in c: c['vol'] = w['x']
            elif u == 'TYPE' and 'type' not in c: c['type'] = w['x']
            elif u == 'NUMBR': c['refer'] = w['x']
    return c


def _hdr(lines):
    for ln in lines[:4]:
        s = ' '.join(w['t'] for w in ln)
        m = re.search(r'(GRANT\w+)\s+INDEX', s, re.I)
        d = re.findall(r'\d{2}/\d{2}/\d{4}', s)
        if m: return m.group(1).upper(), (d[0] if d else None), (d[1] if len(d) > 1 else None)
    return None, None, None

def parse_page(tsv_text, prev_kind=None, prev_name=None):
    """(kind, (from, to), rows). kind GRANTOR/GRANTEE; a page whose title was cut off inherits prev_kind.
    Rows always carry grantor/grantee in their true roles (a GRANTEE INDEX row is swapped back)."""
    lines = _lines(tsv_text)
    kind, d0, d1 = _hdr(lines)
    kind = kind or prev_kind
    c = _cols(lines)
    if 'grantee' not in c: return kind, (d0, d1), []
    gx = c['grantee'] - 25
    px = c.get('party', c['grantee'] - 400) - 60
    out, name = [], prev_name      # a page can open mid-way through the previous page's surname group
    started = False
    for ln in lines:
        txt = [w['t'] for w in ln]
        if not started:
            if any(t.upper() == 'NUMBR' for t in txt): started = True
            continue
        if _is_header(ln) or any(t.upper() in ('NUMBR', 'PARTY') for t in txt):
            continue
        first = ln[0]
        refer = first['t'] if NUM.match(first['t'].strip('.,')) and first['x'] < px else None
        # locate vol/page/type/dates
        di = [i for i, w in enumerate(ln) if DATE.match(w['t'])]
        if not refer:
            s = ' '.join(txt).strip(' .:,-')
            if di or not s or len(s) < 2: 
                if out and not di and s and ln[0]['x'] > c.get('vol', 9999) + 300:  # description wrap
                    out[-1]['legal'] = (out[-1]['legal'] + ' ' + s).strip()
                continue
            if ln[0]['x'] < gx: name = s
            continue
        body = ln[1:]
        if di:
            first_date = di[0] - 1
            # numbers before first date: vol page then type token(s)
            pre = body[:first_date]
        else:
            pre = body
        party = ' '.join(w['t'] for w in pre if w['x'] < gx)
        rest = [w for w in pre if w['x'] >= gx]
        # rest = grantee words ... vol page type
        vi = None
        for i, w in enumerate(rest):
            if c.get('vol') and w['x'] >= c['vol'] - 60: vi = i; break
        grantee_w = rest[:vi] if vi is not None else rest
        tail = rest[vi:] if vi is not None else []
        vol = page = None; typ = []
        tx = c.get('type')
        nums = [w for w in tail if not tx or w['x'] < tx - 25]
        typ = [w['t'] for w in tail if tx and w['x'] >= tx - 25]
        digits = [re.sub(r'[^0-9OoIl]', '', w['t']) for w in nums]
        digits = [d.replace('O', '0').replace('o', '0').replace('I', '1').replace('l', '1') for d in digits if d]
        if digits:
            vol = digits[0] if digits[0].isdigit() else None
            page = digits[1] if len(digits) > 1 and digits[1].isdigit() else None
        if not tx:   # no TYPE header found: old rule
            typ = []
            vol = page = None
            for w in tail:
                if vol is None and NUM.match(w['t']): vol = w['t']
                elif vol is not None and page is None and re.match(r'^[\dOoIl]{1,4}$', w['t']): page = w['t']
                else: typ.append(w['t'])
        grantee_s = ' '.join(w['t'] for w in grantee_w)
        if vol is None:
            # columns not located: "LOVE, CHRITIAN ANDERSON 116 657 TDb*" -> volume, page, type off the end
            m = re.search(r'\s+([0-9OoIl]{1,4})\s+([0-9OoIl]{1,4})\s+(\S.{0,14})$', grantee_s)
            if m and re.search(r'\d', m.group(1)):
                fix = lambda v: v.replace('O', '0').replace('o', '0').replace('I', '1').replace('l', '1')
                vol, page, typ = fix(m.group(1)), fix(m.group(2)), [m.group(3)]
                grantee_s = grantee_s[:m.start()]
        dates = [ln[i]['t'] for i in di]
        after = ln[di[-1] + 1:] if di else []
        legal = ' '.join(w['t'] for w in after).strip(' :.')
        full = name or ''
        if party:
            if full and ',' not in full and ' ' not in full: full = f"{full}, {party}"
            elif full: full = f"{full} {party}"
            else: full = party
        out.append(dict(refer=refer, grantor=full.strip(), grantee=grantee_s.strip(), vol=vol, page=page,
                        type=' '.join(typ).strip(), recorded=dates[0] if dates else None,
                        inst_date=dates[1] if len(dates) > 1 else None, legal=legal))
    parse_page.last_name = name
    if kind == 'GRANTEE':
        for r in out:
            r['grantor'], r['grantee'] = r['grantee'], r['grantor']
    return kind, (d0, d1), out


# ----------------------------------------------------------------- legal descriptions
# Sterling's clerk writes compact legals: "H&TC RY CO S22 B22", "H&TC RY CO SE/2-29, E/2-32 B23",
# "J.G.SOULARD SURV. S4,A-352", "W&NW RY CO S4 B30", "ORIGINAL TOWN L7 B10 L5 B14", "STERLING ADD L11 L12 B41".
_SURV = [(re.compile(r'H\s*[&S$]\s*T\s*C'), 'H&TC RR CO'), (re.compile(r'W\s*&\s*N\s*W'), 'W&NW RR CO'),
         (re.compile(r'T\s*&\s*P\b'), 'T&P RR CO'), (re.compile(r'G\s*C\s*&\s*S\s*F'), 'GC&SF RR CO'),
         (re.compile(r'\bS\.?\s*P\.?\s*R[YR]'), 'SP RR CO'), (re.compile(r'T\s*T\s*R[YR]|T\s*T\s*RR'), 'TT RR CO'),
         (re.compile(r'\bPSL\b|PUBLIC SCHOOL'), 'PSL'), (re.compile(r'UNIVERSITY|\bUL\b'), 'UL'),
         (re.compile(r'\bCSL\b|COUNTY SCHOOL'), 'CSL')]
_ALQ = r'(?:[NSEW]{1,2}|NE|NW|SE|SW|C|PT|PART)/?[0-9]?'
_TOK = re.compile(r'\b(?:(?P<s>S(?:EC(?:TIONS?)?)?\.?\s*(?P<sa>[NSEW]{1,2}/\d-)?(?P<sn>\d{1,3}[A-Z]?))'
                  r'|(?P<al>(?P<aa>[NSEW]{1,2}/\d(?:\s*OF\s*[NSEW]{1,2}/\d)?)\s*-\s*(?P<an>\d{1,3}))'
                  r'|(?P<b>B(?:LK|LOCK)?\.?\s*(?P<bn>[A-Z]?\d{1,3}[A-Z]?|[A-Z]))'
                  r'|(?P<ab>(?:ABST(?:RACT)?\.?\s*(?:NO\.?\s*)?|A(?:BST)?\.?\s*-\s*)(?P<abn>\d{1,5}))'
                  r'|(?P<l>L(?:OTS?|TS?)?\.?\s*(?P<ln>\d{1,3}[A-Z]?(?:\s*-\s*\d{1,3})?))'
                  r'|(?P<ac>(?P<acn>\d{1,5}(?:\.\d+)?)\s*AC(?:RES|S)?\.?))(?=[\s,;&]|$)')
_LIST = re.compile(r'\s*(?:[,&]|\bAND\b)\s*(\d{1,3})\b(?!\s*-?\s*(?:AC|/))')


_SUBWORD = re.compile(r'\b(ADD|ADDN|ADDITION|TOWN|SUBD?|SUBDIVISION|HEIGHTS|ESTATES|ACRES|PARK|ORIGINAL|HILLS|PLACE)\b')


def legal(desc):
    """(legals, lots, survey_or_subdivision) from one Sterling index description."""
    u = re.sub(r'(?<=[0-9])[lI]|[lI](?=[0-9])', '1', desc or '')
    u = re.sub(r'\$(?=\d)', 'S', u.upper()).replace('HSTC', 'H&TC').replace('H$TC', 'H&TC')
    u = re.sub(r'(?<=[A-Z])1(?=[A-Z])', 'I', u)
    if not u or u.startswith('SEE INSTRUMENT'):
        return [], [], None
    first = _TOK.search(u)
    prefix = u[:first.start()].strip(' ,.') if first else u.strip()
    prefix = re.sub(r'^(?:(?:ALL|PT|PART|PORTION)\s*)?(?:OF\b)?', '', prefix).strip(' ,.')
    prefix = re.sub(r'\b(?:ALL|PT|PART)\s+OF$', '', prefix).strip(' ,.')
    survey = None
    for rx, name in _SURV:
        if rx.search(prefix):
            survey = name
            break
    if not survey:
        for rx, name in _SURV:          # "SECTION 12, BLOCK 22, H&TC RR CO SURVEY"
            if rx.search(u):
                survey = name
                break
    if not survey and re.search(r'\bSURV|\bSUR\b|\bSVY', prefix):
        survey = re.sub(r'\s*\bSURV\w*\.?|\s*\bSVY\.?|\s*\bSUR\b\.?', '', prefix).strip(' .,') or None
    is_sub = bool(re.search(r'\b(ADD|ADDN|ADDITION|TOWN|SUBD?|SUBDIVISION|HEIGHTS|ESTATES|ACRES|PARK|ORIGINAL)\b', prefix)) \
        and not survey
    legals, lots, secs, pend_lots, abst, acres = [], [], [], [], None, None
    pos = first.start() if first else len(u)
    while True:
        m = _TOK.search(u, pos)
        if not m:
            break
        pos = m.end()
        if m.group('s') or m.group('al'):
            if m.group('s'):
                al, n = (m.group('sa') or '').rstrip('-') or None, m.group('sn')
            else:
                al, n = re.sub(r'\s+', '', m.group('aa')), m.group('an')
            secs.append((al, n))
            # "S23, 25, 26" -> 23, 25, 26
            while True:
                lm = _LIST.match(u, pos)
                if not lm:
                    break
                secs.append((None, lm.group(1)))
                pos = lm.end()
        elif m.group('l'):
            ln = m.group('ln').replace(' ', '')
            pend_lots.append(ln)
            while True:          # "LOTS 19 & 20"
                lm = _LIST.match(u, pos)
                if not lm:
                    break
                pend_lots.append(lm.group(1))
                pos = lm.end()
        elif m.group('b'):
            blk = m.group('bn')
            for al, n in secs:
                legals.append(dict(aliquot=al, section=n.lstrip('0') or n, block=blk, township=None, survey=survey,
                                   abstract=None, acres=None))
            for ln in pend_lots:
                lots.append((ln, blk))
            secs, pend_lots = [], []
        elif m.group('ab'):
            abst = m.group('abn')
        elif m.group('ac'):
            try:
                acres = float(m.group('acn'))
            except ValueError:
                pass
    for al, n in secs:
        legals.append(dict(aliquot=al, section=n.lstrip('0') or n, block=None, township=None, survey=survey,
                           abstract=None, acres=None))
    for ln in pend_lots:
        lots.append((ln, None))
    if abst:
        if legals:
            for l in legals:
                l['abstract'] = abst
        else:
            legals.append(dict(aliquot=None, section=None, block=None, township=None, survey=survey, abstract=abst,
                               acres=None))
    if acres and legals:
        legals[0]['acres'] = acres
    if lots and not is_sub and legals:
        lots = []          # "L" inside a survey legal is a survey lot, not a town lot
    sub = prefix if (lots and prefix and _SUBWORD.search(prefix)) else None
    if lots and not sub:
        # "LOTS 19 & 20, BLOCK 38 STERLING ADDITION TO THE TOWN OF": the subdivision follows the block
        tail = re.sub(r'\bTO\s+THE\s+(?:CITY|TOWN)\b.*$|\bIN\s+STERLING\s+CITY.*$|\bSTERLING\s+CITY\b.*$', '', u[pos:])
        tail = tail.strip(' ,.;')
        sub = re.sub(r'\s+OF$', '', tail).strip(' ,.') or None
        if not sub and prefix:
            sub = prefix
    if sub:
        sub = re.sub(r'\s+OF$', '', sub).strip(' ,.')
    return legals, [dict(lot=a, part=None, block=b, subdivision=sub, town='STERLING CITY' if sub else None)
                    for a, b in lots], survey or sub


# ----------------------------------------------------------------- newer index printouts (2020 on)
# "Indexing Report" (2022-2024): Inst. Number | Instrument Type | Grantor/Grantee + name | File Date | Instrument Date
#   | Vol | Page | Return To, one line per party, then a "Property: ..." line.
# "PUBLIC SEARCH INDEX" (2025-2026): INST NO | NAME | GR/GE | DATE | INST DESC | LEGAL DESCRIPTION (wraps) | VOLUME | PAGE.
_DT = re.compile(r'^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$')


def _date4(t):
    m = _DT.match(t.strip('.,;:'))
    if not m:
        return None
    y = m.group(3)
    y = '20' + y if len(y) == 2 else y
    return '%02d/%02d/%s' % (int(m.group(1)), int(m.group(2)), y)


def report_format(tsv_text):
    words = ' '.join(w['t'] for ln in _lines(tsv_text)[:8] for w in ln).upper()
    if 'INDEXING REPORT' in words or ('PARTY' in words and 'RETURN' in words):
        return 'indexing_report'
    if 'PUBLIC SEARCH INDEX' in words or ('GR/GE' in words and 'VOLUME' in words):
        return 'public_search'
    return None


def _anchors(lines, fmt):
    for ln in lines[:12]:
        us = [w['t'].upper().strip('.:') for w in ln]
        if fmt == 'indexing_report' and 'PARTY' in us and ('RETURN' in us or 'VOL' in us):
            a, seen_inst = {}, 0
            for w, u in zip(ln, us):
                if u == 'INST' and 'inst' not in a: a['inst'] = w['x']
                elif u == 'INSTRUMENT':
                    a['type' if seen_inst == 0 else 'idate'] = w['x']; seen_inst += 1
                elif u == 'PARTY': a['party'] = w['x']
                elif u == 'FILE': a['file'] = w['x']
                elif u == 'VOL': a['vol'] = w['x']
                elif u == 'PAGE': a['page'] = w['x']
                elif u == 'RETURN': a['ret'] = w['x']
            a.setdefault('inst', 0)
            return a, ln
        if fmt == 'public_search' and 'NAME' in us and ('GR/GE' in us or 'VOLUME' in us):
            a, seen_inst = {}, 0
            for w, u in zip(ln, us):
                if u == 'INST':
                    a['inst' if seen_inst == 0 else 'type'] = w['x']; seen_inst += 1
                elif u == 'NAME': a['name'] = w['x']
                elif u in ('GR/GE', 'GR/GB'): a['grge'] = w['x']
                elif u == 'DATE': a['date'] = w['x']
                elif u == 'LEGAL': a['legal'] = w['x']
                elif u == 'VOLUME': a['vol'] = w['x']
                elif u == 'PAGE': a['page'] = w['x']
            a.setdefault('inst', 0)
            return a, ln
    return None, None


def _split_cols(ln, a):
    cols = sorted(a.items(), key=lambda kv: kv[1])
    out = {k: [] for k, _ in cols}
    for w in ln:
        k = cols[0][0]
        for name, x in cols:
            if w['x'] >= x - 25:
                k = name
        out[k].append(w['t'])
    return {k: ' '.join(v).strip() for k, v in out.items()}


def parse_report(tsv_text):
    """Rows (same dict shape as parse_page) from the 2020-on index printouts; one row per party."""
    fmt = report_format(tsv_text)
    if not fmt:
        return None, []
    lines = _lines(tsv_text)
    a, head = _anchors(lines, fmt)
    if not a:
        return fmt, []
    out = []
    started = False
    for ln in lines:
        if ln is head:
            started = True
            continue
        if not started or _is_header(ln):
            continue
        c = _split_cols(ln, a)
        inst = re.sub(r'\D', '', c.get('inst', ''))
        first = ln[0]['t']
        if fmt == 'indexing_report':
            txt = ' '.join(w['t'] for w in ln)
            if re.fullmatch(r'\d{4,6}', first) and first == inst:
                m = re.match(r'(Grantor|Grantee|Grant\w*)\s*(.*)$', c.get('party', ''), re.I)
                role = (m.group(1).lower().startswith('grantor') if m else True)
                name = (m.group(2) if m else c.get('party', '')).strip()
                fd = next((_date4(t) for t in c.get('file', '').split() if _date4(t)), None)
                idt = next((_date4(t) for t in c.get('idate', '').split() if _date4(t)), None)
                vol = re.sub(r'\D', '', c.get('vol', '').split()[0]) if c.get('vol') else None
                pg = re.sub(r'\D', '', c.get('page', '').split()[0]) if c.get('page') else None
                out.append(dict(refer=inst, grantor=name if role else '', grantee='' if role else name,
                                vol=vol or None, page=pg or None, type=c.get('type', ''), recorded=fd, inst_date=idt,
                                legal=''))
            elif out and re.search(r'r?operty:', txt, re.I):
                # the property line: words from "Property:" up to the Return To column
                i = next(k for k, w in enumerate(ln) if re.search(r'r?operty:', w['t'], re.I))
                lim = a.get('ret', 10 ** 6) - 20
                legal = ' '.join(w['t'] for w in ln[i + 1:] if w['x'] < lim).strip(' _-—.')
                if re.match(r'SEE\s+INST', legal, re.I):
                    legal = 'SEE INSTRUMENT'
                legal = re.split(r'\s_{2,}|_{2,}', legal)[0].strip(' ,')
                if legal and not out[-1]['legal']:
                    out[-1]['legal'] = legal
        else:
            if re.fullmatch(r'\d{4,6}', first) and first == inst:
                ge = c.get('grge', '').upper()
                name = c.get('name', '')
                dt = next((_date4(t) for t in c.get('date', '').split() if _date4(t)), None)
                vol = re.sub(r'[^0-9]', '', c.get('vol', '').replace('l', '1').replace('O', '0'))
                pg = re.sub(r'[^0-9]', '', c.get('page', '').replace('l', '1').replace('O', '0'))
                is_ge = ge.startswith('GE') or ge.startswith('GB')
                out.append(dict(refer=inst, grantor='' if is_ge else name, grantee=name if is_ge else '',
                                vol=vol or None, page=pg or None, type=c.get('type', ''), recorded=dt, inst_date=None,
                                legal=c.get('legal', '')))
            elif out and c.get('legal') and not c.get('inst'):
                out[-1]['legal'] = (out[-1]['legal'] + ' ' + c['legal']).strip()
    return fmt, out
