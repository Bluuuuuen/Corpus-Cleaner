"""Learn how each paper sets its headings and tables, whatever the publisher."""
import re
from collections import Counter, defaultdict

# Headings that nearly every paper has; their font shows how titles are set.
MAIN = re.compile(r'^(?:\d{1,2}[.)]?\s+)?(?:introduction|background|(?:\w+ (?:and|&) )?(?:methods?|methodology)|experimental(?: \w+){0,2}|'
                  r'results?(?: (?:and|&) discussions?)?|discussions?(?: (?:and|&) conclusions?)?|conclusions?(?: (?:and|&) [\w ]+)?|concluding remarks)$', re.I)
COUNTED = re.compile(r'^\d{1,2}(?:\.\d{1,2})*\.?\s+[A-Z]')
LABEL = re.compile(r'^(?:fig(?:ure)?s?\.?|table|scheme|chart|图|表)\s*[A-Z]?\d+', re.I)
# Some files label equation glyphs with the publisher's internal reference.
INTERNAL = re.compile(r'(?:inline|display)-?eq-?(?:IEq|Equ)\d+', re.I)


def key_of(span):
    # Drop the subset prefix and any code-page suffix: ABCDEF+Font+e1.
    return max(span['font'].split('+'),key=len), round(span['size']*2)/2


def text_of(span):
    return span['text'] if 'text' in span else ''.join(c['c'] for c in span['chars'])


def emphatic(font):
    return bool(re.search(r'bold|ital|obli|smbd|black|heavy|demi|[-.](?:bd|it|bdit|b|i|bi)(?![a-z])',font,re.I))


def style_of(line):
    """The single style of a line, or None when styles are mixed."""
    count = Counter()
    for s in line['spans']:
        n = sum(not c.isspace() for c in text_of(s))
        if n:
            count[key_of(s)] += n
    if not count:
        return None
    key, n = count.most_common(1)[0]
    return key if n >= .8*sum(count.values()) else None


def learn(doc, body):
    """Return (styles used for headings, whether main headings are numbered)."""
    rows, chars, captions = defaultdict(list), Counter(), set()
    for number, page in enumerate(doc,1):
        height = page.rect.height
        for b in page.get_text('dict')['blocks']:
            merged = {}
            for l in b.get('lines',[]):
                for s in l['spans']:
                    chars[key_of(s)] += len(s['text'].strip())
                shown = [s for s in l['spans'] if s['text'].strip()]
                if shown and LABEL.match(''.join(s['text'] for s in l['spans']).strip()):
                    captions.add(key_of(shown[0]))
                key = style_of(l)
                if key and abs(l['dir'][1])<.1 and height*.06<l['bbox'][1] and l['bbox'][3]<height*.94:
                    merged.setdefault((key,round(l['bbox'][3]/3)),[]).append(l)
            for (key,_),ls in merged.items():
                ls.sort(key=lambda l:l['bbox'][0])
                text = ' '.join(''.join(s['text'] for s in l['spans']).strip() for l in ls)
                text = re.sub(r'\s+',' ',text).strip(' ■')
                if text:
                    rows[key].append(text)
    total = sum(chars.values()) or 1        # shares have a floor for short papers
    prose = max((k for k in chars if abs(k[1]-body)<.45), key=lambda k:chars[k], default=(None,body))
    main, numbered = {}, 0
    for key,texts in rows.items():
        if key==prose or key[1]<body-.6 or chars[key]>max(.05*total,400):
            continue
        named = [t for t in texts if MAIN.match(t)]
        counted = [t for t in texts if COUNTED.match(t) and len(t)<120]
        if named or len(counted)>1 and len(counted)>.4*len(texts):
            main[key] = len(named)
            numbered += sum(bool(COUNTED.match(t)) for t in named) or bool(counted)
    if not main:
        return set(), True
    biggest = max((k[1] for k,n in main.items() if n), default=max(k[1] for k in main))
    found = set(main)
    found |= {k for k,texts in rows.items() if k[1]>=body+.45 and chars[k]<max(.03*total,300) and any(re.fullmatch(r'references|bibliography',t,re.I) for t in texts)}
    # Subheadings: larger than the text, no larger than the main headings.
    for key,texts in rows.items():
        wordy = [t for t in texts if len(re.findall(r'[A-Za-z]',t))>3]
        running = sum(t[0].islower() or len(t)>60 for t in wordy)       # an abstract in larger type
        if (key!=prose and round(body*2)/2+.45<=key[1]<=biggest and running<=.4*len(wordy) and chars[key]<max(.03*total,300) and len(wordy)>.6*len(texts)
                and key not in captions):
            found.add(key)
    return found, bool(numbered)


def mask(blocks):
    """Replace internal equation references, which are not text of the paper."""
    for b in blocks:
        for l in b.get('lines',[]):
            cs = [c for s in l['spans'] for c in s['chars'] if c['c'].strip()]
            joined = ''.join(c['c'][0] for c in cs)
            for m in INTERNAL.finditer(joined):
                for n in range(m.start(),m.end()):
                    cs[n]['c'] = ''
                first, last = cs[m.start()], cs[m.end()-1]
                first['c'] = '\ufffd'
                first['bbox'] = (*first['bbox'][:2],max(last['bbox'][2],first['bbox'][2]),first['bbox'][3])


def tables(page, pieces, body, labels=()):
    """Boxes of ruled tables that sit next to a table caption."""
    levels = []
    for r in sorted((d['rect'] for d in page.get_drawings() if d['rect'].height<3 and d['rect'].width>25), key=lambda r:r.y0):
        hit = next((v for v in levels if abs(v[1]-r.y0)<1.5 and r.x0<v[2]+25 and r.x1>v[0]-25), None)
        if hit:
            hit[0], hit[2] = min(hit[0],r.x0), max(hit[2],r.x1)
        else:
            levels.append([r.x0,r.y0,r.x1])
    out = []
    for c in list(pieces)+[p for p in labels if not any(p is q for q in pieces)]:
        if not re.match(r'table\s*[A-Z]?\d+', c['text'], re.I):
            continue
        x0,y0,x1,y1 = c['box']
        rules = [v for v in levels if v[2]-v[0]>80 and v[1]>y0-3 and min(v[2],x1)-max(v[0],x0)>.5*min(v[2]-v[0],x1-x0)]
        # Rules inside the caption block belong to a caption glued to its table.
        if not rules or rules[0][1]>y1+45:
            continue
        top = rules[0]
        same = [v for v in rules if abs(v[0]-top[0])<12 and abs(v[2]-top[2])<12]
        prose = [p['box'][1] for p in pieces if p is not c and p['box'][1]>top[1] and p['lines']>2 and abs(p['size']-body)<.45
                 and p['box'][2]-p['box'][0]>min(.85*(top[2]-top[0]),.38*page.rect.width) and len(p['text'])>45*p['lines'] and p['styled']<.5]
        other = [p['box'][1] for p in pieces if p is not c and LABEL.match(p['text']) and p['box'][1]>top[1]]
        limit = min(prose+other, default=page.rect.height)
        end = [v for v in same if v[1]<limit]
        if len(end)>1:
            out.append((top[0]-4,top[1]-2,top[2]+4,end[-1][1]+2))
    return out


# Words with ligatures that nearly every paper uses; the paper's own words are added.
COMMON = set('''significant significance significantly specific specifically specified specimens artificial efficient efficiency efficiently
sufficient sufficiently insufficient coefficient coefficients difficult difficulty effect effects effective effectively different difference
differences differential diffusion diffraction affect affected affects offer offers flow flows fluid fluids influence influenced influences
reflect reflected reflects flame flames flat flexible flux inflow outflow field fields final finally find findings fine finite finish first
figure figures five fiber fibers fibre filler fillers film films file filter filtration fill filled filling fit fitted fitting fixed configuration
configurations confirm confirmed define defined definition profile profiles identify identified identification classified classification modified
modification modify verified verification verify benefit benefits beneficial scientific unified simplified refined refinement solidification
sacrificial deficiency office officer affinity off often after aircraft shift shifts shifted drift soft softening software left lift thereafter
draft shaft crafted afterwards attributed attention setting settings cutting pattern patterns better bottom within function functions functional
formation'''.split())
PARTS = ('fi','fl','ff','ffi','ffl','ft','tt','ti','th','fj')
UNKNOWN = re.compile('[\ue000-\uf8ff]')
SYMBOLS = {0:'−',1:'·',2:'×',3:'∗',4:'÷',6:'±',0x14:'≤',0x15:'≥',0x18:'∼',0x19:'≈'}
FENCES = {0:'(',1:')',2:'[',3:']',0x10:'(',0x11:')',0x12:'(',0x13:')',0x14:'[',0x15:']'}


def ligatures(texts):
    """Work out joined letters that the file stores under a private code."""
    body = '\n'.join(texts)
    if not UNKNOWN.search(body):
        return {}
    words = {w.lower() for w in re.findall(r'[^\W\d_]{3,}',body)} | COMMON
    votes, seen = defaultdict(Counter), Counter()
    for m in re.finditer('([a-zA-Z]*)([\ue000-\uf8ff])([a-z]*)',body):
        left, code, right = m.groups()
        if len(left)+len(right)<2:
            continue
        seen[code] += 1
        for part in PARTS:
            if (left+part+right).lower() in words:
                votes[code][part] += 1
    found = {}
    for code,count in votes.items():
        (best,n),*rest = count.most_common(2)
        if n>=2 and n>=.2*seen[code] and (not rest or n>2*rest[0][1]):
            found[code] = best
    return found


def decode(blocks, joined):
    """Turn codes that stand for letters or signs into characters.

    A code that cannot be read becomes U+FFFD, which the review always reports;
    otherwise 10⁻⁵ would silently turn into 10 5.
    """
    for b in blocks:
        for l in b.get('lines',[]):
            for s in l['spans']:
                font = s['font']
                signs = SYMBOLS if re.search('CMSY|Maths_Symbols',font) else FENCES if re.search('CMEX|Maths_Ext',font) else {}
                for c in s['chars']:
                    if c['c'] in joined:
                        c['c'] = joined[c['c']]
                    elif len(c['c'])==1 and (ord(c['c'])<32 and c['c'] not in '\t\n\r\b' or 0x7f<=ord(c['c'])<0xa0):
                        c['c'] = signs.get(ord(c['c']),'\ufffd')
