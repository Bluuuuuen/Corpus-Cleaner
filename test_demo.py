"""Run an isolated smoke test without personal PDFs."""
import hashlib, json, shutil, tempfile, subprocess, sys
from pathlib import Path
import pymupdf, openpyxl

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
    other = (out/'DEMO/2026/3/Reviewed paper.txt').read_text(encoding='utf8')
    assert other==clean.replace('CO₂ is','CO₂ was')
    assert '未匹配' in (out/'DEMO/2026/3/record.json').read_text(encoding='utf8')
    s = openpyxl.load_workbook(out/'元信息统计.xlsx').active
    assert s.max_row==4 and s['G2'].value==8, list(s.values)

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
    assert run()==0
    pdf.write_bytes(b'conflict')
    assert run()!=0
    print('PASS')
