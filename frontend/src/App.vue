<template>
  <MainLayout>
    <RouterView v-slot="{ Component }" :key="$route.path">
      <Suspense>
        <div class="flex flex-1 min-w-0 [&>*]:min-w-0">
          <component :is="Component" />
        </div>
        <template #fallback>
          <div class="grid justify-center content-center text-center flex-1">
            <q-spinner size="86px" :thickness="2" color="primary"></q-spinner>
          </div>
        </template>
      </Suspense>
    </RouterView>
  </MainLayout>

  <ReleaseNotesDialog v-model:show="showWhatsNewDialog" />
</template>

<script setup lang="ts">
import { onMounted, ref } from 'vue'
import MainLayout from './components/layout/MainLayout.vue'
import ReleaseNotesDialog from '@/components/ReleaseNotesDialog.vue'
import { useVersion } from './utils/version'
import { useAppSettings } from '@/composables/use-app-settings'
import { useRouter } from 'vue-router'
import { useNativeBackButton } from '@/composables/use-native-back-button'

const showWhatsNewDialog = ref(false)
const { pendingChangelogEntries } = useVersion()
const { scannerMode } = useAppSettings()
const { currentRoute } = useRouter()

useNativeBackButton()

const showOrNotToShow = () => {
  // the release notes dialog is a desktop affair - never block a handheld scanner with it
  if (scannerMode.value) {
    showWhatsNewDialog.value = false
    return
  }
  if (currentRoute.value.name === 'logout' || currentRoute.value.name === 'login') {
    // Don't show the dialog if we're already on the release notes page
    showWhatsNewDialog.value = false
    return
  }
  showWhatsNewDialog.value = pendingChangelogEntries.value.length > 0
}

onMounted(() => {
  setTimeout(showOrNotToShow, 2000)
})
</script>

<style lang="scss">
.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.5s;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
}

.list-enter-active,
.list-leave-active {
  transition: all 0.4s ease;
}
.list-enter-from,
.list-leave-to {
  opacity: 0;
  transform: translateX(100px);
}
</style>
