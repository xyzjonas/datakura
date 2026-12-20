import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref, Suspense, type Ref } from 'vue'

import WarehousePurgeCard from '../WarehousePurgeCard.vue'

const mocks = vi.hoisted(() => ({
  start: vi.fn(),
  dismiss: vi.fn(),
  status: null as unknown as Ref<unknown>,
  running: null as unknown as Ref<boolean>,
  getWarehouses: vi.fn(),
}))

vi.mock('@/client', () => ({ warehouseApiRoutesWarehouseGetWarehouses: mocks.getWarehouses }))
vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (r: { data?: unknown }) => r.data }),
}))
vi.mock('@/composables/use-warehouse-purge-job', () => ({
  useWarehousePurgeJob: () => mocks,
}))

const stubs = {
  QBtn: {
    props: ['label', 'disable'],
    emits: ['click'],
    template:
      '<button :data-test="$attrs[\'data-test\']" :disabled="disable" @click="$emit(\'click\')">{{ label }}</button>',
  },
  QSelect: {
    props: ['modelValue', 'options'],
    emits: ['update:modelValue'],
    template:
      '<select data-test="purge-warehouse" @change="$emit(\'update:modelValue\', Number($event.target.value))"><option v-for="o in options" :value="o.value">{{ o.label }}</option></select>',
  },
  QCard: { template: '<div><slot /></div>' },
  QBanner: { template: '<div><slot /></div>' },
  QLinearProgress: { template: '<div />' },
  PurgeConfirmDialog: {
    props: ['modelValue', 'warehouseName'],
    emits: ['confirm'],
    template:
      '<div data-test="dialog" :data-open="modelValue" :data-name="warehouseName" @click="$emit(\'confirm\')" />',
  },
}

const mountCard = async () => {
  const host = defineComponent({
    render: () => h(Suspense, null, { default: () => h(WarehousePurgeCard) }),
  })
  const wrapper = mount(host, { global: { stubs } })
  await flushPromises()
  return wrapper
}

describe('WarehousePurgeCard', () => {
  beforeEach(() => {
    Object.values(mocks).forEach((m) => typeof m === 'function' && m.mockReset())
    mocks.status = ref(null)
    mocks.running = ref(false)
    mocks.getWarehouses.mockResolvedValue({
      data: {
        data: [
          { id: 1, name: 'Main' },
          { id: 2, name: 'Spare' },
        ],
      },
    })
  })

  it('cannot purge before a warehouse is picked', async () => {
    const wrapper = await mountCard()

    expect(wrapper.find('[data-test="purge-start"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test="dialog"]').exists()).toBe(false)
  })

  it('asks for the confirmation first and starts the purge only after it', async () => {
    const wrapper = await mountCard()

    await wrapper.find('[data-test="purge-warehouse"]').setValue('2')
    await wrapper.find('[data-test="purge-start"]').trigger('click')
    const dialog = wrapper.find('[data-test="dialog"]')

    expect(dialog.attributes('data-open')).toBe('true')
    expect(dialog.attributes('data-name')).toBe('Spare')
    expect(mocks.start).not.toHaveBeenCalled()
    await dialog.trigger('click')
    expect(mocks.start).toHaveBeenCalledWith(2, 'Spare')
  })

  it('shows the progress while running and disables the button', async () => {
    mocks.status.value = {
      job_id: 'j',
      state: 'running',
      percent: 42,
      stage_done: 21,
      stage_total: 50,
    }
    mocks.running.value = true

    const wrapper = await mountCard()

    expect(wrapper.find('[data-test="purge-progress"]').text()).toContain('42.0 %')
    expect(wrapper.find('[data-test="purge-progress"]').text()).toContain('21 z 50')
    expect(wrapper.find('[data-test="purge-start"]').attributes('disabled')).toBeDefined()
    expect(wrapper.find('[data-test="purge-stop"]').exists()).toBe(true)
  })

  it('shows the deleted counts and allows to dismiss them', async () => {
    mocks.status.value = {
      job_id: 'j',
      state: 'succeeded',
      result: { items_deleted: 5, movements_deleted: 7, batches_deleted: 1 },
    }

    const wrapper = await mountCard()

    expect(wrapper.find('[data-test="purge-result"]').text()).toContain('5 položek')
    await wrapper.find('[data-test="purge-dismiss"]').trigger('click')
    expect(mocks.dismiss).toHaveBeenCalledOnce()
  })

  it('shows the error of a failed job', async () => {
    mocks.status.value = { job_id: 'j', state: 'failed', error: 'Purge interrupted: boom' }

    const wrapper = await mountCard()

    expect(wrapper.find('[data-test="purge-error"]').text()).toContain('boom')
    expect(wrapper.find('[data-test="purge-result"]').exists()).toBe(false)
  })
})
