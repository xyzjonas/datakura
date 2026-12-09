<template>
  <div class="flex flex-row w-full items-start py-3">
    <template v-for="(s, i) in visibleSteps" :key="s.step">
      <div class="flex flex-col items-center flex-1 min-w-0">
        <div class="flex items-center w-full">
          <div
            class="flex-1 h-0.5 transition-colors"
            :class="i === 0 ? 'invisible' : lineClass(s.step)"
          />
          <div
            class="w-8 h-8 rounded-full flex items-center justify-center shrink-0 transition-colors"
            :class="circleClass(s.step)"
            :data-test="`timeline-circle-${s.step}`"
          >
            <q-icon :name="iconName(s)" size="xs" />
          </div>
          <div
            class="flex-1 h-0.5 transition-colors"
            :class="
              i === visibleSteps.length - 1 ? 'invisible' : lineClass(visibleSteps[i + 1]!.step)
            "
          />
        </div>
        <div class="flex flex-col items-center text-center mt-2 px-1 gap-0.5">
          <span class="text-xs font-600 leading-tight" :class="textClass(s.step)">{{
            s.title
          }}</span>
          <span class="text-2xs text-muted leading-tight italic">{{ s.caption }}</span>
        </div>
      </div>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { useQuasar } from 'quasar'

export interface TimelineStep {
  step: number
  title: string
  caption: string
  icon: string
}

const props = defineProps<{
  /** Ordered list of steps; the last one is the final step. */
  steps: TimelineStep[]
  /** Current step number (matches `TimelineStep.step`). */
  step: number
  cancelled?: boolean
}>()

const $q = useQuasar()

const lastStep = computed(() => props.steps[props.steps.length - 1]?.step)

const isReached = (stepNum: number) => props.step >= stepNum
const isDone = (stepNum: number) =>
  !props.cancelled && (props.step > stepNum || (stepNum === lastStep.value && isReached(stepNum)))
const isCurrentOrFailed = (stepNum: number) => props.cancelled && isReached(stepNum)

const visibleSteps = computed(() => {
  const currentIndex = props.steps.findIndex((s) => s.step === props.step)
  return props.steps.filter((s, i) => {
    if (props.cancelled || currentIndex < 0 || $q.screen.gt.md) return true
    const maxDistance = $q.screen.gt.sm ? 2 : 1
    return Math.abs(currentIndex - i) <= maxDistance
  })
})

const iconName = (s: TimelineStep) => {
  if (isCurrentOrFailed(s.step)) return 'sym_o_block'
  return isDone(s.step) ? 'sym_o_check' : s.icon
}

const lineClass = (stepNum: number) => {
  if (props.cancelled) return 'bg-negative'
  return isReached(stepNum) ? 'bg-positive' : 'bg-gray-3'
}

const circleClass = (stepNum: number) => {
  if (isCurrentOrFailed(stepNum)) return 'bg-negative text-white'
  if (isDone(stepNum)) return 'bg-positive text-white'
  if (props.step === stepNum) return 'bg-accent text-white'
  return 'bg-gray-3 text-gray-6'
}

const textClass = (stepNum: number) => {
  if (isCurrentOrFailed(stepNum)) return 'text-negative'
  if (isDone(stepNum)) return 'text-positive'
  if (props.step === stepNum) return 'text-accent'
  return 'text-gray-5'
}
</script>
