"""Inspect the generated release manifest and unsigned rehearsal bundle."""
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

ANDROID = '{http://schemas.android.com/apk/res/android}'
BUILD = Path('android/app/build')


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check_manifest(root):
    app = root.find('application')
    require(root.get('package') == 'com.blissfulstudio.english', 'Unexpected package')
    target = int(root.find('uses-sdk').get(ANDROID+'targetSdkVersion'))
    require(target >= 36, 'Target SDK below 36')
    require(app.get(ANDROID+'allowBackup') == 'false', 'Backup enabled')
    for flag in ('debuggable', 'usesCleartextTraffic', 'testOnly'):
        require(app.get(ANDROID+flag, 'false') == 'false', flag)
    provider = next((entry for entry in app.findall('provider') if
                     entry.get(ANDROID+'authorities') == 'com.blissfulstudio.english.favbread.images'), None)
    require(provider is not None and provider.get(ANDROID+'exported') == 'false' and
            provider.get(ANDROID+'grantUriPermissions') == 'true', 'Favbread sharing provider missing or invalid')
    permissions = {e.get(ANDROID+'name') for e in root if e.tag.startswith('uses-permission')}
    required = {'INTERNET', 'RECORD_AUDIO', 'CAMERA', 'POST_NOTIFICATIONS',
                'USE_BIOMETRIC', 'FOREGROUND_SERVICE_MEDIA_PLAYBACK'}
    missing = {'android.permission.'+p for p in required} - permissions
    require(not missing, f'Missing permissions: {missing}')
    forbidden = ('_LOCATION', 'READ_MEDIA_', 'EXTERNAL_STORAGE', 'SYSTEM_ALERT_WINDOW',
                 'QUERY_ALL_PACKAGES', 'FOREGROUND_SERVICE_MICROPHONE', '.AD_ID')
    unexpected = {p for p in permissions if any(token in p for token in forbidden)}
    require(not unexpected, f'Unexpected permissions: {unexpected}')
    print('Target SDK', target, 'version code', root.get(ANDROID+'versionCode'))
    print(*sorted(permissions), sep='\n')


def check_bundle(bundle):
    names = bundle.namelist()
    for entry in ('BundleConfig.pb', 'base/manifest/AndroidManifest.xml',
                  'base/dex/classes.dex', 'base/assets/index.android.bundle'):
        require(bundle.getinfo(entry).file_size > 0, f'Empty {entry}')
    require(not any(n.upper().startswith('META-INF/') and n.upper().endswith(('.SF', '.RSA', '.DSA', '.EC'))
                    for n in names), 'Unexpected signature in rehearsal')
    require(any(n.startswith('base/lib/arm64-v8a/') for n in names), 'Missing arm64')
    require(bundle.testzip() is None, 'Corrupt AAB')


if __name__ == '__main__':
    # AGP can emit several merged manifests. Inspect the bundle task's output
    # when available, otherwise validate every merged release manifest.
    intermediates = BUILD / 'intermediates'
    manifests = sorted((intermediates / 'bundle_manifest/release').rglob('AndroidManifest.xml'))
    if not manifests:
        manifests = sorted((intermediates / 'merged_manifest/release').rglob('AndroidManifest.xml'))
    require(manifests, 'Missing Android release manifest')
    for manifest in manifests:
        print('Inspecting', manifest)
        check_manifest(ElementTree.parse(manifest).getroot())
    with ZipFile(BUILD/'outputs/bundle/release/app-release.aab') as archive:
        check_bundle(archive)
    print('Unsigned Android rehearsal passed. No signing or publishing performed.')
