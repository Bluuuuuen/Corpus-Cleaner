"""Local first-pass academic corpus builder."""
import json, re, hashlib, os, shutil, sys
from pathlib import Path
import pymupdf as fitz
from openpyxl import Workbook, load_workbook
from words import count_words
from layout import rebuild
import reviewed

ROOT = Path(__file__).resolve().parents[1]
IN = ROOT / 'input'
OUT = ROOT / 'output'
BOOK = OUT / '元信息统计.xlsx'
HEAD = ['语料收集者','序号','论文名称','发表时间','期刊名称','字数/词数(未清洗)','字数/词数(清洗后)','属性','细分领域','备注','清洗后字符数（不含空白）','归档编号']

def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def extract(pdf):
    raw, notes, scanned = [], [], []
    with fitz.open(pdf) as doc:
        first = doc[0].get_text('dict',flags=fitz.TEXTFLAGS_TEXT)
        spans = [s for b in first['blocks'] for l in b['lines'] for s in l['spans'] if s['text'].strip()]
        size = max((s['size'] for s in spans),default=0)
        guess = ' '.join(s['text'].strip() for s in spans if s['size']>=size*.94)
        title = (doc.metadata.get('title') or guess or pdf.stem).strip()
        for n,page in enumerate(doc,1):
            text = page.get_text()
            if not text.strip():
                scanned.append(n)
            images = page.get_image_info()
            if images or not text.strip():
                try:
                    tp = page.get_textpage_ocr(language=os.getenv('OCR_LANG','eng'),full=not text.strip())
                    enriched = page.get_text(textpage=tp)
                    if not text.strip():
                        text = enriched
                    elif enriched.startswith(text):
                        text = enriched
                    else:
                        raise ValueError('OCR 排序与文字层不一致')
                    notes.append([n,None,'OCR 结果需核对'])
                except Exception as e:
                    notes.append([n,None,'图中文字未补齐 '+str(e)])
            raw.append(text)
        if not any(x.strip() for x in raw):
            raise ValueError('无可提取文字，请安装 Tesseract 和语言包')
        if len(scanned)==len(raw):
            # A scan has no reliable coordinates for columns or scripts.
            clean = '\n'.join(x.strip() for t in raw for x in t.splitlines() if x.strip())+'\n'
            notes.append([1,1,'扫描件，仅输出 OCR 文字，须全文人工清洗'])
        else:
            config = reviewed.find(digest(pdf))
            if config and 'abstract' in config:
                clean, review = reviewed.convert(doc,config), [[None,None,'已采用人工核对的版面与公式']]
            else:
                clean, review, _ = rebuild(doc,reviewed.DEHYPHENATE,config)
                for old,new in (config or {}).get('replacements',{}).items():
                    if old not in clean:
                        review.append([None,None,'核对配置中的原文未匹配',old[:120]])
                    clean = clean.replace(old,new)
            notes += [[n,None,'扫描页未进入清洗文本，请人工补录'] for n in scanned]+review
    if not clean.strip() or clean.strip()=='Abstract':
        raise ValueError('正文为空，请核对版面')
    return title, '\f\n'.join(raw), clean, notes

def filename(title):
    """Keep the full title; replace only characters that file systems reject."""
    name = re.sub(r'\s*:\s*',' - ',title)
    name = re.sub(r'[<>"/\\|?*\x00-\x1f]',' ',name)
    return re.sub(r'\s+',' ',name).strip(' .')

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
    name = filename(title) or pdf.stem
    if len((name+'.txt').encode())>255:
        while len((name+'.txt').encode())>255:
            name = name[:-1].rstrip()
        review.append([1,None,'题名超出系统文件名长度上限，文件名已缩短'])
    directory.mkdir(parents=True)
    rawdir.mkdir(parents=True)
    shutil.copyfile(pdf,directory/pdf.name)
    assert digest(pdf)==digest(directory/pdf.name)
    for d,t in [(directory,clean),(rawdir,raw)]:
        (d/(name+'.txt')).write_bytes(t.encode())
    record = dict(title=title, journal=j, year=int(y), number=int(k), key=pdf.stem,
                  pdf=pdf.name, txt=name+'.txt', sha256=digest(pdf),
                  raw_sha256=digest(rawdir/(name+'.txt')), clean_sha256=digest(directory/(name+'.txt')),
                  status='已采用完整核对配置' if any('已采用人工核对' in n[2] for n in review) else '初稿，待核对', review=review)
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
