import * as Crypto from 'expo-crypto';
import * as SecureStore from 'expo-secure-store';
import { File, Paths } from 'expo-file-system';
import collection from './offline-collection.cjs';

const {normalizeVault,addDocument,updatePage,removeDocument}=collection;
const KEY='studio.offline.v1.key';
const file=new File(Paths.document,'studio-offline-v1.enc');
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
    const value=normalizeVault(doc,Date.now());
    if(!value){await clearOffline();return null}
    if(!Array.isArray(doc.items)||doc.items.length!==value.items.length)await writeVault(value);
    return value;
  }catch{return null}
}
// Explicitly pinned text copies only; no authentication cookies or credentials.
export async function saveOffline(owner,document){
  const hash=await ownerHash(owner),old=await readOffline();
  if(old&&old.owner!==hash)await clearOffline();
  await writeVault(addDocument(old,hash,document,Date.now()));
}
export async function saveOfflinePage(hash,id,page){
  const vault=await readOffline();
  if(!vault||vault.owner!==hash)return null;
  const updated=updatePage(vault,id,page);
  if(updated)await writeVault(updated);
  return updated;
}
export async function deleteOfflineDocument(hash,id){
  const vault=await readOffline();
  if(!vault||vault.owner!==hash)return null;
  const updated=removeDocument(vault,id);
  if(updated)await writeVault(updated);else await clearOffline();
  return updated;
}
