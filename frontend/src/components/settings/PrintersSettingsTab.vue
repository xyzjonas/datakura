<template>
  <div>
    <h1 class="mb-5">TISKÁRNY</h1>

    <div class="flex flex-col gap-10">
      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Kontrola dostupnosti</h2>
        <PrintersStatusCheckSetting />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Výchozí tiskárna čárových kódů</h2>
        <DefaultPrinterSetting printer-type="zebra" />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Výchozí tiskárna dokumentů</h2>
        <DefaultPrinterSetting printer-type="document" />
      </section>

      <section>
        <h2 class="text-lg font-semibold uppercase mb-3">Nastavené tiskárny</h2>
        <PrintersTable />
      </section>
    </div>
  </div>
</template>

<script setup lang="ts">
import PrintersStatusCheckSetting from './PrintersStatusCheckSetting.vue'
import DefaultPrinterSetting from './printers/DefaultPrinterSetting.vue'
import PrintersTable from './printers/PrintersTable.vue'
</script>
