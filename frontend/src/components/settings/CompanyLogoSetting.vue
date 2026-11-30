<template>
  <q-card flat bordered class="rounded-md">
    <div class="p-4 flex flex-col gap-3">
      <p class="text-sm text-muted max-w-3xl">
        Logo firmy se tiskne na dokladech. Nahrání nového loga nahradí to stávající (PNG, JPEG, GIF
        nebo WebP, maximálně 2 MB).
      </p>
      <div class="flex items-center gap-3">
        <img
          v-if="logoUrl"
          :src="logoUrl"
          alt="Logo"
          class="max-h-16 max-w-48 border border-solid border-gray-300 rounded-sm"
          data-test="logo-preview"
        />
        <span v-else class="text-sm text-muted" data-test="logo-empty">Logo není nahráno</span>
        <q-file
          v-model="file"
          outlined
          dense
          hide-bottom-space
          class="w-72"
          label="Nahrát logo"
          accept="image/png,image/jpeg,image/gif,image/webp"
          :max-file-size="MAX_FILE_BYTES"
          :loading="saving"
          data-test="logo-file"
          @update:model-value="upload"
          @rejected="rejected"
        />
        <q-btn
          v-if="logoUrl"
          flat
          dense
          round
          icon="sym_o_delete"
          :disable="saving"
          data-test="logo-remove"
          @click="remove"
        />
      </div>
    </div>
  </q-card>
</template>

<script setup lang="ts">
import {
  warehouseApiRoutesSettingsDeleteLogo,
  warehouseApiRoutesSettingsGetGlobalSettings,
  warehouseApiRoutesSettingsUploadLogo,
} from '@/client'
import { useApi } from '@/composables/use-api'
import { useQuasar } from 'quasar'
import { onMounted, ref } from 'vue'

/** Same as the server limit. */
const MAX_FILE_BYTES = 2 * 1024 * 1024

const { onResponse } = useApi()
const $q = useQuasar()

const logoUrl = ref<string | null>(null)
const file = ref<File | null>(null)
const saving = ref(false)

onMounted(async () => {
  const response = onResponse(await warehouseApiRoutesSettingsGetGlobalSettings())
  if (response?.data) logoUrl.value = response.data.logo_url ?? null
})

const upload = async (picked: File | null) => {
  if (!picked) return
  saving.value = true
  try {
    const response = onResponse(
      await warehouseApiRoutesSettingsUploadLogo({ body: { logo: picked } }),
    )
    if (response?.data) {
      logoUrl.value = response.data.logo_url ?? null
      $q.notify({ type: 'positive', message: 'Logo uloženo' })
    }
  } finally {
    file.value = null
    saving.value = false
  }
}

const remove = async () => {
  saving.value = true
  try {
    const response = onResponse(await warehouseApiRoutesSettingsDeleteLogo())
    if (response?.data) logoUrl.value = response.data.logo_url ?? null
  } finally {
    saving.value = false
  }
}

const rejected = () =>
  $q.notify({ type: 'negative', message: 'Obrázek je příliš velký (maximum 2 MB).' })
</script>
