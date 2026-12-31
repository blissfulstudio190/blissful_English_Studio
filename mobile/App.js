import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator, Alert, AppState, BackHandler, Keyboard, Linking, Pressable, StatusBar,
  StyleSheet, Text, View,
} from 'react-native';
import Constants from 'expo-constants';
import { requireOptionalNativeModule } from 'expo';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';
import navigation from './navigation.cjs';
import bridge from './bridge.cjs';
import * as Crypto from 'expo-crypto';
import * as ImagePicker from 'expo-image-picker';
import { nativeAudio } from './native-audio';
import { clearOffline, ownerHash, readOffline, saveOffline, saveOfflinePage, deleteOfflineDocument } from './offline-vault';
import { NativeTabs, SettingPanel, OfflinePanel } from './HybridPanels';
import { authenticate, cancelStudyReminder, configureNotifications, defaults, enableStudyReminder, listenStudyReminder, loadPreferences, writePreferences, installationKey, nativePushToken, pushProjectId } from './device-settings';

const { APP_USER_AGENT, classifyNavigation, studioOrigin } = navigation;
const origin = studioOrigin(Constants.expoConfig?.extra?.studioOrigin);
const home = origin + '/';
const { readBridgeMessage, routeMessage } = bridge;
const postShare = requireOptionalNativeModule('FavbreadShare');
const colours = { background: '#f6f0fc', ink: '#352b48', accent: '#53416e', muted: '#62576f' };

function Action({ label, onPress, primary = false }) {
  return (
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress}
      style={({ pressed }) => [styles.action, primary && styles.primary, pressed && styles.pressed]}>
      <Text style={[styles.actionText, primary && styles.primaryText]}>{label}</Text>
    </Pressable>
  );
}

function Studio() {
  const web = useRef(null);
  const externalPrompt = useRef(false);
  const lastTrustedUrl = useRef(home);
  const [canGoBack, setCanGoBack] = useState(false);
  const [failure, setFailure] = useState(false);
  const [loading, setLoading] = useState(true);
  const [instance, setInstance] = useState(0);
  const [inactive, setInactive] = useState(['inactive', 'background'].includes(AppState.currentState));

  const [prefs,setPrefs]=useState(defaults);
  const prefsRef=useRef(defaults);
  const [ready,setReady]=useState(false);
  const [settingsError,setSettingsError]=useState(false);
  const [locked,setLocked]=useState(true);
  const lockedRef=useRef(true);
  const [settings,setSettings]=useState(false);
  const [offline,setOffline]=useState(null);
  const [busy,setBusy]=useState(false);
  const [keyboard,setKeyboard]=useState(false);
  const [webState,setWebState]=useState(null);
  const identity=useRef(null), capability=useRef(''), authBusy=useRef(false), operationBusy=useRef(false);
  const sharingPost=useRef(false);
  const pickingPhotos=useRef(false);
  const vaultQueue=useRef(Promise.resolve());
  const nativeState=useRef(null), pushRequests=useRef(new Map()), pushRenewed=useRef(''), pushDetachAttempt=useRef('');
  const setLock=value=>{lockedRef.current=value;setLocked(value)};
  const send=useCallback(message=>{
    if(!capability.current||classifyNavigation(lastTrustedUrl.current,origin)!=='studio')return;
    web.current?.injectJavaScript('window.StudioNativeBridge?.receive('+JSON.stringify({...message,capability:capability.current})+');true;');
  },[]);
  const audio=useRef(null);if(!audio.current)audio.current=nativeAudio(send);
  const vaultWork=fn=>{const task=vaultQueue.current.catch(()=>{}).then(fn);vaultQueue.current=task.catch(()=>{});return task};
  const checkVaultOwner=owner=>vaultWork(async()=>{
    if(!owner){await clearOffline();return}
    const cached=await readOffline();
    if(cached&&cached.owner!==await ownerHash(owner))await clearOffline();
  }).catch(()=>{});
  const loadSettings=useCallback(async()=>{
    try{const saved=await loadPreferences();prefsRef.current=saved;setPrefs(saved);setLock(saved.lock);setSettingsError(false);setReady(true)}
    catch{setSettingsError(true);setLock(true)}
  },[]);
  useEffect(()=>{audio.current.clean();void loadSettings();configureNotifications();return()=>audio.current.clean()},[loadSettings]);
  async function verify(message){
    if(authBusy.current)return false;
    authBusy.current=true;
    try{return await authenticate(message)}finally{authBusy.current=false}
  }
  async function pushRequest(action,token){
    const installation=await installationKey();
    if(!capability.current)throw Error('웹사이트 연결을 확인해 주세요.');
    const id='push_'+Array.from(Crypto.getRandomBytes(12),b=>b.toString(16).padStart(2,'0')).join('');
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{pushRequests.current.delete(id);reject(Error('앱 알림 연결이 지연되고 있습니다.'))},15000);
      pushRequests.current.set(id,{finish:ok=>{clearTimeout(timer);pushRequests.current.delete(id);if(ok)resolve();else reject(Error('서버에서 앱 알림 연결을 확인하지 못했습니다.'))}});
      send({type:'push-request',id,action,installation,token});
    });
  }
  // Refresh only a previously opted-in installation. A different account
  // can never inherit it. Disconnect uses the installation secret, not user data.
  useEffect(()=>{
    const owner=webState?.owner,registered=prefsRef.current.pushOwner;
    if(!ready||!webState||!registered||operationBusy.current)return;
    if(registered!==owner){
      const attempt=registered+'>'+owner;if(pushDetachAttempt.current===attempt)return;pushDetachAttempt.current=attempt;
      operationBusy.current=true;setBusy(true);
      void pushRequest('disconnect').then(async()=>{
        const next={...prefsRef.current,pushOwner:''};await writePreferences(next);prefsRef.current=next;setPrefs(next);
      }).catch(()=>{}).finally(()=>{operationBusy.current=false;setBusy(false)});
    }else if(webState.pushEnabled&&pushProjectId&&pushRenewed.current!==owner){
      pushRenewed.current=owner;operationBusy.current=true;setBusy(true);
      void nativePushToken().then(token=>{if(identity.current===owner)return pushRequest('register',token)}).catch(()=>{}).finally(()=>{operationBusy.current=false;setBusy(false)});
    }
  },[ready,webState?.owner,webState?.pushEnabled,prefs.pushOwner,busy]);
  async function changePreference(key){
    if(operationBusy.current||lockedRef.current)return;
    operationBusy.current=true;setBusy(true);
    let newReminder=null;
    try{
      const next={...prefsRef.current};
      if(key==='lock'){
        if(!await verify('앱 잠금 설정을 확인합니다.'))throw Error('기기에 얼굴 또는 지문 인증을 등록해 주세요.');
        next.lock=!next.lock;
      }else if(key==='background'){
        next.background=!next.background;
        if(!next.background){send({type:'preferences',background:false});audio.current.discard()}
      }else if(key==='push'){
        const owner=identity.current;
        if(!owner)throw Error('회원 로그인 후 이용해 주세요.');
        if(next.pushOwner===owner){await pushRequest('disconnect');next.pushOwner='';pushRenewed.current=''}
        else{
          if(!nativeState.current?.pushEnabled)throw Error('앱 푸시 서버 설정이 필요합니다.');
          const token=await nativePushToken({prompt:true});
          if(identity.current!==owner)throw Error('계정이 변경되었습니다.');
          await pushRequest('register',token);if(identity.current!==owner){await pushRequest('disconnect').catch(()=>{});throw Error('계정이 변경되었습니다.')}next.pushOwner=owner;pushRenewed.current=owner;pushDetachAttempt.current='';
        }
      }else if(key==='reminder'){
        if(next.reminder){await cancelStudyReminder(next.reminder);next.reminder=null}
        else{newReminder=await enableStudyReminder();next.reminder=newReminder}
      }
      await writePreferences(next);prefsRef.current=next;setPrefs(next);
      send({type:'preferences',background:next.background});
    }catch(e){if(newReminder)await cancelStudyReminder(newReminder).catch(()=>{});Alert.alert('설정을 변경하지 못했어요.',String(e.message||'다시 시도해 주세요.'))}
    finally{operationBusy.current=false;setBusy(false)}
  }
  async function unlock(){
    if(await verify('Blissful Studio 잠금 해제'))setLock(false);
    else Alert.alert('잠금을 해제하지 못했어요.','기기 설정에서 얼굴 또는 지문 인증을 확인한 뒤 다시 시도해 주세요.');
  }
  async function openOffline(){
    if(operationBusy.current||lockedRef.current)return;
    operationBusy.current=true;setBusy(true);
    try{
      if(!await verify('오프라인 문서 열기'))throw Error('기기 인증이 필요합니다.');
      const cached=await vaultWork(readOffline);
      if(!cached)throw Error('저장된 오프라인 문서가 없거나 유효기간이 지났습니다.');
      const owner=identity.current;
      if(owner!==null&&(!owner||cached.owner!==await ownerHash(owner)))throw Error('현재 계정의 오프라인 문서가 아닙니다.');
      setSettings(false);setOffline(cached);
    }catch(e){Alert.alert('오프라인 문서',String(e.message||'문서를 열 수 없습니다.'))}
    finally{operationBusy.current=false;setBusy(false)}
  }
  function removeOffline(){
    Alert.alert('오프라인 문서 삭제','이 기기에 저장한 사본만 삭제합니다.',[
      {text:'취소',style:'cancel'},{text:'삭제',style:'destructive',onPress:()=>{void vaultWork(clearOffline).then(()=>Alert.alert('삭제했습니다.')).catch(()=>Alert.alert('삭제하지 못했습니다.'))}}
    ]);
  }
  const goRoute=tab=>{
    if(lockedRef.current||nativeState.current?.hideTabs)return;
    const message=routeMessage(tab);if(message)send(message);
  };
  useEffect(()=>{
    const a=Keyboard.addListener('keyboardDidShow',()=>setKeyboard(true)),b=Keyboard.addListener('keyboardDidHide',()=>setKeyboard(false));
    return()=>{a.remove();b.remove()};
  },[]);
  useEffect(()=>{
    // A reminder is generic, never opens a private screen without an active account.
    const sub=listenStudyReminder(kind=>{if(!lockedRef.current&&!nativeState.current?.hideTabs&&['member','teacher'].includes(nativeState.current?.role))send({type:'route',tab:kind==='studio-notice'?'notifications':'learning'})});
    return()=>sub.remove();
  },[send]);
  function initializeBridge(){
    if(capability.current)audio.current.discard();
    capability.current=Array.from(Crypto.getRandomBytes(32),b=>b.toString(16).padStart(2,'0')).join('');
    send({type:'init',background:prefsRef.current.background,postShare:!!postShare,storyShare:postShare?.story===true,photoPicker:true});
  }
  function onMessage({nativeEvent}){
    const x=readBridgeMessage(nativeEvent.data,nativeEvent.url,origin,capability.current);
    if(!x)return;
    if(x.type==='push-result'){pushRequests.current.get(x.id)?.finish(x.ok);return}
    if(x.type==='state'){
      const changed=identity.current!==x.owner;
      const wasReader=nativeState.current?.reader;
      nativeState.current=x;identity.current=x.owner;setWebState(x);
      if(changed||(!x.reader&&wasReader))audio.current.discard();
      if(changed){setOffline(null);void checkVaultOwner(x.owner)}
      return;
    }
    const owner=identity.current;
    if(x.type==='share-post'){
      const session=capability.current;
      const finish=result=>{
        if(session===capability.current && owner===identity.current)send({type:'post-share-result',id:x.id,result});
      };
      if(!postShare||sharingPost.current||AppState.currentState!=='active'||lockedRef.current||
         !bridge.postShareAllowed(nativeState.current,x)){finish('failed');return}
      sharingPost.current=true;
      void postShare.share(x.images).then(finish,()=>finish('failed')).finally(()=>{sharingPost.current=false});
      return;
    }
    if(x.type==='pick-photos'){
      const session=capability.current;
      const reply=message=>{if(session===capability.current&&owner===identity.current)send(message)};
      const finish=result=>reply({type:'pick-photos-result',id:x.id,result});
      if(pickingPhotos.current||AppState.currentState!=='active'||lockedRef.current||
         !bridge.photoPickAllowed(nativeState.current,x)){finish('failed');return}
      pickingPhotos.current=true;
      // The phone's own photo picker. It hands over only the chosen photos, so the app asks for no gallery permission.
      void ImagePicker.launchImageLibraryAsync({mediaTypes:['images'],allowsMultipleSelection:x.limit>1,selectionLimit:x.limit,
        orderedSelection:true,quality:.9,base64:true,exif:false}).then(picked=>{
        if(picked.canceled){finish('cancelled');return}
        const photos=bridge.pickedPhotoMessages(x.id,picked.assets,x.limit);
        photos.forEach(reply);finish(photos.length?'picked':'unreadable');
      }).catch(()=>finish('failed')).finally(()=>{pickingPhotos.current=false});
      return;
    }
    if(!owner||!nativeState.current?.reader)return;
    if(x.type==='offline-remove'&&x.owner===owner){void vaultWork(async()=>{const cached=await readOffline();if(cached?.owner===await ownerHash(owner)){const updated=await deleteOfflineDocument(cached.owner,x.id);setOffline(v=>v?.owner===cached.owner?updated:v)}}).catch(()=>{});return}
    if(x.type==='audio-command'){audio.current.command(x);return}
    if(x.type==='audio-load'&&x.owner===owner&&prefsRef.current.background){void audio.current.load(x);return}
    if(x.type==='offline-save'&&x.owner===owner&&!lockedRef.current&&!operationBusy.current){
      Alert.alert('오프라인 저장','텍스트 사본을 이 기기에 암호화하여 최대 7일 동안 보관합니다. 문서 5개까지 저장할 수 있습니다.',[
        {text:'취소',style:'cancel',onPress:()=>send({type:'offline-result',ok:false})},
        {text:'저장',onPress:async()=>{
          if(operationBusy.current)return;
          operationBusy.current=true;setBusy(true);
          try{
            if(identity.current!==owner||!await verify('오프라인 문서 보호')||identity.current!==owner||lockedRef.current)throw Error('계정 또는 기기 인증을 확인해 주세요.');
            await vaultWork(async()=>{if(identity.current!==owner)throw Error('계정이 변경되었습니다.');await saveOffline(owner,x.document)});
            send({type:'offline-result',ok:identity.current===owner});
          }catch(e){send({type:'offline-result',ok:false});Alert.alert('저장하지 못했습니다.',String(e.message||'다시 시도해 주세요.'))}
          finally{operationBusy.current=false;setBusy(false)}
        }}
      ],{cancelable:true});
    }
  }
  const canNavigateBack = canGoBack && !failure && !locked && !offline;
  const goBack = useCallback(() => {
    if (!canNavigateBack || !web.current) return false;
    web.current.goBack();
    return true;
  }, [canNavigateBack]);

  useEffect(() => {
    const listener = BackHandler.addEventListener('hardwareBackPress', goBack);
    return () => listener.remove();
  }, [goBack]);

  useEffect(() => {
    const listener = AppState.addEventListener('change', state => {
      setInactive(state!=='active');
      if(state==='background'&&!authBusy.current){
        setOffline(null);setSettings(false);
        if(prefsRef.current.lock)setLock(true);
      }
      if(state==='active')send({type:'request-state'});
    });
    return () => listener.remove();
  }, [send]);

  const openExternal = useCallback(url => {
    // The WebView never receives external HTTPS documents at top level.
    // A system browser/app gets only the chosen URL, never session headers.
    if (externalPrompt.current) return;
    externalPrompt.current = true;
    const finish = () => { externalPrompt.current = false; };
    Alert.alert('외부 앱에서 열기', 'Blissful Studio 외부에서 링크를 열까요?', [
      { text: '취소', style: 'cancel', onPress: finish },
      { text: '열기', onPress: () => {
        finish();
        Linking.openURL(url).catch(() => Alert.alert('링크를 열 수 없어요.', '휴대폰 설정을 확인해 주세요.'));
      } },
    ], { cancelable: true, onDismiss: finish });
  }, []);

  const shouldLoad = useCallback(request => {
    const kind = classifyNavigation(request.url, origin, { isTopFrame: request.isTopFrame });
    if (kind === 'external') openExternal(request.url);
    return kind === 'studio' || kind === 'frame';
  }, [openExternal]);

  const openWindow = useCallback(({ nativeEvent }) => {
    const target = nativeEvent.targetUrl;
    const kind = classifyNavigation(target, origin);
    if (kind === 'studio') {
      // Only a validated same-origin URL is ever inserted. No page-provided JS runs natively.
      web.current?.injectJavaScript('window.location.assign(' + JSON.stringify(target) + '); true;');
    } else if (kind === 'external') {
      openExternal(target);
    } else {
      Alert.alert('앱에서 열 수 없는 링크', '인쇄 또는 다운로드가 필요한 경우 웹 브라우저에서 로그인해 주세요.');
    }
  }, [openExternal]);

  const retry = () => {
    // Never replay payment/booking requests. The WebView starts from the
    // safe studio homepage, not its prior POST, receipt or recovery URL.
    lastTrustedUrl.current = home;
    capability.current='';nativeState.current=null;setWebState(null);audio.current.discard();
    setFailure(false);
    setCanGoBack(false);
    setLoading(true);
    setInstance(value => value + 1);
  };

  const networkError = () => {
    capability.current='';nativeState.current=null;setWebState(null);audio.current.discard();
    setLoading(false);
    setFailure(true);
  };

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar barStyle="dark-content" />
      {!locked&&ready&&!webState?.hideTabs&&<View style={styles.bar}>
        {canNavigateBack?<Action label="‹ 뒤로" onPress={goBack}/>:<View/>}
        <View style={{flexDirection:'row'}}>
          {webState?.role==='teacher'&&<Action label="Reader" onPress={()=>goRoute('reader')}/>}
          {['teacher','member'].includes(webState?.role)&&<Action label="알림" onPress={()=>goRoute('notifications')}/>}
          <Action label="앱 설정" onPress={()=>setSettings(true)}/>
        </View>
      </View>}
      <View style={styles.content} importantForAccessibility={locked||inactive?'no-hide-descendants':'auto'} accessibilityElementsHidden={locked||inactive}>
        {!ready?(<View style={styles.center}><ActivityIndicator color={colours.accent}/></View>):failure ? (
          <View style={styles.center}>
            <Text accessibilityRole="header" style={styles.brand}>Blissful Studio</Text>
            <Text style={styles.heading}>연결할 수 없어요.</Text>
            <Text style={styles.body}>인터넷 연결을 확인한 뒤 다시 시도해 주세요.</Text>
            <Action label="다시 연결" primary onPress={retry} />
            <Action label="오프라인 문서 열기" onPress={openOffline}/>
          </View>
        ) : (
          <WebView
            key={instance}
            ref={web}
            source={{ uri: home }}
            style={styles.web}
            applicationNameForUserAgent={APP_USER_AGENT}
            originWhitelist={['*']}
            onShouldStartLoadWithRequest={shouldLoad}
            onOpenWindow={openWindow}
            setSupportMultipleWindows
            javaScriptEnabled
            domStorageEnabled
            javaScriptCanOpenWindowsAutomatically={false}
            allowsInlineMediaPlayback
            mediaPlaybackRequiresUserAction
            mediaCapturePermissionGrantType="prompt"
            allowsBackForwardNavigationGestures
            allowFileAccess={false}
            allowFileAccessFromFileURLs={false}
            allowUniversalAccessFromFileURLs={false}
            mixedContentMode="never"
            thirdPartyCookiesEnabled={false}
            cacheEnabled={false}
            webviewDebuggingEnabled={false}
            onLoadStart={() => {setLoading(true);capability.current='';nativeState.current=null;setWebState(null);audio.current.discard()}}
            onLoadEnd={({nativeEvent})=>{setLoading(false);if(classifyNavigation(nativeEvent.url,origin)==='studio')initializeBridge()}}
            onMessage={onMessage}
            onError={networkError}
            onHttpError={({ nativeEvent }) => {
              // The website owns 4xx responses (including login/validation).
              // Only an observed main-document 5xx should replace its interface.
              if (nativeEvent.statusCode >= 500 && nativeEvent.url === lastTrustedUrl.current) networkError();
            }}
            onContentProcessDidTerminate={networkError}
            onRenderProcessGone={networkError}
            onNavigationStateChange={state => {
              if (classifyNavigation(state.url, origin) !== 'studio') return;
              lastTrustedUrl.current = state.url;
              setCanGoBack(state.canGoBack);
            }}
            onFileDownload={() => Alert.alert('파일 다운로드', '이 기기 앱에서는 파일 저장이 제한될 수 있습니다. 웹 브라우저에서 직접 로그인하여 저장해 주세요.')}
          />
        )}
        {ready&&!failure && loading && (
          <View pointerEvents="none" style={styles.loading}>
            <ActivityIndicator color={colours.accent} />
          </View>
        )}
      </View>
      {ready&&!locked&&!inactive&&!keyboard&&!failure&&!loading&&webState?.role==='member'&&!webState.hideTabs&&
       <NativeTabs tab={webState.tab} onRoute={goRoute}/>}
      <SettingPanel visible={settings&&!locked&&!inactive} prefs={prefs} busy={busy} onClose={()=>setSettings(false)} onToggle={changePreference} onOffline={openOffline} onClear={removeOffline} pushAvailable={!!(pushProjectId&&webState?.owner&&webState.pushEnabled)} pushConnected={!!webState?.owner&&prefs.pushOwner===webState.owner}/>
      {offline&&!locked&&<OfflinePanel vault={offline} active={!inactive} onClose={()=>setOffline(null)} onPage={(id,page)=>{const hash=offline.owner;void vaultWork(()=>saveOfflinePage(hash,id,page)).then(v=>{if(v)setOffline(current=>current?.owner===hash?v:current)}).catch(()=>Alert.alert("읽기 위치를 저장하지 못했습니다."))}} onDelete={id=>{const hash=offline.owner;Alert.alert("오프라인 사본 삭제","온라인 문서는 유지됩니다.",[{text:"취소",style:"cancel"},{text:"삭제",style:"destructive",onPress:()=>{void vaultWork(()=>deleteOfflineDocument(hash,id)).then(v=>setOffline(current=>current?.owner===hash?v:current)).catch(()=>Alert.alert("삭제하지 못했습니다."))}}])}}/>}
      {(inactive||locked||!ready)&&(
        <View style={styles.privacy} accessibilityViewIsModal>
          <Text style={styles.brand}>Blissful Studio</Text>
          {!inactive&&settingsError?<Action label="앱 설정 다시 불러오기" primary onPress={loadSettings}/>:!inactive&&ready&&locked?<Action label="기기 인증으로 잠금 해제" primary onPress={unlock}/>:null}
        </View>
      )}
    </SafeAreaView>
  );
}

export default function App() {
  return <SafeAreaProvider><Studio /></SafeAreaProvider>;
}

const styles = StyleSheet.create({
  safe: { flex: 1, backgroundColor: colours.background },
  content: { flex: 1 },
  web: { flex: 1, backgroundColor: colours.background },
  bar: { flexDirection:'row',justifyContent:'space-between',alignItems:'center',paddingHorizontal: 4, paddingVertical: 2, backgroundColor: '#fff' },
  center: { flex: 1, padding: 28, justifyContent: 'center', alignItems: 'center', gap: 12 },
  brand: { fontSize: 28, fontFamily: 'serif', color: colours.accent, textAlign: 'center' },
  heading: { fontSize: 20, color: colours.ink, fontWeight: '500' },
  body: { color: colours.muted, fontSize: 15, textAlign: 'center', lineHeight: 23 },
  action: { alignSelf: 'flex-start', minHeight: 44, justifyContent: 'center', paddingHorizontal: 14, borderRadius: 10 },
  actionText: { color: colours.accent, fontSize: 15 },
  primary: { alignSelf: 'center', backgroundColor: colours.accent, marginTop: 8 },
  primaryText: { color: '#fff' },
  pressed: { opacity: 0.75 },
  loading: { position: 'absolute', top: 10, right: 16, backgroundColor: colours.background, padding: 8, borderRadius: 20 },
  privacy: { ...StyleSheet.absoluteFillObject, backgroundColor: colours.background, justifyContent: 'center', alignItems: 'center' },
});
