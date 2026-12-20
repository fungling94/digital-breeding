import base64, html
from playwright.sync_api import sync_playwright
OUT='/home/user/ex/handout.pdf'
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
    pg=b.new_page(viewport={'width':1280,'height':720})
    pg.goto('file:///home/user/ex/index.html?rec');pg.wait_for_timeout(3000)
    S=pg.evaluate('window.__S');EX=pg.evaluate('window.__EX')
    imgs=[];t0=0
    for s in S:
        pg.evaluate(f'window.__seek({t0+s["d"]-0.45})');pg.wait_for_timeout(80)
        pg.evaluate("document.querySelector('#sub').style.opacity=0")
        imgs.append(base64.b64encode(pg.screenshot(type='jpeg',quality=88,clip={'x':0,'y':0,'width':1280,'height':720})).decode())
        t0+=s['d']
    e=html.escape
    pages=[]
    pages.append('''<section class="cover"><h1>數位育種預測流程</h1><p class="st">動畫說明逐段講義</p>
<p>本講義對應動畫說明的 10 個段落。每一頁包含：該段畫面、影片字幕（旁白），以及給初學者的逐段說明與名詞解釋。</p>
<p>示範資料：美國玉米 Genomes to Fields（G2F）公開資料，2018–2021 年。所有數值均為以此資料實際執行之原型分析結果。</p>
<ol>'''+''.join(f'<li>{e(s["n"])}</li>' for s in S)+'</ol></section>')
    for i,(s,x) in enumerate(zip(S,EX)):
        pages.append(f'''<section><div class="hd">第 {i+1} 段／共 {len(S)} 段</div><h2>{e(s["n"])}</h2>
<div class="g"><div><img src="data:image/jpeg;base64,{imgs[i]}">
<h3>影片字幕</h3><div class="sub">{''.join(f'<p>{e(t)}</p>' for _,t in s['s'])}</div></div><div>
<h3 style="margin-top:0">說明</h3>{''.join(f'<p>{e(t)}</p>' for t in x['p'])}
<h3>名詞解釋</h3><dl>{''.join(f'<dt>{e(a)}</dt><dd>{e(c)}</dd>' for a,c in x['t'])}</dl></div></div></section>''')
    doc='''<!DOCTYPE html><html lang="zh-Hant"><head><meta charset="utf-8"><style>
@page{size:A4 landscape;margin:12mm}.g{display:grid;grid-template-columns:1.05fr 1fr;gap:7mm}
body{font-family:"Noto Sans CJK TC","Noto Sans TC",sans-serif;color:#1b211d;font-size:9.6pt;line-height:1.6}
section{page-break-after:always}
.cover h1{font-size:28pt;margin:20mm 0 4mm;color:#0f2b22}.st{font-size:15pt;color:#7c4b20;margin:0 0 10mm}
.cover li{font-size:12pt;margin:2mm 0}
.hd{color:#5b625c;font-size:9pt}h2{font-size:17pt;margin:1mm 0 3mm;color:#0f2b22}
img{width:100%;border-radius:2mm;display:block}
h3{font-size:11pt;color:#7c4b20;margin:4mm 0 1mm}
.sub{background:#f1ecdf;border-left:1.2mm solid #f2c230;padding:2mm 3mm}.sub p{margin:0.6mm 0}
p{margin:0 0 1.6mm}dl{margin:0}dt{font-weight:700;color:#0f2b22;break-after:avoid}dd{margin:0 0 1.6mm;break-inside:avoid;color:#3d443f}
</style></head><body>'''+''.join(pages)+'</body></html>'
    open('/home/user/ex/handout.html','w').write(doc)
    p2=b.new_page();p2.goto('file:///home/user/ex/handout.html');p2.wait_for_timeout(1500)
    p2.pdf(path=OUT,format='A4',landscape=True,print_background=True,margin={'top':'12mm','bottom':'12mm','left':'12mm','right':'12mm'})
    b.close()
print('ok')
