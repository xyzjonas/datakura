import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import SettingsBackupsPanel from '@/components/settings/backups/SettingsBackupsPanel.vue'

const mocks = vi.hoisted(() => ({
  notify: vi.fn(),
  list: vi.fn(),
  create: vi.fn(),
  restore: vi.fn(),
  remove: vi.fn(),
  download: vi.fn(),
  getJob: vi.fn(),
}))

vi.mock('@/client', () => ({
  warehouseApiRoutesSettingsBackupsGetSettingsBackups: mocks.list,
  warehouseApiRoutesSettingsBackupsCreateSettingsBackup: mocks.create,
  warehouseApiRoutesSettingsBackupsRestoreSettingsBackup: mocks.restore,
  warehouseApiRoutesSettingsBackupsDeleteSettingsBackup: mocks.remove,
  warehouseApiRoutesSettingsBackupsDownloadSettingsBackup: mocks.download,
  warehouseApiRoutesBackupJobsGetBackupJob: mocks.getJob,
}))

vi.mock('@/client/sdk.gen', () => ({}))

vi.mock('quasar', async (importOriginal) => ({
  ...(await importOriginal<typeof import('quasar')>()),
  useQuasar: () => ({ notify: mocks.notify }),
}))

vi.mock('@/composables/use-api', () => ({
  useApi: () => ({ onResponse: (response: { data?: unknown }) => response.data }),
}))

const JOB_ID = '5c1e3c6e-9b7e-4c3a-8f57-1c2f7c9a0e11'

const row = (overrides: Record<string, unknown> = {}) => ({
  id: 1,
  filename: 'settings-1.json',
  size: 2048,
  trigger: 'manual',
  status: 'succeeded',
  error: '',
  created: '2026-01-01T10:00:00Z',
  job_id: JOB_ID,
  ...overrides,
})

const respond = (data: unknown) => ({ data: { data } })

const mountPanel = () =>
  mount(SettingsBackupsPanel, {
    global: {
      stubs: {
        BackupsTable: true,
        SettingsUploadRestore: true,
        BackupRestoreDialog: true,
        ConfirmDialog: { template: '<div />' },
      },
    },
  })

describe('SettingsBackupsPanel', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    mocks.list.mockResolvedValue(respond([row()]))
    mocks.getJob.mockResolvedValue(respond({ job_id: JOB_ID, state: 'running', percent: 5 }))
  })

  it('lists the stored backups', async () => {
    const wrapper = mountPanel()
    await flushPromises()

    expect(wrapper.findComponent({ name: 'BackupsTable' }).props('rows')).toEqual([row()])
  })

  it('creating a backup queues it, reloads the list and follows the task', async () => {
    mocks.create.mockResolvedValue(respond(row({ status: 'running' })))
    const wrapper = mountPanel()
    await flushPromises()

    wrapper.findComponent({ name: 'BackupsTable' }).vm.$emit('create')
    await flushPromises()

    expect(mocks.create).toHaveBeenCalled()
    expect(mocks.list).toHaveBeenCalledTimes(2)
    expect(mocks.getJob).toHaveBeenCalledWith({ path: { job_id: JOB_ID } })
    expect(mocks.notify).toHaveBeenCalledWith(expect.objectContaining({ type: 'info' }))
  })

  it('a failed create does not follow anything', async () => {
    mocks.create.mockResolvedValue({ error: 'nope' })
    const wrapper = mountPanel()
    await flushPromises()

    wrapper.findComponent({ name: 'BackupsTable' }).vm.$emit('create')
    await flushPromises()

    expect(mocks.getJob).not.toHaveBeenCalled()
  })

  it('the table gets the live job of a running backup loaded with the list', async () => {
    mocks.list.mockResolvedValue(respond([row({ status: 'running' })]))
    const wrapper = mountPanel()
    await flushPromises()

    expect(mocks.getJob).toHaveBeenCalledWith({ path: { job_id: JOB_ID } })
    expect(wrapper.findComponent({ name: 'BackupsTable' }).props('job')).toMatchObject({
      state: 'running',
    })
  })
})
