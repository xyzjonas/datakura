<template>
  <div class="flex flex-col gap-4 max-w-4xl" data-test="help-view">
    <div>
      <h1 class="text-3xl font-700">Nápověda</h1>
      <p class="text-muted mt-1">
        Jak probíhají nákup, prodej a výroba krok za krokem, co se při tom děje automaticky a kde
        se chování dá nastavit.
      </p>
    </div>
    <q-select
      v-model="flowId"
      :options="options"
      emit-value
      map-options
      outlined
      dense
      label="Téma"
      class="max-w-sm"
      data-test="help-flow-select"
    />
    <p class="text-sm">{{ flow.summary }}</p>
    <HelpFlowTimeline :steps="flow.steps" />
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import HelpFlowTimeline from '@/components/help/HelpFlowTimeline.vue'
import { HELP_FLOWS } from '@/constants/help'

const route = useRoute()
const router = useRouter()

const options = HELP_FLOWS.map((f) => ({ label: f.label, value: f.id }))

const flow = computed(() => HELP_FLOWS.find((f) => f.id === route.query.flow) ?? HELP_FLOWS[0]!)

const flowId = computed<string>({
  get: () => flow.value.id,
  set: (value) => {
    void router.push({ query: { ...route.query, flow: value } })
  },
})
</script>
