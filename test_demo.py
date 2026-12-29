"""Run an isolated smoke test without personal PDFs."""
import hashlib, json, shutil, tempfile, subprocess, sys
from pathlib import Path
import pymupdf, openpyxl

def sample(path):
    """One page with drawn marks: fractions, a radical, an overbar and an arrow."""
    doc = pymupdf.open()
    doc.set_metadata({'title':'Drawn marks'})
    page = doc.new_page()
    def put(x, y, text, size=8, font='helv'):
        page.insert_text((x,y),text,fontsize=size,fontname=font)
        return x+pymupdf.get_text_length(text,fontsize=size,fontname=font)
    line = lambda x0,x1,y: page.draw_line((x0,y),(x1,y),width=.4)
    put(38,100,'Abstract',9)
    put(38,120,'A short abstract about energy in this test paper.',7.2)
    put(38,200,'1. Introduction',8,'hebo')
    put(38,220,'The rate of the process is given by the equation')
    put(38,250,'k =')
    line(54,put(54,245,'a + b'),247.5)
    put(60,255.5,'c')
    put(270,250,'(1)')
    x = put(38,280,'where the mean velocity ')
    line(x,put(x,280,'U'),273.2)
    x = put(x+8,280,'is constant and A + B')
    page.draw_line((x+3,277.8),(x+14,277.8),width=.4)
    page.draw_polyline([(x+11,276.8),(x+14.5,277.8),(x+11,278.8)],closePath=True,fill=(0,0,0),width=.1)
    x = put(x+17,280,'C holds.')
    put(38,290,'This underlined sentence is not a fraction at all.')
    line(38,put(38,300,'and the text goes on below it.'),291.5)
    doc.save(path)

def other_layout(path):
    """Larger headings, an abstract without a label and a table in body-size type."""
    doc = pymupdf.open()
    page = doc.new_page()
    def put(y, text, size=9, font='helv', x=50):
        page.insert_text((x,y),text,fontsize=size,fontname=font)
    def lines(y, *texts):
        for i,t in enumerate(texts):
            put(y+i*11,t)
    put(60,'Hydrogen transport in thin polymer films',18,'hebo')
    put(82,'Ann Author and Ben Writer')
    lines(120,'This work studies how hydrogen moves through thin polymer films and why the rate depends on',
              'the thickness of the film. The measurements show that the rate falls as the films become',
              'thicker, and a simple model explains the trend for all of the films that were tested here.',
              'The findings help in choosing a film for storage tanks, pipes and other parts in daily use.')
    put(180,'Introduction',12,'hebo')
    lines(200,'Polymer films are used in many devices because they are light, cheap and easy to shape into',
              'parts. Their use with hydrogen is limited by leakage, which has been measured many times.')
    put(245,'Results and discussion',12,'hebo')
    lines(265,'The films were tested at room temperature and the results are listed in Table 1 for all of',
              'the samples. The rate falls with thickness, as the model in the previous section predicts.')
    put(300,'Table 1. Rates measured for the films.',8)
    for y in (306,320,346):
        page.draw_line((50,y),(500,y),width=.6)
    for y,row in ((316,('Sample','Thickness','Rate')),(331,('Film alpha','12','0.41')),(342,('Film beta','24','0.22'))):
        for x,t in zip((55,220,380),row):
            put(y,t,x=x)
    put(380,'Conclusions',12,'hebo')
    lines(400,'Thicker films leak less hydrogen, and the simple model gives the right trend for each film.')
    put(430,'Data availability',12,'hebo')
    lines(450,'The data are available from the authors on request.')
    put(480,'References',12,'hebo')
    put(500,'1. Author, A. An excluded reference. J. Test 1, 1-2 (2020).',7)
    doc.save(path)

if sys.argv[1:]==['sample']:
    folder = Path(__file__).parent/'input'
    folder.mkdir(exist_ok=True)
    sample(folder/'DEMO+2026-1.pdf')
    print('input/DEMO+2026-1.pdf')
    sys.exit()

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    shutil.copytree(Path(__file__).parent/'scripts',root/'scripts')
    (root/'input').mkdir()
    pdf = root/'input/DEMO+2026-1.pdf'
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((55,50),'Test paper',fontsize=20)
    page.insert_text((55,90),'Abstract\nHello, world!\n1. Introduction\nSee Appendix A.\nFunding\nGrant text\nAppendix A\nExcluded text')
    doc.save(pdf)

    # Two columns, a wrapped word, a real compound, a subscript, a caption and
    # a sentence that merely starts with "Appendix" at a line break.
    doc = pymupdf.open()
    doc.set_metadata({'title':'Low-carbon fuels: A two-column test'})
    page = doc.new_page()
    def put(x, y, text, size=8, font='helv'):
        page.insert_text((x,y),text,fontsize=size,fontname=font)
    put(38,60,'Low-carbon fuels',14)
    put(38,100,'ARTICLE INFO',9)
    put(200,100,'ABSTRACT',9)
    put(38,120,'Keywords: noise',6.4)
    put(200,120,'The abstract is wrapped over',7.2)
    put(200,130,'two lines.',7.2)
    put(38,200,'1. Introduction',8,'hebo')
    for i,t in enumerate(['The left column starts here and is recon-','ciled before the low-carbon text of low-','carbon fuels continues, as detailed in',
                          'Appendix A and Fig. 1 of the paper [1].']):
        put(38,220+i*10,t)
    put(38,300,'Fig. 1. Caption to remove.',7.2)
    put(307,200,'The right column follows the left one, as CO')
    put(307+pymupdf.get_text_length('The right column follows the left one, as CO',fontsize=8),201.5,'2',5.2)
    put(307,210,'is released.')
    put(307,240,'2. Conclusion',8,'hebo')
    put(307,260,'The last paragraph closes the article body.')
    put(307,290,'Acknowledgments',8,'hebo')
    put(307,310,'We thank everyone who helped with this work.')
    put(307,340,'References',8,'hebo')
    put(307,360,'[1] Excluded reference.',6.4)
    doc.save(root/'input/DEMO+2026-2.pdf')

    # A reviewed correction is applied only to the PDF it was made for.
    shutil.copyfile(root/'input/DEMO+2026-2.pdf',root/'input/DEMO+2026-3.pdf')
    doc = pymupdf.open(root/'input/DEMO+2026-3.pdf')
    doc.set_metadata({'title':'Reviewed paper'})
    doc.saveIncr()
    digest = hashlib.sha256((root/'input/DEMO+2026-3.pdf').read_bytes()).hexdigest()
    (root/'reviewed').mkdir()
    (root/'reviewed/a.json').write_text(json.dumps({'source_sha256':digest,'replacements':{'CO₂ is':'CO₂ was','absent text':'x'}}),encoding='utf8')

    def run():
        return subprocess.run([sys.executable,str(root/'scripts/clean.py')]).returncode
    assert run()==0
    assert run()==0
    out = root/'output'
    clean = (out/'DEMO/2026/1/Test paper.txt').read_text(encoding='utf8')
    assert clean=='Abstract\nHello, world!\n\n1. Introduction\nSee Appendix A.\n',repr(clean)
    assert 'Excluded' in (out/'【未清洗】DEMO/2026/1/Test paper.txt').read_text(encoding='utf8')
    clean = (out/'DEMO/2026/2/Low-carbon fuels - A two-column test.txt').read_text(encoding='utf8')
    assert clean==('Abstract\nThe abstract is wrapped over two lines.\n\n1. Introduction\n'
                   'The left column starts here and is reconciled before the low-carbon text of low-carbon fuels continues, '
                   'as detailed in Appendix A and Fig. 1 of the paper [1].\n'
                   'The right column follows the left one, as CO₂ is released.\n\n2. Conclusion\n'
                   'The last paragraph closes the article body.\n'),clean
    # The printed title wins over file metadata that the page does not confirm.
    other = (out/'DEMO/2026/3/Low-carbon fuels.txt').read_text(encoding='utf8')
    assert other==clean.replace('CO₂ is','CO₂ was')
    assert '未匹配' in (out/'DEMO/2026/3/record.json').read_text(encoding='utf8')
    s = openpyxl.load_workbook(out/'元信息统计.xlsx').active
    assert s.max_row==4 and s['G2'].value==8, list(s.values)

    def tool(*args):
        return subprocess.run([sys.executable,str(root/'scripts/tools.py'),*args],capture_output=True)
    assert tool('preflight').returncode==0
    assert tool('export',str(root/'empty')).returncode!=0
    assert not (root/'empty').exists()
    assert 'Test paper' in (out/'批次概览.html').read_text(encoding='utf8')
    book = openpyxl.load_workbook(out/'元信息统计.xlsx')
    book.active['M1']='自定义'
    book.active['M2']='我的备注'
    book.active['J2']='保留'
    book.save(out/'元信息统计.xlsx')

    # The review gate: nothing passes before every page and equation is answered.
    def review(*args):
        return subprocess.run([sys.executable,str(root/'scripts/review.py'),*args],capture_output=True,text=True,encoding='utf8')
    doc = pymupdf.open()
    doc.set_metadata({'title':'Equation test'})
    page = doc.new_page()
    put(38,100,'Abstract',9)
    put(38,120,'A short abstract about energy in this test paper.',7.2)
    put(38,200,'1. Introduction',8,'hebo')
    put(38,220,'The energy of the body at rest is given by')
    put(38,240,'E = mc')
    put(38+pymupdf.get_text_length('E = mc',fontsize=8),237,'2',5.2)
    put(270,240,'(1)')
    put(38,260,'where the symbols have their usual meaning here.')
    doc.save(root/'input/DEMO+2026-4.pdf')
    assert run()==0
    assert review('prepare','DEMO+2026-4').returncode==0
    folder = out/'DEMO/2026/4'
    assert list((folder/'review/overview').glob('*.png')) and list((folder/'review/sheets').glob('*.png'))
    path = root/'reviewed/DEMO+2026-4.json'
    answers = json.loads(path.read_text(encoding='utf8'))
    result = review('check','DEMO+2026-4')
    assert result.returncode==1 and '未核对' in result.stdout,result
    item = result.stdout.split('公式 ')[1].split('（')[0]
    answers.update(title='Equation test',pages={'1':{}},items={item:{'ok':False}})
    path.write_text(json.dumps(answers),encoding='utf8')
    invalid = review('check','DEMO+2026-4')
    assert invalid.returncode==1 and '版面未核对' in invalid.stdout and '公式 ' in invalid.stdout,invalid
    assert review('prepare','DEMO+2026-4').returncode==0
    assert list((folder/'review/sheets').glob('*.png'))
    answers.update(title='Equation test: renamed',pages={'1':{'ok':True}},items={item:{'text':'E = mv² (1)'}})
    path.write_text(json.dumps(answers),encoding='utf8')
    result = review('apply','DEMO+2026-4')
    assert result.returncode==1 and '字符不符' in result.stdout,result     # a wrong letter is caught
    answers['items'][item] = {'text':'E = mc² (1)','uncertain':'test'}
    path.write_text(json.dumps(answers),encoding='utf8')
    assert review('apply','DEMO+2026-4').returncode==2
    del answers['items'][item]['uncertain']
    path.write_text(json.dumps(answers),encoding='utf8')
    result = review('apply','DEMO+2026-4')
    assert result.returncode==0,result
    assert '\nE = mc² (1)\n' in (folder/'Equation test - renamed.txt').read_text(encoding='utf8')
    assert (folder/'清洗报告.md').exists()
    book = openpyxl.load_workbook(out/'元信息统计.xlsx')
    assert book.active['C5'].value=='Equation test: renamed'
    assert book.active['M2'].value=='我的备注' and book.active['J2'].value=='保留'
    # A layout of another publisher.
    other_layout(root/'input/DEMO+2026-6.pdf')
    assert run()==0
    text = (out/'DEMO/2026/6/Hydrogen transport in thin polymer films.txt').read_text(encoding='utf8')
    assert text.startswith('Abstract\nThis work studies') and text.rstrip().endswith('the right trend for each film.'),text
    assert [x for x in text.split('\n') if x and len(x)<30]==['Abstract','Introduction','Results and discussion','Conclusions'],text
    assert 'Film alpha' not in text and 'Rates measured' not in text and 'Ann Author' not in text,text
    assert '摘要由程序按版面推定' in (out/'DEMO/2026/6/record.json').read_text(encoding='utf8')
    assert review('prepare','DEMO+2026-6').returncode==0
    assert '按版面推定' in (out/'DEMO/2026/6/review/tasks.md').read_text(encoding='utf8')
    dest=root/'交付'
    assert tool('export',str(dest)).returncode==0
    assert len(list(dest.rglob('*.pdf')))==1
    assert (dest/'DEMO期刊语料/熟语料/Equation test - renamed.txt').exists()
    assert tool('export',str(dest)).returncode!=0
    # Marks that the page draws as lines are restored and guarded.
    sample(root/'input/DEMO+2026-5.pdf')
    assert run()==0
    text = (out/'DEMO/2026/5/Drawn marks.txt').read_text(encoding='utf8')
    assert '\nk = (a + b)/c (1)\n' in text,text
    assert 'velocity U\u0305 is constant and A + B → C holds.' in text,text
    assert 'This underlined sentence is not a fraction at all. and the text goes on below it.' in text,text
    assert review('prepare','DEMO+2026-5').returncode==0
    path = root/'reviewed/DEMO+2026-5.json'
    answers = json.loads(path.read_text(encoding='utf8'))
    result = review('check','DEMO+2026-5').stdout
    item = next(p.split('（')[0] for p in result.split('公式 ')[1:])
    answers.update(items={item:{'text':'k = a + b c (1)'}})
    path.write_text(json.dumps(answers),encoding='utf8')
    assert '分式线' in review('apply','DEMO+2026-5').stdout          # a lost fraction bar is caught
    answers.update(items={item:{'text':'k = (a + b/c (1)'}})
    path.write_text(json.dumps(answers),encoding='utf8')
    assert '不成对' in review('apply','DEMO+2026-5').stdout          # so is a lost bracket

    # Wrong names are explained; a missing output file does not crash the run.
    shutil.copyfile(root/'input/DEMO+2026-5.pdf',root/'input/DEMO 2026-06.pdf')
    result = subprocess.run([sys.executable,str(root/'scripts/clean.py')],capture_output=True,text=True,encoding='utf8')
    assert result.returncode==1 and 'DEMO+2026-6.pdf' in result.stdout and '初稿' in result.stdout,result
    (root/'input/DEMO 2026-06.pdf').unlink()
    assert run()==0
    lost = out/'DEMO/2026/5/Drawn marks.txt'
    text = lost.read_bytes()
    lost.unlink()
    result = subprocess.run([sys.executable,str(root/'scripts/clean.py')],capture_output=True,text=True,encoding='utf8')
    assert result.returncode==1 and '输出文件缺失' in result.stdout and 'Traceback' not in result.stderr,result
    lost.write_bytes(text)
    assert run()==0
    # A malformed ledger must never silently discard notes.
    ledger = out/'元信息统计.xlsx'
    book = openpyxl.load_workbook(ledger)
    book.active['L3']=book.active['L2'].value
    book.save(ledger)
    before = ledger.read_bytes()
    assert run()!=0 and ledger.read_bytes()==before
    book.active['L3']='DEMO+2026-2'
    book.save(ledger)
    assert run()==0
    pdf.write_bytes(b'conflict')
    assert run()!=0
    print('PASS')
