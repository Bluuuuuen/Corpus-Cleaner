"""Read-only preflight and explicit, non-destructive delivery export."""
import argparse
import json
import os
import shutil
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import clean


def preflight():
    files = sorted(p for p in clean.IN.rglob('*') if p.is_file()
                   and p.suffix.lower()=='.pdf' and not p.name.startswith('._'))
    errors = []
    groups = defaultdict(list)
    hashes = defaultdict(list)
    for p in files:
        name = p.relative_to(clean.IN)
        match = clean.NAME.fullmatch(p.stem)
        if not match:
            errors.append(f'{name}  {clean.advice(p.stem)}')
            continue
        groups[p.stem.casefold()].append(name)
        try:
            with clean.fitz.open(p) as doc:
                if not doc.is_pdf or not len(doc) or doc.needs_pass:
                    raise ValueError('请提供有效且已解锁的 PDF')
                print(name, len(doc),'页')
            sha = clean.digest(p)
            hashes[sha].append(name)
            d = clean.OUT.joinpath(*match.groups())
            if d.exists():
                r = json.loads((d/'record.json').read_text(encoding='utf8'))
                clean.verify(d,r)
                if r['sha256']!=sha:
                    errors.append(f'{name}  编号与已归档的另一篇论文冲突')
        except Exception as exc:
            errors.append(f'{name}  {exc}')
    for names in groups.values():
        if len(names)>1:
            errors.append('重复编号  '+'、'.join(map(str,names)))
    for names in hashes.values():
        if len(names)>1:
            print('相同内容，请核对是否重复收录',*names)
    tess = os.getenv('TESSDATA_PREFIX')
    print('OCR 语言包目录',tess or '未指定，使用系统检测')
    print(f'找到 {len(files)} 份 PDF，{len(errors)} 个问题')
    for error in errors:
        print(error)
    return int(bool(errors) or not files)


def export(destination, drafts):
    dest = destination.resolve()
    if dest.exists() or any(dest.is_relative_to(p.resolve()) for p in
                            (clean.IN,clean.OUT,clean.ROOT/'reviewed')):
        raise ValueError('请指定 input、output、reviewed 以外的全新交付目录')
    plan = {}
    names = set()
    for path in sorted(clean.OUT.glob('*/*/*/record.json')):
        r = json.loads(path.read_text(encoding='utf8'))
        d = path.parent
        clean.verify(d,r)
        text = d/r['txt']
        if clean.digest(text)!=r.get('clean_sha256'):
            raise ValueError(r['key']+' 清洗文本已变化，须先复核')
        if not drafts and r['status'] not in ('已完成核对','已采用完整核对配置'):
            print('跳过未核对稿',r['key'])
            continue
        for group,source in [('生语料',d/r['pdf']),('熟语料',text)]:
            target = Path(r['journal']+'期刊语料')/group/(text.stem+source.suffix.lower())
            if str(target).casefold() in names:
                raise ValueError('同名冲突，取消导出 '+str(target))
            names.add(str(target).casefold())
            plan[target] = source
    if not plan:
        raise ValueError('没有可导出的论文，请先完成核对')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as folder:
        stage = Path(folder)/'delivery'
        for target,source in plan.items():
            copy = stage/target
            copy.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,copy)
            if clean.digest(copy)!=clean.digest(source):
                raise ValueError('复制校验失败 '+str(target))
        if drafts:
            (stage/'含未核对初稿.md').write_text('本次导出允许包含未核对初稿，使用前请逐篇复核。',encoding='utf8')
        stage.rename(dest)
    print('已导出',len(plan)//2,'篇至',dest)
    return 0


if __name__=='__main__':
    clean.console()
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action',required=True)
    commands.add_parser('preflight',help='只检查输入，不转换')
    cmd = commands.add_parser('export',help='按期刊分别平铺 PDF 和清洗 TXT')
    cmd.add_argument('destination',type=Path)
    cmd.add_argument('--include-drafts',action='store_true')
    args = parser.parse_args()
    try:
        sys.exit(preflight() if args.action=='preflight' else export(args.destination,args.include_drafts))
    except (OSError,ValueError,KeyError) as exc:
        sys.exit(str(exc))
