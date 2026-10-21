/**
 * config.ts — shared configuration constants
 *
 * Plain defaults only: there is no optional config file. The boss is the
 * person watching the office, so it is simply called "You".
 */

// The boss — always in the office
export const BOSS_CHAR = 'employee-3'
export const BOSS_ROLE = 'boss'
export const BOSS_NAME = 'You'
export const BOSS_COLOR = '#ff4444'
export const BOSS_EMOJI = '👑'

// Map agent roles to character sprite base names (in /sprites/characters/)
export const ROLE_TO_CHAR: Record<string, string> = {
  'boss':                  BOSS_CHAR,
  'assistant':             'Claude-1',
  'debugger':              'dev-1',
  'code-reviewer':         'employee-1',
  'frontend-developer':    'Frontend-dev-1',
  'fullstack-developer':   'dev-2',
  'test-engineer':         'employee-2',
  'security-auditor':      'security-audit-1',
  'devops-engineer':       'employee-3',
  'architect-reviewer':    'employee-1',
  'performance-engineer':  'employee-2',
  'database-architect':    'employee-3',
  'typescript-pro':        'employee-1',
  'ai-engineer':           'dev-2',
  'prompt-engineer':       'dev-2',
  'general-purpose':       'employee-3',
  'Explore':               'explore-1',
  'Plan':                  'employee-1',
  'claude-code-guide':     'Claude-1',
  'project-implementer':   'dev-1',
  'verifier':              'employee-2',
  'gameplay-implementer':  'dev-1',
  'playtest-verifier':     'employee-2',
  'game-designer':         'dev-2',
  'researcher':            'security-audit-1',
  'scribe':                'Frontend-dev-1',
}

// ---------------------------------------------------------------------------
// Unknown roles — a look chosen deterministically from the role string, so
// two different agent types look different and one type always looks the same.
// ---------------------------------------------------------------------------

// Every generic sprite set except Claude-1 (reserved for Claude itself)
export const FALLBACK_CHARS = [
  'dev-1', 'dev-2', 'employee-1', 'employee-2', 'employee-3',
  'Frontend-dev-1', 'explore-1', 'security-audit-1',
]

export const FALLBACK_COLORS = [
  '#e74c3c', '#3498db', '#2ecc71', '#9b59b6', '#f39c12', '#1abc9c',
  '#e91e63', '#00bcd4', '#8bc34a', '#ff7043', '#7986cb', '#ffca28',
]

/** Small stable string hash (same shape upstream used for per-agent picks). */
export function hashString(s: string): number {
  let h = 0
  for (let i = 0; i < s.length; i++) h = ((h << 5) - h + s.charCodeAt(i)) | 0
  return Math.abs(h)
}

/** Sprite set for a role: the table above, else a hash pick over the generic sets. */
export function getCharBase(role: string): string {
  // Own-property check: a role named e.g. "constructor" must not hit Object.prototype
  if (Object.prototype.hasOwnProperty.call(ROLE_TO_CHAR, role)) return ROLE_TO_CHAR[role]
  return FALLBACK_CHARS[hashString(role) % FALLBACK_CHARS.length]
}

/** Colour for a role with no entry in AGENT_CONFIGS — salted so it varies independently of the sprite. */
export function getFallbackColor(role: string): string {
  return FALLBACK_COLORS[hashString(`${role}#color`) % FALLBACK_COLORS.length]
}

/** Path of a character sprite. Directions: front-left, front-right, rear-left, rear-right. */
export function getSpritePath(role: string, direction: string): string {
  return `/sprites/characters/${getCharBase(role)}-${direction}.png`
}
