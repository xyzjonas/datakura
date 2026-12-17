<template>
  <div class="flex flex-col gap-3">
    <table class="w-full text-sm" data-test="backup-summary">
      <thead>
        <tr class="text-left">
          <th>Sekce</th>
          <th class="text-right">Nové</th>
          <th class="text-right">Změněné</th>
          <th class="text-right">Beze změny</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="section in summary.sections" :key="section.key">
          <td>{{ section.key }}</td>
          <td class="text-right">{{ section.created }}</td>
          <td class="text-right">{{ section.updated }}</td>
          <td class="text-right">{{ section.unchanged }}</td>
        </tr>
      </tbody>
    </table>
    <ul v-if="summary.warnings.length" class="text-sm text-orange-600" data-test="warnings">
      <li v-for="warning in summary.warnings" :key="warning">{{ warning }}</li>
    </ul>
  </div>
</template>

<script setup lang="ts">
import type { SettingsBackupSummarySchema } from '@/client'

defineProps<{ summary: SettingsBackupSummarySchema }>()
</script>
