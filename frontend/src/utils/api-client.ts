import { client } from '@/client/client.gen'
import { getApiBaseUrl } from '@/utils/api-base-url'
import { loadCsrfToken } from '@/utils/csrf'
import { fetchWithEncodedPath } from '@/utils/encode-api-path'

/** (Re)configures the generated SDK client: base URL, double-encoded paths and CSRF header. */
export async function configureApiClient() {
  // base URL first - the native CSRF token is itself fetched through the client
  client.setConfig({ baseUrl: getApiBaseUrl(), fetch: fetchWithEncodedPath })
  const csrfToken = await loadCsrfToken()
  client.setConfig({ headers: { 'X-CSRFToken': csrfToken ?? 'not-set' } })
}
