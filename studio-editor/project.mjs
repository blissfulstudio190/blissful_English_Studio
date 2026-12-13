// Convert the current Content Studio snapshot into independent SDK tracks.
// All media stays in this browser session. Data URIs avoid temporary public hosting.
export function createProject({images,seconds,audio=[],music=null,cues=[],style={},aspect='vertical',fade=false}){
  if(!Array.isArray(images)||!images.length||images.length>6||seconds.length!==images.length||seconds.some(s=>!Number.isFinite(s)||s<=0)||seconds.reduce((a,b)=>a+b,0)>180.001)throw Error('Invalid slide durations.');
  const [width,height]=aspect==='wide'?[960,540]:aspect==='square'?[720,720]:[540,960];
  const clips=[];let start=0;
  for(let i=0;i<images.length;i++){
    const src=images[i];if(!/^data:image\/(jpeg|png);base64,/.test(src))throw Error('Invalid slide image.');
    clips.push({asset:{type:'image',src},start,length:seconds[i],fit:'contain',...(fade?{transition:{in:'fade',out:'fade'}}:{})});start+=seconds[i];
  }
  const duration=start,tracks=[];
  const size=({small:22,medium:28,large:34}[style.size]||28)*Math.min(width/540,height/960);
  const textColor={white:'#ffffff',ivory:'#fff4e9',lavender:'#f0dff5'}[style.color]||'#ffffff';
  const position=({top:'top',middle:'center',bottom:'bottom'}[style.position]||'bottom');
  const captionClips=cues.filter(c=>Number.isFinite(c.start)&&Number.isFinite(c.end)&&c.start>=0&&c.end>c.start&&c.start<duration).map(c=>({
    asset:{type:'rich-text',text:[c.text,c.ko].filter(Boolean).join('\n'),font:{family:c.ko?'Noto Sans KR':style.font==='serif'?'Noto Serif':'Noto Sans',size:Math.round(size),weight:400,color:textColor,opacity:1},background:{color:'#382530',opacity:Math.max(0,Math.min(1,(style.opacity??75)/100)),borderRadius:4},padding:{top:6,right:10,bottom:6,left:10},align:{horizontal:'center',vertical:'middle'}},
    start:c.start,length:Math.min(c.end,duration)-c.start,width:Math.round(width*.86),height:Math.round(Math.max(65,height*.15)),position,offset:{x:0,y:position==='bottom'?.035:position==='top'?-.035:0},fit:'none'
  }));
  if(captionClips.length)tracks.push({clips:captionClips});
  tracks.push({clips});
  const voiceClips=audio.map(a=>({asset:{type:'audio',src:'data:audio/wav;base64,'+a.wav,volume:1},start:a.start,length:Math.min(a.length,duration-a.start)})).filter(a=>a.length>0);
  if(voiceClips.length)tracks.push({clips:voiceClips});
  if(music&&music.length>0&&music.wav){
    const musicClips=[];for(let at=0;at<duration-.001;at+=music.length){if(musicClips.length>=180)throw Error('Music segment is too short.');musicClips.push({asset:{type:'audio',src:'data:audio/wav;base64,'+music.wav,volume:music.volume},start:at,length:Math.min(music.length,duration-at)});}
    if(musicClips.length)tracks.push({clips:musicClips});
  }
  return {timeline:{background:'#faf7f4',tracks},output:{format:'mp4',size:{width,height},fps:25}};
}
