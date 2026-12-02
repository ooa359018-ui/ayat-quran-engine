# Full-surah builder (v2 style): python build_surah.py SURAH NUM_AYAHS [GAP_SECONDS [FIRST_AYAH LAST_AYAH PART_TAG]]
# Work dir /downloads/ayat/surah<S> needs NNN.wav (everyayah, 16k mono) and t.json. Keep output <15 min; compress to <25MB (-b:v 190k -b:a 64k -r 24) for browser upload.
import json, wave, unicodedata, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
import sys
S=int(sys.argv[1]); N=int(sys.argv[2]); GAP=float(sys.argv[3]) if len(sys.argv)>3 else 1.0
A0=int(sys.argv[4]) if len(sys.argv)>4 else 1; A1=int(sys.argv[5]) if len(sys.argv)>5 else N; TAG=sys.argv[6] if len(sys.argv)>6 else ''
D='/downloads/ayat'; M=f'{D}/surah{S}'; PM=f'{M}/{TAG}'; import os; os.makedirs(PM,exist_ok=True); W,H=1024,576; SR=16000
t=json.load(open(f'{M}/t.json')); al=json.load(open(f'{D}/Abdul_Basit_Murattal_64kbps.json'))
seg={r['ayah']:r['segments'] for r in al if r['surah']==S}
ORN='۝'
def words(a):
    ws=[]
    for w in t[str(a)].split():
        if any(unicodedata.category(c)=='Lo' for c in w): ws.append(w)
        elif ws: ws[-1]+=' '+w
    if a==1: ws=ws[4:]
    return ws
def num(n): return ''.join(chr(0x660+int(d)) for d in str(n))
pieces=[np.zeros(int(.4*SR),dtype=np.int16)]; tl=[]; T=.4; gap=GAP
for a in range(A0,A1+1):
    sg=seg[a]; ws=words(a)
    if len(ws)!=len(sg):  # alignment mismatch: spread words over the ayah span by length
        a0=sg[0][2]; a1=sg[-1][3]; tot=sum(len(w) for w in ws); acc=0; sg=[]
        for i,w in enumerate(ws):
            s0=a0+(a1-a0)*acc/tot; acc+=len(w); sg.append([i,i+1,int(s0),int(a0+(a1-a0)*acc/tot)])
    w=wave.open(f'{M}/{a:03d}.wav'); au=np.frombuffer(w.readframes(w.getnframes()),dtype=np.int16).copy(); dur=len(au)/SR
    st=max(sg[0][2]/1000-.10,0); en=min(sg[-1][3]/1000+.25,dur-.02)
    pieces.append(au[int(st*SR):int(en*SR)]); base=T-st
    i=0
    while i<len(ws):
        j=i
        while sg[j][3]/1000-sg[i][2]/1000<.45 and j+1<len(ws) and len((' '.join(ws[i:j+2])))<34: j+=1
        txt=' '.join(ws[i:j+1])
        if j==len(ws)-1: txt+=' '+ORN
        a0=base+sg[i][2]/1000; a1=base+sg[j+1][2]/1000 if j+1<len(ws) else base+sg[j][3]/1000+.12
        tl.append((txt,a0,a1)); i=j+1
    T+=en-st; pieces.append(np.zeros(int(gap*SR),dtype=np.int16)); T+=gap
pieces.append(np.zeros(int(.4*SR),dtype=np.int16)); T+=.4
full=np.concatenate(pieces)
with wave.open(f'{PM}/audio.wav','wb') as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(full.tobytes())
total=len(full)/SR; print('total',total/60,'screens',len(tl)); sys.stdout.flush()
font=ImageFont.truetype(f'{D}/AmiriQuran.ttf',78,layout_engine=ImageFont.Layout.RAQM)
Image.new('RGB',(W,H),(0,0,0)).save(f'{PM}/blank.png')
lst=[]; cur=0.0
for k,(txt,a0,a1) in enumerate(tl):
    a0=max(a0,cur); a1=max(a1,a0+.05)
    if a0>cur+.001: lst.append(('blank.png',a0-cur))
    img=Image.new('RGB',(W,H),(0,0,0)); d=ImageDraw.Draw(img)
    f=font
    bb=d.textbbox((0,0),txt,font=f)
    if bb[2]-bb[0]>W-60:
        f=ImageFont.truetype(f'{D}/AmiriQuran.ttf',int(78*(W-60)/(bb[2]-bb[0])),layout_engine=ImageFont.Layout.RAQM); bb=d.textbbox((0,0),txt,font=f)
    x=(W-(bb[2]-bb[0]))//2-bb[0]; y=(H-(bb[3]-bb[1]))//2-bb[1]
    gl=Image.new('RGB',(W,H),(0,0,0)); ImageDraw.Draw(gl).text((x,y),txt,font=f,fill=(140,140,140)); gl=gl.filter(ImageFilter.GaussianBlur(6))
    from PIL import ImageChops
    img=ImageChops.lighter(img,gl); ImageDraw.Draw(img).text((x,y),txt,font=f,fill=(255,255,255))
    img.save(f'{PM}/s{k:04d}.png'); lst.append((f's{k:04d}.png',a1-a0)); cur=a1
if total>cur: lst.append(('blank.png',total-cur))
with open(f'{PM}/list.txt','w') as fh:
    for n,d in lst: fh.write(f"file '{PM}/{n}'\nduration {d:.3f}\n")
    fh.write(f"file '{PM}/blank.png'\n")
m=Image.new('L',(988,534),0); ImageDraw.Draw(m).rounded_rectangle([0,0,987,533],radius=64,fill=255); m.save(f'{PM}/mask.png')
json.dump({'total':total,'tl':tl},open(f'{PM}/tl.json','w'),ensure_ascii=False)
print('prepped')
