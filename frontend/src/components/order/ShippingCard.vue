<template>
  <ForegroundPanel class="flex flex-col">
    <template #header>
      <div class="flex w-full flex-nowrap items-center" data-testid="shipping-header">
        <span class="text-xs text-muted">DOPRAVA</span>
        <q-btn
          v-if="editable"
          class="ml-auto"
          flat
          dense
          size="sm"
          color="primary"
          icon="edit"
          data-testid="shipping-edit"
          label="upravit dopravu"
          @click="emit('edit')"
        >
          <span class="ml-1 hidden sm:inline">Upravit</span>
          <q-tooltip>Upravit dopravu</q-tooltip>
        </q-btn>
      </div>
    </template>

    <div class="grid grid-cols-1 gap-5 md:grid-cols-[1fr_2fr]">
      <div class="flex flex-col gap-1">
        <span class="flex items-center gap-2 text-lg font-bold text-primary">
          <q-icon name="sym_o_local_shipping" size="24px" />
          <span v-if="shipping.shipping_type" data-testid="shipping-type">
            {{ shipping.shipping_type.name }}
          </span>
          <span v-else class="text-muted font-normal" data-testid="shipping-type">
            Typ dopravy nezadán
          </span>
        </span>
        <div v-if="shipping.package_number" class="flex items-center gap-1 text-sm">
          <small class="text-muted">číslo balíku:</small>
          <strong>{{ shipping.package_number }}</strong>
          <CopyToClipBoardButton :text="shipping.package_number" />
        </div>
        <div class="flex items-center gap-1 text-sm">
          <q-icon name="sym_o_straighten" size="16px" class="text-muted" />
          <span data-testid="shipping-dimensions">{{ dimensions }}</span>
        </div>
        <div class="flex items-center gap-1 text-sm">
          <q-icon name="sym_o_weight" size="16px" class="text-muted" />
          <span data-testid="shipping-weight">{{ formattedWeight }} kg</span>
        </div>
      </div>

      <div class="flex flex-wrap gap-x-8 gap-y-4">
        <ShippingAddressView
          v-if="shipping.has_separate_contact"
          :address="contactAddress"
          label="Kontakt"
          data-testid="shipping-contact"
        />
        <ShippingAddressView
          :address="shippingAddress"
          :label="shipping.has_separate_contact ? 'Doručení' : undefined"
          data-testid="shipping-address"
        />
      </div>
    </div>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import type { OutboundOrderShippingSchema } from '@/client'
import CopyToClipBoardButton from '@/components/CopyToClipBoardButton.vue'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import ShippingAddressView from '@/components/order/ShippingAddressView.vue'
import type { ShippingAddress } from '@/utils/shipping-form'
import { computed } from 'vue'

const props = defineProps<{
  shipping: OutboundOrderShippingSchema
  /** derived from the order items */
  weight: number
  editable?: boolean
}>()

const emit = defineEmits<{
  (e: 'edit'): void
  (e: 'remove'): void
}>()

const formattedWeight = computed(() => (Math.round(props.weight * 100) / 100).toFixed(2))

const shippingAddress = computed<ShippingAddress>(() => ({
  name: props.shipping.name ?? '',
  state: props.shipping.state ?? '',
  city: props.shipping.city ?? '',
  street: props.shipping.street ?? '',
  postal_code: props.shipping.postal_code ?? '',
  email: props.shipping.email ?? '',
  phone: props.shipping.phone ?? '',
}))

const contactAddress = computed<ShippingAddress>(() => ({
  name: props.shipping.contact_name ?? '',
  state: props.shipping.contact_state ?? '',
  city: props.shipping.contact_city ?? '',
  street: props.shipping.contact_street ?? '',
  postal_code: props.shipping.contact_postal_code ?? '',
  email: props.shipping.contact_email ?? '',
  phone: props.shipping.contact_phone ?? '',
}))

const dimensions = computed(() => {
  const { width, height, depth } = props.shipping ?? {}
  if (width == null && height == null && depth == null) {
    return 'rozměry nezadány'
  }
  return [width, height, depth].map((value) => value ?? '?').join(' × ') + ' cm'
})
</script>
