import * as LocalAuthentication from 'expo-local-authentication';
import * as SecureStore from 'expo-secure-store';
import * as Crypto from 'expo-crypto';
import Constants from 'expo-constants';
import * as Notifications from 'expo-notifications';
import { Platform } from 'react-native';

const KEY='studio.device.preferences.v1';
const channel='studio-study-reminder';
export const defaults={lock:false,background:false,reminder:null,pushOwner:''};

export async function loadPreferences(){
  const raw=await SecureStore.getItemAsync(KEY);
  if(!raw)return {...defaults};
  const p=JSON.parse(raw);
  if(typeof p.lock!=='boolean'||typeof p.background!=='boolean')throw Error('앱 설정을 읽을 수 없습니다.');
  return {lock:p.lock,background:p.background,reminder:typeof p.reminder==='string'?p.reminder:null,pushOwner:''};
}
export async function writePreferences(p){await SecureStore.setItemAsync(KEY,JSON.stringify(p))}
export async function authenticate(message){
  try{
    if(!await LocalAuthentication.hasHardwareAsync()||!await LocalAuthentication.isEnrolledAsync())return false;
    const result=await LocalAuthentication.authenticateAsync({promptMessage:message,cancelLabel:'취소',disableDeviceFallback:false});
    return result.success;
  }catch{return false}
}
export async function enableStudyReminder(){
  if(Platform.OS==='android')await Notifications.setNotificationChannelAsync(channel,{name:'학습 알림',importance:Notifications.AndroidImportance.DEFAULT});
  let permission=await Notifications.getPermissionsAsync();
  if(!permission.granted)permission=await Notifications.requestPermissionsAsync();
  if(!permission.granted)throw Error('휴대폰 설정에서 알림을 허용해 주세요.');
  return Notifications.scheduleNotificationAsync({
    content:{title:'Blissful Studio',body:'오늘의 영어 학습을 이어가 볼까요?',data:{kind:'studio-study-reminder'}},
    trigger:{type:Notifications.SchedulableTriggerInputTypes.DAILY,hour:20,minute:0,channelId:channel},
  });
}
export async function cancelStudyReminder(id){if(id)await Notifications.cancelScheduledNotificationAsync(id)}
export function listenStudyReminder(callback){
  return Notifications.addNotificationResponseReceivedListener(response=>{
    const kind=response.notification.request.content.data?.kind;
    if(['studio-study-reminder','studio-notice'].includes(kind))callback(kind);
  });
}
export function configureNotifications(){
  Notifications.setNotificationHandler({handleNotification:async()=>({shouldShowBanner:true,shouldShowList:true,shouldPlaySound:false,shouldSetBadge:false})});
}

const pushInstallKey='studio.push.installation.v1';
export async function installationKey(){
  const existing=await SecureStore.getItemAsync(pushInstallKey);if(existing)return existing;
  const generated=Array.from(await Crypto.getRandomBytesAsync(32),b=>b.toString(16).padStart(2,'0')).join('');
  await SecureStore.setItemAsync(pushInstallKey,generated);return generated;
}
export const pushProjectId=Constants.easConfig?.projectId||Constants.expoConfig?.extra?.eas?.projectId||'';
export async function nativePushToken({prompt=false}={}){
  if(!pushProjectId)throw Error('앱의 알림 프로젝트 설정이 필요합니다.');
  if(Platform.OS==='android')await Notifications.setNotificationChannelAsync('default',{name:'Blissful Studio 알림',importance:Notifications.AndroidImportance.DEFAULT});
  let permission=await Notifications.getPermissionsAsync();
  if(!permission.granted&&prompt)permission=await Notifications.requestPermissionsAsync();
  if(!permission.granted)throw Error('기기 설정에서 알림을 허용해 주세요.');
  return (await Notifications.getExpoPushTokenAsync({projectId:pushProjectId})).data;
}
