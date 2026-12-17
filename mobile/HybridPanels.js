import React, {useEffect,useState} from 'react';
import {Modal,Pressable,ScrollView,StyleSheet,Switch,Text,View} from 'react-native';
import {SafeAreaView} from 'react-native-safe-area-context';
import bridge from './bridge.cjs';
const {tabs}=bridge;
const ink='#272334',accent='#53416e';
export function NativeTabs({tab,onRoute}){
 return <View style={styles.tabs} accessibilityRole="tablist">
  {tabs.map(t=><Pressable key={t.id} accessibilityRole="tab" accessibilityState={{selected:tab===t.id}} onPress={()=>onRoute(t.id)}
   style={[styles.tab,tab===t.id&&styles.selectedTab]}>
   <Text style={[styles.tabIcon,tab===t.id&&styles.selectedText]}>{t.icon}</Text>
   <Text style={[styles.tabLabel,tab===t.id&&styles.selectedText]}>{t.label}</Text>
  </Pressable>)}
 </View>
}
export function SettingPanel({visible,onClose,prefs,busy,onToggle,onOffline,onClear,pushAvailable,pushConnected}){
 return <Modal visible={visible} animationType="slide" onRequestClose={onClose}>
  <SafeAreaView style={styles.page}>
   <View style={styles.header}><Text accessibilityRole="header" style={styles.title}>앱 설정</Text><Pressable style={styles.touch} onPress={onClose}><Text style={styles.link}>닫기</Text></Pressable></View>
   <ScrollView contentContainerStyle={styles.stack}>
    <Text style={styles.section}>보안</Text>
    <Setting label="Face ID / 지문 앱 잠금" description="앱으로 돌아올 때 기기 인증을 요청합니다. 웹 로그인은 별도로 유지됩니다." value={prefs.lock} disabled={busy} onChange={()=>onToggle('lock')}/>
    <Text style={styles.section}>Reader</Text>
    <Setting label="백그라운드 재생" description="Azure Reader 음성을 잠금 화면에서도 재생합니다. 다음 음성 구간은 앱이 일시 중지된 경우 기다릴 수 있습니다." value={prefs.background} disabled={busy} onChange={()=>onToggle('background')}/>
    <Pressable style={styles.listButton} onPress={onOffline} disabled={busy}><Text style={styles.link}>오프라인 문서 열기</Text><Text style={styles.description}>Reader에서 저장한 텍스트 · 기기 인증 필요</Text></Pressable>
    <Pressable style={styles.listButton} onPress={onClear} disabled={busy}><Text style={styles.link}>오프라인 문서 삭제</Text></Pressable>
    <Text style={styles.section}>알림</Text>
    <Setting label="수업·숙제 앱 알림" description={pushAvailable?'웹 프로필에서 선택한 알림을 이 기기로 받습니다. 연결을 정기적으로 갱신합니다.':'앱 및 서버에 푸시 설정을 완료해야 이용할 수 있습니다.'} value={pushConnected} disabled={busy||(!pushAvailable&&!pushConnected)} onChange={()=>onToggle('push')}/>
    <Setting label="매일 오후 8시 학습 알림" description="이 기기에서만 예약하는 학습 알림입니다. 수업·숙제 알림과 별개입니다." value={!!prefs.reminder} disabled={busy} onChange={()=>onToggle('reminder')}/>
   </ScrollView>
  </SafeAreaView>
 </Modal>
}
function Setting({label,description,value,disabled,onChange}){
 return <View style={styles.setting}><View style={{flex:1,gap:5}}><Text style={styles.label}>{label}</Text><Text style={styles.description}>{description}</Text></View><Switch accessibilityLabel={label} value={value} disabled={disabled} trackColor={{true:accent,false:'#b8b6bf'}} onValueChange={onChange}/></View>
}
export function OfflinePanel({vault,onClose,active,onPage,onDelete}){
 const [selected,setSelected]=useState(null);
 const item=vault?.items.find(x=>x.document.id===selected),doc=item?.document;
 const [index,setIndex]=useState(0);
 const change=i=>{setIndex(i);onPage?.(doc.id,i)};
 if(!vault)return null;
 return <Modal visible animationType="slide" onRequestClose={()=>doc?setSelected(null):onClose()}>
  <SafeAreaView style={styles.page}>
   <View style={styles.header}><Text style={[styles.title,{flex:1}]} numberOfLines={2}>{active?(doc?.title||'오프라인 문서함'):'Blissful Studio'}</Text><Pressable style={styles.touch} onPress={()=>doc?setSelected(null):onClose()}><Text style={styles.link}>{doc?'문서함':'닫기'}</Text></Pressable></View>
   {active&&!doc&&<ScrollView contentContainerStyle={styles.stack}>
    <Text style={styles.description}>저장한 텍스트 사본 {vault.items.length}/5개 · 온라인 원본과 별도</Text>
    {vault.items.map(({document:d,expires})=><View key={d.id} style={styles.setting}>
     <Pressable style={{flex:1,minHeight:44}} onPress={()=>{setIndex(d.page);setSelected(d.id)}}><Text style={styles.label}>{d.title}</Text><Text style={styles.description}>{d.page+1}/{d.pages.length} 구간 · {new Date(expires).toLocaleDateString('ko-KR')}까지</Text></Pressable>
     <Pressable accessibilityLabel={d.title+' 사본 삭제'} style={styles.touch} onPress={()=>onDelete?.(d.id)}><Text style={styles.link}>삭제</Text></Pressable>
    </View>)}
   </ScrollView>}
   {active&&doc&&<>
    <Text style={styles.caption}>오프라인 텍스트 · 이 기기의 읽기 위치만 저장됩니다.</Text>
    <View style={styles.controls}>
     <Pressable style={styles.touch} accessibilityState={{disabled:index===0}} disabled={index===0} onPress={()=>change(index-1)}><Text style={[styles.link,index===0&&styles.disabled]}>이전</Text></Pressable>
     <Text style={[styles.label,{flexShrink:1}]}>{doc.pages[index]?.label} ({index+1}/{doc.pages.length})</Text>
     <Pressable style={styles.touch} disabled={index===doc.pages.length-1} onPress={()=>change(index+1)}><Text style={[styles.link,index===doc.pages.length-1&&styles.disabled]}>다음</Text></Pressable>
    </View>
    <ScrollView key={index} contentContainerStyle={{padding:20}}><Text selectable style={styles.reading}>{doc.pages[index]?.text||'표시할 텍스트가 없습니다.'}</Text></ScrollView>
   </>}
  </SafeAreaView>
 </Modal>
}

const styles=StyleSheet.create({
 tabs:{flexDirection:'row',backgroundColor:'#ffffff',borderTopWidth:StyleSheet.hairlineWidth,borderColor:'#bdb8c5',paddingHorizontal:4,paddingTop:4},
 tab:{flex:1,minHeight:58,alignItems:'center',justifyContent:'center',gap:2,borderRadius:9},
 selectedTab:{backgroundColor:'#ede8f5'},tabIcon:{fontSize:21,color:'#686371'},tabLabel:{color:'#514b59',fontSize:11,fontWeight:'500'},selectedText:{color:accent,fontWeight:'700'},
 page:{flex:1,backgroundColor:'#fff'},header:{paddingHorizontal:18,paddingVertical:8,flexDirection:'row',justifyContent:'space-between',alignItems:'center',borderBottomWidth:StyleSheet.hairlineWidth,borderColor:'#c6c3cb'},
 title:{fontSize:22,fontWeight:'600',color:ink},touch:{minHeight:44,minWidth:44,alignItems:'center',justifyContent:'center',paddingHorizontal:8},link:{fontSize:16,fontWeight:'600',color:accent},disabled:{color:'#999'},
 stack:{padding:20,gap:12},section:{fontSize:19,fontWeight:'600',color:ink,marginTop:9},setting:{flexDirection:'row',alignItems:'center',gap:12,borderBottomWidth:StyleSheet.hairlineWidth,borderColor:'#d4d1da',paddingVertical:12},
 label:{fontSize:16,color:ink,fontWeight:'500'},description:{fontSize:13,color:'#5c5963',lineHeight:20},listButton:{paddingVertical:12,gap:4,borderBottomWidth:StyleSheet.hairlineWidth,borderColor:'#d4d1da'},
 caption:{fontSize:13,color:'#5c5963',paddingHorizontal:18,paddingVertical:8},controls:{flexDirection:'row',alignItems:'center',justifyContent:'space-between',paddingHorizontal:10,backgroundColor:'#f5f3f8'},reading:{fontSize:19,lineHeight:30,color:'#22202a'},
});
