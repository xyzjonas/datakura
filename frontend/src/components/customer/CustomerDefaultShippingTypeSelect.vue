<template>
  <ShippingTypeSelect
    v-model="selected"
    label="Výchozí typ dopravy"
    hint="Předvyplní se u nových objednávek zákazníka."
  />
</template>

<script setup lang="ts">
import { warehouseApiRoutesShippingTypesGetShippingTypes, type ShippingTypeSchema } from '@/client'
import ShippingTypeSelect from '@/components/selects/ShippingTypeSelect.vue'
import { onMounted, ref, watch } from 'vue'

// the form stores only the id, the select needs the whole type to show its name
const shippingTypeId = defineModel<number | null | undefined>()

const selected = ref<ShippingTypeSchema | null>(null)

watch(selected, (type) => {
  shippingTypeId.value = type?.id ?? null
})

onMounted(async () => {
  if (shippingTypeId.value == null) return
  const result = await warehouseApiRoutesShippingTypesGetShippingTypes({
    query: { page: 1, page_size: 100 },
  })
  selected.value = result.data?.data.find((type) => type.id === shippingTypeId.value) ?? null
})
</script>
