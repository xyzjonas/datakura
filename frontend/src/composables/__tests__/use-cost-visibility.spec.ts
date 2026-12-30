import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

const mocks = vi.hoisted(() => ({ group: { value: undefined as string | undefined } }))

vi.mock('../use-auth', async () => {
  const { computed } = await import('vue')
  const group = ref<string | undefined>()
  mocks.group = group
  return { isAdmin: computed(() => ['admin', 'superuser'].includes(group.value ?? '')) }
})

import { useCostVisibility } from '../use-cost-visibility'

describe('useCostVisibility', () => {
  it.each([
    ['superuser', true],
    ['admin', true],
    ['warehouse', false],
    [undefined, false],
  ])('group %s -> canSeeCosts %s', (group, expected) => {
    mocks.group.value = group
    expect(useCostVisibility().canSeeCosts.value).toBe(expected)
  })
})
