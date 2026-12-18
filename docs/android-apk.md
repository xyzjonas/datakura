# Android APK release

The Capacitor Android app is built by `.github/workflows/android-apk.yml` (manual `workflow_dispatch`)
and published as a GitHub release. Android only allows installing a newer APK over an existing one
when both are signed with the **same key**, so CI always signs with one stable release keystore and
fails if it is not configured.

## One-time keystore setup

```sh
keytool -genkeypair -v -keystore release.keystore -alias datakura \
  -keyalg RSA -keysize 2048 -validity 36500
base64 -w0 release.keystore   # value for ANDROID_KEYSTORE_B64
```

Add these repository secrets (Settings -> Secrets and variables -> Actions):

| Secret | Value |
| --- | --- |
| `ANDROID_KEYSTORE_B64` | base64 of `release.keystore` |
| `ANDROID_KEYSTORE_PASSWORD` | keystore password |
| `ANDROID_KEY_ALIAS` | `datakura` (alias used above) |
| `ANDROID_KEY_PASSWORD` | key password |

**Back up the keystore and passwords** (password manager). If lost, every device must uninstall
the app (losing connection settings) before a newly signed APK can be installed.

## Release

1. Bump `version` in `frontend/package.json`.
2. Run the "Android APK" workflow. `versionCode` is the run number (always increasing).

## Migration from debug-signed builds

APKs published before the keystore existed were signed with a per-run debug key. Devices running
one of them must uninstall once (connection settings are lost) before installing the first APK
signed with the release key. After that, updates install in place and keep app data.

## Verify

```sh
apksigner verify --print-certs datakura-<version>.apk   # SHA-256 digest must be identical across releases
```
