import { installQuasarPlugin } from '@quasar/quasar-app-extension-testing-unit-vitest'
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import PackageTypeUpsertDialog from '../PackageTypeUpsertDialog.vue'

installQuasarPlugin()

const mountDialog = (amount: number | null) =>
  mount(PackageTypeUpsertDialog, {
    props: {
      show: true,
      modelValue: { name: 'BARREL', description: null, amount: amount as number, unit: '' },
    },
    global: {
      stubs: {
        QDialog: { template: '<div><slot /></div>' },
        QCard: { template: '<div><slot /></div>' },
        QForm: { template: '<form @submit.prevent="$emit(\'submit\')"><slot /></form>' },
        QInput: { props: ['label'], template: '<input :data-label="label" />' },
        QToggle: {
          props: ['modelValue'],
          template:
            '<input type="checkbox" class="toggle" :checked="modelValue" @change="$emit(\'update:modelValue\', $event.target.checked)" />',
        },
        QBtn: { template: '<button><slot /></button>' },
        UnitOfMeasureSelect: { template: '<div />' },
      },
    },
  })

describe('PackageTypeUpsertDialog', () => {
  it('normalizes optional fields on submit', async () => {
    const wrapper = mount(PackageTypeUpsertDialog, {
      props: {
        show: true,
        modelValue: {
          name: 'BOX-10',
          description: '   ',
          amount: 10,
          unit: '',
        },
      },
      global: {
        stubs: {
          QDialog: {
            template: '<div><slot /></div>',
          },
          QCard: {
            template: '<div><slot /></div>',
          },
          QForm: {
            template: '<form @submit.prevent="$emit(\'submit\')"><slot /></form>',
          },
          QInput: {
            template: '<input />',
          },
          QBtn: {
            template: '<button><slot /></button>',
          },
          UnitOfMeasureSelect: {
            template: '<div />',
          },
        },
      },
    })

    await wrapper.find('form').trigger('submit')

    expect(wrapper.emitted('submit')?.at(-1)).toEqual([
      {
        name: 'BOX-10',
        description: null,
        amount: 10,
        unit: null,
      },
    ])
  })

  it('shows the amount input and toggle off by default', () => {
    const wrapper = mountDialog(10)

    expect(wrapper.find('input[data-label="Množství v měrné jednotce"]').exists()).toBe(true)
    expect((wrapper.find('input.toggle').element as HTMLInputElement).checked).toBe(false)
  })

  it('starts toggled on and hides the input when editing a type with amount 0', () => {
    const wrapper = mountDialog(0)

    expect(wrapper.find('input[data-label="Množství v měrné jednotce"]').exists()).toBe(false)
    expect((wrapper.find('input.toggle').element as HTMLInputElement).checked).toBe(true)
  })

  it('submits amount 0 when the toggle is turned on', async () => {
    const wrapper = mountDialog(10)

    await wrapper.find('input.toggle').setValue(true)
    await wrapper.find('form').trigger('submit')

    expect(wrapper.find('input[data-label="Množství v měrné jednotce"]').exists()).toBe(false)
    expect(wrapper.emitted('submit')?.at(-1)?.[0]).toMatchObject({ amount: 0 })
  })

  it('clears amount and shows the input again when the toggle is turned off', async () => {
    const wrapper = mountDialog(0)

    await wrapper.find('input.toggle').setValue(false)

    expect(wrapper.find('input[data-label="Množství v měrné jednotce"]').exists()).toBe(true)
    expect(wrapper.emitted('update:modelValue')?.at(-1)?.[0]).toMatchObject({ amount: null })
  })
})
