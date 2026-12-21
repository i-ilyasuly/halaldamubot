from PIL import Image, ImageChops
import sys
for th in ['light','dark']:
    a=Image.open(f'app_{th}.png').convert('RGB'); f=Image.open(f'fig_{th}.png').convert('RGBA')
    bg=Image.new('RGBA',f.size,(255,255,255,255) if th=='light' else (14,17,16,255)); bg.alpha_composite(f); f=bg.convert('RGB')
    d=ImageChops.difference(a,f).convert('L')
    # маска: бұрыштар (r28) және home indicator аймағы
    w,h=d.size; px=d.load(); bad=0; tot=0; mx=0
    for y in range(h):
        for x in range(w):
            if y>=836: continue
            if (x<28 and y<28) or (x>w-29 and y<28): continue
            tot+=1; v=px[x,y]
            if v>24: bad+=1
            mx=max(mx,v)
    print(th,'pixels diff>24:',bad,'of',tot,f'({100*bad/tot:.2f}%)','max',mx)
    d.point(lambda v:255 if v>24 else 0).save(f'diff_{th}.png')
