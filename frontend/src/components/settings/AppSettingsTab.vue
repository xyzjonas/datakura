<template>
  <div>
    <h1 class="mb-2">PŘIZPŮSOBENÍ APLIKACE</h1>
    <p class="mb-5 text-muted max-w-3xl">Nastavení ovládání aplikace pro aktuálního uživatele.</p>

    <div class="flex flex-col gap-10">
      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Zobrazení</h2>
        <q-toggle
          v-model="isDark"
          size="lg"
          :label="isDark ? 'Tmavý režim' : 'Světlý režim'"
          color="primary"
          checked-icon="sym_o_bedtime"
          icon="sym_o_wb_sunny"
        />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Ovládání</h2>
        <q-list bordered separator class="rounded overflow-hidden">
          <q-item tag="label">
            <q-item-section>
              <q-item-label>Režim čtečky (scanner mode)</q-item-label>
              <q-item-label caption>
                Kompaktní ovládání pro Zebra TC72 / TC73 a další ruční čtečky: velká tlačítka,
                výdejky, příjemky a přesuny skenováním čárových kódů
              </q-item-label>
            </q-item-section>
            <q-item-section side>
              <q-toggle v-model="scannerMode" color="primary" />
            </q-item-section>
          </q-item>
        </q-list>
        <div class="mt-3 ml-3 text-caption text-muted">
          Aktuální režim:
          <q-badge :color="scannerMode ? 'secondary' : 'primary'">
            {{ scannerMode ? 'čtečka' : 'webové rozhraní' }}
          </q-badge>
        </div>
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Úvodní stránka – klíčové ukazatele</h2>
        <DashboardLayoutSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Minimální hodnota položky</h2>
        <MinimumItemValueSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Výchozí doba doručení</h2>
        <DefaultDeliveryDaysSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Minimální zisk objednávky</h2>
        <MinimumProfitSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Koeficient prodejní ceny</h2>
        <SellingPriceCoefficientSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Číslování dokladů</h2>
        <CodeSequenceSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Automatický tisk příjemky</h2>
        <AutoPrintGoodsReceiptSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Logo firmy</h2>
        <CompanyLogoSetting />
      </section>

      <section v-if="user.is_superuser">
        <h2 class="text-lg font-semibold uppercase mb-3">Záloha a obnova nastavení</h2>
        <SettingsBackupCard />
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import AutoPrintGoodsReceiptSetting from '@/components/settings/AutoPrintGoodsReceiptSetting.vue'
import DashboardLayoutSetting from '@/components/settings/DashboardLayoutSetting.vue'
import CompanyLogoSetting from '@/components/settings/CompanyLogoSetting.vue'
import CodeSequenceSetting from '@/components/settings/CodeSequenceSetting.vue'
import DefaultDeliveryDaysSetting from '@/components/settings/DefaultDeliveryDaysSetting.vue'
import MinimumItemValueSetting from '@/components/settings/MinimumItemValueSetting.vue'
import MinimumProfitSetting from '@/components/settings/MinimumProfitSetting.vue'
import SettingsBackupCard from '@/components/settings/SettingsBackupCard.vue'
import SellingPriceCoefficientSetting from '@/components/settings/SellingPriceCoefficientSetting.vue'
import { useAppSettings } from '@/composables/use-app-settings'
import { useAuth } from '@/composables/use-auth'
import { useDarkmode } from '@/composables/use-dark-mode'

const { scannerMode } = useAppSettings()
const { isDark } = useDarkmode()
const { user } = useAuth()
</script>
