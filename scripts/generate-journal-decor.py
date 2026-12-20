"""Print original, deterministic PNG-backed journal artwork CSS. No external assets."""
from PIL import Image,ImageDraw,ImageFilter
from io import BytesIO
import base64,random,math
def uri(im):
 b=BytesIO();im.save(b,'PNG',optimize=True);return 'data:image/png;base64,'+base64.b64encode(b.getvalue()).decode()
# Original stylized, restrained corner illustrations; central writing area stays blank.
def motif(kind):
 im=Image.new('RGBA',(192,192));d=ImageDraw.Draw(im);rng=random.Random(17)
 if kind in ('botanical','lavender'):
  for k in range(7):
   x=8+k*22;y=5+int(16*math.sin(k))
   d.line([(x,0),(x+12,47),(x+32,94)],fill=(103,133,94,140),width=2)
   for j in range(5):
    xx=x+j*6;yy=y+j*15
    if kind=='botanical':
     d.ellipse((xx-14,yy-8,xx+5,yy+10),fill=(139,163,122,125))
     d.ellipse((xx+6,yy+2,xx+28,yy+17),fill=(90,129,111,105))
    else:
     for dx,dy in [(-4,0),(2,6),(9,1),(6,-6)]:
      d.ellipse((xx+dx,yy+dy,xx+dx+10,yy+dy+10),fill=(166+k*4,139+j*4,204,95))
 elif kind=='daydream':
  for i in range(35):
   x=rng.randrange(-30,170);y=rng.randrange(-30,50);r=rng.randrange(15,48)
   d.ellipse((x-r,y-r,x+r,y+r),fill=(132,190+rng.randrange(32),232,40))
  im=im.filter(ImageFilter.GaussianBlur(5))
 elif kind in ('letter','scrapbook','cafe'):
  # Washi paper, antique ink lines and small café cup.
  d.polygon([(0,4),(119,0),(128,73),(0,86)],fill=(189,151,102,85))
  d.polygon([(5,18),(98,7),(107,63),(12,77)],fill=(244,226,194,220))
  for y in range(23,60,10):d.line((18,y,87,y-5),fill=(119,91,69,75),width=2)
  d.polygon([(64,0),(140,7),(136,20),(60,13)],fill=(223,181,118,130))
  if kind=='cafe':
   d.ellipse((117,16,181,75),fill=(173,118,82,120));d.ellipse((125,20,173,68),fill=(250,233,211,230));d.ellipse((132,27,166,61),fill=(117,71,42,220));d.arc((170,34,189,58),-90,90,fill=(154,104,69,200),width=4)
  if kind=='scrapbook':d.polygon([(88,52),(145,40),(159,101),(102,113)],fill=(228,186,162,180));d.polygon([(98,57),(139,48),(149,88),(107,97)],fill=(135,165,141,140))
 return im
def character(kind,variant=False):
 im=Image.new('RGBA',(104,104));d=ImageDraw.Draw(im);ink='#59483f';cream='#fff4e9'
 if kind in ('bear','rabbit','cat'):
  fill={'bear':'#d2a979','rabbit':'#f6e6f0','cat':'#f3c59b'}[kind]
  if kind=='rabbit':
   for x in (30,55):d.rounded_rectangle((x,4,x+17,43),8,fill=fill,outline=ink,width=2);d.rounded_rectangle((x+5,9,x+12,30),3,fill='#eaaac1')
  elif kind=='bear':
   for x in (20,66):d.ellipse((x-7,16,x+12,36),fill=fill,outline=ink,width=2);d.ellipse((x-2,22,x+6,30),fill='#efc3a4')
  else:
   d.polygon([(20,40),(21,12),(43,30),(63,30),(82,12),(86,44)],fill=fill,outline=ink,width=2)
  d.rounded_rectangle((31,67,75,98),15,fill=fill,outline=ink,width=2)
  d.ellipse((16,26,89,81),fill=fill,outline=ink,width=2)
  for x in (36,68):
   if variant:d.arc((x-5,47,x+5,55),190,350,fill=ink,width=2)
   else:d.ellipse((x-3,48,x+3,54),fill=ink)
   d.ellipse((x-10,57,x-1,63),fill='#e49a98')
  d.ellipse((49,55,55,60),fill=ink);d.arc((46,56,58,66),0,180,fill=ink,width=2)
  if variant:d.ellipse((77,65,99,81),fill=fill,outline=ink,width=2)
 elif kind=='flower':
  d.line((52,58,52,92),fill='#708e68',width=5);d.ellipse((29,68,53,80),fill='#8fb180');d.ellipse((53,73,78,85),fill='#8fb180')
  for a in range(0,360,60):
   x=52+math.cos(math.radians(a))*21;y=43+math.sin(math.radians(a))*21
   d.ellipse((x-15,y-15,x+15,y+15),fill='#e6b5d7',outline='#a7789e',width=2)
  d.ellipse((39,30,65,56),fill='#f8d88d');d.ellipse((46,40,49,44),fill=ink);d.ellipse((55,40,58,44),fill=ink);d.arc((48,43,56,50),0,180,fill=ink,width=1)
 elif kind=='tea':
  d.rounded_rectangle((18,39,78,88),13,fill='#e6ddf4',outline=ink,width=2);d.arc((72,45,95,72),-90,90,fill=ink,width=3);d.ellipse((18,34,78,48),fill='#b28164',outline=ink,width=2)
  d.arc((35,9,50,34),90,270,fill='#ba9fc2',width=3);d.arc((53,10,68,35),90,270,fill='#ba9fc2',width=3)
 else:
  d.ellipse((13,22,55,65),fill='#ed9eb0');d.ellipse((49,22,91,65),fill='#ed9eb0');d.polygon([(15,49),(52,91),(89,49)],fill='#ed9eb0')
  d.ellipse((34,43,40,49),fill=ink);d.ellipse((64,43,70,49),fill=ink);d.arc((45,48,59,61),0,180,fill=ink,width=2)
 return im
css=[]
for k in ('botanical','lavender','daydream','letter','scrapbook','cafe'):
 art=motif(k)
 css.append(f'[data-journal-layout="{k}"]{{--journal-art:url({uri(art)});--journal-art-bottom:url({uri(art.rotate(180))})}}')
for k,kind in zip(('bear','rabbit','cat','flower','tea','heart','bounce','wave','love','sparkle','dance','sleep'),('bear','rabbit','cat','flower','tea','heart','rabbit','bear','heart','flower','cat','tea')):
 css.append(f'[data-journal-sticker="{k}"]{{--journal-sticker-image:url({uri(character(kind,k in ("bounce","wave","love","sparkle","dance","sleep")))})}}')
print('\n'.join(css))
