"""原创动态海报。只从参考图读取五个 RGB 样本，逐帧重建场景。"""
from functools import lru_cache
from math import sin, cos, pi
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import os

W, H, FPS, N = 960, 540, 24, 96
HERE = Path(__file__).resolve().parent
SAMPLES = [(100,50), (1100,350), (1000,660), (1000,955), (550,510)]
with Image.open(HERE/'lake.png') as ref:
    COLORS = [ref.getpixel(p) for p in SAMPLES]
SKY, SUN, LAKE, TRACK, FAR = COLORS
INK, WHITE, MINT = (0,32,57), (255,242,206), (107,248,218)
FONTS = [os.environ.get('LAKE_FONT'), '/System/Library/Fonts/STHeiti Medium.ttc',
         '/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc', 'C:/Windows/Fonts/msyhbd.ttc']
FONT = next((Path(s) for s in FONTS if s and Path(s).is_file()), None)
if not FONT:
    raise SystemExit('Set LAKE_FONT to a Chinese font file.')

@lru_cache(None)
def font(size):
    return ImageFont.truetype(str(FONT), size, index=int(os.getenv('LAKE_INDEX','0')))

def mix(a,b,k):
    return tuple(round(i+(j-i)*k) for i,j in zip(a,b))

def ease(t):
    t=max(0,min(1,t))
    return t*t*(3-2*t)

def pos(i):
    return round(80+800*ease(i/(N-1)))

def draw(shot,i,data):
    index='ABC'.index(shot)
    f=index*N+i
    t=f/FPS
    u=i/(N-1)
    art=Image.new('RGB',(W,H))
    d=ImageDraw.Draw(art)
    def disk(x,y,r,c):
        d.ellipse((x-r,y-r,x+r,y+r),fill=c)
    def label(x,y,s,z,c=WHITE,b=0):
        d.text((x,y),s,anchor='lm',font=font(z),fill=c,stroke_width=b,stroke_fill=c)
    for y in range(316):
        d.line((0,y,W,y),mix(SKY,(4,70,91),(y/315)**2))
    mx,my=(723,204-36*ease(u)) if shot=='A' else ((712,157) if shot=='B' else (690,172+12*u))
    radius={'A':110,'B':101,'C':83}[shot]
    for r in range(radius+32,radius,-1):
        disk(mx,my,r,mix((4,47,72),(62,74,76),(radius+32-r)/32))
    for j in range(50):
        x=(j*199+443)%W
        y=(j*j*61+31)%226
        if x>487 and (x-mx)**2+(y-my)**2>(radius+10)**2:
            disk(x,y,1,mix(SKY,WHITE,(1+sin(j+t*2))/2))
    disk(mx,my,radius,SUN)
    for y in range(-radius,radius):
        x=(radius**2-y*y)**.5
        d.line((mx-x,my+y,mx+x,my+y),mix((255,193,73),SUN,(y+radius)/(2*radius)))
    if shot=='B':
        # A graphic sweep, not a second representation of the start time.
        for j in range(60):
            a=j*pi/30-pi/2
            r2=radius+(15 if j%5==0 else 9)
            d.line((mx+cos(a)*(radius+4),my+sin(a)*(radius+4),mx+cos(a)*r2,my+sin(a)*r2),
                   WHITE if j/60<u else LAKE,3 if j%5==0 else 1)
        a=u*pi*2-pi/2
        disk(mx+cos(a)*116,my+sin(a)*116,5,WHITE)
    # Layered skyline with parallax.
    for j,c in enumerate([FAR,(0,69,85),(1,42,67)]):
        ridge=[]
        for x in range(0,W+3,3):
            q=x+(j+1)*t*4
            h=257+24*j+18*sin(.011*q+j)+9*sin(.021*q+.5*j)+4*cos(.053*q)
            ridge.append((x,min(314,h)))
        d.polygon([(0,318)]+ridge+[(W,318)],fill=c)
    for y in range(315,H):
        d.line((0,y,W,y),mix((0,71,86),SKY,(y-315)/(H-315)))
    d.line((0,315,W,315),LAKE,2)
    for j in range(107):
        x=(233*j+sin(t*1.8+j)*17)%W
        y=319+(j*j*13+j*31)%204
        d.line((x,y,x+15+(37*j)%69,y),mix(INK,LAKE,.5+.28*sin(j+t)),1+j%2)
    for j in range(37):
        x=mx+35*sin(j*3+t)
        y=318+j*4
        w=74+37*sin(t*1.7+2*j)-1.15*j
        d.line((x-w,y,x+w,y),mix((255,177,45),LAKE,j/34),1+j%3)
    # Perspective projection of a curved running track, sampled from back to front.
    travel=3.4*t
    def project(z,offset):
        k=370/z
        return (556+k*(3.0*sin(.18*(z+travel)+.6)+offset),315+2.25*k)
    rows=[42-39.5*(n/300)**.65 for n in range(301)]
    lines=[[project(z,lane) for z in rows] for lane in [-2.8,-1.4,0,1.4,2.8]]
    d.polygon(lines[0]+lines[-1][::-1],fill=TRACK)
    for j,line in enumerate(lines):
        for a,b in zip(line,line[1:]):
            d.line([a,b],WHITE,max(1,int((a[1]-315)/(37 if j in (0,4) else 62))))
    for j in reversed(range(21)):
        z=2.5+((2*j-travel)%42)
        q,r=project(z,3.05)
        if r<H+30:
            d.line((q,r,q,r-178/z),INK,max(1,round(18/z)))
            disk(q,r-178/z,max(1,round(40/z)),MINT)
    if shot=='C':
        rise=ease(u*3)
        x,y=project(10,0)
        y-=52*rise
        for j in [0,1]:
            w=10+((i+12*j)%24)*1.8
            d.ellipse((x-w,y+53-w*.22,x+w,y+53+w*.22),outline=MINT,width=2)
        d.polygon([(x-19,y),(x+19,y),(x,y+45)],fill=WHITE)
        disk(x,y,21,WHITE)
        disk(x,y,10,TRACK)
    # Typography is read only from this shot's input record.
    dx=round(44*(1-ease(i/13)))
    if shot=='A':
        line1,line2,z='NIGHT RUN    /    '+data['distance'],data['title'],79
    elif shot=='B':
        line1,line2,z=data['date']+'    /    开跑',data['time'],94
    else:
        line1,line2,z='MEET HERE    /    集合',data['place'],59
    label(75,73,line1,24,MINT)
    label(75-dx,155,line2,z,b=2)
    d.line((80,224,80+int(146*ease(i/20)),224),SUN,5)
    # 3 distinct optical accents at the audio and subtitle in-points.
    d.rounded_rectangle((63,476,897,504),radius=14,fill=INK)
    d.line((80,490,880,490),FAR,3)
    x=pos(i)
    d.line((80,490,x,490),MINT,3)
    disk(x,490,7+round(5*max(0,1-abs(i-12)/3)),WHITE)
    return art
