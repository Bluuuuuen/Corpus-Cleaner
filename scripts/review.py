"""Page-image review: prepare material, apply answers and gate completion.

  python scripts/review.py prepare [编号]   write page images, crops and tasks
  python scripts/review.py apply   [编号]   rebuild the TXT from the answers
  python scripts/review.py check   [编号]   list what is still open

Exit code: 0 complete, 1 work left, 2 only items left for a person.
"""
import json, re, sys, unicodedata
from collections import Counter
from datetime import date
import pymupdf as fitz
import clean, drawn, reviewed
from layout import chars_of, rebuild

STATE = {0:'已完成核对', 1:'核对未完成', 2:'待人工确认'}
GUIDE = '''# {key} 核对任务

答案写入 `{answers}`。每处判断均以图片为准，不得凭常识推断。

## 第一步：逐页核对版面

查看 `review/overview/` 中的每张拼图（每张 4 页），看不清时查看 `review/pages/` 中的单页。绿框为进入 TXT 的内容，编号为阅读顺序；红框为删除的内容。框旁为版面块编号。
核对有无正文被删除、非正文被保留、阅读顺序错误。无误填 `{{"ok": true}}`；有误填 `keep`、`drop` 或 `order`（该页全部保留块的正确顺序）。

{pages}

完成后运行 `apply` 和 `prepare`，再进行第二步。版面改动会改变第二步的任务。

## 第二步：逐条核对公式

查看 `review/sheets/` 中的截图。`formula` 填 `text`，写出整条公式的正确线性形式，多行公式以 `\\n` 分隔；公式夹在句子中时另加 `"join": true`。
`inline` 填 `fixes`，左侧为 TXT 中唯一出现的原文，右侧为更正。自动结果正确时填 `{{"ok": true}}`。无法确认时加 `"uncertain": "原因"`。
一条公式被拆成几个任务时，在其中一个任务中写出整条公式，其余任务填 `{{"with": "该任务编号"}}`。

{items}

## 第三步：核对断词

判断每个词应合并还是保留连字符，填写正确写法。

{hyphens}
'''


def page_done(answer):
    return answer.get('ok') is True or any(
        isinstance(answer.get(k),list) and answer[k] for k in ('keep','drop','order'))


def answered(a):
    return a.get('ok') is True or bool(a.get('fixes')) or any(
        isinstance(a.get(k),str) and a[k].strip() for k in ('text','uncertain'))


def papers(wanted):
    found = []
    for path in sorted(clean.OUT.glob('*/*/*/record.json')):
        r = json.loads(path.read_text(encoding='utf8'))
        if not wanted or r['key'] in wanted:
            found.append((path.parent,r))
    if wanted and len(found)!=len(set(wanted)):
        raise SystemExit('未找到编号：'+' '.join(set(wanted)-{r['key'] for _,r in found}))
    return found


def answers_for(r):
    """Return (path, answers), creating an empty answer file when needed."""
    c = reviewed.find(r['sha256'])
    if c is not None:
        path = next(p for p in sorted(reviewed.FOLDER.glob('*.json')) if p!=reviewed.WORDS
                    and json.loads(p.read_text(encoding='utf8')).get('source_sha256')==r['sha256'])
        return path, c
    path = reviewed.FOLDER/(r['key']+'.json')
    if path.exists():
        raise SystemExit(f'{path.name} 属于另一份 PDF，请先改名')
    c = dict(source_sha256=r['sha256'],title='',pages={},items={},hyphens={},footnotes={},gaps={})
    reviewed.FOLDER.mkdir(exist_ok=True)
    path.write_text(json.dumps(c,ensure_ascii=False,indent=1),encoding='utf8')
    return path, c


def letters(text):
    """Letters, digits and basic operators, ignoring position and style."""
    text = unicodedata.normalize('NFKD', text.replace('ϕ','φ').replace('ϵ','ε').replace('µ','μ').replace('∆','Δ').replace('Ω','Ω').replace('ᐟ','').replace('ɑ','α').replace('ʹ','').replace('exp','e'))
    return Counter(c for c in text if c.isalnum() or c in '=+∑∫')


def source_letters(task):
    return letters(''.join(c['c'] for p in task['pieces'] for c in chars_of(p['raw'])))


def difference(task, answer):
    """Characters that an answer adds to or loses from the PDF text layer."""
    if 'text' in answer:
        have, want = letters(answer['text']), source_letters(task)
    elif 'fixes' in answer:
        have = letters(''.join(answer['fixes'].values()))
        want = letters(''.join(answer['fixes']))
    else:
        return ''
    more, less = have-want, want-have
    say = lambda c:''.join(sorted(c.elements()))
    return '；'.join(x for x in (more and '多出 '+say(more), less and '缺少 '+say(less)) if x)


def structure(task, answer):
    """Compare fractions, bars and brackets with the lines drawn on the page."""
    text = answer.get('text')
    if text is None:
        if 'fixes' not in answer:
            return ''
        # Only a correction that removes a mark can be judged here.
        before, after = ''.join(answer['fixes']), ''.join(answer['fixes'].values())
        lost = [name for name,signs in (('分式线','/∕÷ᐟ'),('上横线','\u0304\u0305'),('根号','√'))
                if sum(before.count(c) for c in signs)>sum(after.count(c) for c in signs)]
        return '更正后减少了'+'、'.join(lost) if lost else ''
    flat = unicodedata.normalize('NFD',text)
    marks = drawn.marks_in(c for p in task['pieces'] for c in chars_of(p['raw']))
    # Slashes typed in the text layer are not fraction bars.
    typed = sum(c['c'].count('/')+c['c'].count('∕') for p in task['pieces'] for c in chars_of(p['raw']) if not c.get('marks'))
    found = []
    have = sum(flat.count(c) for c in '/∕÷ᐟ')-typed
    if have<marks['fraction']:
        found.append(f"页面有 {marks['fraction']} 条分式线，转写只有 {max(have,0)} 个除号")
    if marks['overbar'] and not re.search('[\u0304\u0305]',flat):
        found.append(f"页面有 {marks['overbar']} 处上横线，转写中没有")
    if flat.count('√')<marks['root']:
        found.append(f"页面有 {marks['root']} 个根号，转写只有 {flat.count('√')} 个")
    pairs = [(a,b,text.count(a),text.count(b)) for a,b in ('()','[]','₍₎','⁽⁾')]
    found += [f'括号 {a}{b} 不成对（{m} 个与 {n} 个）' for a,b,m,n in pairs if m!=n]
    return '；'.join(found)


def numbering(text):
    """Report gaps in section and equation numbers."""
    gaps = []
    heads = [m[1] for m in re.finditer(r'^(\d+(?:\.\d+)*)\.?\s+\S.{0,200}$',text,re.M) if text[max(0,m.start()-2):m.start()]=='\n\n']
    seen = {tuple(map(int,h.split('.'))) for h in heads}
    for h in sorted(seen):
        if h[-1]>1 and h[:-1]+(h[-1]-1,) not in seen:
            gaps.append('标题 '+'.'.join(map(str,h))+' 之前缺号')
        if len(h)>1 and h[:-1] not in seen:
            gaps.append('标题 '+'.'.join(map(str,h))+' 缺少上级标题')
    numbers = {int(n) for n in re.findall(r'\((\d{1,3})\)[,.;]?$',text,re.M)}
    if numbers:
        gaps += [f'公式 ({n}) 未见于行末' for n in range(1,max(numbers)+1) if n not in numbers]
    return gaps


def load(d, r):
    path, c = answers_for(r)
    doc = fitz.open(d/r['pdf'])
    text, notes, info = rebuild(doc,reviewed.DEHYPHENATE,c)
    for old,new in c.get('replacements',{}).items():
        if old not in text:
            notes.append([None,None,'核对配置中的原文未匹配',old[:120]])
        text = text.replace(old,new)
    return path, c, doc, text, notes, info


def prepare(d, r):
    path, c, doc, text, notes, info = load(d,r)
    out = d/'review'
    for sub in ('pages','overview','sheets'):
        (out/sub).mkdir(parents=True,exist_ok=True)
        for old in (out/sub).glob('*.png'):
            old.unlink()
    order = {}
    for ids,page,box,kind in info['used']:
        order.setdefault(page,[]).append((ids,box,kind))
    if not order:
        raise ValueError('未定位正文，须人工核对')
    last = max(order)
    pages = [n for n in range(1,min(last+1,len(doc))+1) if not page_done(c.get('pages',{}).get(str(n),{}))]
    for n in pages:
        canvas = fitz.open()
        canvas.insert_pdf(doc,from_page=n-1,to_page=n-1)
        page = canvas[0]
        for k,(ids,box,kind) in enumerate(order.get(n,[]),1):
            page.draw_rect(fitz.Rect(box)+(-2,-1,2,1),color=(0,.55,.2),width=.8)
            page.insert_text((max(box[0]-1,2),box[1]+1),f'{k} [{ids[0]}]',fontsize=6,color=(0,.45,.1))
        for i,pn,box,_ in info['unused']:
            if pn==n:
                page.draw_rect(fitz.Rect(box),color=(.9,.1,.1),width=.6)
                page.insert_text((box[0],box[1]+1),f'[{i}]',fontsize=5.5,color=(.9,.1,.1))
        page.get_pixmap(dpi=130).save(out/'pages'/f'p{n:02}.png')
    # Four pages to an image keep the layout check quick; pages/ has full size.
    shots = sorted((out/'pages').glob('*.png'))
    for k in range(0,len(shots),4):
        board = fitz.open().new_page(width=1980,height=660)
        for i,shot in enumerate(shots[k:k+4]):
            board.insert_image(fitz.Rect(495*i,0,495*i+495,660),filename=shot)
        board.get_pixmap(dpi=72).save(out/'overview'/f'o{k//4+1:02}.png')
    open_items = [(i,t) for i,t in info['tasks'].items() if t['kind']!='footnote' and not answered(c.get('items',{}).get(i,{})) and not c.get('items',{}).get(i,{}).get('with')]
    listing, sheet, y, number = [], None, 0, 0
    def flush():
        if sheet is not None:
            sheet[0].set_cropbox(fitz.Rect(0,0,600,min(y+4,840)))
            sheet[0].get_pixmap(dpi=150).save(out/'sheets'/f's{number:02}.png')
    for i,t in open_items:
        # Show the whole column so that nothing beside the equation is cut off.
        page, box = doc[t['page']-1].rect, t['box']
        half = page.width/2
        left, right = (box[0]-8,box[2]+8) if box[0]<half-20 and box[2]>half+20 else (half+2,page.x1-20) if box[0]>=half-12 else (20,half+2)
        clip = fitz.Rect(min(left,box[0]-4),box[1]-14,max(right,box[2]+4),box[3]+14) & page
        scale = min(570/clip.width,2.1,780/clip.height)
        need = clip.height*scale+18
        if sheet is None or y+need>836:
            flush()
            sheet, y, number = fitz.open(), 4, number+1
            sheet.new_page(width=600,height=842)
        sheet[0].insert_text((8,y+9),f'{i}   PDF page {t["page"]}',fontsize=9,color=(.8,0,0))
        sheet[0].show_pdf_page(fitz.Rect(8,y+13,8+clip.width*scale,y+13+clip.height*scale),doc,t['page']-1,clip=clip)
        listing.append(f"### `{i}`（{t['kind']}，PDF 第 {t['page']} 页，s{number:02}.png）\n\n```text\n{t['text']}\n```\n")
        y += need
    flush()
    words = [h for h in info['hyphens'] if not c.get('hyphens',{}).get(h,'').strip()]
    feet = [f"- `{i}`（PDF 第 {t['page']} 页，TXT 第 {t['line']} 行）：{t['text']}" for i,t in info['tasks'].items() if t['kind']=='footnote']
    body = GUIDE.format(key=r['key'],answers=path.relative_to(clean.ROOT).as_posix(),
                        pages='待核对页：'+('、'.join(map(str,pages)) or '无'),
                        items='\n'.join(listing) or '无', hyphens='、'.join(f'`{w}`' for w in words) or '无')
    if feet:
        body += '\n## 须由用户决定的脚注\n\n向用户展示原文，按其答复在 `footnotes` 中填写 `keep` 或 `delete`。\n\n'+'\n'.join(feet)+'\n'
    doubts = [f'- 第 {n[0]} 页，{n[2]}：{n[3]}' for n in notes if len(n)>3 and any(k in n[2] for k in ('成段文字','推定','字号较小','表格内容'))]
    if doubts:
        body = body.replace('\n待核对页：','\n下列判断由程序作出，须优先对照原页：\n\n'+'\n'.join(doubts)+'\n\n待核对页：',1)
    (out/'tasks.md').write_text(body,encoding='utf8')
    print(f"{r['key']}：任务清单见 {(out/'tasks.md').relative_to(clean.ROOT).as_posix()}")
    print(f"{r['key']}：待核对 {len(pages)} 页、{len(open_items)} 条公式（{number} 张截图）、{len(words)} 个断词、{len(feet)} 条脚注")


def check(d, r, quiet=False):
    path, c, doc, text, notes, info = load(d,r)
    todo, person = [], []
    if not info['used']:
        raise ValueError('未定位正文，须人工核对')
    for n in r['review']:
        if '扫描页未进入' in n[2]:
            person.append(f'第 {n[0]} 页缺少正文，须人工补录')

    if (d/r['txt']).read_bytes()!=text.encode():
        todo.append('TXT 与核对结果不同，请运行 apply')
    if not c.get('title','').strip():
        todo.append('title 未填写，请按论文首页核实完整题名')
    elif c['title'] != r['title']:
        todo.append('核实后的题名尚未写入，请运行 apply')
    last = min(max(p for _,p,_,_ in info['used'])+1,len(doc))
    todo += [f'第 {n} 页版面未核对' for n in range(1,last+1) if not page_done(c.get('pages',{}).get(str(n),{}))]
    items = c.get('items',{})
    for i,t in info['tasks'].items():
        if t['kind']=='footnote':
            person.append(f"脚注 {i}（PDF 第 {t['page']} 页，TXT 第 {t['line']} 行）待用户决定：{t['text']}")
            continue
        a = items.get(i)
        joined = [j for j,b in items.items() if b.get('with')==i and j in info['tasks'] and j!=i]
        if joined:
            t = dict(t,pieces=t['pieces']+[p for j in joined for p in info['tasks'][j]['pieces']])
        if a is not None and a.get('with'):
            other = items.get(a['with'],{})
            if a['with'] not in info['tasks'] or a['with']==i or not other.get('text') or t['kind']!='formula':
                todo.append(f"公式 {i} 的 with 指向 {a['with']}，但该任务没有填写 text")
            continue
        if not a or not answered(a):
            todo.append(f"公式 {i}（第 {t['page']} 页）未核对")
            continue
        gap = difference(t,a)
        if gap and not a.get('note','').strip():
            todo.append(f"公式 {i}（第 {t['page']} 页）与 PDF 字符不符：{gap}。请重看截图；确认无误时在 note 中说明原因")
        shape = structure(t,a)
        if shape and not a.get('note','').strip():
            todo.append(f"公式 {i}（第 {t['page']} 页）结构不符：{shape}。请重看截图；确认无误时在 note 中说明原因")
        if a.get('uncertain'):
            person.append(f"公式 {i}（第 {t['page']} 页）：{a['uncertain']}")
    todo += [f'答案 {i} 没有对应任务，版面改动后须重新核对' for i in items if i not in info['tasks']
             and not any(i in p['ids'] for t in info['tasks'].values() for p in t['pieces']) and not items[i].get('fixes')]
    todo += [f'断词 {h} 未核对' for h in info['hyphens'] if not c.get('hyphens',{}).get(h,'').strip()]
    todo += [f'{n[2]}：{n[3]}' for n in notes if n[2].startswith('核对配置中的')]
    todo += [f'{g}，请补全或在 gaps 中说明原因' for g in numbering(text) if not c.get('gaps',{}).get(g,'').strip()]
    if re.search('[\ue000-\uf8ff\ufffd]',text):
        todo.append('TXT 仍有无法识别的字符')
    state = 1 if todo else 2 if person else 0
    r['status'] = STATE[state]
    r['pending'] = todo + person
    clean.atomic_write(d/'record.json',json.dumps(r,ensure_ascii=False,indent=2).encode())
    done = [i for i,t in info['tasks'].items() if t['kind']!='footnote' and i in items]
    removed = [n[3] for n in notes if '已删除' in n[2] and len(n)>3]
    report = [f"# {r['key']} 清洗报告",'',f"- 题名：{c.get('title') or r['title']}",f'- 状态：{STATE[state]}',f'- 日期：{date.today()}',
              f"- 原 PDF：{len(doc)} 页；正文提取至第 {max(p for _,p,_,_ in info['used'])} 页",
              f"- 章节标题：{sum(k=='标题' for *_,k in info['used'])} 个",
              f"- 版面核对：{len(c.get('pages',{}))} 页",f'- 公式核对：{len(done)} 条，其中更正 {sum(bool({"text","fixes"} & set(items[i])) for i in done)} 条',
              f"- 断词核对：{len(c.get('hyphens',{}))} 处",f'- 清洗后词次：{clean.count_words(text)}（口径见 README 第 9 节）',
              '- 删除的文末部分：'+('、'.join(removed) or '无'),'- 公式及上下标由 AI 对照页面图像核对，不等同于人工校对。']
    explained = [f"{i}：{a['note']}" for i,a in items.items() if a.get('note')]+[f'{k}：{v}' for k,v in c.get('gaps',{}).items()]
    for name,rows in (('尚未完成',todo),('待人工确认',person),('核对说明',explained)):
        if rows:
            report += ['',f'## {name}','']+['- '+x for x in rows]
    (d/'清洗报告.md').write_text('\n'.join(report)+'\n',encoding='utf8')
    if not quiet:
        print(f"{r['key']}：{STATE[state]}")
        for x in todo+person:
            print('  -',x)
    return state


def apply(d, r):
    path, c, doc, text, notes, info = load(d,r)
    target = d/r['txt']
    if r.get('clean_sha256') and clean.digest(target)!=r['clean_sha256']:
        raise SystemExit(f"{r['key']}：TXT 曾被直接修改，未覆盖。请先把修改写入 {path.name}，再删除 record.json 中的 clean_sha256")
    if not text.strip():
        raise ValueError('核对后正文为空，未覆盖')
    if c.get('title') and c['title']!=r['title']:
        r['title'] = c['title']
        name = clean.safe_name(c['title'],d,r['key'])+'.txt'
        raw = clean.OUT/('【未清洗】'+r['journal'])/str(r['year'])/str(r['number'])
        if name!=r['txt']:
            if len(name.encode())>255 or (d/name).exists() or (raw/name).exists():
                raise SystemExit(f"{r['key']}：无法改名为 {name}")
            target.rename(d/name)
            try:
                (raw/r['txt']).rename(raw/name)
            except OSError:
                (d/name).rename(target)
                raise
            r['txt'] = name
    r['status'] = STATE[1]
    clean.atomic_write(d/r['txt'],text.encode())
    r['clean_sha256'] = clean.digest(d/r['txt'])
    r['review'] = [n for n in r['review'] if any(k in n[2] for k in ('OCR','扫描','图片内','长度上限'))] + notes
    clean.atomic_write(d/'record.json',json.dumps(r,ensure_ascii=False,indent=2).encode())


if __name__=='__main__':
    clean.console()
    if len(sys.argv)<2 or sys.argv[1] not in ('prepare','apply','check'):
        raise SystemExit(__doc__)
    states = []
    selected = papers(sys.argv[2:])
    if not selected:
        raise SystemExit('没有归档记录，请先运行清洗程序')
    titles = {}
    for d,r in selected:
        try:
            clean.verify(d,r)
            titles[r['key']] = r['title']
            full = reviewed.find(r['sha256'])
            if full and 'abstract' in full:
                if clean.digest(d/r['txt'])!=r.get('clean_sha256'):
                    raise ValueError('已核对的清洗文本发生变化，请复核')
                print(f"{r['key']}：已采用完整核对配置，无需处理")
                continue
            if not any(p.get_text().strip() for p in fitz.open(d/r['pdf'])):
                print(f"{r['key']}：扫描件，须全文人工清洗")
                states.append(2)
                continue
            if sys.argv[1]=='prepare':
                prepare(d,r)
            else:
                if sys.argv[1]=='apply':
                    apply(d,r)
                states.append(check(d,r))
        except (ValueError,OSError,KeyError,TypeError,AttributeError,SystemExit) as exc:
            if sys.argv[1] in ('check','apply'):
                saved = json.loads((d/'record.json').read_text(encoding='utf8'))
                saved.update(status=STATE[1],pending=[str(exc)])
                clean.atomic_write(d/'record.json',json.dumps(saved,ensure_ascii=False,indent=2).encode())
            print(f"{r['key']} 核对失败，请检查文件和配置：{exc}")
            states.append(1)
    if sys.argv[1] in ('apply','check'):
        try:
            clean.index(titles)
        except (ValueError,OSError,KeyError,clean.zipfile.BadZipFile) as exc:
            raise SystemExit(f'台账更新失败，请检查文件是否被占用或损坏：{exc}')
    sys.exit(1 if 1 in states else 2 if 2 in states else 0)
