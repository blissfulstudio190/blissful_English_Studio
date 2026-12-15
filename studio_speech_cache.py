"""Private, bounded, non-backed-up speech cache. No original text is stored."""
from contextlib import contextmanager
from pathlib import Path
import hashlib, hmac, json, os, struct, tempfile, time, fcntl, shutil, subprocess

TTL=30*86400
MAX_BYTES=200*1024*1024
MIN_FREE=200*1024*1024

class SpeechCacheBusy(RuntimeError): pass

class SpeechCache:
    def __init__(self, db_path, secret):
        self.root=Path(db_path).resolve().parent/'private-speech-cache'
        self.secret=secret.encode()
        self.root.mkdir(mode=0o700,exist_ok=True)
        if self.root.is_symlink(): raise OSError('Unsafe speech cache')
    def prefix(self, owner):
        return hmac.new(self.secret,('owner:'+owner).encode(),hashlib.sha256).hexdigest()
    def path(self, owner, text, options):
        key=hmac.new(self.secret,json.dumps(['tts-v1',text,list(options)],ensure_ascii=False).encode(),hashlib.sha256).hexdigest()
        return self.root/(self.prefix(owner)+'-'+key+'.audio')
    @contextmanager
    def lock(self):
        with open(self.root/'.lock','a+b') as lock:
            try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError: raise SpeechCacheBusy('음성 처리 중입니다. 잠시 후 다시 눌러 주세요.')
            yield
    def prune(self, needed=0):
        now=time.time(); entries=[]; total=0
        for p in self.root.glob('*.audio'):
            if p.is_symlink() or not p.is_file(): continue
            st=p.stat()
            if now-st.st_mtime>=TTL: p.unlink(missing_ok=True)
            else: entries.append((st.st_mtime,p,st.st_size));total+=st.st_size
        for _,p,size in sorted(entries):
            if total+needed<=MAX_BYTES and shutil.disk_usage(self.root).free>=MIN_FREE+needed: break
            p.unlink(missing_ok=True);total-=size
        return total+needed<=MAX_BYTES and shutil.disk_usage(self.root).free>=MIN_FREE+needed
    def read(self,path):
        if not path.is_file() or path.is_symlink(): return None
        try:
            if time.time()-path.stat().st_mtime>=TTL:
                path.unlink(missing_ok=True);return None
            with path.open('rb') as f:
                n=struct.unpack('>I',f.read(4))[0]
                if n>1000000: raise ValueError('Invalid cache metadata')
                data=json.loads(f.read(n)); audio=f.read(12000001)
            if not audio or len(audio)>12000000 or data['mime'] not in ('audio/mpeg','audio/wav') or not isinstance(data['words'],list): raise ValueError('Invalid cache')
            os.utime(path,None)
            return audio,data['words'],data['mime']
        except (OSError,ValueError,KeyError,struct.error,TypeError):
            path.unlink(missing_ok=True);return None
    def store(self,path,audio,words,mime):
        meta=json.dumps({'words':words,'mime':mime},separators=(',',':')).encode()
        size=4+len(meta)+len(audio)
        if not self.prune(size): return False
        fd,tmp=tempfile.mkstemp(prefix='.audio-',dir=self.root)
        try:
            with os.fdopen(fd,'wb') as f:
                f.write(struct.pack('>I',len(meta)));f.write(meta);f.write(audio)
            os.replace(tmp,path)
        finally: Path(tmp).unlink(missing_ok=True)
        return True
    def delete_owner(self,owner):
        for p in self.root.glob(self.prefix(owner)+'-*.audio'): p.unlink(missing_ok=True)

def compress_speech(raw):
    try:
        import imageio_ffmpeg
        p=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-f','wav','-i','pipe:0','-map_metadata','-1','-ac','1','-codec:a','libmp3lame','-b:a','48k','-f','mp3','pipe:1'],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=15,check=True)
        if p.stdout and len(p.stdout)<len(raw): return p.stdout,'audio/mpeg'
    except (ImportError,OSError,subprocess.SubprocessError,RuntimeError): pass
    return raw,'audio/wav'
