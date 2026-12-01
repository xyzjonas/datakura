<template>
  <q-dialog v-model="open">
    <q-card class="w-110 max-w-full">
      <q-card-section class="pb-0">
        <div class="text-lg font-semibold">Importovat vzhledy dokladů</div>
        <p class="m-0 mt-1 text-sm text-muted">
          Archiv „{{ fileName }}“ obsahuje vzhledy těchto dokladů. Po potvrzení se uloží a neuložené
          změny v editoru se zahodí.
        </p>
      </q-card-section>
      <q-list dense class="px-2 py-2">
        <q-item v-for="item in targets" :key="item.target" data-test="import-item">
          <q-item-section>{{ item.label }}</q-item-section>
          <q-item-section side>
            <q-badge :color="item.is_default ? 'positive' : 'warning'">
              {{ item.is_default ? 'nový vzhled' : 'přepíše upravený vzhled' }}
            </q-badge>
          </q-item-section>
        </q-item>
      </q-list>
      <q-card-actions align="right">
        <q-btn
          flat
          label="Zrušit"
          :disable="loading"
          data-test="import-cancel"
          @click="open = false"
        />
        <q-btn
          unelevated
          color="primary"
          label="Importovat"
          :loading="loading"
          data-test="import-confirm"
          @click="emit('confirm')"
        />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { DocumentTargetSchema } from '@/client'

defineProps<{ targets: DocumentTargetSchema[]; fileName: string; loading: boolean }>()
const emit = defineEmits<{ (e: 'confirm'): void }>()
const open = defineModel<boolean>({ required: true })
</script>
