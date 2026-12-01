import { defineConfig, presetUno } from 'unocss'

export default defineConfig({
  rules: [],
  shortcuts: {
    link: 'text-current text-primary font-600 no-underline hover:underline hover:cursor-pointer',
    description: 'light:bg-gray-2 dark:bg-gray-6 p-4 rounded-sm my-1 shadow shadow-inset',
    simple_list_item:
      'w-full flex items-center gap-5 border-b light:border-gray-2 dark:border-b-dark-4 light:hover:bg-light-3 dark:hover:bg-dark-9 py-2 rounded px-3',
    'text-muted': 'light:text-gray-6 dark:text-gray-3',
    'bg-muted': 'light:bg-gray-2 dark:bg-dark-1',
    h1: 'text-primary text-2xl md:text-4xl',
    // handheld scanner (Zebra TC72/TC73) - big, easy to hit buttons
    'touch-btn': '!min-h-14 !text-base !font-semibold w-full',
  },
  presets: [
    // Tailwind-like utility classes, replacement for Bootstrap's utility classes.
    presetUno({
      // Align tailwind darkmode to Quasar's classes,
      // so that darkmode selectors (e.g. 'dark:color-red') can be used as well.
      dark: {
        light: '.body--light',
        dark: '.body--dark',
      },
    }),
  ],
  // duplicated for Quasar in quasar-variables.scss
  // https://brand.suse.com/brand-system/color-palette
  theme: {
    colors: {
      // primary: '#cc3263',
      primary: '#1976d2',
      primary_light: '#1976d27b',
      secondary: '#192072', // Midnight
      accent: '#3f84e5', // blue
      positive: '#30ba78',
      red: '#d92b2b',
      'light-red': '#fee2e2',
      white: '#ffffff',
      grey: '#efefef', // Fog
      'grey-1': '#fafafa',
      'grey-2': '#f1f1f1', // Cloud
      'grey-8': '#6d6d6d',
      'shadow-color': '#666',
      'dark-shadow-color': '#444',
      'dark-3': '#424242',
      'dark-5': '#3a3a3a',
    },
    fontSize: {
      '2xs': '0.625rem', // 10px
    },
  },
})
