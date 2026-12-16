import {
  warehouseApiRoutesEmailGetEmailAccountOptions,
  type EmailAccountOptionSchema,
} from '@/client'
import { ref } from 'vue'

// shared by every account dropdown (templates, send dialogs, test panel)
const accounts = ref<EmailAccountOptionSchema[]>([])
const loading = ref(false)

export const loadEmailAccounts = async () => {
  loading.value = true
  try {
    const response = await warehouseApiRoutesEmailGetEmailAccountOptions()
    if (response.data) accounts.value = response.data.data
  } catch {
    // keeps the last known list, the next mount retries
  } finally {
    loading.value = false
  }
}

/** E-mail accounts a signed in user may pick from (no server details). */
export const useEmailAccounts = () => ({ accounts, loading, reload: loadEmailAccounts })
