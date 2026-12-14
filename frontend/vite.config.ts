import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import UnoCSS from 'unocss/vite'
import { quasar, transformAssetUrls } from '@quasar/vite-plugin'
import vueDevTools from 'vite-plugin-vue-devtools'
import { VitePWA } from 'vite-plugin-pwa'

// https://vite.dev/config/
export default defineConfig(({ mode }) => {
  // `vite build --mode capacitor` bundles the app for the Android APK (no Django, no service worker)
  const capacitor = mode === 'capacitor'
  return {
    server: {
      proxy: {
        '/api': {
          target: 'http://localhost:8000',
          changeOrigin: true,
        },
        '/media': {
          target: 'http://localhost:8000',
          changeOrigin: true,
        },
      },
    },
    base: capacitor ? './' : undefined,
    build: capacitor ? { outDir: 'dist-capacitor' } : { manifest: true },
    plugins: [
      UnoCSS(),
      vue({
        template: { transformAssetUrls },
      }),
      // @quasar/plugin-vite options list:
      // https://github.com/quasarframework/quasar/blob/dev/vite-plugin/index.d.ts
      quasar({
        sassVariables: fileURLToPath(new URL('./src/quasar-variables.scss', import.meta.url)),
      }),
      ...(capacitor ? [] : [vueDevTools()]),
      ...(capacitor
        ? []
        : [
            VitePWA({
              registerType: 'autoUpdate',
              // the HTML shell is rendered by Django (no index.html in dist), so we register the SW in main.ts
              injectRegister: false,
              includeAssets: ['favicon.ico', 'logo.svg', 'apple-touch-icon-180x180.png'],
              manifest: {
                name: 'Datakura',
                short_name: 'Datakura',
                description: 'Warehouse management',
                theme_color: '#1976d2',
                background_color: '#0b2a6b',
                display: 'standalone',
                start_url: '/',
                scope: '/',
                icons: [
                  { src: 'pwa-64x64.png', sizes: '64x64', type: 'image/png' },
                  { src: 'pwa-192x192.png', sizes: '192x192', type: 'image/png' },
                  { src: 'pwa-512x512.png', sizes: '512x512', type: 'image/png' },
                  {
                    src: 'maskable-icon-512x512.png',
                    sizes: '512x512',
                    type: 'image/png',
                    purpose: 'maskable',
                  },
                ],
              },
              workbox: {
                // Pages and the API are dynamic (auth, CSRF) - never precache or serve them offline.
                globPatterns: [],
                navigateFallback: null,
                // Hashed build output is immutable, safe to cache-first.
                runtimeCaching: [
                  {
                    urlPattern: ({ url }) => url.pathname.startsWith('/static/'),
                    handler: 'CacheFirst',
                    options: { cacheName: 'static-assets' },
                  },
                ],
              },
            }),
          ]),
    ],
    resolve: {
      alias: {
        '@': fileURLToPath(new URL('./src', import.meta.url)),
        ...(capacitor
          ? {
              'virtual:pwa-register': fileURLToPath(
                new URL('./src/utils/pwa-register-stub.ts', import.meta.url),
              ),
            }
          : {}),
      },
    },
  }
})
