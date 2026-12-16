import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { enableAutoUnmount, flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { useAppSettings } from '@/composables/use-app-settings'
import CodeSearch from '../CodeSearch.vue'
import CodeSearchResultDialog from '../CodeSearchResultDialog.vue'

installQuasarPlugin()
// unmount so ScanInput timers never outlive the jsdom environment
enableAutoUnmount(afterEach)

const { find, matches, notify, customerMatch } = vi.hoisted(() => ({
  find: vi.fn(),
  customerMatch: { value: null as unknown },
  matches: { value: [] as unknown[] },
  notify: vi.fn(),
}))

vi.mock('@/composables/use-code-finder', () => ({
  useCodeFinder: () => ({
    find,
    loading: ref(false),
    matches: ref(matches.value),
    customerMatch: ref(customerMatch.value),
  }),
}))
vi.mock('@/composables/use-app-settings', async () => {
  const { ref } = await import('vue')
  const scannerMode = ref(false)
  return { useAppSettings: () => ({ scannerMode }) }
})
vi.mock('quasar', async (orig) => ({
  ...(await orig<typeof import('quasar')>()),
  useQuasar: () => ({ notify }),
}))

const mountSearch = () =>
  mount(CodeSearch, {
    global: { stubs: { RouterLink: true, QDialog: { template: '<div><slot /></div>' } } },
  })

beforeEach(() => {
  vi.clearAllMocks()
  useAppSettings().scannerMode.value = false
  matches.value = []
  customerMatch.value = null
})

describe('CodeSearch (desktop)', () => {
  it('has the code search hint', () => {
    expect(mountSearch().get('input').attributes('placeholder')).toBe('Vyhledat podle kódu...')
  })

  it('looks the trimmed code up on Enter', async () => {
    find.mockResolvedValue('navigated')
    const wrapper = mountSearch()

    await wrapper.get('input').setValue('  PKG-1 ')
    await wrapper.get('input').trigger('keydown.enter')

    expect(find).toHaveBeenCalledWith('PKG-1', { offerCustomer: false })
  })

  it('ignores an empty code', async () => {
    const wrapper = mountSearch()
    await wrapper.get('input').setValue('   ')
    await wrapper.get('input').trigger('keydown.enter')
    expect(find).not.toHaveBeenCalled()
  })

  it('warns about an unknown code', async () => {
    find.mockResolvedValue('not-found')
    const wrapper = mountSearch()

    await wrapper.get('input').setValue('NOPE')
    await wrapper.get('input').trigger('keydown.enter')
    await flushPromises()

    expect(notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'warning' }))
  })

  it('shows what it is when there is no single page to open', async () => {
    matches.value = [{ entity_type: 'location', identifier: null, code: 'L-1', title: 'Sklad' }]
    find.mockResolvedValue('ambiguous')
    const wrapper = mountSearch()

    await wrapper.get('input').setValue('L-1')
    await wrapper.get('input').trigger('keydown.enter')
    await flushPromises()

    const dialog = wrapper.getComponent(CodeSearchResultDialog)
    expect(dialog.props('modelValue')).toBe(true)
    expect(dialog.text()).toContain('Skladové místo')
    expect(dialog.text()).toContain('Sklad')
  })
})

describe('CodeSearch (scanner)', () => {
  it('offers a quick sale for a scanned customer', async () => {
    useAppSettings().scannerMode.value = true
    customerMatch.value = { entity_type: 'customer', identifier: null, code: 'ASF', title: 'ASF' }
    find.mockResolvedValue('customer')
    const wrapper = mountSearch()

    await wrapper.get('input[data-test="scan-input"]').setValue('ASF')
    await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')
    await flushPromises()

    expect(wrapper.find('[data-test="quick-sell-offer"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="quick-sell-start"]').exists()).toBe(true)
  })

  it('uses the scan input and looks a scanned code up', async () => {
    useAppSettings().scannerMode.value = true
    find.mockResolvedValue('navigated')
    const wrapper = mountSearch()

    await wrapper.get('input[data-test="scan-input"]').setValue('PKG-9')
    await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')

    expect(find).toHaveBeenCalledWith('PKG-9', { offerCustomer: true })
  })

  it('shows an unknown code as an error under the scan input', async () => {
    useAppSettings().scannerMode.value = true
    find.mockResolvedValue('not-found')
    const wrapper = mountSearch()

    await wrapper.get('input[data-test="scan-input"]').setValue('NOPE')
    await wrapper.get('input[data-test="scan-input"]').trigger('keydown.enter')
    await flushPromises()

    expect(wrapper.get('[data-test="scan-error"]').text()).toContain('NOPE')
    expect(notify).not.toHaveBeenCalled()
  })
})
