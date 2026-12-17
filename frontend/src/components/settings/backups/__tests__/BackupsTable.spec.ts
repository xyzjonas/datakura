import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import BackupsTable from '@/components/settings/backups/BackupsTable.vue'

const row = (overrides: Record<string, unknown> = {}) => ({
  id: 1,
  filename: 'f.json',
  size: 10,
  trigger: 'manual',
  status: 'succeeded',
  error: '',
  created: '2026-01-01T10:00:00Z',
  job_id: 'job-1',
  ...overrides,
})

const mountTable = (props: Record<string, unknown>) =>
  mount(BackupsTable, {
    props: props as never,
    global: {
      stubs: {
        QTable: {
          props: ['rows', 'columns', 'loading'],
          template:
            '<div :data-loading="loading"><span v-for="c in columns" :key="c.name" data-test="col">{{ c.name }}</span><slot name="top-right" /><div v-for="r in rows" :key="r.id"><slot name="body-cell-status" :row="r" /><slot name="body-cell-actions" :row="r" /></div></div>',
        },
        QTd: { template: '<div><slot /></div>' },
        QBtn: {
          props: ['disable'],
          template: '<button :disabled="disable" @click="$emit(\'click\')" />',
        },
        QTooltip: true,
        QLinearProgress: { template: '<div data-test="bar" />' },
      },
    },
  })

describe('BackupsTable', () => {
  it.each([
    [['succeeded', 'failed'], false],
    [['succeeded', 'running'], true],
    [[], false],
  ])('statuses %j: loading indicator is %s', (statuses, loading) => {
    const wrapper = mountTable({ rows: statuses.map((status, id) => row({ id, status })) })

    expect(wrapper.find('[data-loading]').attributes('data-loading') === 'true').toBe(loading)
  })

  it.each([
    [true, true],
    [false, false],
  ])('counted=%s shows the count column: %s', (counted, shown) => {
    const wrapper = mountTable({ rows: [], counted })

    expect(wrapper.findAll('[data-test="col"]').some((c) => c.text() === 'count')).toBe(shown)
  })

  it.each([
    ['running', true],
    ['succeeded', false],
    ['failed', false],
  ])('%s row shows the live progress: %s', (status, tracked) => {
    const wrapper = mountTable({
      rows: [row({ status })],
      job: { job_id: 'job-1', state: 'running', percent: 40 },
    })

    expect(wrapper.find('[data-test="row-progress"]').exists()).toBe(tracked)
  })

  it('a row of another task has no live progress', () => {
    const wrapper = mountTable({
      rows: [row({ status: 'running', job_id: 'other' })],
      job: { job_id: 'job-1', state: 'running', percent: 40 },
    })

    expect(wrapper.find('[data-test="row-progress"]').exists()).toBe(false)
  })

  it.each([
    ['succeeded', false],
    ['running', true],
    ['failed', true],
  ])('%s backup: download / restore disabled: %s', (status, disabled) => {
    const wrapper = mountTable({ rows: [row({ status })] })

    const buttons = wrapper.findAll('button')
    expect(buttons[1]!.attributes('disabled') !== undefined).toBe(disabled)
    expect(buttons[2]!.attributes('disabled') !== undefined).toBe(disabled)
  })
})
