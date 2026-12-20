import subprocess
from playwright.sync_api import sync_playwright
FPS=25
out='/home/user/ex/digital_breeding_explainer.mp4'
ff=subprocess.Popen(['ffmpeg','-y','-loglevel','error','-f','image2pipe','-framerate',str(FPS),'-c:v','mjpeg','-i','-','-c:v','libx264','-pix_fmt','yuv420p','-crf','20','-preset','medium','-movflags','+faststart',out],stdin=subprocess.PIPE)
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--no-sandbox'])
    pg=b.new_page(viewport={'width':1280,'height':720})
    pg.goto('file:///home/user/ex/index.html?rec');pg.wait_for_timeout(3000)
    dur=pg.evaluate('window.__dur');n=int(dur*FPS)
    for i in range(n):
        pg.evaluate(f'window.__seek({i/FPS})')
        ff.stdin.write(pg.screenshot(type='jpeg',quality=92,clip={'x':0,'y':0,'width':1280,'height':720}))
        if i%250==0: print(i,n,flush=True)
    b.close()
ff.stdin.close();ff.wait();print('done')
