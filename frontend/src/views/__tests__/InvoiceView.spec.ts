import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import InvoiceView from '@/views/InvoiceView.vue'

const mocks = vi.hoisted(() => ({
  warehouseApiRoutesInvoicesGetInvoice: vi.fn(),
  warehouseApiRoutesInvoicesGetInvoicePdf: vi.fn(),
  warehouseApiRoutesInvoicesGetInvoicePreview: vi.fn(),
  warehouseApiRoutesInvoicesConfirmInvoice: vi.fn(),
  warehouseApiRoutesInvoicesMarkInvoicePaid: vi.fn(),
  watchEmailJob: vi.fn(),
  clientPut: vi.fn(),
  clientPost: vi.fn(),
  goToInvoice: vi.fn(),
  notify: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesInvoicesGetInvoice: mocks.warehouseApiRoutesInvoicesGetInvoice,
  warehouseApiRoutesInvoicesGetInvoicePdf: mocks.warehouseApiRoutesInvoicesGetInvoicePdf,
  warehouseApiRoutesInvoicesGetInvoicePreview: mocks.warehouseApiRoutesInvoicesGetInvoicePreview,
  warehouseApiRoutesInvoicesConfirmInvoice: mocks.warehouseApiRoutesInvoicesConfirmInvoice,
  warehouseApiRoutesInvoicesMarkInvoicePaid: mocks.warehouseApiRoutesInvoicesMarkInvoicePaid,
}))

vi.mock('@/composables/use-email-job-watcher', () => ({
  useEmailJobWatcher: () => ({ watchEmailJob: mocks.watchEmailJob }),
}))

vi.mock('@/client/client', () => ({
  formDataBodySerializer: {},
}))

vi.mock('@/client/client.gen', () => ({
  client: {
    put: mocks.clientPut,
    post: mocks.clientPost,
  },
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({
    onResponse: (response: { data?: unknown }) => response.data,
  }),
}))

vi.mock('@/composables/use-app-router', () => ({
  useAppRouter: () => ({
    goToInvoice: mocks.goToInvoice,
    goToOrderIn: vi.fn(),
    goToOrderOut: vi.fn(),
  }),
}))

vi.mock('quasar', async (importOriginal) => {
  const actual = await importOriginal<typeof import('quasar')>()
  return {
    ...actual,
    useQuasar: () => ({ notify: mocks.notify }),
  }
})

const baseInvoice = {
  created: '2026-04-01T10:00:00Z',
  changed: '2026-04-01T10:00:00Z',
  code: 'INV-001',
  issued_date: '2026-04-01',
  due_date: '2026-04-20',
  payment_method: {
    id: 1,
    name: 'Bank transfer',
    created: '2026-04-01T10:00:00Z',
    changed: '2026-04-01T10:00:00Z',
  },
  external_code: 'EXT-1',
  taxable_supply_date: '2026-04-01',
  paid_date: null,
  status: 'confirmed',
  currency: 'CZK',
  note: 'Invoice note',
  document: null,
  customer: {
    created: '2026-04-01T10:00:00Z',
    changed: '2026-04-01T10:00:00Z',
    code: 'CUS-1',
    name: 'Customer',
    email: '',
    phone: '',
    street: '',
    city: '',
    postal_code: '',
    state: 'CZ',
    tax_identification: '',
    identification: '',
    customer_type: 'FIRMA',
    price_type: 'FIRMY',
    invoice_due_days: 14,
    block_after_due_days: 30,
    is_self: false,
    data_collection_agreement: false,
    marketing_data_use_agreement: false,
    is_valid: true,
    is_deleted: false,
    owner: null,
    responsible_user: null,
    group: null,
    discount_group: null,
    default_payment_method: null,
    contacts: [],
    note: null,
    register_information: null,
  },
  supplier: {
    created: '2026-04-01T10:00:00Z',
    changed: '2026-04-01T10:00:00Z',
    code: 'SUP-1',
    name: 'Supplier',
    email: '',
    phone: '',
    street: '',
    city: '',
    postal_code: '',
    state: 'CZ',
    tax_identification: '',
    identification: '',
    customer_type: 'FIRMA',
    price_type: 'FIRMY',
    invoice_due_days: 14,
    block_after_due_days: 30,
    is_self: true,
    data_collection_agreement: false,
    marketing_data_use_agreement: false,
    is_valid: true,
    is_deleted: false,
    owner: null,
    responsible_user: null,
    group: null,
    discount_group: null,
    default_payment_method: null,
    contacts: [],
    note: null,
    register_information: null,
  },
  outbound_orders: [
    {
      created: '2026-04-01T10:00:00Z',
      changed: '2026-04-01T10:00:00Z',
      code: 'SORD-1',
      external_code: null,
      state: 'invoiced',
      currency: 'CZK',
      items: [
        {
          created: '2026-04-01T10:00:00Z',
          changed: '2026-04-01T10:00:00Z',
          index: 0,
          amount: 2,
          unit_price: 50,
          total_price: 100,
          product: { code: 'SKU-1', name: 'Product 1', unit: 'ks' },
        },
      ],
    },
  ],
  inbound_orders: [],
}

const ok = (data: unknown) => ({ data: { data } })

describe('InvoiceView', () => {
  beforeEach(() => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockReset()
    mocks.warehouseApiRoutesInvoicesGetInvoicePdf.mockReset()
    mocks.warehouseApiRoutesInvoicesGetInvoicePreview.mockReset()
    mocks.warehouseApiRoutesInvoicesGetInvoicePreview.mockResolvedValue(
      ok({ qr_ok: true, warnings: [], errors: [] }),
    )
    mocks.clientPut.mockReset()
    mocks.clientPost.mockReset()
    mocks.warehouseApiRoutesInvoicesConfirmInvoice.mockReset()
    mocks.warehouseApiRoutesInvoicesMarkInvoicePaid.mockReset()
    mocks.goToInvoice.mockReset()
    mocks.notify.mockReset()
    mocks.watchEmailJob.mockReset()
    mocks.watchEmailJob.mockResolvedValue(true)
  })

  it('marks invoice as paid from detail action', async () => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok(baseInvoice))
    mocks.warehouseApiRoutesInvoicesMarkInvoicePaid.mockResolvedValue(
      ok({
        ...baseInvoice,
        paid_date: '2026-04-24',
        status: 'paid',
      }),
    )

    const wrapper = mount(InvoiceView, {
      props: { code: 'INV-001' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'loading'],
            template:
              '<button :data-label="label" :data-loading="loading" @click="$emit(\'click\')"><slot />{{ label }}</button>',
          },
          QBreadcrumbs: { template: '<div><slot /></div>' },
          QBreadcrumbsEl: { template: '<div><slot /></div>' },
          QMarkupTable: { template: '<table><slot /></table>' },
          QTooltip: { template: '<span />' },
          PrintDropdownButton: { template: '<div />' },
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceDetailsListCard: {
            name: 'InvoiceDetailsListCard',
            props: ['invoice'],
            template: '<div />',
          },
          CommentCard: { template: '<div><slot /></div>' },
          CustomerCard: { template: '<div><slot /></div>' },
          AuditLogDialog: {
            name: 'AuditLogDialog',
            props: ['show', 'source', 'code'],
            template: '<div :data-show="show" :data-source="source" :data-code="code"></div>',
          },
          InboundOrderStateBadge: { template: '<div />' },
          OutboundOrderStateBadge: { template: '<div />' },
          InvoiceConfirmDialog: {
            name: 'InvoiceConfirmDialog',
            props: ['show', 'date'],
            template: '<div />',
          },
          InvoiceUpsertDialog: {
            name: 'InvoiceUpsertDialog',
            props: ['show'],
            template: '<div :data-show="show"></div>',
          },
        },
      },
    })

    await flushPromises()
    await wrapper.get('[data-label="Označit jako uhrazeno"]').trigger('click')
    await flushPromises()

    expect(mocks.warehouseApiRoutesInvoicesMarkInvoicePaid).toHaveBeenCalledWith(
      expect.objectContaining({ path: { invoice_code: 'INV-001' } }),
    )
    expect(wrapper.getComponent({ name: 'InvoiceDetailsListCard' }).props('invoice')).toMatchObject(
      {
        paid_date: '2026-04-24',
      },
    )
    expect(mocks.notify).toHaveBeenCalled()
  })

  it('offers confirmation (not payment) for an outbound invoice awaiting confirmation', async () => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(
      ok({ ...baseInvoice, status: 'awaiting_confirmation', taxable_supply_date: null }),
    )
    mocks.warehouseApiRoutesInvoicesConfirmInvoice.mockResolvedValue(
      ok({ ...baseInvoice, status: 'confirmed', taxable_supply_date: '2026-04-30' }),
    )

    const wrapper = mount(InvoiceView, {
      props: { code: 'INV-001' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'loading'],
            template:
              '<button :data-label="label" :data-loading="loading" @click="$emit(\'click\')"><slot />{{ label }}</button>',
          },
          QBreadcrumbs: { template: '<div><slot /></div>' },
          QBreadcrumbsEl: { template: '<div><slot /></div>' },
          QMarkupTable: { template: '<table><slot /></table>' },
          QTooltip: { template: '<span />' },
          PrintDropdownButton: { template: '<div />' },
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceDetailsListCard: {
            name: 'InvoiceDetailsListCard',
            props: ['invoice'],
            template: '<div />',
          },
          CommentCard: { template: '<div><slot /></div>' },
          CustomerCard: { template: '<div><slot /></div>' },
          AuditLogDialog: {
            name: 'AuditLogDialog',
            props: ['show', 'source', 'code'],
            template: '<div :data-show="show" :data-source="source" :data-code="code"></div>',
          },
          InboundOrderStateBadge: { template: '<div />' },
          OutboundOrderStateBadge: { template: '<div />' },
          InvoiceConfirmDialog: {
            name: 'InvoiceConfirmDialog',
            props: ['show', 'date'],
            template: '<div />',
          },
          InvoiceUpsertDialog: {
            name: 'InvoiceUpsertDialog',
            props: ['show'],
            template: '<div :data-show="show"></div>',
          },
        },
      },
    })

    await flushPromises()

    expect(wrapper.find('[data-label="Označit jako uhrazeno"]').exists()).toBe(false)
    await wrapper.get('[data-label="Potvrdit fakturu"]').trigger('click')
    wrapper.getComponent({ name: 'InvoiceConfirmDialog' }).vm.$emit('update:date', '2026-04-30')
    wrapper.getComponent({ name: 'InvoiceConfirmDialog' }).vm.$emit('confirm')
    await flushPromises()

    expect(mocks.warehouseApiRoutesInvoicesConfirmInvoice).toHaveBeenCalledWith(
      expect.objectContaining({
        path: { invoice_code: 'INV-001' },
        body: { taxable_supply_date: '2026-04-30' },
      }),
    )
    expect(wrapper.getComponent({ name: 'InvoiceDetailsListCard' }).props('invoice')).toMatchObject(
      { status: 'confirmed', taxable_supply_date: '2026-04-30' },
    )
    expect(wrapper.find('[data-label="Potvrdit fakturu"]').exists()).toBe(false)
    expect(wrapper.find('[data-label="Označit jako uhrazeno"]').exists()).toBe(true)
  })

  it('shows no workflow action for a paid invoice', async () => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(
      ok({ ...baseInvoice, status: 'paid', paid_date: '2026-04-24' }),
    )

    const wrapper = mount(InvoiceView, {
      props: { code: 'INV-001' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'loading'],
            template:
              '<button :data-label="label" :data-loading="loading" @click="$emit(\'click\')"><slot />{{ label }}</button>',
          },
          QBreadcrumbs: { template: '<div><slot /></div>' },
          QBreadcrumbsEl: { template: '<div><slot /></div>' },
          QMarkupTable: { template: '<table><slot /></table>' },
          QTooltip: { template: '<span />' },
          PrintDropdownButton: { template: '<div />' },
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceDetailsListCard: {
            name: 'InvoiceDetailsListCard',
            props: ['invoice'],
            template: '<div />',
          },
          CommentCard: { template: '<div><slot /></div>' },
          CustomerCard: { template: '<div><slot /></div>' },
          AuditLogDialog: {
            name: 'AuditLogDialog',
            props: ['show', 'source', 'code'],
            template: '<div :data-show="show" :data-source="source" :data-code="code"></div>',
          },
          InboundOrderStateBadge: { template: '<div />' },
          OutboundOrderStateBadge: { template: '<div />' },
          InvoiceConfirmDialog: {
            name: 'InvoiceConfirmDialog',
            props: ['show', 'date'],
            template: '<div />',
          },
          InvoiceUpsertDialog: {
            name: 'InvoiceUpsertDialog',
            props: ['show'],
            template: '<div :data-show="show"></div>',
          },
        },
      },
    })

    await flushPromises()

    expect(wrapper.find('[data-label="Potvrdit fakturu"]').exists()).toBe(false)
    expect(wrapper.find('[data-label="Označit jako uhrazeno"]').exists()).toBe(false)
  })

  it('saves edited invoice and navigates when code changes', async () => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok(baseInvoice))
    mocks.clientPut.mockResolvedValue(
      ok({
        ...baseInvoice,
        code: 'INV-002',
      }),
    )

    const wrapper = mount(InvoiceView, {
      props: { code: 'INV-001' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'loading'],
            template:
              '<button :data-label="label" :data-loading="loading" @click="$emit(\'click\')"><slot />{{ label }}</button>',
          },
          QBreadcrumbs: { template: '<div><slot /></div>' },
          QBreadcrumbsEl: { template: '<div><slot /></div>' },
          QMarkupTable: { template: '<table><slot /></table>' },
          QTooltip: { template: '<span />' },
          PrintDropdownButton: { template: '<div />' },
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceDetailsListCard: { template: '<div />' },
          CommentCard: { template: '<div><slot /></div>' },
          CustomerCard: { template: '<div><slot /></div>' },
          AuditLogDialog: {
            name: 'AuditLogDialog',
            props: ['show', 'source', 'code'],
            template: '<div :data-show="show" :data-source="source" :data-code="code"></div>',
          },
          InboundOrderStateBadge: { template: '<div />' },
          OutboundOrderStateBadge: { template: '<div />' },
          InvoiceConfirmDialog: {
            name: 'InvoiceConfirmDialog',
            props: ['show', 'date'],
            template: '<div />',
          },
          InvoiceUpsertDialog: {
            name: 'InvoiceUpsertDialog',
            props: ['show', 'modelValue'],
            template: '<div :data-show="show"></div>',
          },
        },
      },
    })

    await flushPromises()
    const dialog = wrapper.getComponent({ name: 'InvoiceUpsertDialog' })
    dialog.vm.$emit('submit', {
      body: {
        code: 'INV-002',
        issued_date: '2026-04-01',
        due_date: '2026-04-20',
        payment_method_name: 'Bank transfer',
        taxable_supply_date: '2026-04-01',
        currency: 'CZK',
        customer_code: 'CUS-1',
        supplier_code: 'SUP-1',
        external_code: 'EXT-1',
        paid_date: undefined,
        note: 'Invoice note',
      },
      invoiceFile: null,
    })
    await flushPromises()

    expect(mocks.clientPut).toHaveBeenCalledWith(
      expect.objectContaining({
        url: '/api/v1/invoices/{invoice_code}',
        path: { invoice_code: 'INV-001' },
      }),
    )
    expect(mocks.goToInvoice).toHaveBeenCalledWith('INV-002')
    expect(mocks.notify).toHaveBeenCalled()
  })
  it.each([
    ['Invoice note', true],
    ['', false],
    [null, false],
  ])('renders note %j via CommentCard: %s', async (note, shown) => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok({ ...baseInvoice, note }))

    const wrapper = mount(InvoiceView, {
      props: { code: 'INV-001' },
      global: {
        stubs: {
          QBtn: { template: '<button><slot /></button>' },
          QBreadcrumbs: { template: '<div><slot /></div>' },
          QBreadcrumbsEl: { template: '<div><slot /></div>' },
          QMarkupTable: { template: '<table><slot /></table>' },
          QTooltip: { template: '<span />' },
          PrintDropdownButton: { template: '<div />' },
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceDetailsListCard: { template: '<div data-test="details-card" />' },
          CommentCard: { template: '<div><slot /></div>' },
          CustomerCard: { template: '<div><slot /></div>' },
          InboundOrderStateBadge: { template: '<div />' },
          OutboundOrderStateBadge: { template: '<div />' },
          InvoiceUpsertDialog: { template: '<div />' },
        },
      },
    })

    await flushPromises()
    expect(wrapper.find('[data-test="details-card"]').exists()).toBe(true)
    expect(wrapper.find('[data-test="invoice-note"]').exists()).toBe(shown)
    expect(wrapper.text()).not.toContain('Faktura byla vygenerována')
  })

  it('opens the invoice history dialog from the detail page', async () => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok(baseInvoice))

    const wrapper = mount(InvoiceView, {
      props: { code: 'INV-001' },
      global: {
        stubs: {
          QBtn: {
            props: ['label', 'loading'],
            template:
              '<button :data-label="label" :data-loading="loading" @click="$emit(\'click\')"><slot />{{ label }}</button>',
          },
          QBreadcrumbs: { template: '<div><slot /></div>' },
          QBreadcrumbsEl: { template: '<div><slot /></div>' },
          QMarkupTable: { template: '<table><slot /></table>' },
          QTooltip: { template: '<span />' },
          PrintDropdownButton: { template: '<div />' },
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceDetailsListCard: { template: '<div />' },
          CommentCard: { template: '<div><slot /></div>' },
          CustomerCard: { template: '<div><slot /></div>' },
          InboundOrderStateBadge: { template: '<div />' },
          OutboundOrderStateBadge: { template: '<div />' },
          InvoiceUpsertDialog: { template: '<div />' },
          AuditLogDialog: {
            name: 'AuditLogDialog',
            props: ['show', 'source', 'code'],
            template: '<div :data-show="show" :data-source="source" :data-code="code"></div>',
          },
        },
      },
    })

    await flushPromises()
    const dialog = wrapper.getComponent({ name: 'AuditLogDialog' })
    expect(dialog.props('show')).toBe(false)

    await wrapper.get('[data-test="invoice-history-button"]').trigger('click')

    expect(dialog.props('show')).toBe(true)
    expect(dialog.props('source')).toBe('invoice')
    expect(dialog.props('code')).toBe('INV-001')
  })

  it.each([
    { paid_date: null, status: 'confirmed', expected: true },
    { paid_date: '2026-04-24', status: 'paid', expected: false },
  ])(
    'renders workflow bar inside page root (paid_date=$paid_date)',
    async ({ paid_date, status, expected }) => {
      mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(
        ok({ ...baseInvoice, paid_date, status }),
      )

      const wrapper = mount(InvoiceView, {
        props: { code: 'INV-001' },
        global: {
          stubs: {
            QBtn: { template: '<button><slot /></button>' },
            QBreadcrumbs: { template: '<div><slot /></div>' },
            QBreadcrumbsEl: { template: '<div><slot /></div>' },
            QMarkupTable: { template: '<table><slot /></table>' },
            QTooltip: { template: '<span />' },
            PrintDropdownButton: { template: '<div />' },
            ForegroundPanel: { template: '<div><slot /></div>' },
            InvoiceDetailsListCard: { template: '<div />' },
            CommentCard: { template: '<div><slot /></div>' },
            CustomerCard: { template: '<div><slot /></div>' },
            InboundOrderStateBadge: { template: '<div />' },
            OutboundOrderStateBadge: { template: '<div />' },
            InvoiceUpsertDialog: { template: '<div />' },
            AuditLogDialog: { template: '<div />' },
          },
        },
      })

      await flushPromises()
      const bar = wrapper.find('[data-test="workflow-bar"]')
      expect(bar.exists()).toBe(expected)
      if (expected) {
        // must be a child of the page root (flex-col), not a sibling next to it
        expect(bar.element.parentElement?.classList.contains('flex-col')).toBe(true)
      }
    },
  )

  it.each([
    ['errors and warnings', [{ code: 'missing_iban' }], [{ code: 'w' }], ['w', 'missing_iban']],
    ['nothing when clean', [], [], []],
  ])('passes payment QR issues to the banner: %s', async (_name, errors, warnings, codes) => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok(baseInvoice))
    mocks.warehouseApiRoutesInvoicesGetInvoicePreview.mockResolvedValue(
      ok({ qr_ok: errors.length === 0, warnings, errors }),
    )

    const wrapper = mount(InvoiceView, {
      props: { code: 'INV-001' },
      global: {
        stubs: {
          QBtn: { template: '<button><slot /></button>' },
          QBreadcrumbs: { template: '<div><slot /></div>' },
          QBreadcrumbsEl: { template: '<div><slot /></div>' },
          QMarkupTable: { template: '<table><slot /></table>' },
          QTooltip: { template: '<span />' },
          PrintDropdownButton: { template: '<div />' },
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceDetailsListCard: { template: '<div />' },
          CommentCard: { template: '<div><slot /></div>' },
          CustomerCard: { template: '<div><slot /></div>' },
          AuditLogDialog: { template: '<div />' },
          InboundOrderStateBadge: { template: '<div />' },
          OutboundOrderStateBadge: { template: '<div />' },
          InvoiceUpsertDialog: { template: '<div />' },
          PaymentQrWarnings: {
            name: 'PaymentQrWarnings',
            props: ['issues'],
            template: '<div />',
          },
        },
      },
    })

    await flushPromises()
    const banner = wrapper.findComponent({ name: 'PaymentQrWarnings' })
    expect(banner.props('issues').map((i: { code: string }) => i.code)).toEqual(codes)
    expect(mocks.warehouseApiRoutesInvoicesGetInvoicePreview).toHaveBeenCalledWith({
      path: { invoice_code: 'INV-001' },
    })
  })

  it('shows no workflow bar when the invoice is not found', async () => {
    mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok(undefined))

    const wrapper = mount(InvoiceView, {
      props: { code: 'MISSING' },
      global: {
        stubs: {
          ForegroundPanel: { template: '<div><slot /></div>' },
          InvoiceUpsertDialog: { template: '<div />' },
        },
      },
    })

    await flushPromises()
    expect(wrapper.find('[data-test="workflow-bar"]').exists()).toBe(false)
  })
  describe('e-mail status refresh', () => {
    const mountView = () =>
      mount(InvoiceView, {
        props: { code: 'INV-001' },
        global: {
          stubs: {
            QBtn: { template: '<button><slot /></button>' },
            QBreadcrumbs: { template: '<div><slot /></div>' },
            QBreadcrumbsEl: { template: '<div><slot /></div>' },
            QMarkupTable: { template: '<table><slot /></table>' },
            QTooltip: { template: '<span />' },
            QIcon: { template: '<i />' },
            PrintDropdownButton: { template: '<div />' },
            ForegroundPanel: { template: '<div><slot /></div>' },
            InvoiceDetailsListCard: { template: '<div />' },
            CommentCard: { template: '<div><slot /></div>' },
            CustomerCard: { template: '<div><slot /></div>' },
            AuditLogDialog: { template: '<div />' },
            InboundOrderStateBadge: { template: '<div />' },
            OutboundOrderStateBadge: { template: '<div />' },
            InvoiceUpsertDialog: { template: '<div />' },
            EmailGateDialog: { name: 'EmailGateDialog', template: '<div />' },
          },
        },
      })

    it.each([
      [
        'queued mail: waits for the job, then reloads',
        { execution: 'queue', job_id: 'job-1' },
        true,
      ],
      ['in-process mail: reloads right away', { execution: 'in_process', job_id: null }, false],
    ])('%s', async (_name, email, watches) => {
      mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok(baseInvoice))
      const wrapper = mountView()
      await flushPromises()
      expect(mocks.warehouseApiRoutesInvoicesGetInvoice).toHaveBeenCalledTimes(1)

      wrapper
        .getComponent({ name: 'EmailGateDialog' })
        .vm.$emit('done', { confirmed: false, email })
      await flushPromises()

      expect(mocks.watchEmailJob).toHaveBeenCalledTimes(watches ? 1 : 0)
      expect(mocks.warehouseApiRoutesInvoicesGetInvoice).toHaveBeenCalledTimes(2)
    })

    it('does not reload when no e-mail was requested', async () => {
      mocks.warehouseApiRoutesInvoicesGetInvoice.mockResolvedValue(ok(baseInvoice))
      const wrapper = mountView()
      await flushPromises()

      wrapper
        .getComponent({ name: 'EmailGateDialog' })
        .vm.$emit('done', { confirmed: false, email: null })
      await flushPromises()

      expect(mocks.watchEmailJob).not.toHaveBeenCalled()
      expect(mocks.warehouseApiRoutesInvoicesGetInvoice).toHaveBeenCalledTimes(1)
    })
  })
})
