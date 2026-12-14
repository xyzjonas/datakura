<template>
  <img
    v-if="logoUrl && !broken"
    :src="resolveUrl(logoUrl)"
    alt="Logo"
    class="h-7 max-w-48 object-contain bg-transparent rounded-md p-1"
    data-test="app-logo-image"
    @error="broken = true"
  />
  <slot v-else-if="loaded" />
</template>

<script setup lang="ts">
import { useCompanyLogo } from '@/composables/use-company-logo'
import { resolveUrl } from '@/utils/api-base-url'
import { onMounted, ref, watch } from 'vue'

const { logoUrl, loaded, ensureLoaded } = useCompanyLogo()
const broken = ref(false)

// a freshly uploaded logo gets another chance
watch(logoUrl, () => (broken.value = false))
onMounted(ensureLoaded)
</script>
