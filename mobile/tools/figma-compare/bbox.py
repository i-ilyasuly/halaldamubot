from PIL import Image
import sys
th=sys.argv[1] if len(sys.argv)>1 else 'light'
def load(p):
    f=Image.open(p).convert('RGBA'); bg=Image.new('RGBA',f.size,(255,255,255,255) if th=='light' else (14,17,16,255)); bg.alpha_composite(f); return bg.convert('RGB')
A=load(f'app_{th}.png'); F=load(f'fig_{th}.png')
regs={'menu':(10,50,70,100),'logo':(140,160,260,240),'title':(60,240,340,275),'sub':(60,280,340,325),'chip1':(80,335,320,385),'chip2':(110,380,290,430),'chip3':(95,425,300,470),'chip4':(90,468,305,520),'plus':(10,685,55,745),'ph':(55,700,290,735),'mic':(295,700,335,735),'send':(330,690,375,745),'tab1':(40,775,150,830),'tab2':(150,775,250,830),'tab3':(250,775,350,830)}
def bb(img,r):
    x0,y0,x1,y1=r; c=img.crop(r); px=c.load(); w,h=c.size
    bgc=px[0,0]; xs=[];ys=[]
    for y in range(h):
        for x in range(w):
            p=px[x,y]
            if sum(abs(p[i]-bgc[i]) for i in range(3))>40: xs.append(x);ys.append(y)
    return (min(xs)+x0,min(ys)+y0,max(xs)+x0,max(ys)+y0) if xs else None
for k,r in regs.items():
    a=bb(A,r); f=bb(F,r); print(k,'app',a,'fig',f,'d',None if not a or not f else tuple(a[i]-f[i] for i in range(4)))
