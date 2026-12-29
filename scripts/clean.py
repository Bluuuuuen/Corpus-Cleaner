"""Local first-pass academic corpus builder."""
import tempfile, zipfile
from collections import Counter
import json, re, hashlib, os, shutil, sys, unicodedata
from pathlib import Path
import pymupdf as fitz
from openpyxl import Workbook, load_workbook
from words import count_words
from layout import LIGATURES, rebuild
import reviewed
import ocr_setup

ocr_setup.configure()

ROOT = Path(__file__).resolve().parents[1]
IN = ROOT / 'input'
OUT = ROOT / 'output'
BOOK = OUT / '元信息统计.xlsx'
HEAD = ['语料收集者','序号','论文名称','发表时间','期刊名称','字数/词数(未清洗)','字数/词数(清洗后)','属性','细分领域','备注','清洗后字符数（不含空白）','归档编号']

def console():
    """Print Chinese on any terminal, including older Windows code pages."""
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,'reconfigure'):
            stream.reconfigure(encoding='utf8',errors='replace')

def digest(p):
    with p.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def atomic_write(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(content)
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def verify(d,r):
    raw = OUT/('【未清洗】'+r['journal'])/d.parent.name/d.name/r['txt']
    gone = [str(p.relative_to(OUT)) for p in (raw,d/r['pdf'],d/r['txt']) if not p.is_file()]
    if gone:
        raise ValueError('输出文件缺失，未更新台账：'+'、'.join(gone))
    if digest(raw)!=r['raw_sha256'] or digest(d/r['pdf'])!=r['sha256']:
        raise ValueError('原始文件变化 '+str(d))
    return raw

def title_of(doc):
    """The title as printed; file metadata is used only if the page confirms it."""
    page = doc[0]
    letters = lambda t: re.sub(r'[\W_]','',unicodedata.normalize('NFKC',t)).lower()
    rows = []
    for b in page.get_text('dict',flags=fitz.TEXTFLAGS_TEXT)['blocks']:
        for l in b['lines']:
            spans = [s for s in l['spans'] if s['text'].strip()]
            label = re.fullmatch(r'(?:research |original |mini |full )*(?:article|review|paper|communication|open(?: access)?)',''.join(s['text'] for s in spans).strip(),re.I)
            if spans and not label and abs(l['dir'][1])<.1:
                rows.append((round(max(s['size'] for s in spans),1),l['bbox'],''.join(s['text'] for s in l['spans']).strip()))
    amount = Counter()
    for size,_,t in rows:
        amount[size] += len(t)
    usual = amount.most_common(1)[0][0] if amount else 0
    printed = short = ''
    for size in sorted((z for z in amount if z>usual*1.1),reverse=True):
        # The largest type may be a journal name or a label such as OPEN.
        lines = [r for r in rows if r[0]>=size*.94 and r[0]<=size*1.02]
        lines.sort(key=lambda r:(round(r[1][1]/4),r[1][0]))
        text = ''
        for _,_,t in lines:
            text = text[:-1]+t if text.endswith('\u00ad') else text+t if re.search(r'\w[-–]$',text) else text+' '+t
        text = re.sub(r'\s+',' ',text.replace('\u00ad','').translate(LIGATURES)).strip()
        if len(text.split())>3 and len(text)>20:
            printed = text
            break
        if len(text.split())>1:
            short = short or text
    printed = printed or short
    stored = re.sub(r'\s+',' ',doc.metadata.get('title') or '').strip()
    known = len(stored.split())>3 and letters(stored) in letters(page.get_text()) and not re.search(r'&\w+;|<\w+>|^doi',stored)
    longer = printed and letters(stored).startswith(letters(printed))
    return stored if (known or longer) and letters(stored)!=letters(printed) else printed or stored


def extract(pdf):
    raw, notes, scanned, unread = [], [], [], []
    with fitz.open(pdf) as doc:
        title = title_of(doc) or pdf.stem
        for n,page in enumerate(doc,1):
            text = page.get_text()
            if not text.strip():
                scanned.append(n)
            images = page.get_image_info()
            if images or not text.strip():
                try:
                    tp = page.get_textpage_ocr(dpi=300 if not text.strip() else 72,language=os.getenv('OCR_LANG','eng'),full=not text.strip())
                    enriched = page.get_text(textpage=tp)
                    if not text.strip():
                        text = enriched
                    elif enriched.startswith(text):
                        text = enriched
                    else:
                        raise ValueError('OCR 排序与文字层不一致')
                    notes.append([n,None,'OCR 结果需核对'])
                except Exception as e:
                    unread.append((n,str(e)))
            raw.append(text)
        for reason in dict.fromkeys(e for _,e in unread):
            where = [n for n,e in unread if e==reason]
            notes.append([where[0],None,'未清洗文本缺少图片内的文字',f"第 {'、'.join(map(str,where))} 页；{reason}"])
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

NAME = re.compile(r'([A-Za-z0-9_-]+)\+([0-9]{4})-([1-9][0-9]*)')

def advice(stem):
    """Explain why a file name is rejected and suggest a valid one if possible."""
    text = unicodedata.normalize('NFKC',stem).replace('–','-').replace('—','-').replace('−','-')
    tidy = re.sub(r'\s*([+-])\s*',r'\1',text.strip())
    tidy = re.sub(r'^([A-Za-z0-9_-]+?)[\s_-]+((?:19|20)\d{2}-\d+)$',r'\1+\2',tidy)
    tidy = re.sub(r'-0+([1-9]\d*)$',r'-\1',tidy)
    tidy = re.sub(r'^([A-Za-z0-9_ -]+)\+',lambda m:m[1].replace(' ','')+'+',tidy)
    if NAME.fullmatch(tidy):
        return f'文件名不符合规则，建议改为 {tidy}.pdf'
    if re.search('[\u3400-\u9fff]',text):
        return '文件名不符合规则：期刊简称不能含中文。格式为 期刊简称+年份-编号.pdf，如 IJMTM+2026-1.pdf'
    return '文件名不符合规则。格式为 期刊简称+年份-编号.pdf，如 IJMTM+2026-1.pdf'

def build(pdf):
    match = NAME.fullmatch(pdf.stem)
    if not match:
        raise ValueError(advice(pdf.stem))
    j,y,k = match.groups()
    directory = OUT/j/y/k
    rawdir = OUT/('【未清洗】'+j)/y/k
    if directory.exists() or rawdir.exists():
        dest = directory/pdf.name
        if dest.exists() and digest(dest)==digest(pdf) and (directory/'record.json').exists():
            return
        if dest.exists() and digest(dest)!=digest(pdf):
            raise ValueError('编号已被另一篇论文使用，请换一个编号')
        raise ValueError(f'上次输出不完整，未覆盖。请检查 output/{j}/{y}/{k}，确认无需保留后将该文件夹及【未清洗】中的同名文件夹移走，再重新运行')
    title,raw,clean,review = extract(pdf)
    name = safe_name(title,directory,pdf.stem,review)
    return save_paper(pdf,directory,rawdir,j,y,k,title,name,raw,clean,review)


def safe_name(title,directory,key,review=None):
    rawdir = OUT/('【未清洗】'+directory.parent.parent.name)/directory.parent.name/directory.name
    name = filename(title) or key
    if re.fullmatch(r'(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',name,re.I):
        name = '_'+name
    # Windows also limits the whole path unless long paths are enabled.
    room = 255-len(str(rawdir))-len('/.txt') if os.name=='nt' else 255
    if room<40:
        raise ValueError('工具所在文件夹的路径过长，请移到较短的路径，如 C:\\Corpus')
    too_long = lambda n: len((n+'.txt').encode())>255 or len(n)>room
    if too_long(name):
        while too_long(name):
            name = name[:-1].rstrip()
        if review is not None:
            review.append([1,None,'题名超出系统文件名长度上限，文件名已缩短'])
    return name


def save_paper(pdf,directory,rawdir,j,y,k,title,name,raw,clean,review):
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        stage = Path(tmp)
        dest, source = stage/'paper',stage/'raw'
        write_paper(pdf,dest,source,j,y,k,title,name,raw,clean,review)
        directory.parent.mkdir(parents=True,exist_ok=True)
        rawdir.parent.mkdir(parents=True,exist_ok=True)
        source.rename(rawdir)
        try:
            dest.rename(directory)
        except Exception:
            rawdir.rename(source)
            raise


def write_paper(pdf,directory,rawdir,j,y,k,title,name,raw,clean,review):
    directory.mkdir(parents=True)
    rawdir.mkdir(parents=True)
    shutil.copyfile(pdf,directory/pdf.name)
    if digest(pdf)!=digest(directory/pdf.name):
        raise ValueError('PDF 复制校验失败')
    for d,t in [(directory,clean),(rawdir,raw)]:
        (d/(name+'.txt')).write_bytes(t.encode())
    record = dict(title=title, journal=j, year=int(y), number=int(k), key=pdf.stem,
                  pdf=pdf.name, txt=name+'.txt', sha256=digest(pdf),
                  raw_sha256=digest(rawdir/(name+'.txt')), clean_sha256=digest(directory/(name+'.txt')),
                  status='已采用完整核对配置' if any('已采用人工核对' in n[2] for n in review) else '初稿，待核对', review=review)
    (directory/'record.json').write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf8')

def index(previous_titles=None):
    book = load_workbook(BOOK) if BOOK.exists() else Workbook()
    sheet = book['中英对应'] if '中英对应' in book.sheetnames else book.worksheets[0]
    if BOOK.exists() and tuple(c.value for c in sheet[1][:12])!=tuple(HEAD):
        raise ValueError('台账表头已变更，请核对 A–L 列，原文件保留')
    sheet.title = '中英对应'
    if '细分领域' not in book.sheetnames:
        book.create_sheet('细分领域').append(['请填写自己的分类列表'])
    old = {}
    for row in sheet.iter_rows(min_row=2,values_only=True):
        if all(x is None for x in row):
            continue
        if not row[11] or row[11] in old:
            raise ValueError('台账归档编号为空或重复，原文件保留')
        old[row[11]]=row
    extra = [c.value for c in sheet[1][12:]]
    data = []
    for path in OUT.glob('*/*/*/record.json'):
        r = json.loads(path.read_text(encoding='utf8'))
        d = path.parent
        raw = verify(d,r)
        if r.get('clean_sha256') and r['clean_sha256'] != digest(d/r['txt']):
            r['status']='TXT 已变动，待复核'
        clean = (d/r['txt']).read_text(encoding='utf8')
        data.append((r,raw.read_text(encoding='utf8'),clean))
    if set(old)-{r['key'] for r,_,_ in data}:
        raise ValueError('历史记录缺失，停止覆盖台账')
    sheet.delete_rows(1,sheet.max_row)
    sheet.append(HEAD+extra)
    for i,(r,raw,clean) in enumerate(sorted(data,key=lambda t:(t[0]['journal'],-t[0]['year'],t[0]['number'])),1):
        row = [os.getenv('COLLECTOR',''),i,r['title'],r['year'],r['journal'],count_words(raw),count_words(clean),'论文','','核对题名、期刊全称、分类及 record.json',sum(not c.isspace() for c in clean),r['key']]
        if r['key'] in old:
            for col in (0,2,4,8,9):
                if col==2 and old[r['key']][col]==(previous_titles or {}).get(r['key']):
                    continue
                row[col] = old[r['key']][col]
            row.extend(old[r['key']][12:])
        sheet.append(row)
        for cell in sheet[i+1]:
            if cell.data_type=='f':
                cell.data_type='s'
    from openpyxl.styles import Font, PatternFill
    for cell in sheet[1]:
        cell.font = Font(bold=True,color='FFFFFF')
        cell.fill = PatternFill('solid',fgColor='155E63')
    sheet.auto_filter.ref = sheet.dimensions
    sheet.freeze_panes='C2'
    for col,width in zip('ABCDEFGHIJKL',[16,8,60,12,32,22,22,10,24,44,30,22]):
        sheet.column_dimensions[col].width=width
    tmp = BOOK.with_suffix('.tmp.xlsx')
    book.save(tmp)
    check = load_workbook(tmp,read_only=True)
    try:
        if check['中英对应'].max_row!=len(data)+1:
            raise ValueError('写入行数不符，已保留原表')
    finally:
        check.close()
    tmp.replace(BOOK)
    from report import dashboard
    dashboard(OUT,data)
    missing = [r['key'] for r,_,_ in data if any('缺少图片' in n[2] for n in r['review'])]
    if missing:
        print(f'注意：{len(missing)} 篇原文未完整提取图中文字，详见批次概览。请检查 OCR 语言包。')
    return [(r['key'],r['status']) for r,_,_ in data]

def summary(states, errors, seen):
    """Say plainly which texts are ready and what to do with the drafts."""
    if not seen:
        print('input 文件夹中没有 PDF。请放入按 期刊简称+年份-编号.pdf 命名的论文后重新运行。')
    ready = ('已采用完整核对配置','已完成核对')
    drafts = [k for k,s in states if s not in ready]
    if states:
        print('可打开 output/批次概览.html 搜索、筛选和复核。')
    print(f'\n共登记 {len(states)} 篇：已核对 {len(states)-len(drafts)} 篇，初稿 {len(drafts)} 篇。结果在 output 文件夹。')
    if drafts:
        print('初稿：'+'、'.join(drafts[:20])+(' 等' if len(drafts)>20 else ''))
        print('【注意】初稿中的公式和断词尚未核对，不能直接作为正式语料。')
        print('下一步：用能运行命令并查看图片的 AI 工具打开本文件夹，输入：')
        print('  请阅读 SKILL.md，处理 input 中的论文，逐页逐条核对，直至 review.py check 通过。')
    if errors:
        print(f'\n未处理 {len(errors)} 个文件：')
        print(*('  '+e for e in errors),sep='\n')

if __name__=='__main__':
    console()
    IN.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    seen, errors, states = set(), [], []
    while True:
        batch = sorted(p for p in IN.rglob('*') if p.is_file() and p.suffix.lower()=='.pdf' and not p.name.startswith('._') and p not in seen)
        if not batch:
            break
        for pdf in batch:
            seen.add(pdf)
            print('处理',pdf.name,flush=True)
            try:
                build(pdf)
            except Exception as e:
                errors.append(f'{pdf.name}：{e}')
    try:
        states = index()
    except PermissionError:
        errors.append('元信息统计.xlsx：文件正被占用，请关闭 Excel 后重新运行')
    except (ValueError,zipfile.BadZipFile,OSError,KeyError) as e:
        errors.append(f'元信息统计.xlsx：{e}')
    (OUT/'errors.log').write_text('\n'.join(errors),encoding='utf8')
    summary(states,errors,seen)
    sys.exit(bool(errors))
