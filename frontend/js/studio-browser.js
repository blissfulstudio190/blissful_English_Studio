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

async function prepareAvatar(file,{quality=.85}={}){
 if(!['image/jpeg','image/png','image/webp'].includes(file.type)||file.size>5*1024*1024)
  throw Error('5MB 이하의 JPG, PNG, WebP 사진을 선택해 주세요.');
 const url=URL.createObjectURL(file);
 try{
  const img=new Image();img.src=url;await img.decode();
  const n=Math.min(img.naturalWidth,img.naturalHeight);
  if(!n)throw Error();
  const canvas=document.createElement('canvas');canvas.width=canvas.height=256;
  canvas.getContext('2d').drawImage(img,(img.naturalWidth-n)/2,(img.naturalHeight-n)/2,n,n,0,0,256,256);
  return canvas.toDataURL('image/jpeg',quality);
 }catch{
  throw Error('사진을 열 수 없어요. 다른 파일을 선택해 주세요.');
 }finally{URL.revokeObjectURL(url)}
}
