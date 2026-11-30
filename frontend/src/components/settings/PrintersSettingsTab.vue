<template>
  <div>
    <h1 class="mb-5">TISKÁRNY</h1>
    <PrintersStatusCheckSetting />
    <PrintersTable />
  </div>
</template>

<script setup lang="ts">
import PrintersStatusCheckSetting from './PrintersStatusCheckSetting.vue'
import PrintersTable from './printers/PrintersTable.vue'
</script>
