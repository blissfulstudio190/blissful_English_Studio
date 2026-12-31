"""Paint the modern places of the Greenhouse: the Han River, a desk, an office, a living room, a kitchen and a fireplace.

No museum painting shows these, so each is our own drawing (SCENES). The owner chose the look on December 31, 2026:
Renoir's colour with marks as soft as a Renaissance painting. Four steps:

1. pieces(): the drawing again with one flat colour for each solid object.
2. lit(): each object is rounded by its own light, casts a soft shadow, and the room falls off into shade.
3. painted(): every small patch takes the look of the closest patch in six Renoir paintings of The Met (Open Access,
   CC0), seen through the first layers of VGG19. Only curtains, flowers, furniture and the sea are used, never a person.
4. softened(): separate marks vanish and one warm glaze joins the colours.

    python scripts/paint-greenhouse-modern-places.py FOLDER [name ...]     # about three minutes for each place
    python scripts/paint-greenhouse-pots.py                                # then the small pictures in the picker

FOLDER holds the photographs named in RENOIR, each from
https://storage.googleapis.com/gcs-public-data--met/NUMBER/0.jpg, and vgg.h5, from https://storage.googleapis.com/
tensorflow/keras-applications/vgg19/vgg19_weights_tf_dim_ordering_tf_kernels_notop.h5
Needs playwright, lxml, numpy, opencv-python-headless, pillow, h5py and torch.
"""
import math
import random
import sys
import time
from pathlib import Path

import cv2
import h5py
import numpy as np
import torch
import torch.nn.functional as F
from lxml import etree
from PIL import Image
from playwright.sync_api import sync_playwright

ART = Path(__file__).resolve().parents[1] / 'static/garden'
# Drawings are 1200 x 750. The bench hides the lowest part, and a phone shows only the middle.
W,H=1200,750
def r(x,y,w,h,f,rx=0,o=1,extra=''):return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{f}" rx="{rx}" opacity="{o}" {extra}/>'
def p(d,f='none',s='none',w=0,o=1,extra=''):return f'<path d="{d}" fill="{f}" stroke="{s}" stroke-width="{w}" opacity="{o}" stroke-linecap="round" stroke-linejoin="round" {extra}/>'
def e(x,y,a,b,f,o=1,extra=''):return f'<ellipse cx="{x}" cy="{y}" rx="{a}" ry="{b}" fill="{f}" opacity="{o}" {extra}/>'
def g(i,*s,x2=0,y2=1):return f'<linearGradient id="{i}" x1="0" y1="0" x2="{x2}" y2="{y2}">'+''.join(f'<stop offset="{a}" stop-color="{c}"/>' for a,c in s)+'</linearGradient>'
BL=''.join(f'<filter id="b{n}" x="-50%" y="-50%" width="200%" height="200%"><feGaussianBlur stdDeviation="{n}"/></filter>' for n in (4,10,24,50))
f=lambda n:f'filter="url(#b{n})"'
def svg(defs,*body):return f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}"><defs>{BL}{defs}</defs>{"".join(body)}</svg>'
def leaves(rng,x,y,w,h,cols,n,a=16,b=9):
    out=''
    for _ in range(n):
        q,t=rng.gauss(0,.42),rng.gauss(0,.42);k=rng.uniform(.6,1.3)
        out+=f'<ellipse cx="{x+q*w:.0f}" cy="{y+t*h:.0f}" rx="{a*k:.0f}" ry="{b*k:.0f}" fill="{rng.choice(cols)}" opacity=".9" transform="rotate({rng.uniform(-70,70):.0f} {x+q*w:.0f} {y+t*h:.0f})"/>'
    return out
def city(rng,x0,x1,base,lo,hi,cols,win,step=(26,60)):
    out,x='',x0
    while x<x1:
        w=rng.randint(*step);h=rng.randint(lo,hi);c=rng.choice(cols)
        out+=r(x,base-h,w,h,c)+r(x+w*.68,base-h,w*.32,h,'#6f7f9c',0,.22)
        for yy in range(base-h+8,base-6,11):out+=r(x+4,yy,w-8,4,win,0,.5)
        x+=w+rng.randint(-4,12)
    return out
def clouds(rng,n,y0,y1,c='#fffaf0'):
    out=''
    for _ in range(n):
        x,y,w=rng.uniform(-50,1250),rng.uniform(y0,y1),rng.uniform(70,190)
        for k in range(5):out+=e(x+rng.uniform(-w,w)*.6,y+rng.uniform(-8,8),w*rng.uniform(.3,.55),rng.uniform(9,22),c,.75)
    return f'<g {f(4)}>{out}</g>'

def hanriver():
    R=random.Random(4);b=''
    b+=r(0,0,W,H,'url(#sky)')+clouds(R,11,60,270)+e(860,300,420,60,'#ffdcc0',.55,f(24))
    b+=p('M0 352 Q90 300 190 318 T370 286 Q440 250 505 286 T720 330 T960 300 T1200 330 V400 H0Z','#a9b4d0')+p('M300 352 Q400 270 470 262 Q560 268 660 352Z','#8fa6a0')
    # Namsan and its tower
    b+=r(464,190,12,80,'#9aa0b6')+r(454,206,32,20,'#6f7896',7)+r(467,132,5,62,'#cf7465')
    b+=city(R,-10,420,392,34,92,['#e6dcd6','#d9d3dc','#efe6da','#cfd3e0'],'#8d9ab6')+city(R,560,1210,392,30,84,['#ece2d8','#dcd6de','#f1e8dc','#d3d8e4'],'#8d9ab6')
    b+=p('M842 392 L848 214 Q870 200 892 214 L898 392Z','#d9b27a')+''.join(r(848,y,45,3,'#a97f55',0,.55) for y in range(222,390,9))+p('M876 206 L892 214 L898 392 H878Z','#9d7a5c',o=.35)
    b+=p('M1052 392 L1060 170 Q1070 138 1080 170 L1088 392Z','#c6d3e3')+p('M1070 150 L1080 172 L1088 392 H1072Z','#8fa1bf',o=.5)
    b+=leaves(R,300,388,900,16,['#8fae8a','#7a9c80','#a6bd8f'],150,16,10)+leaves(R,900,390,640,14,['#8fae8a','#7a9c80','#a6bd8f'],150,16,10)
    b+=r(0,396,W,240,'url(#water)')
    for _ in range(520):
        y=R.uniform(400,625);k=(y-395)/230;b+=r(R.uniform(-40,1200),y,R.uniform(20,90)*(.4+k),2+3*k,R.choice(['#f6e6dc','#c5d4e6','#8fa9c9','#e7d3da','#9fb9cf']),2,.55)
    for x,w,c in ((470,8,'#f3eef0'),(870,46,'#dcb888'),(1070,24,'#cfdbe8')):
        for y in range(402,560,7):b+=r(x-w/2+R.uniform(-9,9),y,w,4,c,2,.5)
    # A bridge with arches
    b+=r(-10,432,1220,11,'#f2ece6')+r(-10,443,1220,6,'#8a93ac')
    for x in range(-60,1240,216):
        b+=p(f'M{x} 434 Q{x+108} 344 {x+216} 434','none','#d9776a',8)+p(f'M{x+8} 434 Q{x+108} 356 {x+208} 434','none','#f0a897',3)
        for q in range(1,8):
            t=q/8;yy=434-90*2*t*(1-t);b+=r(x+216*t-1.2,yy,2.4,434-yy,'#e39a8c')
        b+=r(x-9,446,18,56,'#cfc9cf')+r(x+2,446,7,56,'#8790aa',0,.6)+r(x-9,504,18,40,'#a7b3c9',2,.5)
    # Riverside grass
    b+=p('M0 566 Q240 540 470 588 T840 612 T1200 572 V750 H0Z','#a9c08c')+leaves(R,240,600,560,30,['#b9cc94','#8fae7c','#d6d59a','#9dbb86'],260,18,6)+leaves(R,1010,604,420,26,['#b9cc94','#8fae7c','#d6d59a'],180,18,6)
    for k in range(70):
        x=R.choice([R.uniform(0,200),R.uniform(980,1200)]);h=R.uniform(50,120);l=R.uniform(-22,22);b+=p(f'M{x} 625 Q{x+l*.3} {625-h*.6} {x+l} {625-h}','none','#c4bd8b',2.4)+e(x+l,618-h,5,17,'#f3e3cd',.95,f'transform="rotate({l} {x+l} {618-h})"')
    return svg(g('sky',(0,'#a9c7ea'),(.3,'#cfdcee'),(.52,'#fbe3d2'))+g('water',(0,'#cdd3e4'),(.35,'#9db7d4'),(1,'#7fa3c0')),b)

def window(x,y,w,h,inside,bars=(1,1),frame='#fbf8f2'):
    out=f'<svg x="{x}" y="{y}" width="{w}" height="{h}" viewBox="0 0 {w} {h}">{inside}</svg>'
    out+=f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="none" stroke="{frame}" stroke-width="13"/><rect x="{x-7}" y="{y-7}" width="{w+14}" height="{h+14}" fill="none" stroke="#c9c1b6" stroke-width="2" opacity=".7"/>'
    for i in range(1,bars[0]):out+=r(x+w*i/bars[0]-4,y,8,h,frame)
    for i in range(1,bars[1]):out+=r(x,y+h*i/bars[1]-3,w,6,frame)
    return out
def outside(R,w,h,town=True):
    o=r(0,0,w,h,'url(#out)')+''.join(e(R.uniform(0,w),R.uniform(0,h*.45),R.uniform(40,90),R.uniform(8,18),'#fffdf6',.8) for _ in range(9))
    if town:o+=city(R,-5,w,int(h*.86),int(h*.12),int(h*.42),['#dfe0ea','#ece4de','#d3dae8','#f2eadf'],'#97a6c2',(22,48))
    return o+leaves(R,w/2,h*.93,w*1.2,h*.2,['#a3c08f','#86ab82','#bfd19c','#94b792'],int(w*.7),17,10)
OUT=g('out',(0,'#b5d3ef'),(.7,'#f3efe6'))
def curtain(x,w,y0,y1,c='#f7efe0',s='#dfd3c2',flip=1):
    o=p(f'M{x} {y0} h{w} Q{x+w-6*flip} {(y0+y1)/2} {x+w+6*flip} {y1} H{x-4}Z',c,o=.94)
    for k in range(1,7):o+=p(f'M{x+w*k/7} {y0} Q{x+w*k/7+5} {(y0+y1)/2} {x+w*k/7+3} {y1}','none',s,5 if k%2 else 3,.55)
    return o
def book(x,base,w,h,c,tilt=0):return f'<g transform="rotate({tilt} {x} {base})">'+r(x,base-h,w,h,c,2)+r(x+w*.62,base-h,w*.38,h,'#000',2,.1)+r(x+w*.25,base-h+10,w*.5,5,'#fff',1,.55)+'</g>'
def plantpot(R,x,base,s=1,cols=('#7fa67c','#5f8f6c','#9cbd86')):
    o=''
    for k in range(13):
        a=(k-6)*13;l=R.uniform(95,150)*s;
        X=x+math.sin(math.radians(a))*l;Y=base-46*s-math.cos(math.radians(a))*l
        o+=p(f'M{x} {base-44*s} Q{(x+X)/2-6*s} {(base-46*s+Y)/2-22*s} {X:.0f} {Y:.0f} Q{(x+X)/2+14*s} {(base-46*s+Y)/2+6*s} {x} {base-44*s}Z',cols[k%3])
    return o+p(f'M{x-30*s} {base-50*s} H{x+30*s} L{x+23*s} {base} H{x-23*s}Z','#f4eee6')+p(f'M{x+6*s} {base-50*s} H{x+30*s} L{x+23*s} {base} H{x+8*s}Z','#cfc3b6',o=.7)

def desk():
    R=random.Random(8);b=r(0,0,W,H,'url(#wall)')
    b+=window(420,56,470,370,outside(R,470,370),(3,1))+curtain(330,120,34,560)+curtain(862,112,34,560,flip=-1)+r(310,26,690,9,'#c9a27c',4)
    b+=p('M430 430 L880 430 L1010 640 L300 640Z','#fff3d6',o=.35,extra=f(24))
    # Shelves with books on both sides
    for y in (196,344):
        b+=r(30,y,258,12,'#c99f74',2)+r(30,y+12,258,7,'#8d6a4c',2,.35)+r(1000,y,190,12,'#c99f74',2)+r(1000,y+12,190,7,'#8d6a4c',2,.35)
    cs=['#d98f7c','#8fb0c9','#f0d9a6','#a5bf9b','#c7b3d6','#f3efe6','#7f9bb8','#e6b7a6']
    for x0,y,n in ((44,196,8),(52,344,6),(1010,196,5),(1014,344,6)):
        x=x0
        for k in range(n):w=R.randint(15,25);b+=book(x,y,w,R.randint(74,104),cs[(k*3+x0)%8]);x+=w+2
    b+=book(206,344,18,86,'#8fb0c9',-13)+plantpot(R,246,196,.5)+plantpot(R,1150,196,.5)
    b+=r(1132,276,44,68,'#fbf7ef',3)+r(1138,282,32,56,'#b9cfdc',2)
    # On the desk: lamp, screen, books, cup
    b+=e(600,628,560,16,'#6f5a48',.25,f(10))
    b+=e(196,620,56,12,'#7d8f94')+p('M196 618 L150 470 L270 372','none','#7d8f94',10)+p('M250 330 L334 394 L300 432 Q236 420 236 372Z','#e8b45e')+p('M250 330 L334 394 L326 402 L246 340Z','#fff2c9',o=.6)+p('M322 404 L520 625 H214 L262 420Z','#ffe9ae',o=.42,extra=f(10))
    b+=r(452,392,300,180,'#48505e',10)+r(462,402,280,156,'url(#scr)',4)+r(582,572,40,40,'#c9ccd2')+r(540,608,124,12,'#dcdee2',5)+r(486,428,120,9,'#fff',4,.85)+r(486,448,180,7,'#fff',3,.6)+r(486,464,150,7,'#fff',3,.6)
    for k,(w,c) in enumerate(((150,'#8fb0c9'),(136,'#e6b7a6'),(144,'#f3e6c4'),(120,'#a5bf9b'))):b+=r(850+k*5,598-k*22,w,21,c,3)+r(850+k*5,611-k*22,w,7,'#fff',2,.45)
    b+=p('M1052 548 H1116 L1110 622 H1058Z','#d98f7c')+p('M1114 562 q30 4 22 28 t-26 14','none','#d98f7c',8)+p('M1088 548 H1116 L1110 622 H1092Z','#b06a58',o=.6)
    for k in range(3):b+=p(f'M{1070+k*13} 536 q-9 -16 2 -30 t0 -26','none','#fff',4,.6)
    b+=p('M354 560 h44 l-4 62 h-36Z','#9fb7a6')+''.join(p(f'M{362+k*7} 562 L{354+k*11} {500-k%3*14}','none',c,6) for k,c in enumerate(['#d98f7c','#e8b45e','#7f9bb8','#c7b3d6']))
    return svg(OUT+g('wall',(0,'#f1e9de'),(1,'#e3d6c8'))+g('scr',(0,'#dfeaf4'),(1,'#b8d0e4')),b)

def office():
    R=random.Random(12);b=r(0,0,W,H,'#eef0f0')
    b+=f'<svg x="0" y="60" width="1200" height="480" viewBox="0 0 1200 480">{r(0,0,1200,480,"url(#out)")}{clouds(R,9,30,190)}{city(R,-10,1200,470,70,190,["#d6dcea","#e4e1e8","#cbd6e6"],"#9aabc8",(40,80))}{city(R,-10,1200,480,90,270,["#dfe6f0","#efe6dd","#c3d2e4","#e9e2ea","#b9cbe0"],"#8297ba",(44,86))}{leaves(R,600,470,1300,30,["#a3c08f","#86ab82","#bfd19c"],420,17,10)}</svg>'
    for x in range(-6,1210,201):b+=r(x,60,12,484,'#f8f8f6')+r(x+9,60,4,484,'#a8b0ba',0,.6)
    b+=r(0,0,W,62,'#fafaf7')+r(0,58,W,7,'#c8ccd0')+r(0,536,W,14,'#fafaf7')+p('M0 550 H1200 V750 H0Z','#d8cdc0')
    for x in range(30,1200,201):b+=p(f'M{x} 552 L{x+150} 552 L{x+210} 700 L{x-30} 700Z','#fffaf0',o=.5)
    for x in (170,430,770,1030):b+=r(x-1,0,3,112,'#8d8f94')+p(f'M{x-46} 150 Q{x-40} 108 {x} 108 Q{x+40} 108 {x+46} 150Z','#e6b25c' if x in(170,1030) else '#5d7485')+e(x,151,45,7,'#fff3cf')
    # Two rows of desks
    def seat(x,y,s,c):
        o=r(x-120*s,y,240*s,11*s,'#d9ab7c',3)+r(x-120*s,y+11*s,240*s,5*s,'#8d6a4c',2,.4)
        for q in (-108,98):o+=r(x+q*s,y+12*s,8*s,90*s,'#f3f2ee')
        o+=r(x-62*s,y-88*s,122*s,72*s,'#3f4856',6)+r(x-56*s,y-82*s,110*s,60*s,'url(#scr)',3)+r(x-7*s,y-18*s,14*s,18*s,'#c4c8ce')+r(x-26*s,y-3*s,52*s,5*s,'#c4c8ce',2)
        o+=r(x-46*s,y+24*s,92*s,74*s,c,16*s)+r(x-46*s,y+24*s,92*s,20*s,'#fff',10*s,.25)+r(x-4*s,y+94*s,8*s,30*s,'#7a808a')
        return o+r(x+76*s,y-24*s,18*s,24*s,'#f6efe4',3)+r(x-104*s,y-14*s,30*s,14*s,'#d98f7c',2)
    for x,c in ((330,'#8fb0c9'),(600,'#a5bf9b'),(870,'#8fb0c9')):b+=seat(x,470,.62,c)
    for x,c in ((210,'#e0a08c'),(990,'#6f93b0')):b+=seat(x,528,1.0,c)
    b+=plantpot(R,50,640,1.5)+plantpot(R,1150,640,1.5)
    return svg(OUT+g('scr',(0,'#eaf2f8'),(1,'#bdd3e6')),b)

def living():
    R=random.Random(21);b=r(0,0,W,H,'url(#wall)')+p('M0 548 H1200 V750 H0Z','#d9b48e')+r(0,540,W,10,'#fbf6ee')
    for y in (566,590,618):b+=r(0,y,W,2,'#a97f5c',0,.4)
    b+=window(500,40,560,440,outside(R,560,440),(4,1))+curtain(418,120,22,548)+curtain(1036,116,22,548,flip=-1)+r(400,16,770,9,'#8d7763',4)
    b+=p('M520 548 L1040 548 L960 700 L330 700Z','#fff5da',o=.6,extra=f(10))
    # Pictures over the sofa
    for x,y,w,h,k in ((86,96,130,166,0),(236,110,104,132,1)):
        b+=r(x+5,y+7,w,h,'#7d6a58',2,.25,f(4))+r(x,y,w,h,'#c49a6c',2)+r(x+7,y+7,w-14,h-14,'#fdfaf4')
        b+=(r(x+22,y+24,w-44,h-48,'#a9c6d8')+e(x+w*.62,y+h*.4,17,17,'#f0b27a')+p(f'M{x+22} {y+h*.68} Q{x+w*.4} {y+h*.5} {x+w-22} {y+h*.66} V{y+h-24} H{x+22}Z','#8fae94')) if k==0 else p(f'M{x+w/2} {y+h-26} C{x+18} {y+h*.6} {x+26} {y+30} {x+w/2} {y+24} C{x+w-24} {y+34} {x+w-20} {y+h*.6} {x+w/2} {y+h-26}Z','#d99a84')
    b+=e(560,640,560,46,'#efe3d6')+e(560,640,470,34,'#dfcbbd',.8)
    # Sofa
    b+=e(300,622,330,20,'#5d4a3c',.35,f(10))+r(44,392,520,170,'#a9b9ae',34)+r(44,392,520,60,'#c3d0c5',34,.8)+r(66,482,240,96,'#bccabf',22)+r(304,482,240,96,'#b4c3b8',22)
    b+=r(12,446,76,166,'#9fb0a5',30)+r(524,446,76,166,'#93a59b',30)+r(12,446,76,52,'#bccabf',26,.7)+r(60,566,490,44,'#8fa197',10)
    b+=f'<g transform="rotate(-10 150 450)">{r(104,408,96,92,"#e8b98f",16)}{r(104,408,96,36,"#fff",16,.22)}</g><g transform="rotate(9 470 450)">{r(424,410,92,90,"#f4ead9",16)}{r(424,440,92,9,"#d98f7c",0,.7)}{r(424,462,92,9,"#d98f7c",0,.7)}</g>'
    # Floor lamp, side table, television-free
    b+=r(1098,210,7,404,'#6b5b4c')+e(1101,614,44,9,'#6b5b4c')+p('M1048 226 L1070 128 H1134 L1156 226Z','#f0c987')+e(1101,226,54,8,'#fff6dd')+e(1101,190,150,120,'#ffe7ae',.4,f(24))
    b+=plantpot(R,690,612,1.35)+e(900,520,96,17,'#d2a679')+e(900,516,96,15,'#e6bf93')+r(848,528,8,86,'#a97f5c')+r(942,528,8,86,'#a97f5c')+r(868,492,56,10,'#8fb0c9',2)+r(872,482,50,10,'#e6b7a6',2)+p('M936 484 h24 l-3 28 h-18Z','#fbf8f2')
    return svg(OUT+g('wall',(0,'#f3ece2'),(1,'#e8dccd')),b)

def kitchen():
    R=random.Random(33);b=r(0,0,W,H,'#efe9df')
    # Tiles
    b+=r(0,150,W,330,'#e9ece6')
    for y in range(150,480,33):
        for x in range(-60,1200,66):b+=r(x+(33 if (y//33)%2 else 0)+1,y+1,63,30,R.choice(['#f4f4ee','#eaeee8','#f1efe6','#e3ebe6']),3)
    b+=window(410,70,390,300,outside(R,390,300,False),(2,1))+r(392,372,426,16,'#fbf8f2',3)+r(392,386,426,6,'#b7ada0',0,.5)
    for x,s in ((452,.42),(748,.42)):b+=plantpot(R,x,372,s)
    b+=p('M560 372 v-34 h34 v34Z','#d98f7c')+leaves(R,577,322,46,34,['#7fa67c','#9cbd86'],40,9,5)
    # Cabinets and an open shelf
    for x,w in ((-6,150),(144,150)):b+=r(x,0,w-4,186,'#a9bcae',4)+r(x+13,14,w-30,158,'#b9c9bc',3)+r(x+w-30,146,6,24,'#c99f5e',3)
    b+=r(0,184,292,8,'#7d8f82',0,.5)
    b+=r(856,0,150,150,'#e2ddd4')+p('M822 210 L856 128 H1006 L1040 210Z','#d5cfc6')+r(822,206,218,20,'#bfb8ae',3)
    for y in (120,232):b+=r(1066,y,134,11,'#c99f74',2)+r(1066,y+11,134,6,'#7a5b40',2,.3)
    for x,y,c in ((1078,120,'#f6efe4'),(1118,120,'#8fb0c9'),(1156,120,'#f6efe4'),(1078,232,'#e6b7a6'),(1122,232,'#f6efe4'),(1162,232,'#a5bf9b')):b+=r(x,y-44,32,44,c,7)+r(x+20,y-44,12,44,'#000',7,.08)
    b+=r(52,300,240,8,'#c99f5e',3)+''.join(r(x,306,4,26,'#a27d48')+(e(x+2,356,22,26,c) if k%2==0 else r(x-15,330,34,44,c,5)) for k,(x,c) in enumerate(((84,'#c98a68'),(142,'#8d9aa2'),(200,'#d9a57c'),(254,'#6f8792'))))
    # Counter with cooker, sink and things on it
    b+=r(0,478,W,24,'#f7f2ea',3)+r(0,500,W,6,'#a59a8c',0,.5)+r(0,506,W,130,'#9fb3a5')
    for x in range(0,1200,172):b+=r(x+8,518,156,112,'#afc0b3',4)+r(x+62,532,48,6,'#c99f5e',3)
    b+=r(838,470,186,12,'#49515c',4)+r(846,506,170,128,'#59626e',4)+r(862,540,138,70,'#7f8a96',4)
    b+=p('M874 420 h84 v44 q0 8 -8 8 h-68 q-8 0 -8 -8Z','#d98f7c')+r(866,414,100,9,'#c27866',4)+r(904,404,24,10,'#c27866',4)+r(958,430,24,9,'#c27866',4)
    for k in range(3):b+=p(f'M{896+k*18} 398 q-10 -18 2 -32 t0 -28','none','#fff',5,.6)
    b+=p('M584 478 V408 Q584 380 612 380 T640 408','none','#aab2ba',10)+r(540,474,140,8,'#c3cad0',3)
    b+=e(336,474,60,10,'#e9dfd0')+''.join(e(x,y,17,16,c) for x,y,c in ((308,458,'#f0b04e'),(338,454,'#e58a5a'),(366,459,'#f3c65c'),(326,440,'#e58a5a'),(352,441,'#a9c26f')))+p('M274 456 Q336 500 398 456 L388 474 Q336 496 284 474Z','#f8f4ec')
    b+=r(90,392,30,86,'#c9d9c4',8)+r(98,370,14,26,'#b8866a',3)+r(134,412,60,66,'#c99f74',6)+r(208,424,44,54,'#f6efe4',8)+r(724,418,60,60,'#e9e3da',10)+p('M1072 478 v-70 q30 -26 60 0 v70Z','#dfe5e8')+r(1096,392,12,12,'#59626e',3)
    for x in (300,600,900):b+=r(x-1,0,3,70,'#8d8f94')+p(f'M{x-40} 112 Q{x-34} 68 {x} 68 Q{x+34} 68 {x+40} 112Z','#f3d58e')+e(x,113,39,6,'#fff8df')
    return svg(OUT,b)

def fireplace():
    R=random.Random(41);b=r(0,0,W,H,'url(#wall)')+p('M0 566 H1200 V750 H0Z','#b98d68')
    for x in range(20,1200,118):b+=r(x,36,96,190,'none',0,1,'stroke="#d9c7b3" stroke-width="4"')
    b+=r(0,250,W,9,'#f6ecdf')+r(0,558,W,12,'#f6ecdf')
    # A tall chimney breast with a wide fire
    b+=r(330,0,540,570,'#f1e6d9')+r(330,0,14,570,'#cbb6a2',0,.4)+r(856,0,14,570,'#b59d89',0,.45)
    b+=r(296,262,608,26,'#a97650',4)+r(296,286,608,9,'#6d4a33',2,.5)
    b+=r(372,320,456,272,'#d8c9b9',4)
    for y in range(320,590,30):
        for x in range(372,828,76):b+=r(x+(38 if (y//30)%2 else 0)-20,y+1,73,27,R.choice(['#dccfc1','#cdbcab','#e4d8ca','#d3c0ac']),2)
    b+=r(312,320,60,280,'#efe4d6')+r(828,320,60,280,'#efe4d6')+r(312,296,576,26,'#efe4d6')
    b+=p('M424 606 V400 Q424 366 460 366 H740 Q776 366 776 400 V606Z','#4a332b')+e(600,560,190,120,'#e8742e',.7,f(24))+e(600,570,150,70,'#ffb347',.8,f(24))
    for k in range(34):
        x=R.gauss(600,74);h=max(30,170-abs(x-600)*1.25)*R.uniform(.55,1.08);w=R.uniform(16,34);c=R.choice(['#f0762b','#f79a3c','#ffc65a','#ffe08a','#e85a24'])
        b+=p(f'M{x-w/2} 586 Q{x-w*.9} {586-h*.5} {x+R.uniform(-9,9)} {586-h} Q{x+w*.9} {586-h*.45} {x+w/2} 586Z',c,o=.85)
    for x,y,a in ((520,584,-6),(600,592,4),(560,570,9),(640,576,-10)):b+=f'<g transform="rotate({a} {x+40} {y})">{r(x-20,y-11,140,24,"#6b4630",12)}{r(x-16,y-9,130,6,"#e58a4a",5,.7)}</g>'
    b+=e(600,640,520,80,'#ffc47a',.6,f(24))+e(600,470,430,240,'#ffcf8f',.22,f(50))
    # On the mantel
    b+=r(352,206,18,56,'#d9a58c',3)+e(361,196,5,12,'#ffcf6a')+r(384,222,18,40,'#d9a58c',3)+e(393,212,5,12,'#ffcf6a')+plantpot(R,800,262,.6)+book(742,262,16,52,'#8fa9b8')+book(724,262,16,46,'#d98f7c')+book(430,262,15,48,'#a5bf9b')
    # Armchair, blanket, logs, lamp
    b+=e(1040,628,170,16,'#4b3527',.4,f(10))+r(930,372,214,200,'#c98a6b',46)+r(930,372,214,70,'#e0ab8d',46,.7)+r(946,490,190,82,'#d79b7c',24)+r(900,452,64,158,'#bd7d60',28)+r(1112,452,64,158,'#ad7056',28)+r(922,566,232,42,'#a96e54',10)
    b+=p('M1108 440 q50 -14 66 20 l10 118 q-34 16 -70 4Z','#f6ead6')+''.join(r(1112,y,70,6,'#8fa9b8',0,.7) for y in (478,500,540))
    b+=e(150,624,130,14,'#4b3527',.4,f(10))+r(52,470,190,150,'none',8,1,'stroke="#5d5148" stroke-width="9"')
    for y in range(3):
        for k in range(4-y%2):
            x=84+k*42+(y%2)*20;b+=e(x,596-y*38,20,20,'#8a6044')+e(x,596-y*38,14,14,'#e3bd90')+e(x,596-y*38,6,6,'#c4966a')
    b+=r(136,250,7,222,'#6b5b4c')+p('M88 266 L108 176 H172 L192 266Z','#eebf7c')+e(140,240,130,110,'#ffdf9c',.45,f(24))
    return svg(g('wall',(0,'#eadccb'),(1,'#dcc7b1')),b)
SCENES=dict(hanriver=hanriver,desk=desk,office=office,living=living,kitchen=kitchen,fireplace=fireplace)


SV='{http://www.w3.org/2000/svg}';TILE={'#f4f4ee','#eaeee8','#f1efe6','#e3ebe6','#dccfc1','#cdbcab','#e4d8ca','#d3c0ac','#fbf8f2'}
def pieces(scene):
    t=etree.fromstring(scene());kind={};c=0
    for el in list(t.iter(SV+'rect',SV+'path',SV+'ellipse')):
        glass=any(a.tag==SV+'svg' for a in list(el.iterancestors())[:-1]);fill,st=el.get('fill') or '',el.get('stroke') or 'none'
        soft=float(el.get('opacity') or 1)<.6 or 'url' in fill or el.get('filter') or any(a.get('filter') for a in el.iterancestors())
        if soft and 'url' not in fill:el.getparent().remove(el);continue
        c+=1;leaf=el.tag==SV+'ellipse' and 'rotate' in (el.get('transform') or '')
        how='flat' if soft or (glass and not leaf) or fill in TILE else 'leaf' if leaf else 'box' if el.tag==SV+'rect' and float(el.get('rx') or 0)<6 else 'round'
        col='#%06x'%(c*37%16777213+1) if how!='flat' else '#000000';kind[col]=how
        if fill!='none':el.set('fill',col)
        if st!='none':el.set('stroke',col)
        el.set('opacity','1');el.set('shape-rendering','crispEdges')
    return etree.tostring(t).decode(),kind


LIGHT=dict(hanriver=(-.5,-.75),desk=(.35,-.7),office=(0,-.8),living=(.7,-.5),kitchen=(0,-.75),fireplace=(-.5,-.6))
def lit(n,k,a,ID,kind):
    rng=np.random.default_rng(k);H,W=a.shape[:2];S=cv2.cvtColor(a.astype(np.float32)/255,cv2.COLOR_BGR2LAB)
    ID=ID.astype(np.int64);ID=ID[...,2]*65536+ID[...,1]*256+ID[...,0]
    z=np.zeros((H,W),np.float32);fg=np.zeros((H,W),np.float32)
    for v in np.unique(ID):
        how=kind.get('#%06x'%v,'flat')
        if how=='flat':continue
        c,lab,st,_=cv2.connectedComponentsWithStats((ID==v).astype(np.uint8),connectivity=8)
        for i in range(1,c):
            x,y,w,h,A=st[i]
            if A<25 or A>.13*H*W:continue
            s=cv2.copyMakeBorder((lab[y:y+h,x:x+w]==i).astype(np.uint8),1,1,1,1,cv2.BORDER_CONSTANT);d=cv2.distanceTransform(s,cv2.DIST_L2,5)[1:-1,1:-1];R=min(d.max(),6 if how=='box' else 60)
            t=np.clip(d/R,0,1);z[y:y+h,x:x+w]+=np.sqrt(np.clip(1-(1-t)**2,0,1))*R*(.5 if how=='box' else .8)*(d>0)
            if how!='leaf':fg[y:y+h,x:x+w]=np.maximum(fg[y:y+h,x:x+w],s[1:-1,1:-1])
    z=cv2.GaussianBlur(z,(0,0),3.2);gx,gy=cv2.Sobel(z,5,1,0)/8,cv2.Sobel(z,5,0,1)/8;lx,ly=LIGHT[n];nn=np.sqrt(gx*gx+gy*gy+1);sh=(-gx*lx-gy*ly+.75)/nn-.75
    sh=cv2.GaussianBlur(sh,(0,0),1.6)
    M=np.float32([[1,0,-lx*20],[0,1,14]]);cast=cv2.GaussianBlur(cv2.warpAffine(fg,M,(W,H)),(0,0),13)*(1-cv2.GaussianBlur(fg,(0,0),2))
    d=lambda s:(lambda v:v/v.std())(cv2.GaussianBlur(rng.normal(size=(H,W)).astype(np.float32),(0,0),s))
    y,x=np.mgrid[0:H,0:W].astype(np.float32);far=np.clip(np.hypot((x-W/2)/(W*.52),(y-H*.3)/(H*.72)),0,1.3)**2
    k2=.35 if n=='hanriver' else 1
    S[...,0]=100*(np.clip(S[...,0],0,100)/100)**(1.35+.55*far)+sh*34*k2-cast*17*k2+np.tanh(d(60))*3
    S[...,1:]=S[...,1:]*1.15+(sh*k2)[...,None]*np.float32([4,12])-(cast*k2)[...,None]*np.float32([-2,3])
    S=cv2.GaussianBlur(S,(0,0),1.5);return (np.clip(cv2.cvtColor(S,cv2.COLOR_LAB2BGR),0,1)*255).astype(np.uint8)


CFG=[('block1_conv1',),('block1_conv2',),'M',('block2_conv1',),('block2_conv2',),'M',('block3_conv1',),('block3_conv2',),('block3_conv3',),('block3_conv4',),'M',('block4_conv1',)]
W19={}
MEAN=torch.tensor([103.939,116.779,123.68]).view(1,3,1,1)
def feats(x):
    x=x[:,[2,1,0]]*255-MEAN;out=[]
    for c in CFG:
        if c=='M':x=F.max_pool2d(x,2);continue
        w=W19[c[0]];x=F.relu(F.conv2d(F.pad(x,(1,1,1,1),mode='replicate'),w['w'].permute(3,2,0,1).contiguous(),w['b']))
        if c[0] in('block2_conv1','block2_conv2','block3_conv1','block3_conv2','block3_conv3','block4_conv1'):out.append(x)
    s=out[2].shape[-2:]
    out=[F.interpolate(o,size=s,mode='bilinear',align_corners=False) if o.shape[-1]<s[1] else F.adaptive_avg_pool2d(o,s) for o in out]
    return torch.cat([o/(o.pow(2).sum(1).mean().sqrt()+1e-6) for o in out],1)
def load(p,box=None):
    i=Image.open(FOLDER/p).convert('RGB')
    if box:i=i.crop([int(v*(i.width if k%2==0 else i.height)) for k,v in enumerate(box)])
    return i
def T(i,long):
    k=long/max(i.size);i=i.resize((max(16,round(i.width*k)),max(16,round(i.height*k))),Image.LANCZOS);return torch.tensor(np.asarray(i,np.float32)/255).permute(2,0,1)[None]
# Faces and hands are left out: curtains, flowers, chairs, floors and the sea only
# Number in the museum, and the parts used, as shares of the photograph: left, top, right, bottom
RENOIR=dict(piano=('459112.jpg',[(.1,.05,.42,.14),(.38,.05,.94,.34),(.06,.36,.26,.56),(.56,.55,.93,.93),(.06,.74,.5,.93)]),salon=('438815.jpg',[(.04,.05,.4,.24),(.64,.05,.95,.55),(.47,.75,.95,.95)]),
 mums=('437430.jpg',[(.07,.1,.93,.93)]),sea=('437424.jpg',[(.55,.05,.95,.4),(.05,.05,.27,.5),(.05,.52,.28,.94)]),daughters=('438014.jpg',[(.4,.04,.94,.18),(.06,.72,.94,.95)]),harbor=('437427.jpg',[(.05,.06,.95,.94)]))
def recolour(c,px,amount):
    # The palette of the paintings, laid over the drawing's own (Monge-Kantorovich map of the two colour clouds)
    q=c[0].flatten(1).T;mq,mp=q.mean(0),px.mean(0);a=torch.cov(q.T)+1e-4*torch.eye(3);b=torch.cov(px.T)+1e-4*torch.eye(3)
    def rt(m,p):
        l,v=torch.linalg.eigh(m);return v@torch.diag(l.clamp_min(1e-7)**p)@v.T
    A=rt(a,-.5)@rt(rt(a,.5)@b@rt(a,.5),.5)@rt(a,-.5)
    return (c*(1-amount)+((q-mq)@A.T+mp*.5+mq*.5).T.view_as(c)*amount).clamp(.02,.98)
def match(c,s):
    mu_c,mu_s=c.mean(0),s.mean(0);a=F.normalize(c-mu_c,dim=1);b=F.normalize(s-mu_s,dim=1)
    return torch.cat([(q@b.T).argmax(1) for q in a.split(4096)])
def painted(C,styles,longs=(160,320,640),amount=.55,alpha=.15,iters=(70,60,45,26),scale=.62,cap=26000):
    crops=[(load(RENOIR[n][0],b),max(b[2]-b[0],0)*Image.open(FOLDER/RENOIR[n][0]).width) for n in styles for b in RENOIR[n][1]]
    x=None;t=time.time();px=torch.cat([T(i,90)[0].flatten(1).T for i,_ in crops])
    for L,n in zip(longs,iters):
        c=recolour(T(C,L),px,amount);sizes=c.shape[-2:]
        with torch.no_grad():
            fs=[]
            for i,_ in crops:
                fs.append(feats(T(i,max(48,L*scale*max(i.size)/3000*1.0)))[0].flatten(1).T)
            S=torch.cat(fs)
            if len(S)>cap:S=S[torch.randperm(len(S),generator=torch.Generator().manual_seed(1))[:cap]]
        base=c if x is None else F.interpolate(x,size=sizes,mode='bicubic',align_corners=False)*(1-alpha)+c*alpha
        with torch.no_grad():
            f=feats(base)[0];hh,ww=f.shape[-2:];tgt=S[match(f.flatten(1).T,S)].T.view(1,-1,hh,ww)
        pyr=[];q=base
        for _ in range(4):
            d=F.avg_pool2d(q,2,ceil_mode=True);u=F.interpolate(d,size=q.shape[-2:],mode='bilinear',align_corners=False);pyr.append((q-u).detach().clone().requires_grad_());q=d
        pyr.append(q.detach().clone().requires_grad_())
        def build():
            q=pyr[-1]
            for p in pyr[-2::-1]:q=F.interpolate(q,size=p.shape[-2:],mode='bilinear',align_corners=False)+p
            return q
        opt=torch.optim.Adam(pyr,lr=4e-3)
        for k in range(n):
            opt.zero_grad();im=build();g=feats(im.clamp(-.1,1.1))
            p=max(3,L//110);loss=(1-F.cosine_similarity(g,tgt,dim=1)).mean()+.12*(g-tgt).pow(2).sum(1).mean()/6+14*(F.avg_pool2d(im,p)-F.avg_pool2d(c,p)).pow(2).mean()+2*(im-im.clamp(0,1)).pow(2).mean()
            loss.backward();opt.step()
        x=build().detach().clamp(0,1);print(L,len(S),round(loss.item(),3),round(time.time()-t),flush=True)
    return x[0].permute(1,2,0).numpy()[...,::-1].copy()


lab=lambda a:cv2.cvtColor(cv2.resize(a.astype(np.float32),(1200,750),interpolation=cv2.INTER_CUBIC).clip(0,1),cv2.COLOR_BGR2LAB)
def guided(g,p,r,e):
    b=lambda v:cv2.blur(v,(r,r));mg,mp=b(g),b(p);a=(b(g*p)-mg*mp)/(b(g*g)-mg*mg+e);return b(a)*g+b(mp-a*mg)
def softened(paint,drawing):
    P,C=lab(paint),lab(drawing/255);out=P.copy()
    # Stray specks of colour go; the colour then follows the drawn shapes
    for i in(1,2):
        m=cv2.medianBlur(((P[...,i]+128)).round().clip(0,255).astype(np.uint8),17).astype(np.float32)-128
        out[...,i]=.62*guided(C[...,i],guided(C[...,0],m,13,6),13,4)+.38*(C[...,i]*1.05+(cv2.GaussianBlur(m,(0,0),40)-cv2.GaussianBlur(C[...,i],(0,0),40)))
    l=P[...,0].copy()
    for _ in range(3):l=cv2.bilateralFilter(l,0,8,5)
    tone=C[...,0]+cv2.GaussianBlur(P[...,0]-C[...,0],(0,0),18)
    l=.5*l+.5*tone;out[...,0]=l*.75+cv2.GaussianBlur(l,(0,0),2.5)*.25
    glow=cv2.GaussianBlur(out[...,0],(0,0),26);out[...,0]=out[...,0]*.88+glow*.12
    k=np.clip((72-out[...,0])/60,0,1);out[...,1]+=1.5+2*k;out[...,2]+=4+5*k
    return np.clip(cv2.cvtColor(out,cv2.COLOR_LAB2BGR),0,1)


FOLDER=Path(sys.argv[1] if len(sys.argv)>1 else '.')
STYLE=dict(hanriver='sea harbor piano',desk='piano daughters salon',office='sea piano harbor',living='piano salon daughters',kitchen='piano mums sea',fireplace='salon daughters mums')


if __name__=='__main__':
    def grab(name,o):
        if isinstance(o,h5py.Dataset):W19.setdefault(name.split('/')[0],{})['b' if o.ndim==1 else 'w']=torch.tensor(o[()])
    with h5py.File(FOLDER/'vgg.h5') as h:h.visititems(grab)
    shots={}
    with sync_playwright() as pw:
        page=pw.chromium.launch().new_page(viewport=dict(width=W,height=H))
        def shot(svg):
            page.set_content('<style>body{margin:0}</style>'+svg);return cv2.imdecode(np.frombuffer(page.screenshot(),np.uint8),cv2.IMREAD_COLOR)
        for name,scene in SCENES.items():
            flat,kind=pieces(scene);shots[name]=(shot(scene()),shot(flat),kind)
    for k,name in enumerate(SCENES):
        if sys.argv[2:] and name not in sys.argv[2:]:continue
        drawing=lit(name,k,*shots[name]);paint=painted(Image.fromarray(drawing[...,::-1]),STYLE[name].split())
        # A little paler than the painting, so the plants stay the clearest thing.
        art=softened(paint,drawing)[...,::-1]*.92+np.float32([1,.98,.94])*.08
        Image.fromarray((art*255).round().astype(np.uint8)).save(ART/f'greenhouse-sky-place-{name}.webp',quality=84,method=6)
