// Random office events — silent ambience only.
//
// Every so often the characters get up and move: to the door, to a desk, to the
// printer. Nothing is posted to the activity log and nothing is claimed about
// anyone's work; the log carries only what the real agents report.

import type { AgentActivity } from './types'

export interface RandomOfficeEvent {
  id: string
  duration: number // ms the characters stay away before walking back
  type: 'all-move' | 'single-agent' | 'visual-only'
  /** icon above the heads on the way there (set by the page, not read from any text) */
  activity?: AgentActivity
}

export const RANDOM_EVENTS: RandomOfficeEvent[] = [
  { id: 'fire-drill',    duration: 6000, type: 'all-move' },
  { id: 'pizza',         duration: 5000, type: 'all-move', activity: 'pizza' },
  { id: 'standup',       duration: 7000, type: 'all-move' },
  { id: 'birthday',      duration: 4000, type: 'all-move', activity: 'birthday' },
  { id: 'printer-jam',   duration: 4000, type: 'single-agent' },
  { id: 'power-flicker', duration: 3000, type: 'visual-only' },
]

export function pickEvent(): RandomOfficeEvent {
  return RANDOM_EVENTS[Math.floor(Math.random() * RANDOM_EVENTS.length)]
}
