<template>
  <div class="flex-1">
    <LargeTabs
      v-model:tab="activeTabKey"
      :items="[
        { key: 'issued', icon: 'sym_o_call_made', title: 'Vydané dobropisy' },
        { key: 'received', icon: 'sym_o_call_received', title: 'Přijaté dobropisy' },
      ]"
      class="mb-5"
    />
    <div class="mb-2">
      <h1>{{ CREDIT_NOTE_DIRECTION_LABELS[direction].title }}</h1>
      <h5 class="mt-2 text-gray-5">
        {{
          direction === 'issued'
            ? 'Daňové doklady vystavené odběratelům'
            : 'Daňové doklady přijaté od dodavatelů'
        }}
      </h5>
    </div>
    <CreditNotesTable :key="direction" :direction="direction" />
  </div>
</template>

<script setup lang="ts">
import type { CreditNoteDirection } from '@/client'
import { CREDIT_NOTE_DIRECTION_LABELS } from '@/components/credit/credit-note-states'
import CreditNotesTable from '@/components/credit/CreditNotesTable.vue'
import LargeTabs from '@/components/LargeTabs.vue'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

const route = useRoute()
const router = useRouter()

/** The tab lives in the URL; switching it drops the filters of the other list. */
const direction = computed<CreditNoteDirection>(() =>
  route.query.tab === 'received' ? 'received' : 'issued',
)

const activeTabKey = computed<string>({
  get: () => direction.value,
  set: (value) => {
    router.push({ query: { tab: value } })
  },
})
</script>
