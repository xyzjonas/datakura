import type { CapacitorConfig } from '@capacitor/cli'

const config: CapacitorConfig = {
  appId: 'cz.stemax.datakura',
  appName: 'Datakura',
  webDir: 'dist-capacitor',
  server: {
    // the server is typically a LAN IP over plain HTTP, no certificates
    androidScheme: 'http',
    cleartext: true,
  },
  android: {
    allowMixedContent: true,
    // lets chrome://inspect attach to the APK WebView (console, storage)
    webContentsDebuggingEnabled: true,
  },
  plugins: {
    // requests go through the native layer: the WebView would drop the session cookie
    // (cross-site origin) and be subject to CORS
    CapacitorHttp: { enabled: true },
    CapacitorCookies: { enabled: true },
  },
}

export default config
