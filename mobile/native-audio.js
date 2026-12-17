import { createAudioPlayer, setAudioModeAsync } from 'expo-audio';
import { Directory, File, Paths } from 'expo-file-system';

// Single active native clip; the existing web speech engine remains responsible
// for account consent, synthesis, timings, prefetch, and source checkpoints.
export function nativeAudio(send) {
  const dir=new Directory(Paths.cache,'studio-reader-audio');
  let clip=null, generation=0;
  function discard() {
    generation++;
    const old=clip;clip=null;
    if(!old)return;
    clearTimeout(old.timer);
    try{old.listener?.remove()}catch{}
    try{old.player?.pause()}catch{}
    try{old.player?.setActiveForLockScreen(false)}catch{}
    try{old.player?.remove()}catch{}
    try{if(old.file?.exists)old.file.delete()}catch{}
  }
  function clean() {
    discard();try{if(dir.exists)dir.delete()}catch{}
  }
  function emit(c,extra={},status=null) {
    if(clip!==c)return;
    const s=status||c.player?.currentStatus||{};
    send({type:'audio-status',id:c.id,loaded:!!s.isLoaded,playing:!!s.playing,time:Number(s.currentTime)||0,
      duration:Number(s.duration)||0,finished:!!s.didJustFinish, buffering:!!s.isBuffering, ...extra});
  }
  function checkDeadline(c) {
    if(clip!==c||!c.deadline||Date.now()<c.deadline)return false;
    c.deadline=0;try{c.player?.pause();c.player?.setActiveForLockScreen(false)}catch{}emit(c,{sleep:true});return true;
  }
  function deadline(c,value){
    c.deadline=value;clearTimeout(c.timer);
    if(value)c.timer=setTimeout(()=>checkDeadline(c),Math.max(0,value-Date.now()));
  }
  async function load(x) {
    discard();const token=generation;let file;
    try{
      if(!dir.exists)dir.create({intermediates:true,idempotent:true});
      file=new File(dir,x.id+(x.mime==='audio/mpeg'?'.mp3':'.wav'));
      file.create({overwrite:true});file.write(x.data,{encoding:'base64'});
      const c=clip={id:x.id,file,player:null,owner:x.owner,deadline:0};
      await setAudioModeAsync({playsInSilentMode:true,shouldPlayInBackground:true,interruptionMode:'doNotMix',allowsRecording:false});
      if(token!==generation||clip!==c)return;
      const player=c.player=createAudioPlayer({uri:file.uri},{updateInterval:250});
      player.volume=x.volume;player.setPlaybackRate(x.rate);
      c.listener=player.addListener('playbackStatusUpdate',status=>{if(!checkDeadline(c))emit(c,{},status)});
      deadline(c,x.deadline);emit(c);
    }catch{
      if(token===generation){send({type:'audio-status',id:x.id,error:'음성을 네이티브 플레이어에서 열 수 없습니다.'});discard()}
      try{if(file?.exists)file.delete()}catch{}
    }
  }
  function command(x) {
    const c=clip;if(!c||c.id!==x.id)return;
    const p=c.player;
    try{
      if(x.command==='dispose'){discard();return}
      if(x.command==='deadline'){deadline(c,x.value);return}
      if(x.command==='status'){emit(c);return}
      if(!p)return;
      if(x.command==='play'&&!checkDeadline(c)){
        p.setActiveForLockScreen(true,{title:'Blissful English Studio',artist:'Reader'},{showSeekBackward:true,showSeekForward:true});
        p.play();
      }else if(x.command==='pause')p.pause();
      else if(x.command==='seek')void p.seekTo(x.value).catch(()=>emit(c,{error:'이동할 수 없습니다.'}));
      else if(x.command==='rate')p.setPlaybackRate(x.value);
      else if(x.command==='volume')p.volume=x.value;
      emit(c);
    }catch{emit(c,{error:'음성을 제어할 수 없습니다.'});discard()}
  }
  return {load,command,discard,clean};
}
