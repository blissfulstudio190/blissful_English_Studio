# Blissful Studio mobile app (Android + iOS)

[Google Play 등록 자료 및 출시 점검표](play/README.md)

This is a single, small Expo/React Native client for the existing Blissful English Studio, not a second tutoring service. It uses a hybrid architecture: native navigation, device settings, authenticated app lock, notifications, opt-in offline text and native audio; the responsive website is loaded at the configured HTTPS origin and uses the website's login, authorization, booking, passes, billing, materials, Reader, Shadowing, journals and teacher tools. No database, API keys, account migration, payment handler or voice provider is duplicated. Server-side permissions remain authoritative.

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

Use a development/test deployment with fictional accounts for testing account changes, payments and learning. The default address is the studio production address, `https://blissful-english-studio.com`. Confirm that this remains the canonical origin before signing or distributing binaries. The launcher icon uses the current public PWA icon. For a test deployment, set `BLISSFUL_STUDIO_ORIGIN` in the build environment to the exact HTTPS origin (no path). Run only public/guest smoke checks against production, and do not make live AI or payment requests. Expo Go can be used for basic interface smoke tests, but is not a substitute for a signed, standalone build.

### Build locally or with EAS (after owner approval)

- Android: `npm run android` with Android Studio, the Android SDK and a device/emulator.
- iOS: `npm run ios` on macOS with Xcode and a device/simulator.
- Optional EAS: sign in to your own Expo account, run `npx eas-cli build:configure` in this directory if a project has not been linked, verify the linked project and app IDs, then `npx eas-cli build --profile preview --platform android` for a test APK or `npx eas-cli build --profile preview --platform ios` for a registered iOS test device. After device sign-off, the production profile targets Android AAB and iOS store builds. The project has not been registered with Expo or a store, and no billed build or submission is authorized by this PR.

The application identifiers (proposed `com.blissfulstudio.english`) should be checked for availability and finalized before the first store registration. Never put signing credentials or private provider keys in GitHub.

## Purchases and member reports

- The app does not sell passes. `isStudioNativeApp` marks the page `studio-app`, `[data-web-purchase]` elements are hidden and `studioAppView` sends checkout, order and new-trial routes to the member's own records. Remaining passes, purchase history, booking and trial lookup stay available. The website is unchanged. This is presentation only; server rules do not depend on the user agent.
- Google, Kakao and Naver sign-in leave the app for the system browser and cannot return to its session, so the app hides them. Those members set a password through account recovery. Returning them natively needs a one-time server handoff and is not implemented.
- Every learning screen comes from the website. `test_store_app_shows_every_learning_screen_the_website_has` compares the visible controls of both.
- Members report a shared journal or comment in place. The teacher sees open reports above Favbread and in the notice bell, then keeps the item or takes it down. Reports are removed with their target.

## Safety and compatibility

- Only the exact configured HTTPS origin can navigate inside the app as a top-level page. External HTTPS, telephone, calendar and mail links require a native user confirmation. Custom intents, local files and unapproved schemes are not opened. HTTPS subframes with explicit frame metadata may still render; Android WebView may block some external embeds.
- Existing HTTP-only authentication cookies remain in the WebView. Browser and application sessions are separate; users sign in to the app with their existing account. No credentials are read by a native JavaScript bridge. Private WebView responses are not intentionally cached. An explicit Reader offline save encrypts up to five text-only documents with AES-GCM and a device-local SecureStore key, requires biometric authentication to save/open, and expires after seven days. The native bridge accepts only exact-origin, validated, per-page capability-tagged messages. A best-effort cover hides private views when the app becomes inactive; it is not a guarantee against screenshots.
- Network/renderer failures show a retry control. Retrying starts at the safe homepage rather than replaying a booking or purchase POST. The native app does not reload an active editor merely because it returns from the background.
- The app provides microphone/camera usage-purpose declarations and Android permissions. Actual web-based recording, upload, media permissions, audio voices and file-selection behavior must be confirmed on physical devices. The website's consent and server quota rules remain intact. Some browser-specific voice engines are unavailable inside WebViews.
- Native push registration and dispatch are implemented behind an explicit server/live gate. Verified deep/universal links, native printing and reliable authenticated original-file downloads are **not** implemented yet. Existing in-site notices and email remain authoritative. The native user-agent marker hides the duplicate PWA installation control and provides an honest mobile push status, without changing browser PWA behavior or server authorization.
- Review third-party checkout, external payment links, account recovery links and store requirements before publishing. Payment policy or marketplace eligibility is not assumed. A WebView-based app may require additional native value to pass store review.

## Verification / release gates

The focused Node tests cover origin allowlisting, misleading hosts/schemes, external link routing, and native-vs-browser PWA behavior. CI additionally installs the lockfile, checks Expo config/dependencies and produces both JS bundles. These checks are not APK/IPA execution.

On a test backend, pass each of these on Android and iOS before distribution:

1. Guest browsing, signup/email verification, password recovery, login, logout and remembered-login expiry, using fictional accounts.
2. Student and teacher access isolation, booking/change/cancel, and pass balances (no real payments).
3. My Learning tasks, lesson notes, multiple journal entries, privacy choices, draft editing and publication. Confirm changes in the test website as well as the app.
4. PDF/DOCX upload and original-layout Reader, playback/word highlighting, Shadowing microphone permission and playback, interruption and no unauthorized provider fallback.
5. Private messages, email and in-app notice center; mark/read/delete workflows. Test local study reminders and opt-in native push with the separately configured notification infrastructure.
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

## Hybrid native capabilities (PR #318)

- Member bottom navigation uses existing guarded web routes; no second implementation of booking, billing, journaling or lesson data. Teacher Reader and notice shortcuts remain in the app bar.
- Optional biometric app lock supplements, never replaces, the web session. Physical iOS Face ID testing requires a development or signed build; Expo Go is not sufficient.
- Reader background playback is opt-in and only applies to selected Azure audio clips in the full document Reader. The web engine still owns word offsets, source checkpoints, quotas, consent and segment sequencing. The native player exposes lock-screen play/pause and seek. The active clip can continue while locked; transitioning to further clips may pause until WebView scheduling resumes. Device voices are not silently substituted.
- Offline documents are explicitly pinned from the full Reader settings. Up to five encrypted text-only copies, each at most 100,000 UTF-16 units, last at most seven days (or the document's known server expiry, whichever is earlier). The app closes the offline view in the background and clears/disconnects account-owned data on confirmed account changes; local section position is saved independently; no offline edits, PDF visual layout, speech or server checkpoint synchronization. An offline copy cannot be remotely revoked while the device has no network.
- Daily device-only reminder at 20:00 local device time requires permission. Separately, the app can register for server notifications once an Expo/EAS project ID, APNs/FCM credentials and the existing live notification dispatcher have been configured. Only generic lock-screen notification text is sent. Existing per-event member/teacher push preferences, delivery claim budget and notification inbox remain authoritative.
- Configuration: set `BLISSFUL_EAS_PROJECT_ID` at app build after linking the owner-approved Expo project. Set `EXPO_PUSH_ENABLED=1` and `EXPO_PUSH_ACCESS_TOKEN` in the server secret environment only after verifying the existing live dispatcher and Expo push security. Never commit or paste the access token. Without configuration, the remote-push toggle is unavailable. Registrations use a device-specific secret, expire after 30 days, and refresh on app load for the same opted-in account. Provider ticket acceptance does not prove phone delivery; receipt/device verification remains a release gate.
- Both platforms need a signed/dev build and real-device verification for biometrics, background playback, interruption, lock screen, push receipt, offline/airplane mode, orientation, keyboard and session changes. The web deployment must include the matching bridge before these native features can be used. No app-store submission or production deployment in this PR.

Reader now also offers private cross-device bookmarks, embedded PDF table of contents, selection dictionary links with deliberate touch hold, current-sentence repeat and a 15/30/60-minute sleep timer. The PDF outline only shows local page destinations; documents without embedded outlines continue to use the page list.

### Learning and Reader follow-up
- Existing learning records now supply daily goals, seven-day activity reports, student-only learning search and scheduled vocabulary review; teacher preparation summaries deliberately omit private journals, Reader documents and personal goals.
- Reader uses a distinct **새 문서 열기** button even when a document is loaded. The old position is flushed before a new upload, and a failed/cancelled upload leaves the old document intact. Saved documents have folders/tags, filtered notes/highlights, sentence seeking, A–B repetition and an approximate time remaining estimate.
- The encrypted native vault migrates the previous one-document payload without deleting a valid copy. Up to five text documents can be kept; each retains its existing per-document retention limit and local section position. No silent eviction.
- Verified locally: 5 synthetic Python learning/organization/backup tests, 9 Python and 10 Node learning-core checks, 17 native contract tests, iOS and Android Expo JavaScript exports. Browser suite is pending CI (the local Chromium binary is unavailable). No production data or real provider calls used.
- Outstanding: original-layout offline PDF viewing, conflict-safe offline-to-server checkpoints, native queue playback through WebView suspension, full-site dark theme, signed device QA and production provider monitoring verification. No deployment/merge was performed.

- Reader now supports page-coordinate Sticky Notes and Typewriter text (private overlay data; original PDF bytes remain unchanged), with the previous range-linked notes kept only as legacy records. Text and Word documents can be edited as a new, simple DOCX study copy with font, font size, foreground and highlight color; complex source objects/layout are not reproduced. Lesson material and note attachments and body text offer entry points to the same Reader, and selection actions can save vocabulary without leaving playback. Verification is recorded in the PR.

### Favbread Instagram sharing

On a public Favbread post choose **⋯ → Instagram에 공유**, or press the Instagram button on an entry in 내 일기장. A rebuilt Android app passes the rendered JPEGs to the Instagram package via ACTION_SEND or ACTION_SEND_MULTIPLE. Its FileProvider grants temporary read access only to the generated cache files. Old exports are cleaned after one hour or on a subsequent export if the process exits. No gallery or media permission is required. On iOS the app presents the system activity sheet for the same images. The user selects Instagram and confirms the actual post. The installed Instagram version determines accepted formats, destinations and multi-image support.

Story pictures (1080 × 1920) need a module that reports `story`. The page hides 스토리 in apps installed before it.

This local Expo module requires a new native build. Expo Go and earlier clients can use Web Share only where supported. On real hardware check a short post with a photo, multiple pages, cancellation, a device without Instagram, member-only posts and account switching. Use synthetic content and discard the draft in Instagram.

### Choosing journal photos

사진 in the journal editor opens the phone's own photo picker when the app reports `photoPicker` in its `init` message (`expo-image-picker`). Android's photo picker and iOS's picker hand over only the chosen photos, so the app still asks for no gallery permission. The page's framing screen follows, as on the website. Apps installed before this keep the page's file field.

- The page sends `pick-photos` `{id, owner, limit}` with a limit of 1 to 3. The app answers with one `picked-photo` `{id, mime, data}` for each photo, then `pick-photos-result` `{id, result}`: `picked`, `cancelled`, `unreadable` or `failed`.
- The app opens it only for a signed-in writer on the Favbread tab, with the app unlocked and no window open.
- A gallery grid inside the app would need `READ_MEDIA_IMAGES`, which this app blocks and Google Play limits to apps that need it all the time. Use the phone's picker unless the owner decides otherwise.

`expo-image-picker` is linked without its config plugin on purpose: turning off the plugin's camera or microphone text also removes the CAMERA and RECORD_AUDIO permissions that lessons need.

This needs a new native build. On real devices check one and three photos, their order, a HEIC photo on iPhone, a very large photo, cancelling, and switching accounts.
