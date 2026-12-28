"""Rebuild reading order, paragraphs and scripts from PDF coordinates."""
import re, unicodedata
from collections import Counter

SUB = dict(zip('0123456789+-−=()aeijklmnoprstuvxhβγρφχ', '₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓₕᵦᵧᵨᵩᵪ'))
SUP = dict(zip('0123456789+-−=()abcdefghijklmnoprstuvwxyz', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ'))
SUP.update(zip('ABDEGHIJKLMNOPRTUVWαβγδθφχ*', 'ᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂᵅᵝᵞᵟᶿᵠᵡ⁎'))
ACCENTS = {'¨':'\u0308','˙':'\u0307','ˇ':'\u030c','ˆ':'\u0302','˜':'\u0303','´':'\u0301','`':'\u0300'}
ACCENTS.update({c:c for c in '\u0300\u0301\u0302\u0303\u0304\u0305\u0307\u0308\u030c\u20d7\u20db'})
LIGATURES = str.maketrans({'ﬁ':'fi','ﬂ':'fl','ﬀ':'ff','ﬃ':'ffi','ﬄ':'ffl','ﬅ':'st','ﬆ':'st'})
SCRIPT_CAPS = 'ℬℰℱℋℐℒℳℛ'
LEADERS = re.compile(r'(?:\s?\.){6,}')
PRIVATE = re.compile('[\ue000-\uf8ff\ufffd]')

ABSTRACT = re.compile(r'^(?:a\s*b\s*s\s*t\s*r\s*a\s*c\s*t(?![a-z])|摘\s*要)\s*[:：.]?\s*', re.I)
NUMBERED = re.compile(r'^\d{1,2}(?:\.\d{1,2})*\.?\s+[^\W\d_]')
FIRST = re.compile(r'^(?:1\.?\s+\S|introduction$|引言$)', re.I)
CAPTION = re.compile(r'^(?:fig(?:ure)?s?\.?|table|scheme|图|表)\s*[A-Z]?\d+', re.I)
LISTED = re.compile(r'^(?:[•●▪]|\(\d{1,2}\)|\d{1,2}[.)]|\([ivx]+\))\s')
STOP = re.compile(r'^(?:\d+[.)]?\s+)?(?:references?|bibliography|参考文献|appendix|appendices|附录)(?![a-z])', re.I)
BACK = re.compile(r'^(?:\d+[.)]?\s+)?(?:acknowledg|credit\b|declarations?\b|funding\b|data availability|'
                  r'(?:data and )?code availability|authors?[’\']?s? contributions?|conflicts? of interest|competing interest|'
                  r'supplementary|nomenclature|abbreviations?|list of (?:abbreviations|symbols)|glossary|'
                  r'notations?$|symbols?$|keywords?|contents$|highlights$|ethic|biograph|vitae|'
                  r'致谢|基金|利益冲突|缩略语|符号表)', re.I)


def tidy(text):
    text = text.replace('\u00ad','').replace('\b','').replace('\ufeff','').replace('\u200b','').translate(LIGATURES)
    text = re.sub(r'\s+', ' ', text).strip()
    text = re.sub(r'\[\s+(\d)', r'[\1', text)
    return unicodedata.normalize('NFC', re.sub(r'(\d)\s+\]', r'\1]', text))


def script(text, table):
    text = unicodedata.normalize('NFKC', text).replace(' ','')
    if text in '◦∘°':
        return '°'
    if all(c in table or c in ',.′' for c in text):
        return ''.join(table.get(c,c) for c in text)
    # Unicode lacks some script letters; the brackets mark the extent.
    return table['(']+text+table[')']


def chars_of(lines):
    out = []
    for line in lines:
        for s in line['spans']:
            if s['font'] == 'dummy-space':
                continue
            for c in s['chars']:
                c = dict(c, size=s['size'], font=s['font'])
                if 'STIXMathCalligraphy' in s['font'] and 0xe22d <= ord(c['c']) < 0xe22d+26:
                    letter = chr(ord(c['c'])-0xe22d+65)
                    holes = dict(zip('BEFHILMR', SCRIPT_CAPS))
                    c['c'] = holes.get(letter) or chr(0x1d49c+ord(letter)-65)
                x,y,x1,y1 = c['bbox']
                if c['c'].isalpha() and x1-x < .01:
                    c['bbox'] = (x-.2,y,x1,y1)
                out.append(c)
    return out


def plain(lines):
    return ' '.join(''.join(c['c'] for s in l['spans'] for c in s['chars']) for l in lines).strip()


def render(lines, base):
    """Return [(first x, text)] per visual line, restoring scripts and accents."""
    chars = chars_of(lines)
    gap = .07 if any(s['font']=='dummy-space' for l in lines for s in l['spans']) else .18
    buckets = []
    for c in chars:
        if c['c'].strip() and abs(c['size']-base) < .35 and c['c'] not in ACCENTS and c['c'] not in 'ʹ′◦':
            hit = next((b for b in buckets if abs(c['origin'][1]-b[0]) < 1.3), None)
            if hit: hit[1] += 1
            else: buckets.append([c['origin'][1],1])
    anchors = []
    for y,_ in sorted(buckets, key=lambda b:-b[1]):
        if all(abs(y-a) >= base*.85 for a in anchors):
            anchors.append(y)
    if not anchors:
        return [(lines[0]['bbox'][0], tidy(plain(lines)))]
    rows = {a:[] for a in sorted(anchors)}
    for c in chars:
        rows[min(rows, key=lambda a:abs(a-c['origin'][1]))].append(c)
    out = []
    for baseline,row in rows.items():
        row.sort(key=lambda c:(round(c['bbox'][0],2), round(c['origin'][1],2)))
        middle = lambda c:(c['bbox'][0]+c['bbox'][2])/2
        for q in row:
            if q['c'] not in ACCENTS:
                continue
            near = [a for a in row if a['c'][:1].isalpha() and a['size']>=base*.9 and abs(middle(a)-middle(q))<base]
            if near:
                a = min(near, key=lambda a:abs(middle(a)-middle(q))+.1*abs(a['origin'][1]-q['origin'][1]))
                a['c'] += ACCENTS[q['c']]
                q['c'] = ''
        full = [q['bbox'][0] for q in row if q['size']>=base*.9 and q['c'].strip()]
        units, small = [], {'sub':[], 'sup':[]}
        for c in row:
            shift = c['origin'][1]-baseline
            if c['size'] < base*.9 and c['c'].strip() and abs(shift) > .7:
                small['sub' if shift>0 else 'sup'].append(c)
            else:
                units.append((c['bbox'][0],c['c'],c['bbox'][2]))
        for mode,cs in small.items():
            groups = []
            for c in cs:
                last = groups[-1][-1]['bbox'] if groups else None
                if last and c['bbox'][0]-last[2] < base*.7 and not any(last[0]<x<c['bbox'][0] for x in full):
                    groups[-1].append(c)
                else:
                    groups.append([c])
            for g in groups:
                x0, x1 = g[0]['bbox'][0], g[-1]['bbox'][2]
                under = [c for c in row if c['size']>=base*.9 and c['c'].strip() and min(x1,c['bbox'][2])-max(x0,c['bbox'][0])>.4*min(x1-x0,c['bbox'][2]-c['bbox'][0])]
                if under:
                    end = max(c['bbox'][2] for c in under)
                    for c in row:
                        if c['size']>=base*.9 and c['c'].isalpha() and under[-1]['c'].isalpha() and -1<c['bbox'][0]-end<.6:
                            end = c['bbox'][2]
                    x0 = max(x0, end-.05)
                units.append((x0, script(''.join(c['c'] for c in g), SUB if mode=='sub' else SUP), max(x0,x1)))
        text, right = '', None
        for x,t,x1 in sorted(units, key=lambda u:round(u[0],2)):
            if right is not None and t and text and not text[-1].isspace() and not t[0].isspace() and x-right > base*gap:
                text += ' '
            text += t
            if t: right = x1
        out.append((min((c['bbox'][0] for c in row if c['c'].strip()), default=0), text))
    return out


# Second elements that normally keep their hyphen in compounds.
TAILS = set('based dependent induced assisted driven free depth situ process plane cylinder sectional scale emitting '
            'like rich lean level type shaped resolved term speed quality order state phase stage step layer made called '
            'known critical supercritical fold'.split())


class Hyphens:
    """Decide line-end hyphens from the spelling used elsewhere in the paper."""
    def __init__(self, texts, known=()):
        self.known = known
        body = ' '.join(re.sub(r'\S+-\s*$', ' ', t, flags=re.M) for t in texts).translate(LIGATURES).lower()
        self.words = Counter(re.findall(r'[^\W\d_]+', body))
        self.compounds = Counter(re.findall(r'[^\W\d_]+(?=-([^\W\d_]+))', body))
        self.pairs = Counter(re.findall(r'(?=\b([^\W\d_]+-[^\W\d_]+))', body))
        self.tails = Counter(p.split('-')[1] for p in self.pairs)
        self.unsure = []

    def join(self, a, b):
        if not a or not b:
            return a or b
        soft = a.endswith('\u00ad')
        a, b = a.translate(LIGATURES), b.translate(LIGATURES)
        if soft:
            return a[:-1]+b
        if a.endswith(('–','—','/')) or b.startswith('-'):
            return a+b
        if not a.endswith('-'):
            return a+' '+b
        left, right = re.search(r'([^\W\d_]+)-$', a), re.match(r'[^\W\d_]+', b)
        if not left or not left[1].isalpha() or not right or not right[0][0].islower():
            return a+b
        l, r = left[1].lower(), right[0].lower()
        if r in ('or','and','to'):
            return a+' '+b          # suspended hyphen, as in one- or two-sided
        whole, pair = self.words[l+r] or int(l+r in self.known), self.pairs[l+'-'+r]
        if whole or pair:
            return (a[:-1] if whole >= pair else a)+b
        # Two independent words suggest a compound; otherwise a split word.
        keep = (len(l)>2 and r in TAILS or self.words[l] and (r in TAILS or len(l)>2 and self.tails[r])
                or len(l)>2 and len(r)>2 and self.words[l]>1 and self.words[r]>1 or a[:-1].endswith('-'+left[1]))
        self.unsure.append(left[1]+'-'+right[0])
        return (a if keep else a[:-1])+b


def heading(piece, strict):
    text = piece['text']
    if len(text) > 200 or CAPTION.match(text):
        return False
    exact = r'(?:references?|bibliography|参考文献|appendix(?: [A-Z\d])?|附录 ?[A-Z\d]?|acknowledge?ments?|funding|introduction|引言|致谢)'
    known = STOP.match(text) or BACK.match(text) or FIRST.match(text)
    if piece['styled'] > .85:
        return bool(NUMBERED.match(text) or known or piece['bold'] > .85 and len(text) < 120 and not LISTED.match(text)
                    and text[0].isupper() and not text.endswith(('.',',',';')) and piece['lines'] < 3)
    if strict:
        return bool(re.fullmatch(exact, text, re.I))
    return bool((NUMBERED.match(text) or known) and piece['lines']==1 and len(text)<80 and not text.endswith(('.',',')))


def pieces_of(page, number):
    """Split text blocks where a heading shares a block with other text."""
    out = []
    for block in page.get_text('rawdict')['blocks']:
        if block['type'] != 0:
            continue
        groups = []
        for line in block['lines']:
            cs = [c for s in line['spans'] for c in s['chars'] if c['c'].strip()]
            if not cs or abs(line['dir'][1]) > .1:
                continue
            text = tidy(plain([line]))
            styled = all('bold' in s['font'].lower() or 'ital' in s['font'].lower() for s in line['spans'] if plain([{'spans':[s]}]))
            alone = bool(len(text)<(130 if styled else 80) and (ABSTRACT.fullmatch(text) or
                         (NUMBERED.match(text) or STOP.match(text) or BACK.match(text)) and not text.endswith(('.',',',';'))))
            # A block may span both columns; keep the columns apart.
            apart = groups and len(text)>5 and all(line['bbox'][0]>l['bbox'][2]+25 or line['bbox'][2]<l['bbox'][0]-25 for l in groups[-1][0][-1:])
            if apart:
                groups.append(([line],(alone, styled if alone else None)))
            elif groups and alone and styled and groups[-1][1]==(True,True) and NUMBERED.match(text):
                groups.append(([line],(True,True)))
            elif groups and not alone and styled and groups[-1][1]==(True,True) and len(groups[-1][0])<4:
                groups[-1][0].append(line)
            elif groups and groups[-1][1]==(alone, styled if alone else None):
                groups[-1][0].append(line)
            elif groups and alone and not styled and abs(line['bbox'][1]-groups[-1][0][-1]['bbox'][1])<3:
                groups[-1][0].append(line)
            else:
                groups.append(([line],(alone, styled if alone else None)))
        for lines,_ in groups:
            spans = [s for l in lines for s in l['spans']]
            count = Counter()
            for s in spans:
                count[round(s['size'],1)] += sum(1 for c in s['chars'] if c['c'].strip())
            total = sum(count.values())
            weight = lambda *k: sum(sum(1 for c in s['chars'] if c['c'].strip()) for s in spans if any(x in s['font'].lower() for x in k))/total
            xs = [l['bbox'] for l in lines]
            out.append(dict(page=number, lines=len({round(l['bbox'][1]/3) for l in lines}), raw=lines, text=tidy(plain(lines)),
                            box=(min(b[0] for b in xs),min(b[1] for b in xs),max(b[2] for b in xs),max(b[3] for b in xs)),
                            size=count.most_common(1)[0][0], styled=weight('bold','ital','-bd','-it'), bold=weight('bold','-bd')))
    return out


def frames(page):
    """Vertical rules and full-width horizontal rules drawn on the page."""
    rects = [d['rect'] for d in page.get_drawings()]
    upright = [q for q in rects if q.width<2 and q.height>60]
    boxes = [(a.x0,max(a.y0,b.y0),b.x1,min(a.y1,b.y1)) for a in upright for b in upright if b.x0-a.x0>150 and abs(a.y0-b.y0)<4 and abs(a.y1-b.y1)<4]
    boxes += [tuple(q) for q in rects if q.width>150 and q.height>60]
    return boxes, [q.y0 for q in rects if q.height<3 and q.width>page.rect.width*.8]


def merge_rows(pieces, width, body):
    """Join fragments of one display equation that share a visual row."""
    out = []
    side = lambda p: p['box'][0]>=width*.47
    for p in sorted(pieces, key=lambda p:(side(p),p['box'][1])):
        q = out[-1] if out else None
        if q and side(p)==side(q) and p['box'][2]<=width*.96:
            a, b = q['box'], p['box']
            shared = min(a[3],b[3])-max(a[1],b[1])
            tiny = p['size']>=body-.45 or len(p['text'])<=12
            if (shared > .4*min(a[3]-a[1],b[3]-b[1]) and tiny and max(q['lines'],p['lines'])<=5
                    and (b[0]>=a[2]-6 or b[2]<=a[0]+6 or len(p['text'])<=12 or len(q['text'])<=12)
                    and not (q['styled']>.85 and NUMBERED.match(q['text']))):
                q['raw'] = q['raw']+p['raw']
                q['text'] += ' '+p['text']
                q['box'] = (min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3]))
                q['size'] = max(q['size'],p['size'])
                q['lines'] = max(q['lines'],p['lines'])
                q['math'] = True
                continue
        out.append(dict(p))
    return out


def reading_order(pieces, width):
    mid = width/2
    wide = lambda p: p['box'][0] < mid-width*.08 and p['box'][2] > mid+width*.08
    band, out = [], []
    def flush():
        out.extend(sorted(band, key=lambda p:(p['box'][0] >= mid-width*.03, p['box'][1])))
        band.clear()
    for p in sorted(pieces, key=lambda p:p['box'][1]):
        if wide(p):
            flush()
            out.append(p)
        else:
            band.append(p)
    flush()
    return out


def rebuild(doc, known=()):
    """Return (clean text, review notes) for a text-layer article."""
    notes = []
    sizes, every = Counter(), Counter()
    for page in doc:
        for b in page.get_text('dict')['blocks']:
            for l in b.get('lines',[]):
                # Tables and labels consist of short lines; long prose lines decide.
                prose = len(''.join(x['text'] for x in l['spans'])) > 35
                for s in l['spans']:
                    every[round(s['size'],1)] += len(s['text'].strip())
                    if prose:
                        sizes[round(s['size'],1)] += len(s['text'].strip())
    sizes = sizes or every
    if not sizes:
        raise ValueError('无可用文字层')
    pages = [pieces_of(p, n) for n,p in enumerate(doc,1)]
    # Body size: the size used by numbered headings and most prose.
    heads = Counter(p['size'] for ps in pages for p in ps if p['styled']>.85 and NUMBERED.match(p['text']) and len(p['text'])<200)
    top = sizes.most_common(1)[0][1]
    body = next((s for s,_ in heads.most_common(3) if sizes[s] > top*.2), sizes.most_common(1)[0][0])
    strict = bool(heads)
    near = lambda p: abs(p['size']-body) < .45

    edges = Counter()
    key = lambda p: re.sub(r'\d+','#',p['text'])
    height = doc[0].rect.height
    edge = lambda p: p['box'][3] < height*.075 or p['box'][1] > height*.925
    for ps in pages:
        edges.update({key(p) for p in ps if edge(p)})
    need = max(2, min(3, len(doc)))
    pages = [[p for p in ps if not (edge(p) and (edges[key(p)]>=need or not near(p) or p['text'].isdecimal()))] for ps in pages]

    # The abstract ends where the first body heading starts.
    label = next((p for ps in pages[:3] for p in ps if ABSTRACT.match(p['text'])), None)
    start = None
    for ps in pages[:6]:
        for p in reading_order(ps, doc[0].rect.width):
            if near(p) and FIRST.match(p['text']) and heading(p, strict) and (not label or (p['page'],p['box'][1]) > (label['page'],label['box'][1])):
                start = p
                break
        if start: break
    abstract = []
    drawn = [frames(p) for p in doc]
    if label:
        rules = [y for y in drawn[label['page']-1][1] if y > label['box'][3]+30]
        floor = min(rules, default=height)
        final = label['page'] if rules or not start else start['page']
        for ps in pages[label['page']-1:final]:
            for p in ps:
                same = p['page']==label['page']
                if LEADERS.search(p['text']) or same and p['box'][1] > floor:
                    continue
                if same and (p['box'][1] < label['box'][1]-2 or p['box'][0] < label['box'][0]-8):
                    continue
                if start and p['page']==start['page'] and p['box'][1] >= start['box'][1]-2:
                    continue
                if p is not label and (BACK.match(p['text']) or CAPTION.match(p['text'])):
                    continue
                abstract.append(p)
        if abstract:
            main = Counter()
            for p in abstract:
                if p is not label: main[p['size']] += len(p['text'])
            if main:
                size = main.most_common(1)[0][0]
                abstract = [p for p in abstract if p is label or abs(p['size']-size)<.3 and (p['page']==label['page'] or p['text'][:1].strip())]
    else:
        notes.append([1,1,'未定位摘要，保留前置信息待核'])
    if not start:
        notes.append([label['page'] if label else 1,None,'未定位首个正文标题，请核对正文起点'])

    hyphens = Hyphens([p.get_text() for p in doc], known)
    lines = []
    def add(text, blank=False):
        if blank and lines:
            lines.append('')
        lines.append(text)
        return len(lines)
    if label:
        add('Abstract')
        text = ''
        for p in abstract:
            for _,t in render(p['raw'], p['size']):
                t = t.strip()
                if p is label and not text:
                    t = ABSTRACT.sub('', t, count=1)
                text = hyphens.join(text, t)
        if tidy(text): add(tidy(text))

    lefts = {}
    width = doc[0].rect.width
    for side in (0,1):
        xs = Counter(round(l['bbox'][0]) for ps in pages for p in ps if near(p) and p['lines']>2 for l in p['raw'] if (l['bbox'][0]>=width*.47)==bool(side))
        lefts[side] = xs.most_common(1)[0][0] if xs else 0

    begun, skipping, done = start is None, None, False
    previous = None          # kind of the last item written
    in_abstract = {id(p) for p in abstract}
    for ps in pages:
        if done: break
        kept, spare = [], []
        boxes = [f for f in drawn[ps[0]['page']-1][0] if any(f[0]<=p['box'][0] and f[1]-2<=p['box'][1]<=f[3] and p['box'][2]<=f[2]+3 and p['lines']<2
                 and re.match(r'nomenclature|abbreviations|list of|glossary|notation|symbols', p['text'], re.I) for p in ps)] if ps else []
        for f in boxes:
            notes.append([ps[0]['page'],None,'已删除术语或缩略语表，请核对'])
        for p in ps:
            if id(p) in in_abstract or LEADERS.search(p['text']):
                continue
            if any(f[0]-1<=p['box'][0] and p['box'][2]<=f[2]+3 and f[1]-2<=p['box'][1] and p['box'][3]<=f[3]+3 for f in boxes):
                continue
            if near(p) and not (CAPTION.match(p['text']) and p['bold']>0 and p['raw'][0]['spans'][0]['font'].lower().find('bold')>=0):
                kept.append(p)
                continue
            letters = sum(c.isalpha() for c in p['text'])
            note = p['page']>1 and p['size']<body and re.match(r'^(?:\d{1,2}|[*†‡])\s*[A-Z]',p['text']) and p['box'][1]>height*.6 and letters>25 and p['raw'][0]['spans'][0]['size']<p['size']-.5
            if note:
                p['footnote'] = True
                kept.append(p)
            elif len(p['text'])<=12 and p['size']<body and p['box'][1]>height*.06 and p['box'][3]<height*.94:
                spare.append(p)
        # Limits of sums and integrals sit in their own small fragments.
        for p in spare:
            if any(abs(p['box'][1]-q['box'][1])<14 and q['box'][0]-20<p['box'][0]<q['box'][2]+20 and q['lines']<=5 and len(q['text'])<160
                   and re.search(r'[=∑∫∏√]', q['text']) for q in kept):
                kept.append(p)
        kept = [p for p in merge_rows(kept, width, body) if near(p) or p.get('footnote')]
        for p in reading_order(kept, width):
            if start and p['page']==start['page'] and p['text']==start['text']:
                begun = True
            if not begun:
                continue
            if heading(p, strict):
                text = ''
                for _,t in render(p['raw'], p['size']):
                    text = hyphens.join(text, t.strip())
                text = tidy(text)
                if STOP.match(text):
                    notes.append([p['page'],None,'自此截去参考文献或附录，请核对',text])
                    done = True
                    break
                if BACK.match(text):
                    notes.append([p['page'],None,'已删除非正文部分，请核对',text])
                    skipping = text
                    continue
                if skipping and not NUMBERED.match(text):
                    notes.append([p['page'],None,'已删除非正文部分，请核对',text])
                    continue
                skipping = None
                if previous=='heading' and not NUMBERED.match(text) and p['styled']>.85:
                    lines[-1] = hyphens.join(lines[-1], text)
                else:
                    add(text, True)
                previous = 'heading'
                continue
            if skipping:
                continue
            if re.match(r'^(?:funding|declaration of|data availability|acknowledge?ments?)\b[^.]{0,40}[:.]', p['text'], re.I) and p['bold']>0:
                notes.append([p['page'],None,'已删除非正文部分，请核对',p['text'][:80]])
                skipping = p['text'][:20]
                continue
            if p.get('footnote'):
                text = ''
                for _,t in render(p['raw'], p['size']):
                    text = hyphens.join(text, t.strip())
                notes.append([p['page'],add(tidy(text)),'独立脚注，待确认，保留',tidy(text)[:120]])
                previous = 'note'
                continue
            left = lefts[int(p['box'][0]>=width*.47)]
            rows = [(x-left, t.strip()) for x,t in render(p['raw'], body) if t.strip()]
            math = sum(1 for c in chars_of(p['raw']) if 'math' in c['font'].lower() or c['c'] in '=∑∫∂√')
            total = sum(1 for c in p['text'] if c.strip()) or 1
            numbered = re.search(r'\((?:\d{1,3}[a-z]?)\)\s*$', p['text'])
            if numbered and p['lines']<=6 and ('=' in p['text'] or math/total>.4) and len(p['text'])<350:
                lines.append(tidy(' '.join(t for _,t in rows)))
                notes.append([p['page'],len(lines),'编号公式，请核对结构与上下标',lines[-1][:120]])
                if PRIVATE.search(lines[-1]):
                    notes.append([p['page'],len(lines),'含无法识别的字符，请对照原页'])
                previous = 'equation'
                continue
            if previous=='heading' and lines[-1].endswith('-') and rows and rows[0][1][:1].islower():
                # A run-in list title that breaks mid-word is not a heading.
                if len(lines)>1 and not lines[-2]:
                    del lines[-2]
                previous = 'body'
            last = None
            for i,(indent,text) in enumerate(rows):
                ended = not lines or re.search(r'[.!?:;][”’")\]]*(?:[⁰¹²³⁴⁵⁶⁷⁸⁹]*)$', lines[-1])
                capital = re.match(r'[A-Z“"‘(\[]', text)
                if previous != 'body':
                    new = True
                elif LISTED.match(text) and (ended or i==0):
                    new = True
                elif 4 < indent < 20 and (last is None or last < 3):
                    new = bool(ended and (capital or i))
                else:
                    new = i==0 and bool(ended and capital and last is None and re.search(r'[.!?]\W*$', lines[-1]))
                if new:
                    lines.append(tidy(text)+('\u00ad' if text.endswith('\u00ad') else ''))
                else:
                    soft = lines[-1].endswith('\u00ad')
                    lines[-1] = hyphens.join(lines[-1], text)
                    if not lines[-1].endswith('\u00ad'): lines[-1] = tidy(lines[-1])
                previous, last = 'body', indent
                if PRIVATE.search(text):
                    notes.append([p['page'],len(lines),'含无法识别的字符，请对照原页'])
            if p.get('math'):
                notes.append([p['page'],len(lines),'公式或分式，请核对结构与上下标',lines[-1][-120:]])
    if hyphens.unsure:
        notes.append([None,None,'断词依据不足，请核对连字符','; '.join(dict.fromkeys(hyphens.unsure))])
    text = '\n'.join(tidy(l) if l else '' for l in lines)
    return re.sub(r'\n{3,}','\n\n',text).strip()+'\n', notes
