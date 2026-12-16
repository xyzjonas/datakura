<template>
  <div>
    <h1 class="mb-1">ZÁLOHY</h1>
    <p class="mb-5 text-sm text-muted max-w-3xl">
      Zálohy dat do souborů na serveru. Slouží jako pojistka před větší hromadnou změnou, nejde o
      zálohu pro případ havárie serveru.
    </p>

    <q-tabs v-model="kind" align="left" dense class="mb-4" active-color="primary">
      <q-tab name="products" label="Produkty" />
      <q-tab v-if="user.is_superuser" name="settings" label="Nastavení" />
    </q-tabs>
    <q-tab-panels v-model="kind" animated class="bg-transparent">
      <q-tab-panel name="products" class="p-0">
        <ProductBackupsPanel />
      </q-tab-panel>
      <q-tab-panel v-if="user.is_superuser" name="settings" class="p-0">
        <SettingsBackupsPanel />
      </q-tab-panel>
    </q-tab-panels>
  </div>
</template>

<script setup lang="ts">
import { ref } from 'vue'
import { useAuth } from '@/composables/use-auth'
import ProductBackupsPanel from './backups/ProductBackupsPanel.vue'
import SettingsBackupsPanel from './backups/SettingsBackupsPanel.vue'

const { user } = useAuth()
const kind = ref('products')
</script>
