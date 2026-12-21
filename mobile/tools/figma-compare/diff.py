# Қолдану: python3 diff.py  (app_<case>.png мен fig_<case>.png салыстырады)
from PIL import Image, ImageChops
import re, subprocess, json, os
cases=json.loads(subprocess.check_output(['node','-e',"console.log(JSON.stringify(require('./cases')))"]))
for c in cases:
    fa=f"fig_{c['name']}.png"; aa=f"app_{c['name']}.png"
    if not (os.path.exists(fa) and os.path.exists(aa)): continue
    a=Image.open(aa).convert('RGB'); f=Image.open(fa).convert('RGBA')
    bg=Image.new('RGBA',f.size,(255,255,255,255) if c['scheme']=='light' else (14,17,16,255)); bg.alpha_composite(f)
    f=bg.convert('RGB').crop((0,0,a.size[0],a.size[1]))
    d=ImageChops.difference(a,f).convert('L'); w,h=d.size; px=d.load(); bad=tot=0
    for y in range(h):
        for x in range(w):
            if h==852 and y>=836: continue
            if y<28 and (x<28 or x>w-29): continue
            tot+=1; bad+= px[x,y]>24
    print(f"{c['name']:16s} diff>24: {100*bad/tot:.2f}%")
    d.point(lambda v:255 if v>24 else 0).save(f"diff_{c['name']}.png")
