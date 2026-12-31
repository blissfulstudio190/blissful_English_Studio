// Callers own permissions, filenames and feedback. Keep browser resources short-lived.
function downloadStudioBlob(blob,filename,releaseAfter=1000){
 const link=document.createElement('a'),url=URL.createObjectURL(blob);
 try{
  link.href=url;link.download=filename;
  document.body.append(link);link.click();
 }finally{
  link.remove();
  // Browsers may consume the URL asynchronously, especially for large PDFs.
  setTimeout(()=>URL.revokeObjectURL(url),releaseAfter);
 }
}

async function copyStudioText(value){
 // Reject on blocked/insecure contexts so the caller can offer manual copying.
 await navigator.clipboard.writeText(String(value));
}

// Every member and teacher file upload shares this limit with studio_upload_limits.py.
const STUDIO_UPLOAD_MAX=3*1024*1024,STUDIO_UPLOAD_ENCODED=4*Math.ceil(STUDIO_UPLOAD_MAX/3);

// The wildcard is an OS photo-picker hint, not validation. Each storage
// destination retains its existing accepted formats and size budget.
const StudioPhoto=(()=>{
 const formats=Object.freeze(['image/jpeg','image/png','image/webp']);
 const makePolicy=(maxBytes,types,sizeError,formatError=sizeError)=>Object.freeze({maxBytes,types,sizeError,formatError});
 const legacyError='JPG, PNG, WebP 사진을 3MB 이하로 첨부해 주세요.';
 const journalError='JPG, PNG, WebP 사진을 15MB 이하로 첨부해 주세요.';
 const policies=Object.freeze({
  avatar:makePolicy(5*1024*1024,formats,'5MB 이하의 JPG, PNG, WebP 사진을 선택해 주세요.'),
  legacy:makePolicy(STUDIO_UPLOAD_MAX,formats,legacyError),
  journal:makePolicy(15*1024*1024,formats,journalError),
  rich:makePolicy(650000,Object.freeze([...formats,'image/gif']),'본문 이미지 한 장은 약 650 KB 이하로 줄여 주세요.','지원되는 이미지 형식: PNG, JPEG, WEBP, GIF')
 });
 // Android opens one photo app (Google Photos on many phones) for a field that takes images only. With a second
 // type it asks instead: camera, gallery or files. A file that is not a photo is still refused by read().
 if(/Android/i.test(navigator.userAgent))document.addEventListener('click',event=>{
  const field=event.target;
  if(field.matches?.('input[type=file][accept="image/*"]'))field.accept='image/*,application/octet-stream';
 },true);
 function createInput({multiple=false}={}){
  const input=document.createElement('input');
  input.type='file';input.accept='image/*';input.hidden=true;input.multiple=multiple;
  return input;
 }
 function takeFiles(input){
  // Snapshot before clearing, including after cancelling/reselecting a file.
  const files=Array.from(input.files||[]);input.value='';return files;
 }
 function error(file,kind){
  const policy=policies[kind];
  if(!file||!Number.isFinite(file.size)||file.size<0||file.size>policy.maxBytes)return policy.sizeError;
  if(!policy.types.includes(file.type))return policy.formatError;
  return '';
 }
 function validate(file,kind){const problem=error(file,kind);if(problem)throw Error(problem)}
 async function read(file,kind){
  validate(file,kind);
  return new Promise((resolve,reject)=>{
   const reader=new FileReader();
   reader.onload=()=>resolve(String(reader.result));
   reader.onerror=reader.onabort=()=>reject(Error('사진을 읽지 못했어요.'));
   reader.readAsDataURL(file);
  });
 }
 async function withImage(file,kind,transform){
  validate(file,kind);
  const url=URL.createObjectURL(file);
  try{
   const img=new Image();img.src=url;await img.decode();
   if(!img.naturalWidth||!img.naturalHeight)throw Error();
   return transform(img);
  }catch{throw Error('사진을 열 수 없어요. 다른 파일을 선택해 주세요.')}
  finally{URL.revokeObjectURL(url)}
 }
 // The CSS filter functions, worked out on the pixels: Safari has no filter for a canvas.
 // Each step is a 3×3 colour matrix and an offset, as in the Filter Effects specification.
 function toneSteps(tones){
  const mix=(a,b)=>a.map((row,i)=>row.map((v,j)=>v*b+(i===j?1-b:0)));
  const grey=[[.2126,.7152,.0722],[.2126,.7152,.0722],[.2126,.7152,.0722]],brown=[[.393,.769,.189],[.349,.686,.168],[.272,.534,.131]];
  const even=v=>[[v,0,0],[0,v,0],[0,0,v]];
  return tones.map(([kind,v])=>kind==='brightness'?[even(v),0]:kind==='contrast'?[even(v),127.5*(1-v)]:kind==='sepia'?[mix(brown,v),0]:[mix(grey,kind==='grayscale'?v:1-v),0]);
 }
 function applyTones(ctx,width,height,tones){
  if(!tones.length)return;
  const image=ctx.getImageData(0,0,width,height),data=image.data,steps=toneSteps(tones).map(([m,offset])=>[...m.flat(),offset]);
  for(let i=0;i<data.length;i+=4){
   let r=data[i],g=data[i+1],b=data[i+2];
   for(const m of steps){
    const x=m[0]*r+m[1]*g+m[2]*b+m[9],y=m[3]*r+m[4]*g+m[5]*b+m[9],z=m[6]*r+m[7]*g+m[8]*b+m[9];
    r=x<0?0:x>255?255:x;g=y<0?0:y>255?255:y;b=z<0?0:z>255?255:z;
   }
   data[i]=r;data[i+1]=g;data[i+2]=b;
  }
  ctx.putImageData(image,0,0);
 }
 // crop is the part to keep, as fractions of the photo: {x,y,w,h}. `stored` makes the sharper picture that is
 // kept beside the entry; without it the picture is small enough to live inside the writing.
 async function journalImage(file,crop={x:0,y:0,w:1,h:1},tones=[],stored=false){
  const [bounds,best,least,limit]=stored?[[1440,1200,1000],.88,.48,700000]:[[1000,800,640,512],.8,.24,145000];
  // Decode originals locally and sequentially at the call site; retain the
  // existing saved inline-photo dimensions and data-URL budget.
  return withImage(file,'journal',img=>{
   const canvas=document.createElement('canvas'),left=crop.x*img.naturalWidth,top=crop.y*img.naturalHeight,wide=crop.w*img.naturalWidth,high=crop.h*img.naturalHeight;
   for(const bound of bounds){
    const scale=Math.min(1,bound/Math.max(wide,high));
    canvas.width=Math.max(1,Math.round(wide*scale));canvas.height=Math.max(1,Math.round(high*scale));
    const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,left,top,wide,high,0,0,canvas.width,canvas.height);applyTones(ctx,canvas.width,canvas.height,tones);
    for(let quality=best;quality>=least;quality-=.08){const result=canvas.toDataURL('image/jpeg',quality);if(result.length<=limit)return result}
   }
   throw Error('사진 용량');
  });
 }
 return Object.freeze({createInput,takeFiles,error,read,withImage,journalImage,applyTones});
})();

async function prepareAvatar(file,{quality=.85}={}){
 return StudioPhoto.withImage(file,'avatar',img=>{
  const n=Math.min(img.naturalWidth,img.naturalHeight);
  const canvas=document.createElement('canvas');canvas.width=canvas.height=256;
  canvas.getContext('2d').drawImage(img,(img.naturalWidth-n)/2,(img.naturalHeight-n)/2,n,n,0,0,256,256);
  return canvas.toDataURL('image/jpeg',quality);
 });
}
