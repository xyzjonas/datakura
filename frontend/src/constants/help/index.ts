import { inboundFlow } from './inbound'
import { manufacturingFlow } from './manufacturing'
import { outboundFlow } from './outbound'
import type { HelpFlow } from './types'

export const HELP_FLOWS: HelpFlow[] = [inboundFlow, outboundFlow, manufacturingFlow]

export type { HelpFlow, HelpSetting, HelpStep } from './types'
