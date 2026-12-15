"""Run an isolated smoke test without personal PDFs."""
import shutil, tempfile, subprocess, sys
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
    page.insert_text((55,90),'Abstract\nHello, world!\n1. Introduction\nSee Appendix A.\nFunding\nAppendix A\nExcluded text')
    doc.save(pdf)
    def run():
        return subprocess.run([sys.executable,str(root/'scripts/clean.py')]).returncode
    assert run()==0
    assert run()==0
    out = root/'output'
    clean = (out/'DEMO/2026/1/Test paper.txt').read_text(encoding='utf8')
    assert 'See Appendix A.' in clean and 'Excluded' not in clean and 'Funding' in clean,clean
    assert 'Excluded' in (out/'【未清洗】DEMO/2026/1/Test paper.txt').read_text(encoding='utf8')
    s = openpyxl.load_workbook(out/'元信息统计.xlsx').active
    assert s.max_row==2 and s['G2'].value==9, list(s.values)
    pdf.write_bytes(b'conflict')
    assert run()!=0
    print('PASS')
