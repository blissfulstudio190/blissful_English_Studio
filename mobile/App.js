import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator, Alert, AppState, BackHandler, Linking, Pressable, StatusBar,
  StyleSheet, Text, View,
} from 'react-native';
import Constants from 'expo-constants';
import { SafeAreaProvider, SafeAreaView } from 'react-native-safe-area-context';
import { WebView } from 'react-native-webview';
import navigation from './navigation.cjs';

const { APP_USER_AGENT, classifyNavigation, studioOrigin } = navigation;
const origin = studioOrigin(Constants.expoConfig?.extra?.studioOrigin);
const home = origin + '/';
const colours = { background: '#f6f0fc', ink: '#352b48', accent: '#795ca7', muted: '#62576f' };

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

  const canNavigateBack = canGoBack && !failure;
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
    const listener = AppState.addEventListener('change', state => setInactive(state !== 'active'));
    return () => listener.remove();
  }, []);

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
    setFailure(false);
    setCanGoBack(false);
    setLoading(true);
    setInstance(value => value + 1);
  };

  const networkError = () => {
    setLoading(false);
    setFailure(true);
  };

  return (
    <SafeAreaView style={styles.safe}>
      <StatusBar barStyle="dark-content" />
      {canNavigateBack && (
        <View style={styles.bar}>
          <Action label="‹ 뒤로" onPress={goBack} />
        </View>
      )}
      <View style={styles.content}>
        {failure ? (
          <View style={styles.center}>
            <Text accessibilityRole="header" style={styles.brand}>Blissful Studio</Text>
            <Text style={styles.heading}>연결할 수 없어요.</Text>
            <Text style={styles.body}>인터넷 연결을 확인한 뒤 다시 시도해 주세요.</Text>
            <Action label="다시 연결" primary onPress={retry} />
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
            onLoadStart={() => setLoading(true)}
            onLoadEnd={() => setLoading(false)}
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
        {!failure && loading && (
          <View pointerEvents="none" style={styles.loading}>
            <ActivityIndicator color={colours.accent} />
          </View>
        )}
      </View>
      {inactive && (
        <View style={styles.privacy} accessibilityElementsHidden importantForAccessibility="no-hide-descendants">
          <Text style={styles.brand}>Blissful Studio</Text>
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
  bar: { paddingHorizontal: 8, paddingVertical: 2, backgroundColor: colours.background },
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
