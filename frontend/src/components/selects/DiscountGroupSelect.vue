<template>
  <q-select
    v-model="modelValue"
    :options="options"
    emit-value
    map-options
    clearable
    outlined
    label="Slevová skupina"
    data-test="discount-group-select"
  />
</template>

<script setup lang="ts">
import { warehouseApiRoutesProductGetDiscountGroups } from '@/client'
import type { DiscountGroupSchema } from '@/client'
import { computed, onMounted, ref } from 'vue'

const modelValue = defineModel<string | null | undefined>()

const groups = ref<DiscountGroupSchema[]>([])
const options = computed(() =>
  groups.value
    .filter((g) => g.is_active || g.code === modelValue.value)
    .map((g) => ({ label: `${g.name} (${g.discount_percent} %)`, value: g.code })),
)

onMounted(async () => {
  groups.value = (await warehouseApiRoutesProductGetDiscountGroups()).data?.data ?? []
})
</script>
