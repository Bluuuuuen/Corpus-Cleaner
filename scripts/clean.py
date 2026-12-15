"""Local first-pass academic corpus builder."""
import json, re, hashlib, os, shutil, sys
from pathlib import Path
from collections import Counter
import pymupdf as fitz
from openpyxl import Workbook, load_workbook
from words import count_words

ROOT = Path(__file__).resolve().parents[1]
IN = ROOT / 'input'
OUT = ROOT / 'output'
BOOK = OUT / '元信息统计.xlsx'
HEAD = ['语料收集者','序号','论文名称','发表时间','期刊名称','字数/词数(未清洗)','字数/词数(清洗后)','属性','细分领域','备注','清洗后字符数（不含空白）','归档编号']
END = re.compile(r'^(?:\d+[.)]?\s+)?(?:references|bibliography|参考文献|appendices|appendix(?:\s+[A-Z0-9])?|附录[A-Z0-9]?)(?:[.:：]\s*.*)?$',re.I)
REVIEW = re.compile(r'^(?:[¹²³⁴⁵⁶⁷⁸⁹]|(?:\d+[.)]?\s+)?(?:acknowledg|credit\b|declaration|funding|data availability|author contributions|conflicts? of interest|supplementary|致谢|基金|利益冲突))',re.I)

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def extract(pdf):
    pages, raw, notes = [], [], []
    with fitz.open(pdf) as doc:
        first = doc[0].get_text('dict',flags=fitz.TEXTFLAGS_TEXT)
        spans = [s for b in first['blocks'] for l in b['lines'] for s in l['spans'] if s['text'].strip()]
        size = max((s['size'] for s in spans),default=0)
        guess = ' '.join(s['text'].strip() for s in spans if s['size']>=size*.94)
        title = (doc.metadata.get('title') or guess or pdf.stem).strip()
        for n,page in enumerate(doc,1):
            text = page.get_text()
            lines = page.get_text(sort=True)
            images = page.get_image_info()
            if images or not text.strip():
                try:
                    tp = page.get_textpage_ocr(language=os.getenv('OCR_LANG','eng'),full=not text.strip())
                    enriched = page.get_text(textpage=tp)
                    if not text.strip():
                        lines = enriched
                        text = enriched
                    elif enriched.startswith(text):
                        text = enriched
                    else:
                        raise ValueError('OCR 排序与文字层不一致')
                    notes.append([n,None,'OCR 结果需核对'])
                except Exception as e:
                    notes.append([n,None,'图中文字未补齐 '+str(e)])
            raw.append(text)
            pages.append([x.strip() for x in lines.splitlines() if x.strip()])
    if not any(pages):
        raise ValueError('无可提取文字，请安装 Tesseract 和语言包')
    edges = Counter(x for p in pages for x in set(p[:2]+p[-2:]))
    body, started, done = [], False, False
    has_abs = any(re.match(r'^(?:a\s*b\s*s\s*t\s*r\s*a\s*c\s*t\b|摘要)',x,re.I) for p in pages for x in p)
    if not has_abs:
        notes.append([1,1,'未定位摘要，保留前置信息待核'])
    for n,p in enumerate(pages,1):
        for i,x in enumerate(p):
            if done:
                break
            if (i<2 or i>=len(p)-2) and (edges[x]>=3 or x.isdecimal()):
                continue
            if not started and has_abs:
                m = re.match(r'^(?:a\s*b\s*s\s*t\s*r\s*a\s*c\s*t\b|摘要)\s*[:：]?\s*(.*)',x,re.I)
                if not m:
                    continue
                started = True
                body.append('Abstract')
                x = m[1]
                if not x:
                    continue
            if END.fullmatch(x) or re.match(r'^(?:Appendix [A-Z]|附录[A-Z])\s+[A-Z\u4e00-\u9fff]',x):
                notes.append([n,None,'截断位置请核对',x])
                done = True
                break
            if re.match(r'^(?:key\s*words?\s*[:：]|关键词[:：]|(?:fig(?:ure)?\.?|table)\s*\d+[.:])',x,re.I):
                continue
            if REVIEW.match(x):
                notes.append([n,len(body)+1,'待确认，保留',x])
            body.append(x)
    if not body or body==['Abstract']:
        raise ValueError('正文为空，请核对版面')
    return title, '\f\n'.join(raw), '\n'.join(body)+'\n', notes

def build(pdf):
    match = re.fullmatch(r'([A-Za-z0-9_-]+)\+(\d{4})-([1-9]\d*)',pdf.stem)
    if not match:
        raise ValueError('需按 DEMO+2026-1.pdf 命名')
    j,y,k = match.groups()
    directory = OUT/j/y/k
    rawdir = OUT/('【未清洗】'+j)/y/k
    if directory.exists() or rawdir.exists():
        dest = directory/pdf.name
        if dest.exists() and digest(dest)==digest(pdf) and (directory/'record.json').exists():
            return
        raise ValueError('编号冲突或上次输出不完整，未覆盖')
    title,raw,clean,review = extract(pdf)
    name = re.sub(r'[\W_]+',' ',title).strip()[:80].strip() or pdf.stem
    directory.mkdir(parents=True)
    rawdir.mkdir(parents=True)
    shutil.copyfile(pdf,directory/pdf.name)
    assert digest(pdf)==digest(directory/pdf.name)
    for d,t in [(directory,clean),(rawdir,raw)]:
        (d/(name+'.txt')).write_bytes(t.encode())
    record = dict(title=title, journal=j, year=int(y), number=int(k), key=pdf.stem,
                  pdf=pdf.name, txt=name+'.txt', sha256=digest(pdf),
                  raw_sha256=digest(rawdir/(name+'.txt')), review=review)
    (directory/'record.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')

def index():
    book = load_workbook(BOOK) if BOOK.exists() else Workbook()
    sheet = book.worksheets[0]
    sheet.title = '中英对应'
    if '细分领域' not in book.sheetnames:
        book.create_sheet('细分领域').append(['请填写自己的分类列表'])
    old = {r[11]:r for r in sheet.iter_rows(min_row=2,values_only=True) if len(r)>=12 and r[11]}
    data = []
    for path in OUT.glob('*/*/*/record.json'):
        r = json.loads(path.read_text(encoding='utf8'))
        d = path.parent
        raw = OUT/('【未清洗】'+r['journal'])/d.parent.name/d.name/r['txt']
        if digest(raw)!=r['raw_sha256'] or digest(d/r['pdf'])!=r['sha256']:
            raise ValueError('原始文件变化 '+str(d))
        clean = (d/r['txt']).read_text(encoding='utf8')
        data.append((r,raw.read_text(encoding='utf8'),clean))
    if set(old)-{r['key'] for r,_,_ in data}:
        raise ValueError('历史记录缺失，停止覆盖台账')
    sheet.delete_rows(1,sheet.max_row)
    sheet.append(HEAD)
    for i,(r,raw,clean) in enumerate(sorted(data,key=lambda t:(t[0]['journal'],-t[0]['year'],t[0]['number'])),1):
        row = [os.getenv('COLLECTOR',''),i,r['title'],r['year'],r['journal'],count_words(raw),count_words(clean),'论文','','核对题名、期刊全称、分类及 record.json',sum(not c.isspace() for c in clean),r['key']]
        if r['key'] in old:
            for col in (0,2,4,8,9):
                row[col] = old[r['key']][col]
        sheet.append(row)
        for cell in sheet[i+1]:
            if cell.data_type=='f':
                cell.data_type='s'
    sheet.freeze_panes='C2'
    for col,width in zip('ABCDEFGHIJKL',[16,8,60,12,32,22,22,10,24,44,30,22]):
        sheet.column_dimensions[col].width=width
    tmp = BOOK.with_suffix('.tmp.xlsx')
    book.save(tmp)
    assert load_workbook(tmp).worksheets[0].max_row==len(data)+1
    tmp.replace(BOOK)
    print('已登记',len(data),'篇，请检查各篇 record.json 和元信息表。')

if __name__=='__main__':
    IN.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    seen = set()
    errors = []
    while True:
        batch = [p for p in IN.rglob('*') if p.is_file() and p.suffix.lower()=='.pdf' and p not in seen]
        if not batch:
            break
        for pdf in batch:
            seen.add(pdf)
            try:
                build(pdf)
            except Exception as e:
                errors.append(f'{pdf.name}  {e}')
        index()
    if not seen:
        index()
    (OUT/'errors.log').write_text('\n'.join(errors),encoding='utf8')
    print(*errors,sep='\n')
    sys.exit(bool(errors))
