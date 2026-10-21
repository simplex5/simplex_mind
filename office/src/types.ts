import type { RoomId } from './rooms'

export type AgentState =
  | 'idle'
  | 'walking-to-manager'
  | 'talking-to-manager'
  | 'walking-to-desk'
  | 'working'
  | 'coffee-break'
  | 'completed'
  | 'new-hire'
  | 'changing-room'

/**
 * What the page itself has a character doing — a break, an office event.
 * It picks the icon above the head and is never derived from status text.
 */
export type AgentActivity = 'coffee' | 'water' | 'pizza' | 'birthday'

export interface Position {
  x: number
  y: number
}

export interface Agent {
  id: string
  name: string
  type: 'subagent' | 'mcp'
  role: string
  state: AgentState
  position: Position
  targetPosition: Position
  deskPosition: Position
  room: RoomId              // which room the agent is currently in
  assignedRoom: RoomId      // where their desk is
  assignedSpotId?: string   // which spot they're assigned to
  task?: string
  /** The latest status the server reported (or the result while walking out). The page never invents one. */
  statusText?: string
  activity?: AgentActivity
  spriteFacing?: 'front-left' | 'front-right' | 'rear-left' | 'rear-right'
  color: string
  emoji: string
  hiredAt: number
  pathQueue?: { x: number; y: number }[]  // waypoints to walk through
}

/** One agent as the server lists it in a snapshot (and sends it in agent_spawned). */
export interface ServerAgent {
  id: string
  name?: string
  role?: string
  task?: string
  /** optional: the agent's latest status, so a reloaded page shows it at once */
  status?: string
  state?: string
  spawnedAt?: number
}

/**
 * A message from GET /events (Server-Sent Events, one JSON object per message).
 * `snapshot` arrives on every (re)connect and lists every agent the server
 * considers alive; the other three are live updates.
 */
export interface OfficeEvent {
  type: 'snapshot' | 'agent_spawned' | 'agent_working' | 'agent_completed'
  agent?: Partial<Agent>
  agentId?: string
  status?: string
  result?: string
  activeAgents?: ServerAgent[]
  timestamp?: number
}

import { BOSS_NAME, BOSS_COLOR, BOSS_EMOJI, getFallbackColor } from './config'

export interface AgentConfig { color: string; emoji: string; title: string }

export const AGENT_CONFIGS: Record<string, AgentConfig> = {
  // The boss — the person watching
  'boss':                  { color: BOSS_COLOR, emoji: BOSS_EMOJI, title: BOSS_NAME },
  // Subagents
  'debugger':              { color: '#e74c3c', emoji: '🔍', title: 'Debugger' },
  'code-reviewer':         { color: '#3498db', emoji: '📋', title: 'Reviewer' },
  'frontend-developer':    { color: '#2ecc71', emoji: '🎨', title: 'Frontend' },
  'fullstack-developer':   { color: '#9b59b6', emoji: '⚡', title: 'Fullstack' },
  'test-engineer':         { color: '#f39c12', emoji: '🧪', title: 'Tester' },
  'security-auditor':      { color: '#e67e22', emoji: '🛡️', title: 'Security' },
  'architect-reviewer':    { color: '#1abc9c', emoji: '🏗️', title: 'Architect' },
  'performance-engineer':  { color: '#e91e63', emoji: '🚀', title: 'PerfEng' },
  'devops-engineer':       { color: '#607d8b', emoji: '🔧', title: 'DevOps' },
  'database-architect':    { color: '#795548', emoji: '🗄️', title: 'DBA' },
  'typescript-pro':        { color: '#3178c6', emoji: '📘', title: 'TS Pro' },
  'ai-engineer':           { color: '#ff6f00', emoji: '🤖', title: 'AI Eng' },
  'prompt-engineer':       { color: '#ab47bc', emoji: '✍️', title: 'Prompts' },
  'general-purpose':       { color: '#78909c', emoji: '👤', title: 'General' },
  'Explore':               { color: '#4caf50', emoji: '🔭', title: 'Explorer' },
  'Plan':                  { color: '#ffca28', emoji: '🗺️', title: 'Planner' },
  'claude-code-guide':     { color: '#d4a27f', emoji: '📖', title: 'Code Guide' },
  'project-implementer':   { color: '#26c6da', emoji: '🛠️', title: 'Implementer' },
  'verifier':              { color: '#ffa726', emoji: '✅', title: 'Verifier' },
  'gameplay-implementer':  { color: '#26c6da', emoji: '🛠️', title: 'Implementer' },
  'playtest-verifier':     { color: '#ffa726', emoji: '🎮', title: 'Verifier' },
  'game-designer':         { color: '#ec407a', emoji: '🎲', title: 'Designer' },
  'researcher':            { color: '#7e57c2', emoji: '🔬', title: 'Researcher' },
  'scribe':                { color: '#9ccc65', emoji: '🪶', title: 'Scribe' },
  'assistant':             { color: '#cc785c', emoji: '🤖', title: 'Claude' },
  'default':               { color: '#95a5a6', emoji: '👤', title: 'Worker' },
}

/**
 * Colour, emoji and title for a role. A role with no entry above gets a colour
 * picked deterministically from its name and uses the role string as its title.
 */
export function getAgentConfig(role: string): AgentConfig {
  // Own-property check: a role named e.g. "constructor" must not hit Object.prototype
  if (Object.prototype.hasOwnProperty.call(AGENT_CONFIGS, role)) return AGENT_CONFIGS[role]
  return { color: getFallbackColor(role), emoji: '👤', title: role }
}
