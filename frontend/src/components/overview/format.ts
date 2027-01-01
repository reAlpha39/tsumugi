import type { UsageRow } from '../../types'
import { stageOf } from '../run/stages'

const NOT_REPORTED = 'not reported'
const dollars = (cost: number): string => `$${cost.toFixed(2)}`

/** A cost under half a cent would read "$0.00": Overview's right column leaves it out. */
export const readsAsZero = (cost: number | null): boolean => cost !== null && cost < 0.005

/** A total; when some spend was not reported it is only a lower bound, so it says "reported". */
export function costText(cost: number | null, complete: boolean): string {
  if (cost === null) return NOT_REPORTED
  return complete ? dollars(cost) : `${dollars(cost)} reported`
}

/** One row's cost: its amount, else the reason there is none (an agy row is a subscription, never $0). */
export function rowCost(row: UsageRow): string {
  if (row.cost !== null) return dollars(row.cost)
  return row.cost_label === 'subscription' ? 'subscription' : NOT_REPORTED
}

export const stagesText = (stages: string[]): string => stages.map((s) => stageOf(s).label).join(', ')

/** "1 line", "2 lines". */
export const plural = (n: number, one: string, many: string): string => `${n} ${n === 1 ? one : many}`
