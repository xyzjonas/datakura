<template>
  <div v-if="certification" class="flex flex-col gap-3 flex-1">
    <q-breadcrumbs class="mb-2">
      <q-breadcrumbs-el label="Domů" :to="{ name: 'home' }" />
      <q-breadcrumbs-el :label="`Certifikace ${certification.code}`" />
    </q-breadcrumbs>

    <ForegroundPanel class="flex flex-col gap-3" data-test="certification-detail">
      <div class="flex justify-between items-start gap-4 flex-wrap">
        <div class="min-w-0">
          <span class="text-gray-5 flex items-center gap-1 mb-1">
            <q-icon name="sym_o_verified" size="18px" /> CERTIFIKACE
          </span>
          <h1 class="text-primary mb-1" data-test="certification-code">{{ certification.code }}</h1>
          <p v-if="certification.description" class="text-gray-6 whitespace-pre-line">
            {{ certification.description }}
          </p>
        </div>
        <q-btn
          v-if="certification.attachment"
          unelevated
          color="primary"
          no-caps
          icon="sym_o_description"
          :label="certification.attachment.name"
          :href="resolveUrl(certification.attachment.url)"
          target="_blank"
          rel="noopener"
          data-test="certification-open-file"
        />
        <span v-else class="text-gray-5 italic">bez přílohy</span>
      </div>

      <div v-if="certification.batch_codes?.length" class="flex items-center gap-2 flex-wrap">
        <span class="text-gray-5 text-sm">Šarže:</span>
        <BatchBadge v-for="code in certification.batch_codes" :key="code" :batch-code="code" />
      </div>
    </ForegroundPanel>

    <ForegroundPanel>
      <div class="flex items-center justify-between mb-3">
        <h2>Skladem s touto certifikací</h2>
        <span class="text-gray-5 text-sm" data-test="items-count">{{ items.length }} pol.</span>
      </div>
      <WarehouseItemsTable
        :items="items"
        no-data-label="Žádné zboží s touto certifikací není skladem"
      />
    </ForegroundPanel>
  </div>
  <ForegroundPanel v-else class="grid justify-center w-full content-center text-center">
    <span class="text-5xl text-gray-5">404</span>
    <span class="text-lg text-gray-5">CERTIFIKACE NENALEZENA</span>
  </ForegroundPanel>
</template>

<script setup lang="ts">
import { resolveUrl } from '@/utils/api-base-url'
import {
  warehouseApiRoutesCertificationsGetCertification,
  warehouseApiRoutesCertificationsGetCertificationItems,
  type WarehouseItemSchema,
} from '@/client'
import ForegroundPanel from '@/components/ForegroundPanel.vue'
import BatchBadge from '@/components/warehouse/BatchBadge.vue'
import WarehouseItemsTable from '@/components/warehouse/WarehouseItemsTable.vue'
import { useApi } from '@/composables/use-api'

const props = defineProps<{ id: string }>()

const { onResponse } = useApi()

const [certificationResponse, itemsResponse] = await Promise.all([
  warehouseApiRoutesCertificationsGetCertification({
    path: { certification_id: Number(props.id) },
  }),
  warehouseApiRoutesCertificationsGetCertificationItems({
    path: { certification_id: Number(props.id) },
  }),
])

const certification = onResponse(certificationResponse, { hideNotification: true })?.data
const items: WarehouseItemSchema[] =
  onResponse(itemsResponse, { hideNotification: true })?.data ?? []
</script>
