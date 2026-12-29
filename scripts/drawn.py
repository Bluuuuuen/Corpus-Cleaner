"""Read fraction bars, overbars, radicals and arrows that are drawn, not typed.

Publishers draw these marks as lines, so the text layer has no trace of them.
Their coordinates are exact. Each fraction becomes one linear glyph such as
(a + b)/c, which the layout code then treats like any other character.
"""
import re
from collections import Counter

BAR = '\u0305'
TALL = '√∫∑∏()[]{}|'


def rules_of(page):
    """Return (horizontal rules, arrows) drawn on the page."""
    rules, heads = [], []
    for d in page.get_drawings():
        for item in d['items']:
            if item[0]=='l' and abs(item[1].y-item[2].y)<.2:
                box = (min(item[1].x,item[2].x),item[1].y,max(item[1].x,item[2].x),item[1].y)
            elif item[0]=='re' and abs(item[1].height)<.9:
                r = item[1]
                box = (r.x0,(r.y0+r.y1)/2,r.x1,(r.y0+r.y1)/2)
            else:
                continue
            if 2<box[2]-box[0]<260:
                rules.append(box)
        r = d['rect']
        if 'f' in d['type'] and len(d['items'])>=3 and 1.5<r.width<7 and 1.2<r.height<6:
            heads.append(r)
    unique = []
    for r in sorted(set(rules), key=lambda r:r[2]-r[0]):
        if not any(abs(r[1]-q[1])<.6 and abs(r[0]-q[0])<.6 and abs(r[2]-q[2])<.6 for q in unique):
            unique.append(r)
    arrows = []
    for r in unique[:]:
        if any(abs(h.x1-r[2])<1.5 and h.y0<r[1]<h.y1 for h in heads) and r[2]-r[0]>5:
            arrows.append(r)
            unique.remove(r)
    return unique, arrows


class Glyph:
    def __init__(self, char, span, line):
        self.char, self.span, self.line = char, span, line
        self.size = span['size']
        self.x0, _, self.x1, _ = char['bbox']
        self.y = char['origin'][1]
        self.top, self.bottom = self.y-.7*self.size, self.y+.18*self.size
        # Tall TeX signs hang below their origin instead of standing on it.
        self.tall = 'CM_Maths_Ext' in span['font'] and char['c'] in TALL or char['c']=='√' and 'CM_Maths' in span['font']
        if self.tall:
            self.top, self.bottom = self.y, self.y+1.25*self.size
        self.mid = (self.x0+self.x1)/2


def tie(text):
    """Bracket a numerator or denominator that holds an operator."""
    inner = re.sub(r'^[(\[][^()\[\]]*[)\]]$','x',text)
    return '('+text+')' if re.search(r'[\s+−=·⋅•×∕/,-]',inner) else text


def tie_below(text):
    """In a/bc the reader cannot tell whether c is divided, so bracket bc."""
    bare = re.sub(r'[₍⁽][^₎⁾]*[₎⁾]|[⁰¹²³⁴-⁾₀-₎ₐ-ₜᵢ-ᵪᵃ-ᶿᴬ-ᵂ\u0300-\u036f]','',text)
    single = len(bare)<2 or re.fullmatch(r'[d𝑑𝐷∂ΔD]\S|\d+(?:\.\d+)?|\([^()]*\)|√\([^()]*\)|[A-Za-z]{3,}',bare)
    return tie(text) if single else '('+text+')'


def fit(line):
    """Recompute the box of a line whose characters changed."""
    cs = [c['bbox'] for s in line['spans'] for c in s['chars'] if c['c'].strip()]
    if cs:
        line['bbox'] = (min(c[0] for c in cs),min(c[1] for c in cs),max(c[2] for c in cs),max(c[3] for c in cs))


def restore(page, blocks, render):
    """Put drawn marks into the raw blocks, in place.

    A fraction that cannot be rebuilt with certainty is left as extracted but
    still counted, so that the review reports it.
    """
    rules, arrows = rules_of(page)
    glyphs = [Glyph(c,s,l) for b in blocks if b['type']==0 for l in b['lines'] if abs(l['dir'][1])<.1
              for s in l['spans'] for c in s['chars'] if c['c'].strip()]
    if not glyphs:
        return
    # Some fonts build the top of a radical from a row of overbar characters.
    roots = {}
    for g in [g for g in glyphs if g.char['c']=='√']:
        run, end = [], g.x1
        for q in sorted((q for q in glyphs if q.char['c']==BAR and abs(q.y-g.y)<1.5), key=lambda q:q.x0):
            if abs(q.x0-end)<1:
                run.append(q)
                end = q.x1
        if run:
            roots[(g.x1,g.y,end,g.y)] = run
    rules = sorted(rules+list(roots), key=lambda r:r[2]-r[0])
    if not rules and not arrows:
        return
    common = Counter(round(g.size,1) for g in glyphs).most_common(1)[0][0]

    def lone(part, x0, x1):
        """False when the glyphs belong to a longer line of running text."""
        for g in glyphs:
            if g in part or g.x0>=x0-.6 and g.x1<=x1+.6:
                continue
            if any(abs(g.y-p.y)<.8 and min(abs(g.x0-p.x1),abs(p.x0-g.x1))<5 for p in part):
                if not any(r[0]-1<=g.mid<=r[2]+1 and abs(r[1]-y)<3 and not (r[0]-1<=x0 and x1<=r[2]+1) for r in rules):
                    return False
        return True

    def spread(seed, pool, sign):
        """Collect the glyphs stacked on one side of a fraction bar."""
        part, rest = list(seed), [g for g in pool if g not in seed]
        while True:
            more = [g for g in rest if any(min(g.bottom,p.bottom)-max(g.top,p.top)>.25*min(g.size,p.size) for p in part)]
            if not more:
                return part
            part += more
            rest = [g for g in rest if g not in more]

    def linear(part):
        # Accents and spaces are missing from part only if they were blank.
        base = max((round(g.size,1) for g in part if g.char['c'][0].isalnum()), default=max(g.size for g in part))
        level = [g for g in part if g.size>=base*.9 and not g.tall and g.char['c'][0].isalnum()]
        def char(g):
            if not g.tall or not level:
                return g.char
            y = min(level,key=lambda q:min(abs(q.x0-g.x1),abs(g.x0-q.x1))).y
            return dict(g.char,origin=(g.x0,y))
        spans = [dict(g.span,size=max(g.span['size'],base) if g.tall else g.span['size'],chars=[char(g)]) for g in sorted(part,key=lambda g:g.x0)]
        box = (min(g.x0 for g in part),min(g.top for g in part),max(g.x1 for g in part),max(g.bottom for g in part))
        return re.sub(r'\s+',' ',' '.join(t.strip() for _,t in render([dict(spans=spans,bbox=box)],base))).strip()

    def put(text, x0, x1, y, part, marks):
        """Replace part with one glyph on the main baseline."""
        for g in part:
            g.span['chars'] = [c for c in g.span['chars'] if c is not g.char]
            glyphs.remove(g)
        level = [g for g in glyphs if y-1<g.y-.27*g.size<y+2.4 and g.size>=.8*common and (0<=x0-g.x1+2<25 or 0<=g.x0-x1+2<25)]
        beside = min(level, key=lambda g:min(abs(x0-g.x1),abs(g.x0-x1)), default=None)
        size = beside.size if beside else max(common,max((g.size for g in part),default=0))
        base = beside.y if beside else y+.3*size
        if not beside and part and max(g.size for g in part)<.9*common:
            size = max(g.size for g in part)        # a fraction set as a superscript
            base = max(g.y for g in part)
        if '/' in text:
            close = [g for g in glyphs if g.char['c'][0].isalnum() or g.char['c'][0] in '([√{∂∇∑∫𝛷']
            if any(-1<g.x0-x1<2.2 and g.top-3<base<g.bottom+7 for g in close) or any(-1<x0-g.x1<1.4 and abs(g.y-base)<1.5 and g.char['c'][0].isalnum() for g in close):
                text = '('+text+')'
        char = dict(c=text,bbox=(x0,base-.8*size,x1,base+.2*size),origin=(x0,base),marks=marks)
        if beside:
            span, line = beside.span, beside.line
            k = next(n for n,c in enumerate(span['chars']) if c is beside.char)
            span['chars'].insert(k+1 if beside.mid<x0 else k, char)
        else:
            first = min(part, key=lambda g:g.x0)
            span, line = dict(first.span,size=size,chars=[char],font='math'), first.line
            line['spans'].append(span)
        new = Glyph(char,span,line)
        new.size = size
        if part:
            new.top, new.bottom = min(g.top for g in part), max(g.bottom for g in part)
        glyphs.append(new)
        for l in [line]+[g.line for g in part]:
            fit(l)

    for x0,y,x1,_ in rules:
        within = [g for g in glyphs if x0-.8<=g.mid<=x1+.8 and g.x0>x0-2.5 and g.x1<x1+2.5]
        above = [g for g in within if (g.top if g.tall else g.y)<y+.3 and g.bottom<y+(4 if g.tall else 1.7)]
        below = [g for g in within if g.top>y-1.6 and (g.tall or g.y>y+1.5) and g.char['c']!=BAR]
        up = spread([g for g in above if y-g.bottom<3.2],above,-1)
        down = spread([g for g in below if g.top-y<3.2],below,1)
        if not down:
            continue
        span = lambda part: max(g.x1 for g in part)-min(g.x0 for g in part)
        root = next((g for g in glyphs if g.char['c']=='√' and abs(g.x1-x0)<1.6 and (abs(g.y-y)<1.5 if g.tall else g.top-4<y<g.bottom)), None)
        whole = up+down
        high, low = min(g.top for g in whole), max(g.bottom for g in whole)
        # Never write a fraction with a sign missing from it.
        stray = any(g not in whole and x0+.5<g.mid<x1-.5 and g.top<low-2.5 and g.bottom>high+2.5 for g in glyphs)
        prose = any(len(re.findall('[A-Za-z]{4,}',''.join(g.char['c'] for g in part)))>1 or len(re.findall('[A-Za-z]',''.join(g.char['c'] for g in part)))>24 for part in (up,down))
        if not root and stray and up:
            near = min(whole,key=lambda g:abs(g.mid-(x0+x1)/2))
            near.char['marks'] = Counter(near.char.get('marks',{}),fraction=1)
            continue
        if not root and up and not prose and max(span(up),span(down))>.5*(x1-x0) and lone(up,x0,x1) and lone(down,x0,x1) and max(len(up),len(down))<70:
            marks = Counter(fraction=1)
            for g in up+down:
                marks.update(g.char.get('marks',{}))
            put(tie(linear(up))+'/'+tie_below(linear(down)),x0,x1,y,up+down,marks)
            continue
        if up and not root and not prose and lone(up,x0,x1) and max(len(up),len(down))<70 and span(up)>.3*(x1-x0):
            down[0].char['marks'] = Counter(down[0].char.get('marks',{}),fraction=1)
            continue
        # A line under the text above it is an underline or a table rule.
        if not root and sum(g.x1-g.x0 for g in within if -.5<y-g.y<3.2 and g.y<y)>.6*(x1-x0) and not any(abs(g.x0-x0)<1 for g in down):
            continue
        row = [g for g in down if .45*g.size<g.y-y<1.05*g.size or g.size<common*.9]
        if not row and not root or x1-x0>60 and not root:
            continue
        if not root and (min(abs(g.x0-x0) for g in row)>1.5 or min(abs(g.x1-x1) for g in row)>1.7):
            continue
        if root:
            for g in roots.get((x0,y,x1,y),[]):
                g.span['chars'] = [c for c in g.span['chars'] if c is not g.char]
                glyphs.remove(g)
            marks = Counter(root=1)
            for g in down:
                marks.update(g.char.get('marks',{}))
            body = linear(down)
            full = [g for g in down if g.size>=.9*max(q.size for q in down) and not g.tall] or down
            put('√('+body+')',root.x0,x1,max(g.y for g in full)-.27*full[0].size,down+[root],marks)
        elif x1-x0<45 and all(g.char['c'][0].isalnum() or g.size<common*.9 for g in row):
            for n,g in enumerate(sorted(row,key=lambda g:g.x0)):
                if BAR not in g.char['c']:
                    g.char['c'] += BAR
                if not n:
                    g.char['marks'] = Counter(g.char.get('marks',{}),overbar=1)

    for x0,y,x1,_ in arrows:
        if any(abs(x0-g.x1)<8 and abs(g.y-.27*g.size-y)<2 for g in glyphs) and any(abs(g.x0-x1)<12 and abs(g.y-.27*g.size-y)<2 for g in glyphs):
            put(' → ',x0,x1,y,[],Counter(arrow=1))
    # Move the remaining tall signs to the baseline of the text beside them.
    for g in glyphs:
        if g.tall:
            level = [q for q in glyphs if not q.tall and q.size>=.9*common and q.char['c'][0] not in BAR and g.y-1<q.y<g.y+2.6*g.size
                     and min(abs(q.x0-g.x1),abs(g.x0-q.x1))<14]
            if level:
                y = min(level,key=lambda q:(min(abs(q.x0-g.x1),abs(g.x0-q.x1)),abs(q.y-g.y))).y
                g.char['origin'] = (g.char['origin'][0],y)
                g.char['bbox'] = (g.x0,y-.8*common,g.x1,y+.2*common)
                fit(g.line)


def marks_in(chars):
    total = Counter()
    for c in chars:
        total.update(c.get('marks',{}))
    return total
