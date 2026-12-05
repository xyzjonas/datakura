<template>
  <router-link :to="{ name: 'home' }" class="flex items-center gap-3 flex-nowrap no-underline">
    <AppLogoImage>
      <span class="h-[16px] bg-transparent ml-2 flex items-end justify-center rounded gap-1 px-2">
        <span class="h-[8px] w-[6px] bg-red rounded-sm"></span>
        <span class="h-[12px] w-[6px] bg-orange rounded-sm"></span>
        <span class="h-[16px] w-[6px] bg-primary rounded-sm"></span>
      </span>
      <q-separator vertical class="my-3 bg-gray h-[1rem]" />
      <span class="font-bold text-xl text-light">SKLAD</span>
    </AppLogoImage>
  </router-link>
</template>

<script setup lang="ts">
import AppLogoImage from './layout/AppLogoImage.vue'
</script>
