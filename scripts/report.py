"""Offline, escaped, relative links only. Never send corpus data to a server."""
from html import escape
from urllib.parse import quote
from words import count_words


def dashboard(root, data):
    rows = []
    total = words = ready = 0
    for r, raw, text in sorted(data,key=lambda x:(x[0]['journal'],-x[0]['year'],x[0]['number'])):
        d = root/r['journal']/str(r['year'])/str(r['number'])
        rawpath = root/('【未清洗】'+r['journal'])/d.parent.name/d.name/r['txt']
        def link(path,label):
            return f'<a href="{quote(path.relative_to(root).as_posix())}">{label}</a>' if path.is_file() else ''
        n, m = count_words(raw), count_words(text)
        total += n
        words += m
        done = r['status'] in ('已完成核对','已采用完整核对配置')
        ready += done
        notes = ''.join(f'<li>第 {p or "—"} 页 · 第 {l or "—"} 行　{escape(str(kind))} {escape(" ".join(map(str,detail)))}</li>'
                        for p,l,kind,*detail in r['review'])
        if any('缺少图片' in n[2] for n in r['review']):
            notes = '<li><strong>图中文字提取不完整，原文词次可能偏低。</strong></li>'+notes
        links = ' '.join([link(d/r['pdf'],'PDF'),link(rawpath,'原文'),link(d/r['txt'],'清洗版'),
                          link(d/'清洗报告.md','核对报告'),link(d/'review/tasks.md','任务')])
        review = f'<details><summary>提取记录（{len(r["review"])}）</summary><ul>{notes}</ul></details>' if notes else ''
        if r.get('pending'):
            review = '<details><summary>上次核对待办（'+str(len(r['pending']))+'）</summary><ul>'+''.join(
                '<li>'+escape(msg)+'</li>' for msg in r['pending'])+'</ul></details>'+review
        rows.append(f"""<article data-ready="{int(done)}"><div><b>{escape(r['key'])}</b> · {escape(r['status'])}</div>
        <h2>{escape(r['title'])}</h2><p>原文 {n:,} 词　清洗后 {m:,} 词</p>{links}{review}</article>""")
    html = """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>语料清洗 · 批次概览</title><style>
body{background:#f3f6f5;color:#173437;font:16px/1.65 system-ui;margin:4vw auto;padding:0 20px;max-width:960px}
article{background:white;border-radius:12px;padding:20px;margin:14px 0;border-left:5px solid #ce832d;overflow-wrap:anywhere}
article[data-ready="1"]{border-color:#11816b}
a,b,summary{color:#106360}a{margin-right:16px}summary{cursor:pointer;margin-top:10px}
h2{font-size:18px;margin:6px 0}p{margin:6px 0}input{padding:10px;border:1px solid #99b4ae;border-radius:6px;font:inherit;max-width:90%}
</style><h1>语料清洗 · 批次概览</h1>"""
    html += f'<p>{len(data)} 篇　已核对 {ready} 篇　原文 {total:,} 词　清洗后 {words:,} 词</p>'
    html += """<p><a href="元信息统计.xlsx">打开台账</a><a href="errors.log">查看运行错误</a>初稿须对照 PDF 核实，提取记录包含 OCR 提示。</p>
<input type="search" placeholder="搜索编号、题名或提示" aria-label="搜索"> <label><input type="checkbox"> 只看未完成</label> <span></span>
""" + ''.join(rows) + """<script>
const [query,pending]=document.querySelectorAll('input');
function filter(){let count=0;for(const row of document.querySelectorAll('article')){
row.hidden=(pending.checked&&row.dataset.ready==='1')||!row.textContent.toLowerCase().includes(query.value.trim().toLowerCase());
if(!row.hidden)count++}document.querySelector('span').textContent='显示 '+count+' 篇'}
document.addEventListener('input',filter);filter()</script></html>"""
    tmp = root/'批次概览.tmp.html'
    tmp.write_text(html,encoding='utf8')
    tmp.replace(root/'批次概览.html')
