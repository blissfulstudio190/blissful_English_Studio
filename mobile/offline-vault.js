import * as Crypto from 'expo-crypto';
import * as SecureStore from 'expo-secure-store';
import { File, Paths } from 'expo-file-system';
import bridge from './bridge.cjs';

const {validOfflineDocument}=bridge;
const KEY='studio.offline.v1.key';
const file=new File(Paths.document,'studio-offline-v1.enc');
const WEEK=7*86400*1000;
const cryptoOptions={keychainAccessible:SecureStore.WHEN_UNLOCKED_THIS_DEVICE_ONLY};
function bytes(text){const s=encodeURIComponent(text),a=[];for(let i=0;i<s.length;i++){if(s[i]==='%'){a.push(parseInt(s.slice(i+1,i+3),16));i+=2}else a.push(s.charCodeAt(i))}return Uint8Array.from(a)}
function utf8(a){return decodeURIComponent(Array.from(a,b=>'%'+b.toString(16).padStart(2,'0')).join(''))}
async function key(create=false){
  let raw=await SecureStore.getItemAsync(KEY,cryptoOptions);
  if(!raw&&create){const k=await Crypto.AESEncryptionKey.generate(Crypto.AESKeySize.AES256);raw=await k.encoded('base64');await SecureStore.setItemAsync(KEY,raw,cryptoOptions);return k}
  return raw?Crypto.AESEncryptionKey.import(raw,'base64'):null;
}
export async function ownerHash(owner){return Crypto.digestStringAsync(Crypto.CryptoDigestAlgorithm.SHA256,owner)}
export async function clearOffline(){
  // Key removal renders a leftover file unreadable, even if filesystem cleanup fails.
  await SecureStore.deleteItemAsync(KEY,cryptoOptions);
  try{if(file.exists)file.delete()}catch{}
}
async function writeVault(value){
  const k=await key(true),sealed=await Crypto.aesEncryptAsync(bytes(JSON.stringify(value)),k);
  const encoded=await sealed.combined('base64');
  if(!file.exists)file.create({overwrite:true});
  file.write(encoded);
}
export async function readOffline(){
  if(!file.exists)return null;
  try{
    const k=await key(false);if(!k)return null;
    const sealed=Crypto.AESSealedData.fromCombined(await file.text());
    const doc=JSON.parse(utf8(await Crypto.aesDecryptAsync(sealed,k)));
    if(!doc||typeof doc.owner!=='string'||!Number.isFinite(doc.expires)||!validOfflineDocument(doc.document))return null;
    if(doc.expires<Date.now()){await clearOffline();return null;}
    return doc;
  }catch{return null}
}
// Single explicitly pinned document; never store login cookies/passwords.
export async function saveOffline(owner, document){
  if(!validOfflineDocument(document))throw Error('지원되는 텍스트 문서를 선택해 주세요.');
  const expires=Math.min(Date.now()+WEEK,document.expires??Number.MAX_SAFE_INTEGER);
  if(expires<=Date.now())throw Error('문서의 저장 기간이 지났습니다.');
  await writeVault({owner:await ownerHash(owner),expires,document});
}
