import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import MainLayout from '../MainLayout.vue'

const scannerMode = ref(false)
const isAdmin = ref(true)

vi.mock('@/composables/use-app-settings', () => ({
  useAppSettings: () => ({ scannerMode }),
}))
vi.mock('@/composables/use-auth', () => ({
  useAuth: () => ({ isAdmin }),
}))
vi.mock('@/composables/use-global-loading', () => ({
  useGlobalLoading: () => ({ isLoading: ref(false) }),
}))
vi.mock('@/composables/use-drawer', () => ({
  useDrawer: () => ({ isOpened: ref(true), mobileOpened: ref(false) }),
}))
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn(), currentRoute: ref({ meta: {} }) }),
}))

installQuasarPlugin()

const stub = (tag: string) => ({ template: `<${tag}><slot /></${tag}>` })
const stubs = {
  QLayout: stub('div'),
  QHeader: stub('div'),
  QToolbar: stub('div'),
  QDrawer: stub('div'),
  QScrollArea: stub('div'),
  QList: stub('div'),
  QPageContainer: stub('div'),
  QPage: stub('main'),
  QSpinner: true,
  AppLogo: true,
  MenuList: true,
  CodeSearch: true,
  BackToTopFab: true,
  DrawerSelfCustomerCard: true,
  LoginInfo: true,
  MobileHeader: true,
  ToggleDrawerButton: true,
}

describe('MainLayout', () => {
  it.each([false, true])(
    'lets page content shrink so wide tables scroll themselves (scannerMode=%s)',
    (mode) => {
      scannerMode.value = mode
      const wrapper = mount(MainLayout, {
        slots: { default: '<div data-test="view">content</div>' },
        global: { stubs },
      })
      const page = wrapper.find('main')
      expect(page.exists()).toBe(true)
      expect(page.classes()).toContain('[&>*]:min-w-0')
      expect(page.find('[data-test="view"]').exists()).toBe(true)
    },
  )

  it.each([
    [false, true],
    [true, false],
  ])('shows the help menu entry (scannerMode=%s -> %s)', (mode, shown) => {
    scannerMode.value = mode
    const wrapper = mount(MainLayout, { global: { stubs } })
    const labels = wrapper
      .findAllComponents({ name: 'MenuList' })
      .flatMap((c) => (c.props('items') as { label: string }[]).map((i) => i.label))
    expect(labels.includes('Nápověda')).toBe(shown)
  })

  it.each([
    [true, false, true],
    [false, false, false],
    [true, true, false],
    [false, true, false],
  ])(
    'offers/invoices/credit notes nav only for admins (admin=%s, scannerMode=%s -> %s)',
    (admin, mode, shown) => {
      isAdmin.value = admin
      scannerMode.value = mode
      const wrapper = mount(MainLayout, { global: { stubs } })
      const labels = wrapper
        .findAllComponents({ name: 'MenuList' })
        .flatMap((c) => (c.props('items') as { label: string }[]).map((i) => i.label))
      for (const label of ['Nabídky', 'Faktury', 'Dobropisy']) {
        expect(labels.includes(label)).toBe(shown)
      }
      expect(labels.includes('Objednávky') || mode).toBe(true)
    },
  )

  it('has the warehouse movements entry in the drawer', () => {
    scannerMode.value = false
    const wrapper = mount(MainLayout, { global: { stubs } })
    const items = wrapper
      .findAllComponents({ name: 'MenuList' })
      .flatMap((c) => c.props('items') as { label: string; routeName: string }[])
    expect(items).toContainEqual(
      expect.objectContaining({ label: 'Pohyby', routeName: 'warehouseMovements' }),
    )
  })
})
