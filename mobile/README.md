# Blissful Studio mobile app (Android + iOS)

This is a single, small Expo/React Native client for the existing Blissful English Studio, not a second tutoring service. It loads the responsive website at the configured HTTPS origin and uses the website's login, authorization, booking, passes, billing, materials, Reader, Shadowing, journals and teacher tools. No database, API keys, account migration, payment handler or voice provider is duplicated. Server-side permissions remain authoritative.

## Run

From the repository root:

```sh
cd mobile
npm ci
npm test
npm run check:config
npm run check:dependencies
npm run check:bundle
npm start
```

Use a development/test deployment with fictional accounts for testing account changes, payments and learning. The default address is the previously used studio production address, `https://blissful-english.onrender.com`; the public HTTPS homepage returned HTTP 200 during development. Confirm that this remains the canonical origin before signing or distributing binaries. The launcher icon uses the current public PWA icon. For a test deployment, set `BLISSFUL_STUDIO_ORIGIN` in the build environment to the exact HTTPS origin (no path). Run only public/guest smoke checks against production, and do not make live AI or payment requests. Expo Go can be used for basic interface smoke tests, but is not a substitute for a signed, standalone build.

### Build locally or with EAS (after owner approval)

- Android: `npm run android` with Android Studio, the Android SDK and a device/emulator.
- iOS: `npm run ios` on macOS with Xcode and a device/simulator.
- Optional EAS: sign in to your own Expo account, run `npx eas-cli build:configure` in this directory if a project has not been linked, verify the linked project and app IDs, then `npx eas-cli build --profile preview --platform android` for a test APK or `npx eas-cli build --profile preview --platform ios` for a registered iOS test device. After device sign-off, the production profile targets Android AAB and iOS store builds. The project has not been registered with Expo or a store, and no billed build or submission is authorized by this PR.

The application identifiers (proposed `com.blissfulstudio.english`) should be checked for availability and finalized before the first store registration. Never put signing credentials or private provider keys in GitHub.

## Safety and compatibility

- Only the exact configured HTTPS origin can navigate inside the app as a top-level page. External HTTPS, telephone, calendar and mail links require a native user confirmation. Custom intents, local files and unapproved schemes are not opened. HTTPS subframes with explicit frame metadata may still render; Android WebView may block some external embeds.
- Existing HTTP-only authentication cookies remain in the WebView. Browser and application sessions are separate; users sign in to the app with their existing account. No credentials are read by a native JavaScript bridge. No private content is intentionally cached by the app. A best-effort cover hides private views when the app becomes inactive; it is not a guarantee against screenshots.
- Network/renderer failures show a retry control. Retrying starts at the safe homepage rather than replaying a booking or purchase POST. The native app does not reload an active editor merely because it returns from the background.
- The app provides microphone/camera usage-purpose declarations and Android permissions. Actual web-based recording, upload, media permissions, audio voices and file-selection behavior must be confirmed on physical devices. The website's consent and server quota rules remain intact. Some browser-specific voice engines are unavailable inside WebViews.
- Native APNs/FCM push subscriptions, verified deep/universal links, native printing and reliable authenticated document downloads are **not** implemented yet. Existing in-site notices and email remain authoritative. The native user-agent marker hides the duplicate PWA installation control and provides an honest mobile push status, without changing browser PWA behavior or server authorization.
- Review third-party checkout, external payment links, account recovery links and store requirements before publishing. Payment policy or marketplace eligibility is not assumed. A WebView-based app may require additional native value to pass store review.

## Verification / release gates

The focused Node tests cover origin allowlisting, misleading hosts/schemes, external link routing, and native-vs-browser PWA behavior. CI additionally installs the lockfile, checks Expo config/dependencies and produces both JS bundles. These checks are not APK/IPA execution.

On a test backend, pass each of these on Android and iOS before distribution:

1. Guest browsing, signup/email verification, password recovery, login, logout and remembered-login expiry, using fictional accounts.
2. Student and teacher access isolation, booking/change/cancel, and pass balances (no real payments).
3. My Learning tasks, lesson notes, multiple journal entries, privacy choices, draft editing and publication. Confirm changes in the test website as well as the app.
4. PDF/DOCX upload and original-layout Reader, playback/word highlighting, Shadowing microphone permission and playback, interruption and no unauthorized provider fallback.
5. Private messages, email and in-app notice center; mark/read/delete workflows. Push delivery is not a native app feature yet.
6. File download, receipt/certificate print, payment link and calendar/link opening; document any required native adapter before the store release.
7. Airplane mode/recovery, hardware back, rotation, keyboard, safe-area, font scaling, denied permissions and privacy cover.

No production credentials, student records, deployment, account registration or store submission are involved in this change.

### Observed development checks

- Existing public homepage: HTTP 200 over HTTPS (read-only HEAD request).
- Mobile tests: 7 passed. Existing offline learning contracts: 9 Python and 7 Node tests passed.
- Expo configuration resolved for both platforms; installed package versions matched the SDK 55 bundled dependency table.
- Android native project generation (`expo prebuild --platform android --no-install`) succeeded. The generated manifest was checked for microphone permission, blocked location/overlay/storage permissions and disabled Android backup.
- Metro exported Android and iOS production JavaScript bundles. Native compilation/signing and device testing were not run: no Android SDK or Xcode is available in this environment.

### Integrated website changes (#317)

The app deliberately continues to consume the same website, including the journal naming, retired student-board navigation, multiple diary entries, learning task priority, Reader UI and document library/checkpoint improvements. No second implementation of these pages or persistence is introduced. The Favbread-style editor preview is not part of this integration.

The integration shares URL parsing between build configuration and runtime navigation, shares the native back action between UI and Android, and tests the actual app user-agent marker against the web PWA behavior. Focused Node contracts: 8 passed locally. Actual device behavior and the release gates above remain unverified.
