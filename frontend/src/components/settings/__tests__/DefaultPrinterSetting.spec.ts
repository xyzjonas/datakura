import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import DefaultPrinterSetting from '@/components/settings/printers/DefaultPrinterSetting.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  setDefaultPrinter: vi.fn(),
  createPrinter: vi.fn(),
  whoami: vi.fn(),
  user: {
    value: {
      username: 'john',
      default_barcode_printer: {
        code: 'ZEBRA-01',
        description: 'Front desk printer',
        created: '2026-04-01T10:00:00Z',
        changed: '2026-04-01T10:00:00Z',
      },
    },
  },
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesAuthSetDefaultPrinter: mocks.setDefaultPrinter,
  warehouseApiRoutesPrintersCreatePrinter: mocks.createPrinter,
}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown }) => response.data,
  }),
}))

vi.mock('@/composables/use-auth', () => ({
  useAuth: () => ({
    user: mocks.user,
    whoami: mocks.whoami,
  }),
}))

describe('DefaultPrinterSetting', () => {
  beforeEach(() => {
    mocks.setDefaultPrinter.mockReset()
    mocks.notify.mockReset()
    mocks.createPrinter.mockReset()
    mocks.whoami.mockReset()
    mocks.user.value = {
      username: 'john',
      default_barcode_printer: {
        code: 'ZEBRA-01',
        description: 'Front desk printer',
        created: '2026-04-01T10:00:00Z',
        changed: '2026-04-01T10:00:00Z',
      },
    }
  })

  it('saves selected default printer and refreshes current user', async () => {
    mocks.setDefaultPrinter.mockResolvedValue({ data: { data: { code: 'PACK-01' } } })

    const wrapper = mount(DefaultPrinterSetting, {
      props: { printerType: 'zebra' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'icon', 'disable', 'loading'],
            emits: ['click'],
            template:
              '<button :data-label="label" :data-icon="icon" :disabled="disable" @click="$emit(\'click\')"><slot />{{ label }}</button>',
          },
          QList: { template: '<div><slot /></div>' },
          QItem: { template: '<div><slot /></div>' },
          QItemSection: { template: '<div><slot /></div>' },
          QItemLabel: { template: '<div><slot /></div>' },
          QToggle: {
            props: ['modelValue'],
            emits: ['update:modelValue'],
            template:
              '<input type="checkbox" :checked="modelValue" @change="$emit(\'update:modelValue\', !modelValue)" />',
          },
          QBadge: { template: '<span><slot /></span>' },
          QCard: { template: '<div><slot /></div>' },
          PrinterSelect: {
            props: ['modelValue'],
            emits: ['update:modelValue'],
            template:
              '<button data-test="select-printer" @click="$emit(\'update:modelValue\', \'PACK-01\')">select printer</button>',
          },
          PrinterUpsertDialog: {
            props: ['show', 'modelValue'],
            template: '<div />',
          },
        },
      },
    })

    expect(wrapper.text()).toContain('ZEBRA-01')

    await wrapper.get('[data-test="select-printer"]').trigger('click')
    await wrapper.get('[data-label="nastavit jako výchozí"]').trigger('click')
    await flushPromises()

    expect(mocks.setDefaultPrinter).toHaveBeenCalledWith({
      body: { printer_code: 'PACK-01', printer_type: 'zebra' },
    })
    expect(mocks.whoami).toHaveBeenCalled()
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })

  it('stores the document default as a document printer', async () => {
    mocks.setDefaultPrinter.mockResolvedValue({ data: { data: { code: 'OFFICE' } } })
    mocks.user.value = { username: 'john' } as never

    const wrapper = mount(DefaultPrinterSetting, {
      props: { printerType: 'document' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'disable'],
            emits: ['click'],
            template:
              '<button :data-label="label" :disabled="disable" @click="$emit(\'click\')">{{ label }}</button>',
          },
          QBadge: { template: '<span><slot /></span>' },
          QCard: { template: '<div><slot /></div>' },
          PrinterSelect: {
            props: ['modelValue', 'printerType'],
            emits: ['update:modelValue'],
            template:
              '<button data-test="select" :data-type="printerType" @click="$emit(\'update:modelValue\', \'OFFICE\')" />',
          },
          PrinterUpsertDialog: { template: '<div />' },
        },
      },
    })

    expect(wrapper.get('[data-test="select"]').attributes('data-type')).toBe('document')
    await wrapper.get('[data-test="select"]').trigger('click')
    await wrapper.get('[data-label="nastavit jako výchozí"]').trigger('click')
    await flushPromises()

    expect(mocks.setDefaultPrinter).toHaveBeenCalledWith({
      body: { printer_code: 'OFFICE', printer_type: 'document' },
    })
  })

  it('clears default printer assignment', async () => {
    mocks.setDefaultPrinter.mockResolvedValue({ data: { data: null } })

    const wrapper = mount(DefaultPrinterSetting, {
      props: { printerType: 'zebra' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'icon', 'disable', 'loading'],
            emits: ['click'],
            template:
              '<button :data-label="label" :data-icon="icon" :disabled="disable" @click="$emit(\'click\')"><slot />{{ label }}</button>',
          },
          QList: { template: '<div><slot /></div>' },
          QItem: { template: '<div><slot /></div>' },
          QItemSection: { template: '<div><slot /></div>' },
          QItemLabel: { template: '<div><slot /></div>' },
          QToggle: { template: '<div />' },
          QBadge: { template: '<span><slot /></span>' },
          QCard: { template: '<div><slot /></div>' },
          PrinterSelect: {
            props: ['modelValue'],
            emits: ['update:modelValue'],
            template: '<div />',
          },
          PrinterUpsertDialog: {
            props: ['show', 'modelValue'],
            template: '<div />',
          },
        },
      },
    })

    await wrapper.get('[data-label="odebrat přiřazení"]').trigger('click')
    await flushPromises()

    expect(mocks.setDefaultPrinter).toHaveBeenCalledWith({
      body: { printer_code: null, printer_type: 'zebra' },
    })
    expect(mocks.whoami).toHaveBeenCalled()
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'positive' }))
  })
})
