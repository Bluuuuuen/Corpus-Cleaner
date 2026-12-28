"""Convert a paper with its human-reviewed layout and equation file.

Block numbers, body limits and transcribed equations come from a JSON file in
reviewed/. The file is bound to one PDF by SHA-256, so it never applies to
another paper or edition.
"""
import collections, json, re, unicodedata
from pathlib import Path

FOLDER = Path(__file__).resolve().parents[1]/'reviewed'
WORDS = FOLDER/'dehyphenation.json'
DEHYPHENATE = set(json.loads(WORDS.read_text(encoding='utf8'))) if WORDS.exists() else set()
APPENDIX_HEADING = re.compile(r'^(?:(?:Appendix|Appendices)\b|附录)', re.I)
SUB = dict(zip('0123456789+-=()aeijklmnoprstuvxh', '₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓₕ'))
SUP = dict(zip('0123456789+-=()abcdefghijklmnoprstuvwxyz', '⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ'))
SUP.update({'α':'ᵅ','β':'ᵝ','γ':'ᵞ','δ':'ᵟ','θ':'ᶿ','φ':'ᵠ','χ':'ᵡ','*':'⁎'})
SUP.update(dict(zip('ABDEGHIJKLMNOPRTUVW','ᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ')))
SUB.update({'β':'ᵦ','γ':'ᵧ','ρ':'ᵨ','φ':'ᵩ','χ':'ᵪ'})
SUB['−']='₋'
SUP['−']='⁻'
ACCENTS = {'¨':'\u0308','˙':'\u0307','ˇ':'\u030c','ˆ':'\u0302','˜':'\u0303','̄':'\u0304','̅':'\u0305','̇':'\u0307','̂':'\u0302','̃':'\u0303'}
ACCENTS.update({'̈':'\u0308','⃛':'\u20db'})
ACCENTS.update({'´':'\u0301','`':'\u0300'})
ACCENTS['⃗']='\u20d7'
LIGATURES=str.maketrans({'ﬁ':'fi','ﬂ':'fl','ﬀ':'ff','ﬃ':'ffi','ﬄ':'ffl','ﬅ':'st','ﬆ':'st'})

def script_text(text, mode):
    text = unicodedata.normalize('NFKC', text).replace(' ', '')
    if text=='◦':return '°'
    table = SUB if mode == 'sub' else SUP
    if all(c in table or c in ',.′' for c in text):
        return ''.join(table.get(c,c) for c in text)
    # Unicode has no full subscript alphabet. Parentheses mark the extent
    # without inventing a different letter or silently dropping an index.
    return table['(']+text+table[')']

def chars_of(b):
    result=[dict(c, size=s['size'], font=s['font']) for l in b['lines'] for s in l['spans'] if s['font']!='dummy-space' for c in s['chars']]
    for c in result:
        if c['font']=='RMTMI' and c['c']=='\x04':c['c']='Δ'
        elif c['font']=='MTSY' and c['c']=='\x02':c['c']='·'
        elif c['font']=='LucidaSansUnicode22' and c['c']=='\x02':c['c']='·'
    # A decomposed fi/fl ligature has a zero-width second glyph at the
    # next letter's x coordinate. Retain that glyph before the next letter.
    for c in result:
        if c['c'].isalpha() and c['bbox'][2]-c['bbox'][0]<.01:
            x,y,x1,y1=c['bbox'];c['bbox']=(x-.2,y,x1,y1)
    return result

def simple(b):
    return ' '.join(''.join(c['c'] for s in l['spans'] for c in s['chars']) for l in b['lines']).strip()

def join(a,b):
    a=a.translate(LIGATURES);b=b.translate(LIGATURES)
    if not a:return b
    if a.endswith('\u00ad'):return a[:-1]+b
    if a.endswith(('–','—')):return a+b
    if b.startswith('-'):return a+b
    if a.endswith('-') and b and b[0].isalnum():
        word=re.search(r'([A-Za-z]+)-$',a)
        nextword=re.match(r'[A-Za-z]+',b)
        full=(word[1]+nextword[0]).lower() if word and nextword else ''
        return a[:-1]+b if full in DEHYPHENATE else a+b
    return a+' '+b

def clean(t):
    trailing_soft=t.rstrip().endswith('\u00ad')
    t=t.replace('\u00ad','').replace('\b','').replace('\ue236','𝒥').replace('\ue238','ℒ').replace('\ue22f','𝒞').replace('\ufeff','')
    t=t.replace('\ue230','𝒟').replace('\ue237','𝒦').replace('\ue22d','𝒜').replace('\ue23b','𝒪')
    t=t.translate(LIGATURES)
    t=re.sub(r'\s+',' ',t).strip()
    t=re.sub(r'\[\s+(\d)',r'[\1',t)
    t=re.sub(r'(\d)\s+\]',r'\1]',t)
    return unicodedata.normalize('NFC',t)+('-' if trailing_soft else '')

def render_block(b, base=8, detailed=False):
    chars=chars_of(b)
    gap_factor=.07 if any(s['font']=='dummy-space' for l in b['lines'] for s in l['spans']) else .18
    # Baselines come from full-size glyphs, rather than their bounding boxes.
    buckets=[]
    for c in chars:
        if c['c'].strip() and abs(c['size']-base)<0.35 and c['c'] not in ACCENTS and c['c'] not in 'ʹ′◦':
            y=c['origin'][1]
            bucket=next((z for z in buckets if abs(y-z[0])<1.3),None)
            if bucket:bucket[1]+=1
            else:buckets.append([y,1])
    anchors=[]
    for y,count in sorted(buckets,key=lambda z:-z[1]):
        if not any(abs(y-z)<base*0.85 for z in anchors):anchors.append(y)
    if not anchors:
        text=clean(simple(b))
        return [(b['bbox'][0],text)] if detailed else text
    anchors.sort();rows={a:[] for a in anchors}
    for c in chars:
        a=min(anchors,key=lambda a:abs(a-c['origin'][1]))
        rows[a].append(c)
    result=[]
    for baseline, row in rows.items():
        row.sort(key=lambda c:(round(c['bbox'][0],2),round(c['origin'][1],2)))
        accents=[q for q in row if q['c'] in ACCENTS]
        for q in accents:
            candidates=[a for a in row if a['c'].strip() and a['c'] not in ACCENTS and a['c'].isalpha() and a['size']>=base*.9 and abs((a['bbox'][0]+a['bbox'][2]-q['bbox'][0]-q['bbox'][2])/2)<base]
            if candidates:
                a=min(candidates,key=lambda a:abs((a['bbox'][0]+a['bbox'][2]-q['bbox'][0]-q['bbox'][2])/2)+.1*abs(a['origin'][1]-q['origin'][1]))
                a['c']+=ACCENTS[q['c']];q['c']=''
        units=[];scripts={'sub':[],'sup':[]}
        for c in row:
            mode='normal'
            if c['size']<base*0.9 and c['c'].strip():
                delta=c['origin'][1]-baseline
                if delta>0.7:mode='sub'
                elif delta < -0.7:mode='sup'
            if mode=='normal':units.append([c['bbox'][0],c['c'],c['bbox'][2],c['size']])
            elif c['c'].strip():scripts[mode].append(c)
        for mode,cc in scripts.items():
            groups=[]
            for ch in cc:
                if groups and ch['bbox'][0]-groups[-1][-1]['bbox'][2]<base*.7 and not any(groups[-1][-1]['bbox'][0]<q['bbox'][0]<ch['bbox'][0] and q['size']>=base*.9 and q['c'].strip() for q in row):groups[-1].append(ch)
                else:groups.append([ch])
            for group in groups:units.append([group[0]['bbox'][0],script_text(''.join(q['c'] for q in group),mode),group[-1]['bbox'][2],group[0]['size']])
        units.sort(key=lambda z:round(z[0],2))
        text='';previous=None
        for x,t,right,size in units:
            if previous and t and text and not text[-1].isspace() and not t[0].isspace() and x-previous[0]>base*gap_factor:
                text+=' '
            text+=t
            if t:previous=(right,size)
        # Accent glyphs in these PDFs precede their base glyph in extraction.
        text=re.sub(r'([˙ˇˆ˜̄̅])\s*([^\s])',lambda m:m[2]+ACCENTS[m[1]],text)
        first_x=min((q['bbox'][0] for q in row if q['c'].strip()),default=b['bbox'][0])
        result.append((first_x,text))
    if detailed:return result
    out=''
    for _,t in result:out=join(out,t.strip())
    return clean(out)

def restore_drawn_overbars(page, blocks):
    """Recover thin vector overbars above italic mathematical glyphs.

    This opt-in handles a source whose average bars are PDF paths rather
    than text. Baseline distance rejects fraction rules and underlines;
    only filled thin rectangles matching the glyph's horizontal extent
    are considered. Native text used by the raw exporter is untouched.
    """
    bars=[p['rect'] for p in page.get_drawings()
          if p['fill'] is not None and .12<p['rect'].height<.45
          and 2<p['rect'].width<24]
    for b in blocks:
        if b['type']!=0:continue
        for line in b['lines']:
            for span in line['spans']:
                if not any(f in span['font'] for f in ('Italic','Math')):continue
                for ch in span['chars']:
                    if not ch['c'].isalpha():continue
                    x,y,x1,y1=ch['bbox'];baseline=ch['origin'][1];size=span['size']
                    for bar in bars:
                        if (.72*size<baseline-bar.y0<1.12*size
                            and bar.x0-.4<=x and x1<=bar.x1+.7
                            and bar.width<3*size):
                            ch['c']+='\u0305';break

def find(sha256):
    """Return the reviewed file made for this exact PDF, if there is one."""
    for path in sorted(FOLDER.glob('*.json')):
        if path != WORDS:
            c = json.loads(path.read_text(encoding='utf8'))
            if c.get('source_sha256')==sha256:
                return c
    return None

def convert(d, c):
    items=[]
    abstract=d[0].get_text('rawdict')['blocks'][c['abstract']]
    if 'abstract_trim_y' in c:
        abstract=dict(abstract,lines=[l for l in abstract['lines'] if l['bbox'][1]<c['abstract_trim_y']])
    abstract_text=render_block(abstract,7.2)
    for pn,bi in c.get('abstract_parts',[]):
        abstract_text=clean(join(abstract_text,render_block(d[pn-1].get_text('rawdict')['blocks'][bi],7.2)))
    items.append(dict(kind='abstract',text=abstract_text,page=1,block=c['abstract']))
    for pi,p in enumerate(d):
        pn=pi+1
        blocks=p.get_text('rawdict')['blocks']
        if c.get('restore_drawn_overbars'):restore_drawn_overbars(p,blocks)
        ordered=sorted(((bi,b) for bi,b in enumerate(blocks) if b['type']==0),key=lambda z:(c.get('order_columns',{}).get(f'{pn}:{z[0]}',int(z[1]['bbox'][0]>298)),z[1]['bbox'][1]))
        overrides=c.get('equations',{}).get(str(pn),[])
        body_merges=c.get('body_merges',{}).get(str(pn),[])
        for bi,b in ordered:
            if [pn,bi] in c.get('exclude',[]):continue
            x,y,x1,y1=b['bbox'];col=int(x>298)
            if y<48 or y1>c.get('bottom_y',750):continue
            first_page=c.get('first_body_page',1)
            if pn<first_page or pn==first_page and y<c['start_y']:continue
            if pn>c['last_page']:continue
            if any(pn==z['page'] and col==z['column'] and z.get('from',0)<=y<z.get('to',1e9) for z in c.get('skip_regions',[])):continue
            if 'end_col' in c and pn==c['last_page'] and (col>c['end_col'] or col==c['end_col'] and y>=c['end_y']):continue
            replaced=False
            for o in body_merges:
                if bi in o['blocks']:
                    if bi==o['blocks'][0]:
                        for si,part in enumerate(o['text'].splitlines()):
                            items.append(dict(kind=o.get('kind','body'),text=part,page=pn,block=bi,source_blocks=o['blocks'],indent=o.get('indent',0),new=si>0))
                    replaced=True;break
            if replaced:continue
            for o in overrides:
                if bi in o['blocks']:
                    if bi==o['blocks'][0]:items.append(dict(kind='equation',text=o['text'],page=pn,block=bi))
                    replaced=True;break
            if replaced:continue
            cutoff=c.get('trim_blocks',{}).get(f'{pn}:{bi}')
            if cutoff is not None:
                b=dict(b,lines=[line for line in b['lines'] if line['bbox'][1]<cutoff])
            ch=chars_of(b)
            sizes=collections.Counter(round(a['size'],1) for a in ch if a['c'].strip())
            if not sizes:continue
            size=sizes.most_common(1)[0][0]
            forced_base=c.get('include_blocks',{}).get(f'{pn}:{bi}')
            if not 7.8<=size<=8.4 and forced_base is None:continue
            base=forced_base or 8
            t=render_block(b,base)
            if not t:continue
            styled=sum(1 for a in ch if a['c'].strip() and ('Bold' in a['font'] or 'Italic' in a['font']))
            letters=sum(1 for a in ch if a['c'].strip())
            isheading=bool(re.match(r'^(?:\d+(?:\.\d+)*\.?|[ABC]\.\d+\.)\s+[A-Z]',t) or APPENDIX_HEADING.match(t)) and styled/max(letters,1)>.85 and len(t)<230
            isheading=isheading or [pn,bi] in c.get('heading_blocks',[])
            first=next((a for a in ch if a['c'].strip()),ch[0])
            indent=first['bbox'][0]-(306.6 if col else 37.6)
            if isheading:
                items.append(dict(kind='heading',text=t,page=pn,block=bi,indent=round(indent,2)))
            else:
                segments=[];segment='';sx=None;lastx=None
                for rx,rt in render_block(b,base,detailed=True):
                    rt=rt.strip();ri=rx-(306.6 if col else 37.6)
                    list_pattern=r'^(?:[•●]|\(\d+\)|\d+[.)])\s' if not c.get('roman_lists') else r'^(?:[•●]|\(\d+\)|\d+[.)]|\([ivx]+\)|[ivx]+\.)\s'
                    split=bool(segment) and (bool(re.match(list_pattern,rt)) or (5<ri<15 and lastx is not None and lastx<(306.6 if col else 37.6)+3 and re.match(r'[A-Z]',rt)))
                    if split:segments.append((sx,clean(segment)));segment='';sx=None
                    if sx is None:sx=ri
                    segment=join(segment,rt);lastx=rx
                if segment:segments.append((sx,clean(segment)))
                for si,(sx,st) in enumerate(segments):items.append(dict(kind='body',text=st,page=pn,block=bi,indent=round(sx,2),new=si>0))
            for o in overrides:
                if o.get('after_block')==bi:items.append(dict(kind='equation',text=o['text'],page=pn,block=bi))
    cut=next((n for n,s in enumerate(items) if s['kind']=='heading' and APPENDIX_HEADING.match(s['text'])),len(items))
    items=items[:cut]
    lines=['Abstract',items[0]['text']];meta=[]
    prev=None
    final_list_pattern=r'^(?:[•●]|\(\d+\)|\d+[.)])\s' if not c.get('roman_lists') else r'^(?:[•●]|\(\d+\)|\d+[.)]|\([ivx]+\)|[ivx]+\.)\s'
    for item in items[1:]:
        t=item['text']
        runin=re.match(r'^(\d+(?:\.\d+){3,}\.\s+.+?\.)\s+(.+)$',t) if c.get('roman_lists') and item['kind']=='body' else None
        if runin:lines.extend(['',runin[1],runin[2]])
        elif item['kind']=='heading':lines.extend(['',t])
        elif item['kind']=='equation':lines.append(t)
        elif prev and prev['kind']=='body' and not item.get('new') and (item.get('indent',0)<3 or item.get('indent',0)>15 or not re.search(r'[.!?:;][”’\")]*$',lines[-1])) and not re.match(final_list_pattern,t) and not (re.search(r'[.!?][”’\")]*$',lines[-1]) and re.match('[A-Z]',t)):
            lines[-1]=clean(join(lines[-1],t))
        else:lines.append(t)
        meta.append(item);prev=item
    out='\n'.join(lines).strip()+'\n'
    for old,new in c.get('replacements',{}).items():out=out.replace(old,new)
    for heading in c.get('runin_headings',[]):
        out=re.sub(r'\s*'+re.escape(heading)+r'\s*', '\n\n'+heading+'\n',out)
    out=re.sub(r'\n{3,}','\n\n',out).strip()+'\n'
    return out
