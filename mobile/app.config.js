const { studioOrigin } = require('./navigation.cjs');

module.exports = () => ({
  name: 'Blissful Studio',
  slug: 'blissful-studio',
  version: '1.0.0',
  orientation: 'default',
  platforms: ['ios', 'android'],
  userInterfaceStyle: 'light',
  icon: './assets/icon.png',
  splash: { backgroundColor: '#f6f0fc', image: './assets/icon.png', resizeMode: 'contain' },
  ios: {
    bundleIdentifier: 'com.blissfulstudio.english',
    supportsTablet: true,
    buildNumber: '1',
    infoPlist: {
      NSAppTransportSecurity: { NSAllowsArbitraryLoads: false },
      NSMicrophoneUsageDescription: '영어 발음 연습과 쉐도잉 녹음에 마이크를 사용합니다.',
      NSCameraUsageDescription: '수업 자료나 프로필 사진을 촬영할 때 카메라를 사용합니다.',
      NSPhotoLibraryUsageDescription: '선택한 사진을 수업 자료 또는 일기에 첨부할 때 사용합니다.',
    },
  },
  android: {
    package: 'com.blissfulstudio.english',
    versionCode: 1,
    allowBackup: false,
    permissions: ['android.permission.RECORD_AUDIO', 'android.permission.CAMERA', 'android.permission.POST_NOTIFICATIONS'],
    blockedPermissions: [
      'android.permission.ACCESS_FINE_LOCATION', 'android.permission.ACCESS_COARSE_LOCATION',
      'android.permission.SYSTEM_ALERT_WINDOW', 'android.permission.READ_EXTERNAL_STORAGE',
      'android.permission.WRITE_EXTERNAL_STORAGE',
      'android.permission.READ_MEDIA_IMAGES', 'android.permission.READ_MEDIA_VIDEO',
      'android.permission.READ_MEDIA_AUDIO', 'android.permission.MANAGE_EXTERNAL_STORAGE',
      'com.google.android.gms.permission.AD_ID', 'android.permission.ACCESS_BACKGROUND_LOCATION',
    ],
  },
  plugins: [
    ['expo-audio', { enableBackgroundPlayback: true, enableBackgroundRecording: false, microphonePermission: '영어 발음 연습과 쉐도잉 녹음에 마이크를 사용합니다.' }],
    ['expo-local-authentication', { faceIDPermission: '앱 잠금 해제와 오프라인 문서 보호에 Face ID를 사용합니다.' }],
    'expo-secure-store',
    'expo-notifications',
  ],
  extra: { studioOrigin: studioOrigin(process.env.BLISSFUL_STUDIO_ORIGIN), ...(process.env.BLISSFUL_EAS_PROJECT_ID?{eas:{projectId:process.env.BLISSFUL_EAS_PROJECT_ID}}:{}) },
});
