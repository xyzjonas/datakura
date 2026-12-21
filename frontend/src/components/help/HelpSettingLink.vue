<template>
  <q-chip
    v-if="visible"
    clickable
    dense
    square
    color="primary"
    text-color="white"
    icon="sym_o_settings"
    class="m-0"
    :data-test="`help-setting-${setting.settingsTab}`"
    @click="open"
  >
    {{ setting.label }}
    <q-tooltip>{{ setting.description }}</q-tooltip>
  </q-chip>
  <span v-else class="text-xs text-muted" :title="setting.description">{{ setting.label }}</span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useAuth } from '@/composables/use-auth'
import { SUPERUSER_SETTINGS_TABS } from '@/constants/settings-tabs'
import type { HelpSetting } from '@/constants/help/types'

const props = defineProps<{ setting: HelpSetting }>()

const router = useRouter()
const { user } = useAuth()

// a link to a tab the user cannot open is shown as plain text only
const visible = computed(() => {
  const tab = props.setting.settingsTab
  if (!tab) return false
  return user.value.is_superuser === true || !SUPERUSER_SETTINGS_TABS.has(tab)
})

const open = () => {
  void router.push({ name: 'settings', query: { tab: props.setting.settingsTab } })
}
</script>
