"""Rebuild reading order, paragraphs and scripts from PDF coordinates."""
import re, unicodedata
from collections import Counter
import drawn, styles

SUB = dict(zip('0123456789+-−=()aeijklmnoprstuvxhβγρφχ', '₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓₕᵦᵧᵨᵩᵪ'))
SUP = dict(zip('0123456789+-−=()abcdefghijklmnoprstuvwxyz', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ'))
SUP.update(zip('ABDEGHIJKLMNOPRTUVWαβγδθφχ*', 'ᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂᵅᵝᵞᵟᶿᵠᵡ⁎'))
ACCENTS = {'¨':'\u0308','˙':'\u0307','ˇ':'\u030c','ˆ':'\u0302','˜':'\u0303','´':'\u0301','`':'\u0300'}
ACCENTS.update({c:c for c in '\u0300\u0301\u0302\u0303\u0304\u0305\u0307\u0308\u030c\u20d7\u20db'})
LIGATURES = str.maketrans({'ﬁ':'fi','ﬂ':'fl','ﬀ':'ff','ﬃ':'ffi','ﬄ':'ffl','ﬅ':'st','ﬆ':'st'})
SCRIPT_CAPS = 'ℬℰℱℋℐℒℳℛ'
DOUBLE = dict(zip('CHNPQRZ','ℂℍℕℙℚℝℤ'))
STYLED = re.compile(r'(MSBM|Blackboard)|EnglishScript|RSFS|EUSM|CM_Maths_Symbols|CMSY', re.I)
LEADERS = re.compile(r'(?:\s?\.){6,}')
PRIVATE = re.compile('[\ue000-\uf8ff\ufffd]')

ABSTRACT = re.compile(r'^(?:a\s*b\s*s\s*t\s*r\s*a\s*c\s*t(?![a-z])|摘\s*要)\s*[:：.]?\s*', re.I)
NUMBERED = re.compile(r'^\d{1,2}(?:\.\d{1,2})*\.?\s+[^\W\d_]')
FIRST = re.compile(r'^(?:1\.?\s+\S|introduction$|引言$)', re.I)
CAPTION = re.compile(r'^(?:fig(?:ure)?s?\.?|table|scheme|图|表)\s*[A-Z]?\d+', re.I)
DESCRIBES = re.compile(r'^(?:fig(?:ure)?s?\.?|table|scheme)\s*[A-Z]?\d+\s?[a-z]?(?:[–-][a-z\d]+)?,? (?:also |further |clearly )?(?:shows?|illustrates?|presents?|depicts?|displays?|summari[sz]es?|demonstrates?|compares?|provides?|gives?|lists?|reports?|describes?|reveals?|plots?|and) ', re.I)
LISTED = re.compile(r'^(?:[•●▪]|\(\d{1,2}\)|\d{1,2}[.)]|\([ivx]+\))\s')
DASHED = re.compile(r'^(?:[-–]|[ivx]{1,4}\.)\s+[A-Z]')
ABBREVIATED = re.compile(r'\b(?:Figs?|Eqs?|Refs?|Tabs?|Nos?|Secs?|vs|et al|e\.g|i\.e|cf|ca|approx|Dr|Prof)\.$')
STOP = re.compile(r'^(?:\d+[.)]?\s+)?(?:(?:notes and )?references?|bibliography|参考文献|appendix|appendices|附录)(?![a-z])', re.I)
BACK = re.compile(r'^(?:\d+[.)]?\s+)?(?:acknowledg|credit\b|declarations?\b|funding\b|data availability|'
                  r'(?:data and )?code availability|authors?[’\']?s? contributions?|conflicts? of interest|competing interest|'
                  r'supplementary|supporting information|associated content|author information|additional information|disclosure|'
                  r'electronic supplementary|statements? and declarations|institutional review|informed consent|consent (?:to|for)|'
                  r'open access|publisher[’\']s note|use of (?:ai|artificial)|orcid|patents$|footnotes?$|article information|impact statement|article history|nomenclature|abbreviations?|list of (?:abbreviations|symbols)|glossary|'
                  r'notations?$|symbols?$|keywords?|contents$|highlights$|ethic|biograph|vitae|'
                  r'致谢|基金|利益冲突|缩略语|符号表)', re.I)


def tidy(text):
    text = text.replace('\u00ad','').replace('\b','').replace('\ufeff','').replace('\u200b','').translate(LIGATURES)
    text = re.sub(r'\s+', ' ', text).strip()
    text = re.sub(r'^■\s*(?=[A-Z])', '', text)
    text = re.sub(r'\[\s+(\d)', r'[\1', text)
    text = re.sub(r'(?<=[a-z]{3}) -(?=[a-z]{3})', '-', text)
    return unicodedata.normalize('NFC', re.sub(r'(\d)\s+\]', r'\1]', text))


def script(text, table):
    text = unicodedata.normalize('NFKC', text).replace(' ','')
    if text in '◦∘°':
        return '°'
    text = text.replace('◦','°').replace('∘','°')
    if all(c in table or c in ',.′\u0305' for c in text):
        return ''.join(table.get(c,c) for c in text)
    # Unicode lacks some script letters; the brackets mark the extent.
    return table['(']+text+table[')']


def chars_of(lines):
    out = []
    for line in lines:
        for s in line['spans']:
            if s['font'] == 'dummy-space':
                continue
            last = None
            for c in s['chars']:
                c = dict(c, size=s['size'], font=s['font'])
                # The parts of a ligature can overlap the next letter; keep their order.
                x,y,x1,y1 = c['bbox']
                if last and c['c'].isalpha() and last['c'].isalpha() and abs(c['origin'][1]-last['origin'][1])<.1:
                    x0 = last['bbox'][0]
                    if x1-x<.01:
                        x = x0+.02
                    elif x0-.4*s['size']<x<=x0+.02 and x1>=last['bbox'][2]:
                        x = x0+.02
                    c['bbox'] = (x,y,max(x1,x+.02),y1)
                last = c
                if 'STIXMathCalligraphy' in s['font'] and len(c['c'])==1 and 0xe22d <= ord(c['c']) < 0xe22d+26:
                    letter = chr(ord(c['c'])-0xe22d+65)
                    holes = dict(zip('BEFHILMR', SCRIPT_CAPS))
                    c['c'] = holes.get(letter) or chr(0x1d49c+ord(letter)-65)
                elif len(c['c'])==1 and 'A'<=c['c']<='Z' and STYLED.search(s['font']):
                    double = STYLED.search(s['font'])[1]
                    n = ord(c['c'])-65
                    c['c'] = (DOUBLE.get(c['c']) or chr(0x1d538+n)) if double else dict(zip('BEFHILMR',SCRIPT_CAPS)).get(c['c']) or chr(0x1d49c+n)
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
    # A subheading in slightly larger type can share the block; give it its own row.
    larger = Counter(round(c['origin'][1],1) for c in chars if c['c'].isalpha() and base+.35<=c['size']<base*1.4)
    buckets += [[y,n] for y,n in larger.items() if n>7]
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
            if q['c']=='˜' and any(a['c'].isdigit() and -.5<a['bbox'][0]-q['bbox'][2]<1.5 for a in row):
                q['c'] = '~'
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
    def __init__(self, texts, known=(), decided=None):
        self.known = known
        self.decided = decided or {}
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
            return a.rstrip()+b
        if not a.endswith('-'):
            return a+' '+b
        left, right = re.search(r'([^\W\d_]+)-$', a), re.match(r'[^\W\d_]+', b)
        if not left or not left[1].isalpha() or not right or not right[0][0].islower():
            return a+b
        l, r = left[1].lower(), right[0].lower()
        choice = self.decided.get(left[1]+'-'+right[0])
        if choice:
            return a[:left.start()]+choice+b[right.end():]
        if r in ('or','and','to'):
            return a+' '+b          # suspended hyphen, as in one- or two-sided
        whole, pair = self.words[l+r] or int(l+r in self.known), self.pairs[l+'-'+r]
        if whole or pair:
            if whole and pair:
                self.unsure.append(left[1]+'-'+right[0])    # the paper uses both forms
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
    if piece.get('title'):
        return bool(re.search(r'[^\W\d_]{3}', text))
    exact = r'(?:references?|bibliography|参考文献|appendices|appendix(?: [A-Z\d])?|附录 ?[A-Z\d]?|acknowledge?ments?|funding|introduction|引言|致谢)'
    known = STOP.match(text) or BACK.match(text) or FIRST.match(text)
    if piece['styled'] > .85:
        return bool(NUMBERED.match(text) or known or piece['bold'] > .85 and len(text) < 120 and not LISTED.match(text)
                    and text[0].isupper() and not text.endswith(('.',',',';')) and piece['lines'] < 3)
    if strict:
        return bool(re.fullmatch(exact, text, re.I))
    return bool((NUMBERED.match(text) or known) and piece['lines']==1 and len(text)<80 and not text.endswith(('.',',')))


def pieces_of(page, number, titles=(), numbered=True, joined={}):
    """Split text blocks where a heading shares a block with other text."""
    out = []
    blocks = page.get_text('rawdict')['blocks']
    styles.decode(blocks, joined)
    styles.mask(blocks)
    drawn.restore(page, blocks, render)
    for block in blocks:
        if block['type'] != 0:
            continue
        groups = []
        # An equation row glued to the end of a paragraph block starts a new piece.
        rows = []
        for line in block['lines']:
            y = (line['bbox'][1]+line['bbox'][3])/2
            if rows and abs(y-rows[-1][0])<8:
                rows[-1][1].append(line)
            else:
                rows.append((y,[line]))
        cut = None
        for _,row in reversed(rows[1:]):
            text = plain(row)
            big = any('Extension' in x['font'] or re.search('[∫∑√{⎧]', plain([{'spans':[x]}])) for l in row for x in l['spans'])
            if ('=' in text and big or re.search('[⎧⎨⎩⎪]', text)) and len(text)<90 and not re.search(r'[A-Za-z]{4,}', text):
                cut = row[0]
            else:
                break
        parting = False
        shown = [l for l in block['lines'] if plain([l])]
        for line in block['lines']:
            parting = parting or line is cut
            cs = [c for s in line['spans'] for c in s['chars'] if c['c'].strip()]
            if not cs or abs(line['dir'][1]) > .1:
                continue
            text = tidy(plain([line]))
            styled = all('bold' in s['font'].lower() or 'ital' in s['font'].lower() for s in line['spans'] if plain([{'spans':[s]}]))
            alone = bool(len(text)<(130 if styled else 80) and (ABSTRACT.fullmatch(text) or
                         (NUMBERED.match(text) or STOP.match(text) or BACK.match(text)) and not text.endswith(('.',',',';'))))
            style = styles.style_of(line)
            title = style if style in titles and re.search(r'[^\W\d_]{3}|^\d{1,2}(?:\.\d{1,2})*\.?$', text) and '=' not in text else None
            slanted = all(styles.emphatic(s['font']) for s in line['spans'] if plain([{'spans':[s]}]))
            if title and re.fullmatch(r'[\d.]+', text):
                # A number opens a heading only when the words beside it do.
                beside = [l for l in shown if l is not line and abs(l['bbox'][3]-line['bbox'][3])<3]
                if beside and all(styles.style_of(l) not in titles for l in beside):
                    title, alone = None, False
            if not title and titles and not numbered and slanted and 3<len(text)<100 and text[0].isupper() and text[-1] not in '.,;:':
                # An unnumbered subheading: a whole line in italics or bold, then a new sentence.
                n = next(i for i,l in enumerate(shown) if l is line)
                before, after = shown[n-1] if n else None, shown[n+1] if n+1<len(shown) else None
                if (after and tidy(plain([after]))[:1].isupper() and styles.style_of(after)!=style and after['bbox'][1]>line['bbox'][1]+4
                        and (not before or tidy(plain([before]))[-1:] in '.!?:' and before['bbox'][1]<line['bbox'][1]-4)):
                    title = style
            alone = alone or bool(title)
            mark = (alone, styled if alone else None, title)
            # A block may span both columns; keep the columns apart.
            apart = groups and len(text)>5 and all(line['bbox'][0]>l['bbox'][2]+25 or line['bbox'][2]<l['bbox'][0]-25 for l in groups[-1][0][-1:])
            parting = parting and not title
            if groups and re.match(r'key ?words?\s*:', text, re.I):
                parting = True
                groups.append(([line],('row',None,None)))
            elif line is cut:
                groups.append(([line],('row',None,None)))
            elif parting:
                groups[-1][0].append(line)
            elif apart:
                groups.append(([line],mark))
            elif groups and alone and (styled or title) and groups[-1][1]==mark and NUMBERED.match(text):
                groups.append(([line],mark))
            elif groups and not alone and styled and groups[-1][1][:2]==(True,True) and len(groups[-1][0])<4:
                groups[-1][0].append(line)
            elif groups and groups[-1][1]==mark:
                groups[-1][0].append(line)
            elif groups and alone and not styled and abs(line['bbox'][1]-groups[-1][0][-1]['bbox'][1])<3:
                groups[-1][0].append(line)
            else:
                groups.append(([line],mark))
        for lines,mark in groups:
            spans = [s for l in lines for s in l['spans']]
            count = Counter()
            for s in spans:
                count[round(s['size'],1)] += sum(1 for c in s['chars'] if c['c'].strip())
            total = sum(count.values())
            weight = lambda *k: sum(sum(1 for c in s['chars'] if c['c'].strip()) for s in spans if any(x in s['font'].lower() for x in k))/total
            xs = [l['bbox'] for l in lines]
            out.append(dict(ids=[f'{number}:{len(out)}'], page=number, lines=len({round(l['bbox'][1]/3) for l in lines}), raw=lines, text=tidy(plain(lines)),
                            box=(min(b[0] for b in xs),min(b[1] for b in xs),max(b[2] for b in xs),max(b[3] for b in xs)),
                            size=count.most_common(1)[0][0], styled=weight('bold','ital','-bd','-it'), bold=weight('bold','-bd'), title=mark[2]))
    # The number and the words of a heading may be separate blocks on one row.
    joined = []
    for p in out:
        q = joined[-1] if joined else None
        if q and p['title'] and p['title']==q['title'] and abs(p['box'][3]-q['box'][3])<3 and -2<p['box'][0]-q['box'][2]<30:
            q['raw'] = q['raw']+p['raw']
            q['text'] = tidy(q['text']+' '+p['text'])
            q['ids'] = q['ids']+p['ids']
            q['box'] = (q['box'][0],min(q['box'][1],p['box'][1]),p['box'][2],max(q['box'][3],p['box'][3]))
        else:
            joined.append(p)
    return joined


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
                q['ids'] = q['ids']+p['ids']
                q['text'] = q['text']+' '+p['text'] if b[0]>=a[0] else p['text']+' '+q['text']
                q['box'] = (min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3]))
                q['size'] = max(q['size'],p['size'])
                q['lines'] = max(q['lines'],p['lines'])
                q['math'] = True
                continue
        out.append(dict(p))
    return out


def reading_order(pieces, width):
    mid = width/2
    def sides(p):
        # One stray line must not make a column look as wide as the page.
        if p['lines']<6:
            return p['box'][0], p['box'][2]
        x0, x1 = sorted(l['bbox'][0] for l in p['raw']), sorted(l['bbox'][2] for l in p['raw'])
        return x0[len(x0)//4], x1[len(x1)*3//4]
    wide = lambda p: sides(p)[0] < mid-width*.08 and sides(p)[1] > mid+width*.08
    band, out = [], []
    def flush():
        out.extend(sorted(band, key=lambda p:(sides(p)[0] >= mid-width*.03, p['box'][1])))
        band.clear()
    for p in sorted(pieces, key=lambda p:p['box'][1]):
        if wide(p):
            flush()
            out.append(p)
        else:
            band.append(p)
    flush()
    return out


# A script character with no base letter in front of it is usually misplaced.
ORPHAN = re.compile(r'(?:^|(?<=[\s=+−/·×<>]))(?![⁰¹²³⁴⁵⁶⁷⁸⁹]+[A-Z])[⁰¹²³⁴-⁾₀-₎ₐ-ₜᵢ-ᵪᵃ-ᶿᴬ-ᵂ]'
                    r'|(?:^|\s)[\u0300-\u036f]|[()\[\]] ?₍∞|[⎡⎢⎣⎤⎥⎦⎧⎨⎩⎛⎝⎞⎠]')

# Large signs inside running text have usually slipped in from an equation.
STRAY = re.compile(r'[∫∑∏√⎪⏞⏟⎴⎵]|\u0305\u0305')


def display(p):
    """Tell a set-off equation from running text."""
    chars = [c for c in chars_of(p['raw']) if c['c'].strip()]
    math = sum('math' in c['font'].lower() or c['c'] in '=∑∫∂√' for c in chars)/(len(chars) or 1)
    words = len(re.findall(r'[A-Za-z]{4,}', p['text']))
    numbered = re.search(r'\(\d{1,3}[a-z]?\)\s*$', p['text'])
    if re.search('[⎧⎨⎩⎪]', p['text']) and words<8:
        return True         # one side of an equation given by cases
    return bool(p['lines']<=8 and len(p['text'])<350 and words<8 and
                (numbered and ('=' in p['text'] or math>.4) or p.get('math') or math>.4 or '=' in p['text'] and words<3))


def group_equations(flow, width, strict):
    """Review all fragments of one display equation, or matrix, together."""
    side = lambda p: p['box'][0]>=width*.47
    closed = lambda p: bool(re.search(r'\(\d{1,3}[a-z]?\)\s*$', p['text']))
    small = lambda p: p['lines']<=8 and len(p['text'])<350 and not p.get('footnote') and not heading(p, strict)
    groups = []
    for p in flow:
        p['shown'] = small(p) and (display(p) or bool(re.fullmatch(r'\(\d{1,3}[a-z]?\)', p['text'])))
        if not p['shown']:
            continue
        for g in groups:
            if g['side']!=side(p):
                continue
            overlap = min(g['y1'],p['box'][3])-max(g['y0'],p['box'][1])
            number = re.fullmatch(r'\(\d{1,3}[a-z]?\)', p['text']) and not g['closed'] and -20<overlap
            runs_on = not g['closed'] and -20<overlap and re.match(r'\s*[−+=×·]', p['text']) and p['box'][1]>g['y0']
            if overlap>2 or number or runs_on or -9<overlap and p['box'][1]>g['y0'] and not g['closed'] and abs(p['box'][0]-g['x0'])<width*.4:
                break
        else:
            g = dict(side=side(p),y0=p['box'][1],y1=p['box'][3],x0=p['box'][0],closed=False,members=[])
            groups.append(g)
        g['members'].append(p)
        g['y0'], g['y1'] = min(g['y0'],p['box'][1]), max(g['y1'],p['box'][3])
        g['closed'] = g['closed'] or closed(p)
    # Short leftovers on the same rows belong to the equation as well.
    for p in flow:
        if p['shown'] or not small(p) or len(p['text'])>60:
            continue
        for g in groups:
            if g['side']==side(p) and min(g['y1'],p['box'][3])-max(g['y0'],p['box'][1])>.5*(p['box'][3]-p['box'][1]):
                p['shown'] = True
                g['members'].append(p)
                break
    for g in groups:
        first = min(g['members'], key=lambda p:next(n for n,q in enumerate(flow) if q is p))
        for p in g['members']:
            p['task'] = first['ids'][0]


def rebuild(doc, known=(), config=None):
    """Return (clean text, review notes, layout record) for a text-layer article.

    config holds decisions made while comparing the output with the pages:
    pieces to keep or drop, reading order, equations and hyphens.
    """
    config = config or {}
    decisions = config.get('pages',{}).values()
    keep = {i for d in decisions for i in d.get('keep',[])}
    drop = {i for d in decisions for i in d.get('drop',[])}
    drop |= {i for i,v in config.get('footnotes',{}).items() if v=='delete'}
    items = config.get('items',{})
    tasks, used, notes = {}, [], []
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
    titles, numbered = styles.learn(doc, sizes.most_common(1)[0][0])
    joined = styles.ligatures([p.get_text() for p in doc])
    pages = [pieces_of(p, n, titles, numbered, joined) for n,p in enumerate(doc,1)]
    every_piece = [p for ps in pages for p in ps]
    known_ids = {i for p in every_piece for i in p['ids']}
    for i in sorted((keep|drop)-known_ids):
        notes.append([None,None,'核对配置中的版面块不存在',i])
    pages = [[p for p in ps if p['ids'][0] not in drop] for ps in pages]
    # Body size: the size used by numbered headings and most prose.
    heads = Counter(p['size'] for ps in pages for p in ps if p['styled']>.85 and NUMBERED.match(p['text']) and len(p['text'])<200)
    top = sizes.most_common(1)[0][1]
    body = next((s for s,_ in heads.most_common(3) if sizes[s] > top*.2), sizes.most_common(1)[0][0])
    strict = bool(heads or titles)
    def near(p):
        if p.get('title') or abs(p['size']-body) < .45:
            return True
        # Scripts can outnumber the full-size letters of an equation.
        cs = [c for c in chars_of(p['raw']) if c['c'].strip()]
        return '=' in p['text'] and p['size']<body and sum(abs(c['size']-body)<.45 for c in cs) > .25*len(cs)

    edges = Counter()
    key = lambda p: re.sub(r'\d+','#',p['text'])
    height = doc[0].rect.height
    edge = lambda p: p['box'][3] < height*.075 or p['box'][1] > height*.925
    for ps in pages:
        edges.update({key(p) for p in ps if edge(p)})
    need = max(2, min(3, len(doc)))
    pages = [[p for p in ps if p['ids'][0] in keep or not (edge(p) and (edges[key(p)]>=need or not near(p) or p['text'].isdecimal()))] for ps in pages]

    # The abstract ends where the first body heading starts.
    label = next((p for ps in pages[:3] for p in ps if ABSTRACT.match(p['text'])), None)
    start = None
    for ps in pages[:6]:
        for p in reading_order(ps, doc[0].rect.width):
            if near(p) and FIRST.match(p['text']) and heading(p, strict) and (not label or (p['page'],p['box'][1]) > (label['page'],label['box'][1])):
                start = p
                break
        if start: break
    # Some publishers print the abstract without its name, or no first heading.
    width = doc[0].rect.width
    prose = lambda p: len(p['text'])>150 and p['lines']>1 and not p.get('title') and not BACK.match(p['text']) and not CAPTION.match(p['text'])
    def runs(ps):
        # A paragraph may arrive as one block per line.
        groups = []
        for p in ps:
            font = lambda p: styles.style_of(p['raw'][0])
            above = next((g for g in groups[-6:] if (q:=g[-1])['page']==p['page'] and font(q)==font(p) and abs(q['box'][0]-p['box'][0])<3
                          and -3<p['box'][1]-q['box'][3]<p['size']), None)
            if above:
                above.append(p)
            else:
                groups.append([p])
        return [g for g in groups if sum(len(p['text'].split()) for p in g)>60 and not any(p.get('title') or BACK.match(p['text']) or CAPTION.match(p['text']) for p in g)]
    opening, unnamed = [p for ps in pages[:3] for p in reading_order(ps, width)], None
    if not label:
        if start:
            # The abstract stands above the first heading, or in a column to its left.
            before = opening[:next((n for n,p in enumerate(opening) if p is start),0)]
            before += [p for p in opening if p['page']==start['page'] and p['box'][2]<=start['box'][0] and not any(p is q for q in before)]
            unnamed = max(runs(before), key=lambda g:sum(len(p['text']) for p in g), default=None)
        elif titles:
            unnamed = next(iter(runs([p for p in opening if near(p) or p['page']==1 and p['size']>body])), None)
    if not start and titles and (label or unnamed):
        after = opening[next((n for n,p in enumerate(opening) if p is (label or unnamed[-1])),0)+1:]
        if label and len(label['text'])<30:
            after = after[next((n for n,p in enumerate(after) if prose(p)),0)+1:]
        start = next((n for n,p in enumerate(after) if near(p) and prose(p)), None)
        if start is not None:
            start = after[start-1] if start and after[start-1].get('title') and not BACK.match(after[start-1]['text']) else after[start]
        if start:
            notes.append([start['page'],None,'论文没有引言标题，正文起点由程序推定，请核对',start['text'][:80]])
    abstract = []
    ruled = [frames(p) for p in doc]
    if label:
        rules = [y for y in ruled[label['page']-1][1] if label['box'][3]+30 < y < height*.85]
        floor = min(rules, default=height)
        final = label['page'] if rules or not start else start['page']
        ends = []
        for ps in pages[label['page']-1:final]:
            for p in ps:
                same = p['page']==label['page']
                if LEADERS.search(p['text']) or same and p['box'][1] > floor:
                    continue
                if same and (p['box'][1] < label['box'][1]-2 or p['box'][0] < label['box'][0]-8):
                    continue
                if start and p['page']==start['page'] and p['box'][1] >= start['box'][1]-12 and p['box'][2]>start['box'][0]:
                    continue
                if p is not label and (BACK.match(p['text']) or CAPTION.match(p['text'])):
                    if abs(p['box'][0]-label['box'][0])<15 and p['box'][1]>label['box'][3]+20:
                        ends.append(p)      # keywords below the abstract
                    continue
                if any(q['page']==p['page'] and p['box'][1]>q['box'][1] and p['box'][0]<q['box'][2] and p['box'][2]>q['box'][0] for q in ends):
                    continue
                abstract.append(p)
        if abstract:
            main = Counter()
            for p in abstract:
                if p is not label: main[p['size']] += len(p['text'])
            if main:
                size = main.most_common(1)[0][0]
                abstract = [p for p in abstract if p is label or abs(p['size']-size)<.3 and (p['page']==label['page'] or p['text'][:1].strip())]
    elif unnamed:
        label, abstract = unnamed[0], unnamed
        notes.append([label['page'],None,'论文没有 Abstract 字样，摘要由程序按版面推定，请核对',label['text'][:80]])
    else:
        notes.append([1,1,'未定位摘要，保留前置信息待核'])
    # An abstract that stops in mid-sentence runs on at the top of the next page.
    if label and abstract and start and start['page']==abstract[-1]['page']+1 and re.search(r'[a-z,–-]$', abstract[-1]['text']):
        size = max(abstract, key=lambda p:len(p['text']))['size']
        for p in reading_order(pages[start['page']-1], width):
            if p is start or p['box'][1]>=start['box'][1] or p.get('title'):
                break
            if abs(p['size']-size)<.3 and not CAPTION.match(p['text']) and not BACK.match(p['text']):
                abstract.append(p)
                if p['text'].endswith('.'):
                    break
    if not start:
        notes.append([label['page'] if label else 1,None,'未定位首个正文标题，请核对正文起点'])

    fonts = Counter()
    for ps in pages:
        for p in ps:
            if near(p) and p['lines']>2:
                fonts[(styles.style_of(p['raw'][0]) or ('',0))[0]] += len(p['text'])
    typical = fonts.most_common(1)[0][0] if fonts else ''
    # Small print after the last section heading is statements, not body text.
    closing = max(((p['page'],p['box'][1]) for ps in pages for p in ps if p.get('title') and heading(p, strict) and not BACK.match(p['text']) and not STOP.match(p['text'])
                   and (NUMBERED.match(p['text']) or styles.MAIN.match(p['text']))), default=(0,0))
    def caption(p):
        first = next((x for l in p['raw'] for x in l['spans'] if plain([{'spans':[x]}])), None)
        if DESCRIBES.match(p['text']):
            return False
        return CAPTION.match(p['text']) and first and (p['bold']>0 and 'bold' in first['font'].lower() or styles.key_of(first)[0]!=typical)

    hyphens = Hyphens([p.get_text().translate(str.maketrans(joined)) for p in doc], known, config.get('hyphens'))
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
            used.append((p['ids'],p['page'],p['box'],'摘要'))
        if tidy(text): add(tidy(text))

    lefts = {}
    for side in (0,1):
        xs = Counter(round(l['bbox'][0]) for ps in pages for p in ps if near(p) and p['lines']>2 for l in p['raw'] if (l['bbox'][0]>=width*.47)==bool(side))
        lefts[side] = xs.most_common(1)[0][0] if xs else 0

    # Facing pages may have different margins.
    margin = {}
    for ps in pages:
        for side in (0,1):
            xs = Counter(round(l['bbox'][0]) for p in ps if near(p) and p['lines']>2 and not p.get('title') for l in p['raw'] if (l['bbox'][0]>=width*.47)==bool(side))
            x, n = xs.most_common(1)[0] if xs else (0,0)
            if n>7 and abs(x-lefts[side])<30:
                margin[ps[0]['page'],side] = x

    begun, skipping, done = start is None, None, False
    previous = None          # kind of the last item written
    carried = None           # paragraph in smaller type at the foot of the last page
    above = None             # the last heading piece
    later = lambda p: any(q.get('title') and re.match(r'(?:online )?(?:materials and )?methods?\b',q['text'],re.I) and (q['page'],q['box'][1])>(p['page'],p['box'][3]) for ps in pages for q in ps)
    in_abstract = {id(p) for p in abstract}
    for ps in pages:
        if done: break
        kept, spare = [], []
        boxes = [f for f in ruled[ps[0]['page']-1][0] if any(f[0]<=p['box'][0] and f[1]-2<=p['box'][1]<=f[3] and p['box'][2]<=f[2]+3 and p['lines']<2
                 and re.match(r'nomenclature|abbreviations|list of|glossary|notation|symbols', p['text'], re.I) for p in ps)] if ps else []
        for f in boxes:
            notes.append([ps[0]['page'],None,'已删除术语或缩略语表，请核对'])
        for f in styles.tables(doc[ps[0]['page']-1], ps, body, [p for p in every_piece if p['page']==ps[0]['page'] and p['text'][:5].lower()=='table']) if ps else []:
            inside = [p for p in ps if near(p) and f[0]<=p['box'][0] and p['box'][2]<=f[2] and f[1]<=p['box'][1] and p['box'][3]<=f[3]]
            if inside:
                boxes.append(f)
                notes.append([ps[0]['page'],None,'已略去表格内容，请核对',' '.join(p['text'] for p in inside)[:120]])
        column = lambda p: (int(p['box'][0]>=width*.47),p['box'][1])
        # Statements may have headings in smaller type; small print below them is no body text.
        fine = min((column(p) for p in ps if p['page']>=closing[0] and p['size']<body and p['lines']==1 and len(p['text'])<60 and p['styled']>.8
                    and (BACK.match(p['text']) or STOP.match(p['text']))), default=(9,0))
        for p in ps:
            if id(p) in in_abstract:
                continue
            if label and titles and p['page']==label['page'] and p['box'][3]<=label['box'][1]+2 and p['ids'][0] not in keep:
                continue            # title, authors and affiliations
            if p['ids'][0] in keep:
                p['forced'] = True
                kept.append(p)
                continue
            if LEADERS.search(p['text']):
                continue
            if any(f[0]-1<=p['box'][0] and p['box'][2]<=f[2]+3 and f[1]-2<=p['box'][1] and p['box'][3]<=f[3]+3 for f in boxes):
                continue
            if near(p) and not caption(p) and not p['text'].startswith('©'):
                kept.append(p)
                continue
            if re.match(r'(?:©|copyright ?©|this is an open.access article)', p['text'], re.I):
                continue
            # A few journals set some body paragraphs one size smaller.
            if (titles and column(p)<fine and body-1.3<p['size']<body and p['lines']>5 and len(p['text'])>38*p['lines'] and p['styled']<.3 and start and start['page']<p['page']<=closing[0]+int(p['text'][:1].islower())
                    and (styles.style_of(p['raw'][0]) or ('',0))[0]==typical and not CAPTION.match(p['text'])
                    and (p['text'][:1].isupper() or p['lines']>9 and p['size']>body-1.05 and p['box'][1]<height*.12)):
                p['small'] = True
                kept.append(p)
                continue
            # A section in smaller type that runs on from the page before.
            if (carried and column(p)<fine and abs(p['size']-carried['size'])<.1 and p['styled']<.3 and len(p['text'])>38*p['lines']-(20 if p['lines']<4 else 0) and not CAPTION.match(p['text'])
                    and p['box'][2]-p['box'][0]>.8*(carried['box'][2]-carried['box'][0]) and height*.06<p['box'][1]<height*.94
                    and (styles.style_of(p['raw'][0]) or ('',0))[0]==(styles.style_of(carried['raw'][0]) or ('',1))[0]):
                p['small'] = True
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
        kept = [p for p in merge_rows(kept, width, body) if near(p) or p.get('footnote') or p.get('forced') or p.get('small')]
        flow = reading_order(kept, width)
        order = config.get('pages',{}).get(str(ps[0]['page']) if ps else '',{}).get('order')
        if order:
            rank = {i:n for n,i in enumerate(order)}
            flow.sort(key=lambda p:min((rank[i] for i in p['ids'] if i in rank), default=len(rank)))
        first = next((n for n,p in enumerate(flow) if start and p['page']==start['page'] and p['text']==start['text']), 0)
        if first and not begun:
            # Text to the right of the first heading and below it is body text.
            beside = [p for p in flow[:first] if p['box'][0]>=flow[first]['box'][2] and p['box'][1]>=flow[first]['box'][1]-3]
            flow = [p for p in flow[:first] if not any(p is q for q in beside)]+flow[first:]+beside
        group_equations(flow, width, strict)
        opened, halted = begun, bool(skipping)
        carried = flow[-1] if flow and flow[-1].get('small') and flow[-1]['page']>=start['page'] else None
        stop_at, masthead = None, False
        for p in flow:
            if start and p['page']==start['page'] and p['text']==start['text']:
                begun = True
            if not begun:
                continue
            if p['page']<3 and re.match(r'key ?words?\b', p['text'], re.I) and not p.get('forced'):
                notes.append([p['page'],None,'已删除关键词，请核对',p['text'][:80]])
                continue
            if skipping and masthead and p['page']==start['page'] and p['box'][1]>=start['box'][1]-3:
                skipping = None         # below the article history and keywords beside the abstract
            masthead = bool(start) and p['page']==start['page'] and p['box'][3]<=start['box'][1]
            here = (p['ids'],p['page'],p['box'])
            if not p.get('forced') and heading(p, strict):
                text = ''
                for _,t in render(p['raw'], p['size']):
                    text = hyphens.join(text, t.strip())
                text = tidy(text)
                if STOP.match(text):
                    notes.append([p['page'],None,'自此截去参考文献或附录，请核对',text])
                    stop_at = stop_at or p
                    if later(p):            # some journals print the methods last
                        skipping = text
                        continue
                    done = True
                    break
                if BACK.match(text):
                    notes.append([p['page'],None,'已删除非正文部分，请核对',text])
                    skipping = text
                    stop_at = stop_at or p
                    continue
                if skipping and not NUMBERED.match(text) and not (p.get('title') and styles.MAIN.match(text)):
                    notes.append([p['page'],None,'已删除非正文部分，请核对',text])
                    continue
                skipping = None
                gap = p['box'][1]-above['box'][3] if above and above['page']==p['page'] else 99
                if previous=='heading' and not NUMBERED.match(text) and (p.get('title')==above.get('title') and gap<p['size']*.8 if p.get('title') else p['styled']>.85):
                    lines[-1] = hyphens.join(lines[-1], text)
                else:
                    add(text, True)
                previous, above = 'heading', p
                used.append((*here,'标题'))
                continue
            if skipping and not p.get('forced'):
                continue
            if p.get('small'):
                notes.append([p['page'],None,'字号较小的段落，按正文保留，请核对',p['text'][:80]])
            if re.match(r'^(?:funding|declaration of|data availability|acknowledge?ments?)\b[^.]{0,40}[:.]', p['text'], re.I) and p['bold']>0:
                notes.append([p['page'],None,'已删除非正文部分，请核对',p['text'][:80]])
                skipping = p['text'][:20]
                continue
            if p.get('footnote'):
                text = ''
                for _,t in render(p['raw'], p['size']):
                    text = hyphens.join(text, t.strip())
                used.append((*here,'脚注'))
                line = add(tidy(text))
                if config.get('footnotes',{}).get(p['ids'][0])!='keep':
                    tasks[p['ids'][0]] = dict(kind='footnote',line=line,page=p['page'],box=p['box'],text=tidy(text),pieces=[p])
                    notes.append([p['page'],line,'独立脚注，待确认，保留',tidy(text)])
                previous = 'note'
                continue
            side = int(p['box'][0]>=width*.47)
            left = margin.get((p['page'],side), lefts[side])
            rows = [(x-left, t.strip()) for x,t in render(p['raw'], body) if t.strip()]
            used.append((*here,'公式' if p['shown'] else '正文'))
            if p['shown']:
                plain_text = tidy(' '.join(t for _,t in rows))
                task = tasks.setdefault(p['task'], dict(kind='formula',page=p['page'],box=p['box'],text='',pieces=[]))
                a, b = task['box'], p['box']
                task['box'] = (min(a[0],b[0]),min(a[1],b[1]),max(a[2],b[2]),max(a[3],b[3]))
                task['text'] = (task['text']+'\n'+plain_text).strip()
                task['pieces'].append(p)
                task['line'] = task.get('line') or len(lines)+1
                answer = items.get(p['task'],{})
                if answer.get('with') in items and items[answer['with']].get('text'):
                    continue        # written out as part of another task
                if answer.get('text'):
                    if p['task']==p['ids'][0]:
                        given = [tidy(t) for t in answer['text'].split('\n') if t.strip()]
                        if answer.get('join') and previous=='body':
                            lines[-1] = tidy(lines[-1]+' '+' '.join(given))
                            previous = 'body'
                        else:
                            lines.extend(given)
                            previous = 'equation'
                    continue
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
            if p['shown'] and (p.get('math') or math/total>.4) and rows:
                text = tidy(' '.join(t for _,t in rows))
                if text:
                    lines.append(text)
                    previous = 'equation'
                    notes.append([p['page'],len(lines),'公式或分式，请核对结构与上下标',text[-120:]])
                continue
            if previous=='heading' and lines[-1].endswith('-') and rows and rows[0][1][:1].islower():
                # A run-in list title that breaks mid-word is not a heading.
                if len(lines)>1 and not lines[-2]:
                    del lines[-2]
                previous = 'body'
            last, first = None, max(len(lines)-1,0)
            for i,(indent,text) in enumerate(rows):
                ended = not lines or not ABBREVIATED.search(lines[-1]) and re.search(r'[.!?:;][”’")\]]*(?:[⁰¹²³⁴⁵⁶⁷⁸⁹⁻,–-]*)$', lines[-1])
                capital = re.match(r'[A-Z“"‘(\[]|\d{1,2}(?:\.\d{1,2})+\.?\s+[A-Z]', text)
                if previous != 'body':
                    new = True
                elif LISTED.match(text) and (ended or i==0) or DASHED.match(text) and ended:
                    new = True
                elif 4 < indent < 20 and (last is None or last < 3):
                    new = bool(ended and (capital or i))
                elif 20 <= indent < 34 and i and last < 3 and len(rows)>i+1 and rows[i+1][0]<3:
                    new = bool(ended and capital)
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
            answer = items.get(p['ids'][0],{})
            for old,new in answer.get('fixes',{}).items():
                n = sum(l.count(old) for l in lines[first:])
                if n!=1:
                    notes.append([p['page'],len(lines),'核对配置中的原文未匹配或不唯一',old[:120]])
                    continue
                lines[first:] = [l.replace(old,new) for l in lines[first:]]
            if not p['shown']:
                odd = [t for _,t in rows if ORPHAN.search(t) or PRIVATE.search(t) or STRAY.search(t)]
                if not odd and drawn.marks_in(chars_of(p['raw'])):
                    odd = [t for _,t in rows if re.search('[/√→\u0305]',t)]
                if odd or p.get('math'):
                    tasks[p['ids'][0]] = dict(kind='inline',page=p['page'],box=p['box'],text='\n'.join(odd) or tidy(' '.join(t for _,t in rows)),pieces=[p],line=len(lines))
            if p.get('math'):
                notes.append([p['page'],len(lines),'公式或分式，请核对结构与上下标',lines[-1][-120:]])
        if halted:
            continue
        # Never leave out a passage of running text without saying so.
        inside = {i for ids,*_ in used for i in ids} | drop
        for p in ps:
            if (set(p['ids']) & inside or re.match(r'\[?\d+\s?[.\]]|[*✩☆]|(?:available online|author|competing|conflicts? of|ethics|correspond|data|code|supplementary)\b', p['text'], re.I) or p['lines']<3 or len(p['text'])<max(150,32*p['lines']) or p['styled']>.5 or p['text'].startswith('©')
                    or not body-1.6<p['size']<body+1.1 or caption(p) or CAPTION.match(p['text']) or LEADERS.search(p['text'])
                    or label and p['page']==label['page'] and p['box'][1]<max(q['box'][3] for q in abstract or [label])
                    or not opened and start and p['page']==start['page'] and p['box'][3]<=start['box'][1]
                    or stop_at and column(p)>column(stop_at) or p['size']<body and column(p)>fine
                    or any(f[0]-1<=p['box'][0] and p['box'][2]<=f[2]+3 and f[1]-2<=p['box'][1] and p['box'][3]<=f[3]+3 for f in boxes)):
                continue
            notes.append([p['page'],None,'有成段文字未收入，请核对是否属于正文',p['text'][:120]])
    unsure = list(dict.fromkeys(hyphens.unsure))
    if unsure:
        notes.append([None,None,'断词依据不足，请核对连字符','; '.join(unsure)])
    taken = {i for ids,*_ in used for i in ids}
    # Limits and signs left out of the text still count as equation glyphs.
    for t in tasks.values():
        if t['kind']=='formula':
            x0,y0,x1,y1 = t['box']
            signs = re.search('[∫∑∏]', t['text'])
            reach = lambda p: 9 if signs and len(p['text'])<=4 and p['size']<body and p['box'][0]<x1 else 0
            t['pieces'] += [p for p in every_piece if p['page']==t['page'] and p['ids'][0] not in taken and (len(p['text'])<=30 and not re.search(r'[A-Za-z]{4,}',p['text']) or len(p['text'])<60 and '=' in p['text'])
                            and y0-3-reach(p)<(p['box'][1]+p['box'][3])/2<y1+3+reach(p) and (p['box'][0]>=width*.47)==(x0>=width*.47)]
    record = dict(tasks=tasks, used=used, hyphens=unsure, body=body, title=doc.metadata.get('title') or '',
                  unused=[(p['ids'][0],p['page'],p['box'],p['text']) for p in every_piece if p['ids'][0] not in taken])
    text = '\n'.join(tidy(l) if l else '' for l in lines)
    return re.sub(r'\n{3,}','\n\n',text).strip()+'\n', notes, record
