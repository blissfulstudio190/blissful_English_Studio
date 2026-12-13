"""Pure subtitle helpers; all times come from Azure's word-boundary events."""
import math
import re

COLORS = {'lavender':'F5CEB9', 'sage':'B6E1B9', 'yellow':'75E6FF'}

def options(data):
    defaults={'mode':'highlight','size':'medium','position':'bottom','color':'lavender','background':'dark','korean':False}
    allowed={'mode':('highlight','phrase','sentence'),'size':('small','medium','large'),'position':('bottom','middle','top'),'color':tuple(COLORS),'background':('dark','outline')}
    if not isinstance(data,dict): raise ValueError('Invalid subtitle settings.')
    for key,values in allowed.items():
        if key in data:
            if data[key] not in values: raise ValueError('Invalid subtitle '+key+'.')
            defaults[key]=data[key]
    if 'korean' in data:
        if type(data['korean']) is not bool: raise ValueError('Invalid translation option.')
        defaults['korean']=data['korean']
    return defaults

def timed_cues(text, words, duration, mode='highlight'):
    """Keep original text and verified UTF-16 offsets; never estimate word times."""
    raw=text.encode('utf-16-le')
    points=[]
    for word in words:
        t,off=word['time'],word['offset']
        if math.isfinite(t) and 0<=t<duration and 0<=off<len(raw)//2 and (not points or (t>points[-1][0] and off>points[-1][1])):
            points.append((t,off))
    if not points: return []
    def segment(a,b):
        return raw[a*2:b*2].decode('utf-16-le',errors='ignore')
    starts=[0]
    for i in range(1,len(points)):
        k=starts[-1]
        excerpt=segment(points[k][1],points[i][1]).strip()
        if re.search(r'[.!?。！？]["\u201d\u2019)]*$',excerpt) or (mode=='sentence' and (len(excerpt)>=80 or points[i][0]-points[k][0]>=6)) or (mode!='sentence' and (len(excerpt)>=34 or i-k>=7 or points[i][0]-points[k][0]>=2.8)):
            starts.append(i)
    cues=[]
    for k,idx in enumerate(starts):
        nxt=starts[k+1] if k+1<len(starts) else len(points)
        end=points[nxt][0] if nxt<len(points) else duration
        pieces=[]
        for j in range(idx,nxt):
            first=0 if j==0 else points[j][1]
            last=points[j+1][1] if j+1<len(points) else len(raw)//2
            pieces.append((points[j][0],segment(first,last)))
        caption=' '.join(''.join(p[1] for p in pieces).split())
        if caption and end>pieces[0][0]:
            cues.append({'start':pieces[0][0],'end':end,'text':caption,'words':pieces})
    return cues

def srt_stamp(seconds):
    ms=max(0,round(seconds*1000))
    return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d},{ms%1000:03d}'

def ass_stamp(seconds):
    cs=max(0,round(seconds*100))
    return f'{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}'

def safe_ass(text):
    # Untrusted caption text must not be interpreted as ASS override commands.
    return re.sub(r'\s+',' ',text).translate(str.maketrans({'\\':'＼','{':'｛','}':'｝'}))

def safe_srt(text):
    return text.translate(str.maketrans({'<':'＜','>':'＞','{':'｛','}':'｝','\\':'＼'}))

def subtitle_files(cues, settings, aspect='vertical'):
    width,height={'vertical':(720,1280),'square':(720,720),'wide':(960,540)}[aspect]
    font_size=round(min(width,height)*{'small':.038,'medium':.052,'large':.065}[settings['size']])
    alignment={'bottom':2,'middle':5,'top':8}[settings['position']]
    margin=round(height*.065)
    font='Noto Sans CJK KR' if settings['korean'] else 'DejaVu Sans'
    border=3 if settings['background']=='dark' else 1
    color=COLORS[settings['color']]
    header=f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Learning,{font},{font_size},&H00FFFFFF,&H00FFFFFF,&H302B2637,&H302B2637,0,0,0,0,100,100,0,0,{border},3,0,{alignment},32,32,{margin},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    srt=[]; events=[]
    for cue in cues:
        start,end=cue['start'],cue['end']
        if end<=start: continue
        ko=cue.get('ko','')
        plain=safe_srt(cue['text'])+('\n'+safe_srt(ko) if ko else '')
        srt.append(f'{len(srt)+1}\n{srt_stamp(start)} --> {srt_stamp(end)}\n{plain}')
        translated=(r'\N'+r'{\fs'+str(round(font_size*.8))+r'\1c&HFFFFFF&}'+safe_ass(ko)) if ko else ''
        def event(a,b,caption):
            if ass_stamp(b)!=ass_stamp(a):
                events.append(f'Dialogue: 0,{ass_stamp(a)},{ass_stamp(b)},Learning,,0,0,0,,{caption}{translated}')
        if settings['mode']!='highlight':
            event(start,end,safe_ass(cue['text']))
        else:
            words=cue['words']
            for i,(when,_) in enumerate(words):
                until=words[i+1][0] if i+1<len(words) else end
                parts=[]
                for j,(_,word) in enumerate(words):
                    part=safe_ass(word)
                    if i==j:
                        # Preserve trailing spaces so every event has the same line wrapping.
                        part=r'{\1c&H'+color+'&}'+part+r'{\1c&HFFFFFF&}'
                    parts.append(part)
                event(when,until,''.join(parts).strip())
    return '\n\n'.join(srt)+'\n',header+'\n'.join(events)+'\n'
