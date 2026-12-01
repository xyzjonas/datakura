<template>
  <q-dialog v-model="show">
    <q-card class="w-full max-w-md" data-test="code-result-dialog">
      <q-card-section class="pb-0">
        <div class="text-lg font-bold">
          {{ matches.length > 1 ? 'Kód odpovídá více záznamům' : 'Nalezeno' }}
        </div>
        <div class="text-xs text-muted font-mono">{{ code }}</div>
      </q-card-section>
      <q-list separator>
        <q-item
          v-for="match in matches"
          :key="`${match.entity_type}-${match.identifier ?? match.code}`"
          :clickable="!!linkRoute(match)"
          :to="linkRoute(match) ?? undefined"
          class="min-h-14"
          data-test="code-result-item"
          @click="show = false"
        >
          <q-item-section avatar>
            <q-icon :name="CODE_ENTITIES[match.entity_type].icon" color="primary" />
          </q-item-section>
          <q-item-section>
            <q-item-label caption>{{ CODE_ENTITIES[match.entity_type].label }}</q-item-label>
            <q-item-label class="font-bold">{{ match.title || match.code }}</q-item-label>
            <q-item-label v-if="match.title || match.subtitle" caption class="font-mono">
              {{ [match.code, match.subtitle].filter(Boolean).join(' · ') }}
            </q-item-label>
          </q-item-section>
          <q-item-section v-if="linkRoute(match)" side>
            <q-icon name="sym_o_chevron_right" />
          </q-item-section>
        </q-item>
      </q-list>
      <q-card-actions align="right">
        <q-btn flat label="Zavřít" v-close-popup />
      </q-card-actions>
    </q-card>
  </q-dialog>
</template>

<script setup lang="ts">
import type { CodeMatchSchema } from '@/client'
import { CODE_ENTITIES, linkRoute } from '@/constants/code-entity'

defineProps<{ code: string; matches: CodeMatchSchema[] }>()
const show = defineModel<boolean>({ required: true })
</script>
