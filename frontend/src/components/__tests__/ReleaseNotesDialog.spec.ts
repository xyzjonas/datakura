import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import ReleaseNotesDialog from '@/components/ReleaseNotesDialog.vue'

vi.mock('@/utils/version', () => ({
  APP_VERSION: '9.9.9',
  CHANGELOG_ENTRIES: [{ version: '9.9.9', rows: ['a'] }],
  useVersion: () => ({
    pendingChangelogEntries: ref([{ version: '9.9.9', rows: ['a'] }]),
    syncLatestAcknowledgedVersion: () => {},
  }),
}))

const stubs = {
  QDialog: { template: '<div><slot /></div>' },
  QCard: { template: '<div class="card"><slot /></div>' },
  QCardSection: { template: '<div class="section"><slot /></div>' },
  QCardActions: { template: '<div class="actions"><slot /></div>' },
  QBtn: { template: '<button />' },
}

describe.each([true, false])('ReleaseNotesDialog (showAll=%s)', (showAll) => {
  const mountDialog = () =>
    mount(ReleaseNotesDialog, { props: { show: true, showAll }, global: { stubs } })

  it('caps card height to viewport', () => {
    expect(mountDialog().find('.card').classes()).toContain('max-h-[90vh]')
  })

  it('scrolls only the content, header and actions stay fixed', () => {
    const sections = mountDialog().findAll('.section')
    expect(sections[0]!.classes()).toContain('shrink-0')
    expect(sections[1]!.classes()).toEqual(
      expect.arrayContaining(['flex-1', 'min-h-0', 'overflow-y-auto']),
    )
    expect(mountDialog().find('.actions').classes()).toContain('shrink-0')
  })

  it('keeps hint visible only for the release popup', () => {
    const hint = mountDialog().find('span.text-2xs')
    expect(hint.exists()).toBe(!showAll)
    if (!showAll) expect(hint.classes()).toContain('shrink-0')
  })
})
