import React, { useState, useEffect, useCallback, useRef, lazy, Suspense } from 'react'
import './styles/office.css'
import './styles/rooms.css'
import SlackChat, { ChatMessage } from './components/SlackChat'
import Character, { CharacterLabel } from './components/Character'
import FurnitureRenderer from './components/FurnitureRenderer'
import { Agent, OfficeEvent, ServerAgent, getAgentConfig } from './types'
import { getCurrentPhase, getPhaseLabel, type DayPhase } from './daylight'
import { ROOMS, type AgentSpot } from './rooms'
import { useAgentSocket } from './hooks/useAgentSocket'
import * as sfx from './sounds'
import {
  assignSpot,
  createAgent,
  stepToward,
  findWaypointPath,
  WALK_SPEED,
  BREAK_MIN_DESK_TIME,
  BREAK_CHANCE_PER_SEC,
  BREAK_DURATION,
} from './agentManager'
import { BOSS_ROLE, BOSS_NAME } from './config'
import { pickEvent } from './events'
import { getInteraction } from './interactions'

// ---------------------------------------------------------------------------
// Placement helper — loaded via ?helper query param
// ---------------------------------------------------------------------------
const PlacementHelper = lazy(() => import('./components/PlacementHelper'))
const params = new URLSearchParams(window.location.search)
const isHelperMode = params.has('helper')
const isSimMode = params.has('sim') || params.has('video')
const isVideoMode = params.has('video')

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function timeNow(): string {
  return new Date().toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })
}

let nextMsgId = 1
function makeMsgId() { return nextMsgId++ }

// Room spots for main office
const MAIN_ROOM = ROOMS['main-office']
const ENTRY = MAIN_ROOM.entryPoint           // door position (%)
const COFFEE_SPOT = MAIN_ROOM.agentSpots.find(s => s.type === 'coffee') ?? null
const WATER_SPOTS  = MAIN_ROOM.agentSpots.filter(s => s.type === 'water')

// Agent that is walking toward door to leave has this as targetPosition
const DOOR_TARGET = { x: ENTRY.x, y: ENTRY.y }

const FILING_SPOT = MAIN_ROOM.agentSpots.find(s => s.type === 'filing') ?? null

// Waypoints for the main office
const MAIN_WAYPOINTS = MAIN_ROOM.waypoints ?? []

/**
 * Compute a pathQueue from one position to another using the main-office
 * waypoint graph.  Returns an array of intermediate {x,y} steps — the agent
 * should walk through each in order, then continue straight to targetPosition.
 */
function computePath(
  from: { x: number; y: number },
  to: { x: number; y: number },
): { x: number; y: number }[] {
  if (MAIN_WAYPOINTS.length === 0) return []
  return findWaypointPath(from.x, from.y, to.x, to.y, MAIN_WAYPOINTS)
}

// Roles that go to the filing cabinet instead of their desk (browsing codebase)
const FILING_ROLES = new Set(['Explore', 'general-purpose'])

/**
 * A free spot for a new agent of this role, or null when the office is full.
 * A leaving agent keeps its spot until it is through the door.
 */
function findSpotFor(agents: Agent[], role: string): AgentSpot | null {
  if (
    FILING_ROLES.has(role) &&
    FILING_SPOT !== null &&
    !agents.some(a => a.assignedSpotId === FILING_SPOT.id)
  ) {
    return FILING_SPOT
  }
  return assignSpot(agents, SEATING_ORDER)
}

// Desks are handed out in this order, not in room order: first the four spots
// behind a desk (their labels sit above the head, on free wall, and collide with
// nothing), then the two front spots with open floor below them, last the two
// whose label has to share space with a neighbour.
const SEATING_PREFERENCE = ['spot-3', 'spot-6', 'spot-9', 'spot-10', 'spot-7', 'spot-8', 'spot-5', 'spot-4']
const SEATING_ORDER: AgentSpot[] = [...MAIN_ROOM.agentSpots].sort((a, b) => {
  const rank = (s: AgentSpot) => { const i = SEATING_PREFERENCE.indexOf(s.id); return i < 0 ? SEATING_PREFERENCE.length : i }
  return rank(a) - rank(b)
})

// The office is drawn as a fixed 1056x682 window; it is scaled as a whole to fit
// the browser, so the small labels grow with the window instead of staying 7px.
const APP_WIDTH = 1056
const APP_HEIGHT = 682
function fitScale(): number {
  const s = Math.min(window.innerWidth / APP_WIDTH, window.innerHeight / APP_HEIGHT)
  return Math.max(0.5, Math.min(s, 3))
}

// The boss — always in the office, permanent desk (spot-1)
const BOSS_ID = `boss-${BOSS_NAME.toLowerCase()}`
const BOSS_SPOT = MAIN_ROOM.agentSpots.find(s => s.id === 'spot-1') ?? MAIN_ROOM.agentSpots.find(s => s.type === 'desk') ?? null

function createBoss(): Agent {
  const cfg = getAgentConfig(BOSS_ROLE)
  const spot = BOSS_SPOT ?? { id: 'spot-temp', type: 'desk' as const, x: 28.9, y: 66 }
  const entry = MAIN_ROOM.entryPoint
  const target = { x: spot.x, y: spot.y }
  return {
    id: BOSS_ID,
    name: cfg.title,
    type: 'subagent',
    role: BOSS_ROLE,
    state: 'new-hire',
    position: { x: entry.x, y: entry.y },
    targetPosition: target,
    deskPosition: target,
    room: 'main-office',
    assignedRoom: 'main-office',
    assignedSpotId: spot.id,
    spriteFacing: spot.spriteFacing,
    color: cfg.color,
    emoji: cfg.emoji,
    hiredAt: Date.now(),
    pathQueue: computePath(entry, target),
  }
}

// Lead assistant — always in the office at spot-2
const ASSISTANT_ID = 'assistant-lead'
const ASSISTANT_ROLE = 'assistant'
const ASSISTANT_SPOT = MAIN_ROOM.agentSpots.find(s => s.id === 'spot-2') ?? null

function createAssistant(): Agent {
  const cfg = getAgentConfig(ASSISTANT_ROLE)
  const spot = ASSISTANT_SPOT ?? { id: 'spot-2', type: 'desk' as const, x: 37.9, y: 68.2, spriteFacing: 'rear-right' as const }
  const entry = MAIN_ROOM.entryPoint
  const target = { x: spot.x, y: spot.y }
  return {
    id: ASSISTANT_ID,
    name: cfg.title,
    type: 'subagent',
    role: ASSISTANT_ROLE,
    state: 'new-hire',
    position: { x: entry.x, y: entry.y },
    targetPosition: target,
    deskPosition: target,
    room: 'main-office',
    assignedRoom: 'main-office',
    assignedSpotId: spot.id,
    spriteFacing: spot.spriteFacing,
    color: cfg.color,
    emoji: cfg.emoji,
    hiredAt: Date.now() + 500, // arrives just after the boss
    pathQueue: computePath(entry, target),
  }
}

// How close (in %-units) an agent must be to their target before we consider
// them "arrived"
const ARRIVAL_THRESHOLD = 0.3

// ---------------------------------------------------------------------------
// Per-agent runtime metadata (not stored in Agent itself to avoid re-renders)
// ---------------------------------------------------------------------------
// Minimum time (ms) an agent stays visible after spawning before they can leave
const MIN_VISIBLE_TIME = 30_000

interface AgentMeta {
  /** Timestamp when agent spawned */
  spawnedAt: number
  /** Timestamp when agent arrived at their desk */
  arrivedAtDeskAt: number | null
  /** Timestamp when agent entered idle state */
  idleSince: number | null
  /** Is agent currently on a break (coffee/water) */
  onBreak: boolean
  /** When the break started */
  breakStartedAt: number | null
}

// ---------------------------------------------------------------------------
// Side-effect descriptor — computed during state updates, flushed after
// ---------------------------------------------------------------------------
type SfxEffect = 'doorOpen' | 'typing' | 'celebration' | 'coffee' | 'alarm' | 'error' | 'powerDown' | 'notification'

/** An agent the server announced while every desk was taken. */
interface WaitingAgent {
  id: string
  name: string
  role: string
  task?: string
  /** latest real status, when the server already knows one (snapshot) */
  status?: string
}

/** Result text for an agent that a snapshot no longer lists (it ended while we were not listening). */
const SIGNED_OFF_TEXT = 'signed off'

// Neutral wording when the server sends no text. The chat is a log of what the
// agents really did, so a made-up "PR opened" or "deployed" must not appear in it.
const NO_TASK_TEXT = 'clocked in'
const NO_RESULT_TEXT = 'done'

/** The string, or undefined when it is missing or blank. */
function textOrUndefined(v: unknown): string | undefined {
  return typeof v === 'string' && v.trim() !== '' ? v : undefined
}

/** A server event, or a completion the page re-sends to itself after MIN_VISIBLE_TIME. */
type HandledEvent = OfficeEvent & { quiet?: boolean }

interface PendingEffect {
  /** agentId: whose head shows the typing bubble before the line appears */
  msg?: { sender: string; role: string; color: string; text: string; isSystem?: boolean; agentId?: string }
  sfx?: SfxEffect
  furnitureState?: { id: string; state: string }
}

// ---------------------------------------------------------------------------
// App component
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Cinematic simulation data — realistic agent activity for screen recording
// ---------------------------------------------------------------------------
const SIM_SCENARIOS = [
  {
    role: 'security-auditor',
    task: 'Auditing auth middleware for session token vulnerabilities',
    slackMessages: [
      '🔍 scanning auth middleware...',
      '⚠️ found session tokens stored in localStorage — flagging',
      '🔐 checking CORS configuration on API endpoints',
      '📋 reviewing JWT expiry and refresh flow',
      '✅ auth audit complete — 2 issues found, PRs drafted',
    ],
  },
  {
    role: 'frontend-developer',
    task: 'Building responsive dashboard with real-time charts',
    slackMessages: [
      '🎨 scaffolding dashboard layout with grid system',
      '📊 integrating chart library — testing with live data',
      '💅 adding dark mode support to all components',
      '🧪 writing component tests for chart rendering',
      '🚀 dashboard ready for review',
    ],
  },
  {
    role: 'code-reviewer',
    task: 'Reviewing PR #487 — payment processing refactor',
    slackMessages: [
      '👀 opening PR #487 — 23 files changed',
      '🔍 checking error handling in payment flow',
      '💡 suggesting async/await instead of .then chains',
      '⚡ found a potential race condition in webhook handler',
      '✅ review complete — approved with 3 suggestions',
    ],
  },
]

// Extra random slack chatter between agents
const SIM_CHATTER = [
  { sender: 'Debugger', role: 'debugger', msg: 'found a null pointer in the auth handler, patching now' },
  { sender: 'Frontend', role: 'frontend-developer', msg: 'the new dark mode toggle is looking clean' },
  { sender: 'Security', role: 'security-auditor', msg: 'heads up — that API key should be in env vars, not hardcoded' },
  { sender: 'Reviewer', role: 'code-reviewer', msg: 'lgtm on the PR, just one nit on the error handling' },
  { sender: 'DBA', role: 'database-architect', msg: 'added an index on user_id, queries are 10x faster now' },
  { sender: 'DevOps', role: 'devops-engineer', msg: 'staging deploy is green, promoting to prod' },
  { sender: 'Assistant', role: 'assistant', msg: 'the printer jammed again. third time today.' },
  { sender: 'Tester', role: 'test-engineer', msg: 'coverage is at 94%, just need the edge cases' },
  { sender: 'PerfEng', role: 'performance-engineer', msg: 'shaved 200ms off the initial load, LCP is under 2s' },
  { sender: 'Frontend', role: 'frontend-developer', msg: 'responsive layout done, looks great on mobile' },
  { sender: 'Assistant', role: 'assistant', msg: 'someone get the coffee machine, its making that sound again' },
  { sender: 'Architect', role: 'architect-reviewer', msg: 'the new module boundary looks solid, good separation' },
  { sender: 'AI Eng', role: 'ai-engineer', msg: 'embeddings are indexed, RAG pipeline is live' },
  { sender: 'TS Pro', role: 'typescript-pro', msg: 'fixed the generic inference, no more any casts' },
  { sender: BOSS_NAME, role: 'boss', msg: 'anyone want a coffee?' },
  { sender: BOSS_NAME, role: 'boss', msg: 'ship it, we\'ll fix it in prod' },
  { sender: BOSS_NAME, role: 'boss', msg: 'how are we looking on the dashboard?' },
]

const App: React.FC = () => {
  // All hooks must be at the top — before any conditional returns.
  //
  // The agent list has ONE source of truth: agentsRef. Every change goes through
  // updateAgents(), which applies it synchronously and then hands the result to
  // React to draw. (Upstream mixed functional setState from the event handlers
  // with absolute setState from the animation loop, so an event that landed
  // between a render and the next frame was overwritten by the frame's stale copy
  // — a spawn or a completion could vanish.)
  const [initialAgents] = useState<Agent[]>(() => [createBoss(), createAssistant()])
  const agentsRef = useRef<Agent[]>(initialAgents)
  const [agents, setAgentsState] = useState<Agent[]>(initialAgents)
  const updateAgents = useCallback((fn: (prev: Agent[]) => Agent[]) => {
    const prev = agentsRef.current
    const next = fn(prev)
    if (next !== prev) {
      agentsRef.current = next
      setAgentsState(next)
    }
  }, [])

  // Agents announced while every desk was taken, oldest first. They are seated
  // as soon as a leaving agent is through the door.
  const waitingRef = useRef<WaitingAgent[]>([])
  const [waitingCount, setWaitingCount] = useState(0)
  const setWaiting = useCallback((next: WaitingAgent[]) => {
    waitingRef.current = next
    setWaitingCount(next.length)
  }, [])

  // Completions held back until the agent has been visible for MIN_VISIBLE_TIME
  const pendingExitRef = useRef<Map<string, ReturnType<typeof setTimeout>>>(new Map())
  const agentMetaRef = useRef<Map<string, AgentMeta>>(new Map([
    [BOSS_ID, { spawnedAt: Date.now(), arrivedAtDeskAt: Date.now(), idleSince: null, onBreak: false, breakStartedAt: null }],
    [ASSISTANT_ID, { spawnedAt: Date.now(), arrivedAtDeskAt: Date.now(), idleSince: null, onBreak: false, breakStartedAt: null }],
  ]))

  const [appScale, setAppScale] = useState(fitScale)
  useEffect(() => {
    const onResize = () => setAppScale(fitScale())
    window.addEventListener('resize', onResize)
    return () => window.removeEventListener('resize', onResize)
  }, [])

  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [chatTypingUser, setChatTypingUser] = useState<string | null>(null)
  const [muted, setMuted] = useState(false)
  const [dayPhase, setDayPhase] = useState<DayPhase>(getCurrentPhase())
  const [dayNightMode, setDayNightMode] = useState<'auto' | 'day' | 'night'>('auto')

  // Compressed day cycle: 10 min = 24 hours
  // nightOpacity: 0 = full day, 1 = full night
  const [nightOpacity, setNightOpacity] = useState(0)

  // Track interactive furniture state (coffee on/off, filing open/closed)
  const [furnitureStates, setFurnitureStates] = useState<Record<string, string>>({})

  // Visual flicker state for power-flicker event
  const [flickering, setFlickering] = useState(false)

  // Boss interaction cooldowns
  const interactionCooldowns = useRef<Map<string, number>>(new Map())

  // Boss interaction effect (shown above boss character)
  const [bossEffect, setBossEffect] = useState<string | null>(null)

  const handleFurnitureClick = useCallback((itemId: string) => {
    const interaction = getInteraction(itemId)
    if (!interaction) return

    // Check cooldown
    const now = Date.now()
    const lastUsed = interactionCooldowns.current.get(itemId) ?? 0
    if (now - lastUsed < interaction.cooldown) return
    interactionCooldowns.current.set(itemId, now)

    // Walk boss to the item
    const target = interaction.walkTo
    updateAgents(prev => prev.map(a => {
      if (a.id !== BOSS_ID) return a
      return {
        ...a,
        state: 'walking-to-desk' as const,
        targetPosition: target,
        pathQueue: computePath(a.position, target),
      }
    }))

    // Set up arrival watcher — when boss reaches target, trigger effects
    const checkArrival = setInterval(() => {
      const boss = agentsRef.current.find(a => a.id === BOSS_ID)
      if (!boss) { clearInterval(checkArrival); return }
      const dist = Math.sqrt((boss.position.x - target.x) ** 2 + (boss.position.y - target.y) ** 2)
      if (dist < 2) {
        clearInterval(checkArrival)

        // Play sound if specified
        if (interaction.sound === 'bell') sfx.playBell()
        else if (interaction.sound === 'notification') sfx.playNotification()
        else if (interaction.sound === 'coffee') sfx.playCoffee()

        // Show effect above boss
        setBossEffect(interaction.effect)
        setTimeout(() => setBossEffect(null), interaction.duration)

        // Furniture state change
        if (interaction.furnitureState) {
          const fs = interaction.furnitureState
          setFurnitureStates(prev => ({ ...prev, [fs.id]: fs.state }))
          if (fs.revertAfter) {
            setTimeout(() => {
              setFurnitureStates(prev => {
                const next = { ...prev }
                delete next[fs.id]
                return next
              })
            }, fs.revertAfter)
          }
        }

        // Walk boss back to desk after effect
        setTimeout(() => {
          updateAgents(prev => prev.map(a => {
            if (a.id !== BOSS_ID) return a
            return {
              ...a,
              state: 'walking-to-desk' as const,
              targetPosition: { ...a.deskPosition },
              pathQueue: computePath(a.position, a.deskPosition),
            }
          }))
        }, interaction.duration + 500)
      }
    }, 200)

    // Safety: clear after 15s if boss never arrives
    setTimeout(() => clearInterval(checkArrival), 15000)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Agents currently showing typing indicator (before a Slack message)
  const [typingAgents, setTypingAgents] = useState<Set<string>>(new Set())

  // Video mode: auto-type text into the Slack input
  const [autoTypeText, setAutoTypeText] = useState<string | undefined>(undefined)

  // ---------------------------------------------------------------------------
  // Slack chat helpers
  // ---------------------------------------------------------------------------

  const addMsg = useCallback((
    sender: string,
    role: string,
    color: string,
    text: string,
    isSystem = false,
  ) => {
    setMessages(prev => [...prev.slice(-50), {
      id: makeMsgId(),
      sender,
      senderSprite: role,
      senderColor: color,
      text,
      channel: 'office-general',
      timestamp: timeNow(),
      isSystem,
      reactions: undefined,
    }])
  }, [])

  // ---------------------------------------------------------------------------
  // Side-effects of an event (chat lines, sounds, furniture) — run right away.
  // Agent updates are synchronous now, so there is nothing to wait for.
  // ---------------------------------------------------------------------------

  const runEffects = useCallback((effects: PendingEffect[]) => {
    for (const fx of effects) {
      if (fx.msg && !fx.msg.isSystem) {
        // Show typing indicator 500ms before message appears
        const msg = fx.msg
        const agentId = msg.agentId ?? agentsRef.current.find(a => a.role === msg.role)?.id
        if (agentId) {
          setTypingAgents(prev => new Set(prev).add(agentId))
          setTimeout(() => {
            setTypingAgents(prev => {
              const next = new Set(prev)
              next.delete(agentId)
              return next
            })
            addMsg(msg.sender, msg.role, msg.color, msg.text, msg.isSystem)
          }, 500)
        } else {
          addMsg(msg.sender, msg.role, msg.color, msg.text, msg.isSystem)
        }
      } else if (fx.msg) {
        addMsg(fx.msg.sender, fx.msg.role, fx.msg.color, fx.msg.text, fx.msg.isSystem)
      }
      if (fx.sfx && !sfx.isMuted()) {
        switch (fx.sfx) {
          case 'doorOpen':    sfx.playDoorOpen(); break
          case 'typing':      sfx.playTyping(); break
          case 'celebration': sfx.playCelebration(); break
          case 'coffee':      sfx.playCoffee(); break
          case 'alarm':       sfx.playAlarm(); break
          case 'error':       sfx.playError(); break
          case 'powerDown':   sfx.playPowerDown(); break
          case 'notification': sfx.playNotification(); break
        }
      }
      if (fx.furnitureState) {
        const { id, state } = fx.furnitureState
        setFurnitureStates(prev => ({ ...prev, [id]: state }))
      }
    }
  }, [addMsg])

  /**
   * Put an agent at a spot: it appears at the door and walks to it.
   * Pure apart from registering the agent's runtime meta.
   */
  const seatAgent = useCallback((info: WaitingAgent, spot: AgentSpot): Agent => {
    const agentBase = createAgent({ id: info.id, name: info.name, role: info.role, task: info.task, status: info.status, spot })
    agentMetaRef.current.set(info.id, {
      spawnedAt: Date.now(),
      arrivedAtDeskAt: null,
      idleSince: null,
      onBreak: false,
      breakStartedAt: null,
    })
    return {
      ...agentBase,
      pathQueue: computePath(agentBase.position, agentBase.targetPosition),
    }
  }, [])

  // ---------------------------------------------------------------------------
  // Day/night cycle — compressed: 10 min = 24 hours
  // Timeline (600s total):
  //   0-60s:    dawn transition (night→day fade)
  //   60-300s:  daytime (full day)
  //   300-360s: dusk transition (day→night fade)
  //   360-600s: nighttime (full night)
  // ---------------------------------------------------------------------------

  useEffect(() => {
    const CYCLE_MS = 10 * 60 * 1000 // 10 minutes
    const startTime = Date.now()
    let lastPhase: DayPhase | null = null

    const tick = () => {
      const elapsed = (Date.now() - startTime) % CYCLE_MS
      const t = elapsed / 1000 // seconds into cycle

      let opacity: number
      let phase: DayPhase

      if (t < 60) {
        // Dawn: fade night→day (1→0)
        opacity = 1 - (t / 60)
        phase = 'dawn'
      } else if (t < 300) {
        // Daytime
        opacity = 0
        phase = t < 180 ? 'morning' : 'afternoon'
      } else if (t < 360) {
        // Dusk: fade day→night (0→1)
        opacity = (t - 300) / 60
        phase = 'dusk'
      } else {
        // Nighttime
        opacity = 1
        phase = 'night'
      }

      setNightOpacity(opacity)

      if (phase !== lastPhase) {
        lastPhase = phase
        setDayPhase(phase)
      }
    }

    tick() // initial
    const interval = setInterval(tick, 500) // update every 500ms for smooth fade
    return () => clearInterval(interval)
  }, [])

  // ---------------------------------------------------------------------------
  // Event handler — the four messages of GET /events (see hooks/useAgentSocket.ts)
  // ---------------------------------------------------------------------------

  const handleEvent = useCallback((event: HandledEvent) => {
    const effects: PendingEffect[] = []

    // ── Sender name for the log ─────────────────────────────────────────────
    // The server names an agent after its type, so two live agents of one type
    // would be indistinguishable: then (and only then) the name gets the last
    // three characters of the id. `arriving` = agents the same event brings in.
    const senderFor = (prev: Agent[], who: { id: string; name: string; role: string }, arriving: WaitingAgent[] = []): string => {
      const twin =
        prev.some(a => a.id !== who.id && a.role === who.role && a.state !== 'completed' && a.id !== BOSS_ID && a.id !== ASSISTANT_ID) ||
        waitingRef.current.some(w => w.id !== who.id && w.role === who.role) ||
        arriving.some(w => w.id !== who.id && w.role === who.role)
      return twin ? `${who.name} #${who.id.slice(-3)}` : who.name
    }

    // ── A new agent: seat it, or queue it when every desk is taken ──────────
    const admit = (prev: Agent[], info: WaitingAgent, arriving: WaitingAgent[] = []): Agent[] => {
      // Already on screen or already waiting? Skip.
      if (prev.some(a => a.id === info.id)) return prev
      if (waitingRef.current.some(w => w.id === info.id)) return prev

      const cfg = getAgentConfig(info.role)
      const sender = senderFor(prev, info, arriving)
      effects.push({
        msg: {
          sender, role: info.role, color: cfg.color, agentId: info.id,
          text: info.task ? `📋 ${info.task}` : NO_TASK_TEXT,
        },
      })

      const spot = findSpotFor(prev, info.role)
      if (!spot) {
        setWaiting([...waitingRef.current, info])
        effects.push({
          msg: { sender, role: info.role, color: cfg.color, agentId: info.id, text: 'waiting for a desk...' },
        })
        return prev
      }

      effects.push({ sfx: 'doorOpen' })
      return [...prev, seatAgent(info, spot)]
    }

    // ── An agent is done: walk it out, or drop it from the queue ────────────
    // `quiet` (snapshot reconcile): one plain line and no celebration sound.
    const beginExit = (prev: Agent[], id: string, result: string | undefined, quiet: boolean): Agent[] => {
      // Still waiting for a desk — it never appears at all
      const queued = waitingRef.current.find(w => w.id === id)
      if (queued) {
        setWaiting(waitingRef.current.filter(w => w.id !== id))
        if (!quiet) {
          const cfg = getAgentConfig(queued.role)
          effects.push({
            msg: { sender: senderFor(prev, queued), role: queued.role, color: cfg.color, agentId: id, text: `✅ ${result ?? NO_RESULT_TEXT}` },
          })
        }
        return prev
      }

      const target = prev.find(a => a.id === id)
      // Unknown id, a permanent character, or already on its way out
      if (!target || target.id === BOSS_ID || target.id === ASSISTANT_ID || target.state === 'completed') return prev

      // Delay departure if agent hasn't been visible long enough
      const completeMeta = agentMetaRef.current.get(id)
      if (completeMeta) {
        const elapsed = Date.now() - completeMeta.spawnedAt
        if (elapsed < MIN_VISIBLE_TIME) {
          if (!pendingExitRef.current.has(id)) {
            const timer = setTimeout(() => {
              pendingExitRef.current.delete(id)
              handleEvent({ type: 'agent_completed', agentId: id, result, quiet })
            }, MIN_VISIBLE_TIME - elapsed)
            pendingExitRef.current.set(id, timer)
          }
          return prev
        }
      }

      return prev.map(a => {
        if (a.id !== id) return a
        const cfg = getAgentConfig(a.role)
        const resultMsg = result ?? (quiet ? SIGNED_OFF_TEXT : NO_RESULT_TEXT)
        effects.push({
          msg: { sender: senderFor(prev, a), role: a.role, color: cfg.color, agentId: a.id, text: `✅ ${resultMsg}` },
          sfx: quiet ? undefined : 'celebration',
        })

        // Mark as completed and start walking to door
        const meta = agentMetaRef.current.get(a.id)
        if (meta) {
          meta.arrivedAtDeskAt = null
          meta.onBreak = false
        }
        // Close filing cabinet if this agent was using it
        if (a.assignedSpotId === 'spot-filing') {
          effects.push({ furnitureState: { id: 'filing-1', state: 'closed' } })
        }

        return {
          ...a,
          state: 'completed' as const,
          activity: undefined,
          targetPosition: { ...DOOR_TARGET },
          statusText: `✅ ${resultMsg}`,
          pathQueue: computePath(a.position, DOOR_TARGET),
        }
      })
    }

    const toInfo = (raw: ServerAgent | Partial<Agent>): WaitingAgent | null => {
      if (typeof raw.id !== 'string' || raw.id === '') return null
      const role = textOrUndefined(raw.role) ?? 'general-purpose'
      const name = textOrUndefined(raw.name) ?? role
      const status = 'status' in raw ? textOrUndefined(raw.status) : undefined
      return { id: raw.id, name, role, task: textOrUndefined(raw.task), status }
    }

    updateAgents(prev => {
      switch (event.type) {
        // ── Full list of live agents — sent on every (re)connect ─────────────
        case 'snapshot': {
          const listed = (Array.isArray(event.activeAgents) ? event.activeAgents : [])
            .slice()
            .sort((a, b) => (a?.spawnedAt ?? 0) - (b?.spawnedAt ?? 0))
            .map(a => (a ? toInfo(a) : null))
            .filter((a): a is WaitingAgent => a !== null)
          const alive = new Set(listed.map(a => a.id))

          let next = prev
          // On screen but no longer listed → walks out (boss and lead assistant are never touched)
          for (const a of prev) {
            if (a.id === BOSS_ID || a.id === ASSISTANT_ID) continue
            if (!alive.has(a.id)) next = beginExit(next, a.id, undefined, true)
          }
          // Waiting but no longer listed → dropped without ever appearing
          const stillWaiting = waitingRef.current.filter(w => alive.has(w.id))
          if (stillWaiting.length !== waitingRef.current.length) setWaiting(stillWaiting)
          // The snapshot carries each agent's latest status: bring the agents that
          // are already here up to date (silently — the log gets no line for it).
          // An empty status means "none known" and leaves what is shown alone.
          const latest = new Map<string, string>()
          for (const info of listed) if (info.status) latest.set(info.id, info.status)
          const stale = (a: { id: string; state?: string; statusText?: string }) =>
            a.state !== 'completed' && latest.has(a.id) && latest.get(a.id) !== a.statusText
          if (next.some(stale)) next = next.map(a => (stale(a) ? { ...a, statusText: latest.get(a.id) } : a))
          if (waitingRef.current.some(w => latest.has(w.id) && latest.get(w.id) !== w.status)) {
            setWaiting(waitingRef.current.map(w => (latest.has(w.id) ? { ...w, status: latest.get(w.id) } : w)))
          }
          // Listed but neither on screen nor waiting → walks in, oldest first
          for (const info of listed) next = admit(next, info, listed)
          return next
        }

        // ── New agent spawned ────────────────────────────────────────────────
        case 'agent_spawned': {
          const info = toInfo(event.agent ?? {})
          return info ? admit(prev, info) : prev
        }

        // ── Status update — text only, never the agent's state ──────────────
        // (An agent on a break or on its way out must not be forced back to
        // 'working': nothing would walk it home again.)
        case 'agent_working': {
          const id = event.agentId ?? event.agent?.id
          if (!id) return prev
          const statusMsg = textOrUndefined(event.status)
          if (!statusMsg) return prev
          const target = prev.find(a => a.id === id)
          // Unknown id (never seen, still waiting for a desk) or already leaving → ignored
          if (!target || target.state === 'completed') return prev

          const cfg = getAgentConfig(target.role)
          effects.push({
            msg: { sender: senderFor(prev, target), role: target.role, color: cfg.color, agentId: target.id, text: `⚡ ${statusMsg}` },
          })
          return prev.map(a => (a.id === id ? { ...a, statusText: statusMsg } : a))
        }

        // ── Agent completed task ─────────────────────────────────────────────
        case 'agent_completed': {
          const id = event.agentId ?? event.agent?.id
          if (!id) return prev
          return beginExit(prev, id, textOrUndefined(event.result), event.quiet === true)
        }

        default:
          return prev
      }
    })

    runEffects(effects)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ---------------------------------------------------------------------------
  // Event stream connection (none in ?sim / ?video mode, none in the ?helper tool)
  // ---------------------------------------------------------------------------

  const { connected } = useAgentSocket({ onEvent: handleEvent, disabled: isSimMode || isHelperMode })

  // ---------------------------------------------------------------------------
  // Simulation loop — spawns/completes fake agents (only in ?sim mode)
  // ---------------------------------------------------------------------------

  useEffect(() => {
    if (!isSimMode) return
    const timers: ReturnType<typeof setTimeout>[] = []
    const intervals: ReturnType<typeof setInterval>[] = []

    // Helper: post a message with an optional typing indicator beforehand.
    // showTyping=true will set a typing state for ~1.5s before the message appears.
    const postWithTyping = (
      sender: string,
      role: string,
      msg: string,
      delay: number,
      showTyping: boolean,
    ) => {
      if (showTyping) {
        timers.push(setTimeout(() => {
          setChatTypingUser(sender)
        }, delay))
        timers.push(setTimeout(() => {
          const cfg = getAgentConfig(role)
          setChatTypingUser(null)
          addMsg(sender, role, cfg.color, msg)
        }, delay + 1500))
      } else {
        timers.push(setTimeout(() => {
          const cfg = getAgentConfig(role)
          addMsg(sender, role, cfg.color, msg)
        }, delay))
      }
    }

    // Helper: add a random emoji reaction to the second-to-last chat message.
    const reactToLastMsg = (delay: number) => {
      timers.push(setTimeout(() => {
        setMessages(prev => {
          const target = prev[prev.length - 2]
          if (target && !target.reactions?.length) {
            const emoji = ['👍', '🔥', '😂', '🚀', '💯'][Math.floor(Math.random() * 5)]
            return prev.map(m => m.id === target.id ? { ...m, reactions: [emoji] } : m)
          }
          return prev
        })
      }, delay))
    }

    // Phase 1: Stagger-spawn 3 agents (1s, 3s, 5s) with proactive "starting:" messages
    SIM_SCENARIOS.forEach((sim, i) => {
      const cfg = getAgentConfig(sim.role)
      const spawnAt = 1000 + i * 2500
      timers.push(setTimeout(() => {
        handleEvent({
          type: 'agent_spawned',
          agent: {
            id: `sim-${sim.role}`,
            name: cfg.title,
            role: sim.role,
            task: sim.task,
          },
        })
        // Proactive "starting:" message a moment after spawn
        timers.push(setTimeout(() => {
          addMsg(cfg.title, sim.role, cfg.color, `starting: ${sim.task}`)
        }, 1200))
      }, spawnAt))
    })

    // Phase 2: Drip-feed task progress messages
    const msgIndexes = SIM_SCENARIOS.map(() => 0)
    timers.push(setTimeout(() => {
      const progressInterval = setInterval(() => {
        // Pick a random agent to send a progress update
        const idx = Math.floor(Math.random() * SIM_SCENARIOS.length)
        const sim = SIM_SCENARIOS[idx]
        const msgIdx = msgIndexes[idx]
        if (msgIdx < sim.slackMessages.length) {
          const cfg = getAgentConfig(sim.role)
          // Show typing indicator before every other progress message
          const useTyping = msgIdx % 2 === 0
          if (useTyping) {
            setChatTypingUser(cfg.title)
            timers.push(setTimeout(() => {
              setChatTypingUser(null)
              addMsg(cfg.title, sim.role, cfg.color, sim.slackMessages[msgIdx])
            }, 1500))
          } else {
            addMsg(cfg.title, sim.role, cfg.color, sim.slackMessages[msgIdx])
          }
          msgIndexes[idx]++

          // Add a reaction to the previous message after a short delay
          reactToLastMsg(3000)

          // Trigger ultra-think powerup on specific messages
          if (sim.slackMessages[msgIdx].includes('race condition') ||
              sim.slackMessages[msgIdx].includes('scanning') ||
              sim.slackMessages[msgIdx].includes('architecture')) {
            updateAgents(prev => prev.map(a =>
              a.role === sim.role
                ? { ...a, statusText: 'ultra-think: deep analysis...' }
                : a
            ))
            // Clear ultra-think after a few seconds
            timers.push(setTimeout(() => {
              updateAgents(prev => prev.map(a =>
                a.role === sim.role
                  ? { ...a, statusText: sim.slackMessages[msgIdx] }
                  : a
              ))
            }, 8000))
          }
        }
      }, 4000)
      intervals.push(progressInterval)
    }, 12000)) // start after agents have settled at desks

    // Phase 3: Random chatter between agents — typing indicator on every 3rd message
    timers.push(setTimeout(() => {
      let chatterIdx = 0
      const chatterInterval = setInterval(() => {
        const pool = SIM_CHATTER
        if (chatterIdx >= pool.length) {
          chatterIdx = 0 // loop
        }
        const chat = pool[chatterIdx]
        const showTyping = chatterIdx % 3 === 0
        postWithTyping(chat.sender, chat.role, chat.msg, 0, showTyping)

        // React to the previous message after some chatter
        if (chatterIdx % 4 === 2) {
          reactToLastMsg(4000)
        }

        chatterIdx++
      }, 7000)
      intervals.push(chatterInterval)
    }, 18000))

    // Phase 4: Spawn an Explore agent partway through (codebase search)
    timers.push(setTimeout(() => {
      const exploreCfg = getAgentConfig('Explore')
      handleEvent({
        type: 'agent_spawned',
        agent: {
          id: 'sim-explore',
          name: exploreCfg.title,
          role: 'Explore',
          task: 'Searching codebase for API endpoint patterns',
        },
      })
      timers.push(setTimeout(() => {
        addMsg(exploreCfg.title, 'Explore', exploreCfg.color, 'starting: Searching codebase for API endpoint patterns')
      }, 1200))
      // Explorer completes and leaves after 20s
      timers.push(setTimeout(() => {
        handleEvent({
          type: 'agent_completed',
          agentId: 'sim-explore',
          result: 'Found 12 API endpoints across 4 route files',
        })
        timers.push(setTimeout(() => {
          addMsg(exploreCfg.title, 'Explore', exploreCfg.color, 'done: Found 12 API endpoints across 4 route files')
        }, 800))
      }, 20000))
    }, 25000))

    // Phase 5: One agent completes task, walks to door, leaves — then a new one spawns
    timers.push(setTimeout(() => {
      handleEvent({
        type: 'agent_completed',
        agentId: 'sim-code-reviewer',
        result: 'PR #487 approved — ready to merge',
      })
      timers.push(setTimeout(() => {
        const reviewCfg = getAgentConfig('code-reviewer')
        addMsg(reviewCfg.title, 'code-reviewer', reviewCfg.color, 'done: PR #487 approved — ready to merge')
      }, 800))
      // Replacement agent arrives
      timers.push(setTimeout(() => {
        const cfg = getAgentConfig('debugger')
        handleEvent({
          type: 'agent_spawned',
          agent: {
            id: 'sim-debugger',
            name: cfg.title,
            role: 'debugger',
            task: 'Investigating null pointer in payment webhook handler',
          },
        })
        timers.push(setTimeout(() => {
          addMsg(cfg.title, 'debugger', cfg.color, 'starting: Investigating null pointer in payment webhook handler')
        }, 1200))
      }, 8000))
    }, 50000))

    return () => {
      timers.forEach(t => clearTimeout(t))
      intervals.forEach(i => clearInterval(i))
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ---------------------------------------------------------------------------
  // Video mode — scripted demo for TikTok recording (?video)
  // ---------------------------------------------------------------------------

  useEffect(() => {
    if (!isVideoMode) return
    const timers: ReturnType<typeof setTimeout>[] = []
    const bossCfg = getAgentConfig(BOSS_ROLE)

    // 0-3s: Office is just the boss, settling in
    timers.push(setTimeout(() => {
      addMsg(bossCfg.title, BOSS_ROLE, bossCfg.color, '👑 clocked in, lets get to work')
    }, 2000))

    // 4s: The boss types a question in Slack
    timers.push(setTimeout(() => {
      setAutoTypeText('/ultra-think audit our authentication system for security vulnerabilities')
    }, 4000))

    // 8s: 3 agents spawn with ultra-think tasks (energy drinks!)
    timers.push(setTimeout(() => {
      const spawns = [
        { id: 'vid-security', role: 'security-auditor', name: 'Security', task: 'ultra-think: deep analysis of auth middleware vulnerabilities' },
        { id: 'vid-reviewer', role: 'code-reviewer', name: 'Reviewer', task: 'ultra-think: reviewing authentication token handling' },
        { id: 'vid-frontend', role: 'frontend-developer', name: 'Frontend', task: 'ultra-think: auditing client-side auth state management' },
      ]
      spawns.forEach((s, i) => {
        timers.push(setTimeout(() => {
          handleEvent({ type: 'agent_spawned', agent: s })
        }, i * 2000))
      })
    }, 8000))

    // 16s: Realistic tool output messages in Slack.
    const toolMessages = [
      { t: 16000, sender: 'Security', role: 'security-auditor', text: '⚡ reading src/auth/middleware.ts' },
      { t: 18000, sender: 'Reviewer', role: 'code-reviewer', text: '⚡ running: grep -r "jwt" src/' },
      { t: 20000, sender: 'Security', role: 'security-auditor', text: '⚠️ session tokens stored in localStorage — XSS risk' },
      { t: 22000, sender: 'Frontend', role: 'frontend-developer', text: '⚡ reading src/hooks/useAuth.ts' },
      { t: 24000, sender: 'Reviewer', role: 'code-reviewer', text: '🔍 checking CORS config on /api/auth endpoints' },
      { t: 26000, sender: 'Security', role: 'security-auditor', text: '🚨 JWT refresh token has no expiry set' },
      { t: 28000, sender: 'Frontend', role: 'frontend-developer', text: '⚡ editing src/auth/tokenStore.ts' },
      { t: 30000, sender: 'Reviewer', role: 'code-reviewer', text: '💡 suggesting httpOnly cookies instead of localStorage' },
    ]
    toolMessages.forEach(({ t, sender, role, text }) => {
      timers.push(setTimeout(() => {
        const cfg = getAgentConfig(role)
        addMsg(sender, role, cfg.color, text)
      }, t))
    })

    // 25s: The boss types a follow-up
    timers.push(setTimeout(() => {
      setAutoTypeText('how bad is the localStorage issue?')
    }, 25000))

    // 27s: Agent replies
    timers.push(setTimeout(() => {
      const cfg = getAgentConfig('security-auditor')
      addMsg('Security', 'security-auditor', cfg.color,
        'critical — any XSS gives full account takeover. moving to httpOnly cookies now')
    }, 27500))

    // 30s: Random chatter
    timers.push(setTimeout(() => {
      const cfg = getAgentConfig('frontend-developer')
      addMsg('Frontend', 'frontend-developer', cfg.color, 'I can handle the cookie migration on the client side')
    }, 30000))

    timers.push(setTimeout(() => {
      const cfg = getAgentConfig('code-reviewer')
      addMsg('Reviewer', 'code-reviewer', cfg.color, 'lgtm on the approach, lets ship it')
    }, 32000))

    // 33s: The boss checks status with a slash command
    timers.push(setTimeout(() => {
      setAutoTypeText('/status')
    }, 33000))

    // 35s: Explorer spawns to check codebase
    timers.push(setTimeout(() => {
      handleEvent({
        type: 'agent_spawned',
        agent: { id: 'vid-explore', name: 'Explorer', role: 'Explore', task: 'Scanning auth-related files across codebase' },
      })
    }, 35000))

    // 38s: Pizza delivery event!
    timers.push(setTimeout(() => {
      addMsg('system', 'default', '#8b8d91', '🍕 Pizza has arrived! Free lunch!', true)
      addMsg(bossCfg.title, BOSS_ROLE, bossCfg.color, 'Pizza in the lobby!')
      // Move all agents to door — except the ones already leaving
      updateAgents(prev => prev.map(a => a.state === 'completed' ? a : ({
        ...a,
        state: 'walking-to-desk' as const,
        targetPosition: { x: 67.5, y: 48.9 },
        pathQueue: computePath(a.position, { x: 67.5, y: 48.9 }),
        activity: 'pizza' as const,
      })))
      // Back to desks after 5s
      timers.push(setTimeout(() => {
        updateAgents(prev => prev.map(a => a.state === 'completed' ? a : ({
          ...a,
          state: 'walking-to-desk' as const,
          targetPosition: { ...a.deskPosition },
          pathQueue: computePath(a.position, a.deskPosition),
          activity: undefined,
        })))
      }, 5000))
    }, 38000))

    // 45s: Agent chatter after pizza
    timers.push(setTimeout(() => {
      const cfg = getAgentConfig('security-auditor')
      addMsg('Security', 'security-auditor', cfg.color, 'pineapple on pizza is a security vulnerability')
    }, 46000))

    timers.push(setTimeout(() => {
      const cfg = getAgentConfig('frontend-developer')
      addMsg('Frontend', 'frontend-developer', cfg.color, '😂')
    }, 47500))

    // 48s: Security completes
    timers.push(setTimeout(() => {
      handleEvent({
        type: 'agent_completed',
        agentId: 'vid-security',
        result: 'Auth audit complete — 3 critical issues fixed, 2 PRs merged',
      })
    }, 48000))

    // 52s: Explorer completes
    timers.push(setTimeout(() => {
      handleEvent({
        type: 'agent_completed',
        agentId: 'vid-explore',
        result: 'Found 8 auth-related files, all updated',
      })
    }, 52000))

    // 55s: The boss wraps up
    timers.push(setTimeout(() => {
      setAutoTypeText('great work team, ship it! 🚀')
    }, 55000))

    // 58s: Remaining agents complete
    timers.push(setTimeout(() => {
      handleEvent({ type: 'agent_completed', agentId: 'vid-reviewer', result: 'All PRs reviewed and approved' })
    }, 58000))

    timers.push(setTimeout(() => {
      handleEvent({ type: 'agent_completed', agentId: 'vid-frontend', result: 'Cookie migration deployed to staging' })
    }, 60000))

    return () => timers.forEach(t => clearTimeout(t))
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ---------------------------------------------------------------------------
  // Animation loop — moves agents toward their targets each frame
  // ---------------------------------------------------------------------------

  useEffect(() => {
    let rafId: number
    let lastTime = performance.now()

    function tick(now: number) {
      const dt = Math.min((now - lastTime) / 16.67, 3)
      lastTime = now

      const prev = agentsRef.current
      if (prev.length === 0) {
        rafId = requestAnimationFrame(tick)
        return
      }

      const nowMs = Date.now()
      let changed = false

      const next = prev.map(agent => {
        const meta = agentMetaRef.current.get(agent.id) ?? {
          spawnedAt: Date.now(),
          arrivedAtDeskAt: null,
          idleSince: null,
          onBreak: false,
          breakStartedAt: null,
        }
        agentMetaRef.current.set(agent.id, meta)

        const speed = WALK_SPEED * dt

        // Walk toward the first waypoint in the queue, or directly to the
        // final targetPosition if the queue is empty.
        const queue = agent.pathQueue ?? []
        const immediateTarget = queue.length > 0 ? queue[0] : agent.targetPosition

        const { position, arrived } = stepToward(
          agent.position,
          immediateTarget,
          speed,
        )

        // Always update position (even if not arrived — this is the walking animation)
        const moved = position.x !== agent.position.x || position.y !== agent.position.y
        let updated: Agent = moved
          ? (changed = true, { ...agent, position })
          : agent

        if (arrived) {
          // If there are more waypoints in the queue, pop the first one and
          // keep walking — don't trigger "arrived at final destination" yet.
          if (queue.length > 0) {
            const newQueue = queue.slice(1)
            updated = { ...agent, position, pathQueue: newQueue }
            changed = true
          } else {
            // Queue is empty — agent has reached (or is walking directly to)
            // their final targetPosition.
            const isAtDesk = (
              Math.abs(agent.targetPosition.x - agent.deskPosition.x) < ARRIVAL_THRESHOLD &&
              Math.abs(agent.targetPosition.y - agent.deskPosition.y) < ARRIVAL_THRESHOLD
            )
            const isAtDoor = (
              Math.abs(agent.targetPosition.x - DOOR_TARGET.x) < ARRIVAL_THRESHOLD &&
              Math.abs(agent.targetPosition.y - DOOR_TARGET.y) < ARRIVAL_THRESHOLD
            )

            if (agent.state === 'new-hire' || agent.state === 'walking-to-desk') {
              if (isAtDesk || agent.state === 'new-hire') {
                meta.arrivedAtDeskAt = nowMs
                meta.onBreak = false
                // Open filing cabinet if this agent's desk is the filing spot
                if (agent.assignedSpotId === 'spot-filing') {
                  setFurnitureStates(prev => ({ ...prev, 'filing-1': 'open' }))
                }
                updated = { ...agent, position, state: 'working', activity: undefined }
                changed = true
              }
            } else if (agent.state === 'completed' && isAtDoor) {
              updated = { ...agent, position }
              changed = true
            } else if (agent.state === 'coffee-break') {
              if (!meta.onBreak) {
                meta.onBreak = true
                meta.breakStartedAt = nowMs
                // Toggle furniture state on arrival
                if (COFFEE_SPOT !== null && agent.id !== BOSS_ID) {
                  const atCoffee = Math.abs(position.x - COFFEE_SPOT.x) < 3 && Math.abs(position.y - COFFEE_SPOT.y) < 3
                  if (atCoffee) {
                    setFurnitureStates(prev => ({ ...prev, coffee: 'on' }))
                  }
                }
                const filingSpot = MAIN_ROOM.agentSpots.find(s => s.type === 'filing')
                const atFiling = filingSpot && Math.abs(position.x - filingSpot.x) < 3 && Math.abs(position.y - filingSpot.y) < 3
                if (atFiling) {
                  setFurnitureStates(prev => ({ ...prev, 'filing-1': 'open' }))
                }
                updated = { ...agent, position }
                changed = true
              } else {
                const waited = nowMs - (meta.breakStartedAt ?? nowMs)
                if (waited >= BREAK_DURATION) {
                  meta.onBreak = false
                  meta.breakStartedAt = null
                  meta.arrivedAtDeskAt = nowMs
                  // Toggle furniture state back on departure
                  setFurnitureStates(prev => ({ ...prev, coffee: 'off', 'filing-1': 'closed' }))
                  const newTarget = { ...agent.deskPosition }
                  updated = {
                    ...agent,
                    position,
                    state: 'walking-to-desk',
                    activity: undefined,
                    targetPosition: newTarget,
                    pathQueue: computePath(position, newTarget),
                  }
                  changed = true
                }
              }
            } else {
              if (
                Math.abs(position.x - agent.position.x) > 0.01 ||
                Math.abs(position.y - agent.position.y) > 0.01
              ) {
                updated = { ...agent, position }
                changed = true
              }
            }
          }
        } else {
          // Still walking
          if (
            Math.abs(position.x - agent.position.x) > 0.001 ||
            Math.abs(position.y - agent.position.y) > 0.001
          ) {
            updated = { ...agent, position }
            changed = true
          }
        }

        // Random break trigger
        if (
          updated.state === 'working' &&
          meta.arrivedAtDeskAt !== null &&
          !meta.onBreak &&
          COFFEE_SPOT !== null
        ) {
          const deskTime = nowMs - meta.arrivedAtDeskAt
          if (deskTime >= BREAK_MIN_DESK_TIME) {
            const breakRoll = BREAK_CHANCE_PER_SEC * (dt / 60)
            if (Math.random() < breakRoll) {
              const useWater = Math.random() < 0.35 && WATER_SPOTS.length > 0
              const breakSpot = useWater
                ? WATER_SPOTS[Math.floor(Math.random() * WATER_SPOTS.length)]
                : COFFEE_SPOT

              meta.onBreak = false
              meta.arrivedAtDeskAt = null

              // A break is silent ambience: the character walks off, nothing is logged
              if (!sfx.isMuted()) sfx.playCoffee()

              const breakTarget = { x: breakSpot.x, y: breakSpot.y }
              updated = {
                ...updated,
                state: 'coffee-break',
                activity: useWater ? 'water' : 'coffee',
                targetPosition: breakTarget,
                pathQueue: computePath(updated.position, breakTarget),
              }
              changed = true
            }
          }
        }

        return updated
      })

      // Prune completed agents at the door (never prune the boss)
      const pruned = next.filter(a => {
        if (a.id === BOSS_ID || a.id === ASSISTANT_ID) return true
        if (a.state === 'completed') {
          const atDoor = (
            Math.abs(a.position.x - DOOR_TARGET.x) < ARRIVAL_THRESHOLD * 2 &&
            Math.abs(a.position.y - DOOR_TARGET.y) < ARRIVAL_THRESHOLD * 2
          )
          if (atDoor) {
            agentMetaRef.current.delete(a.id)
            return false
          }
        }
        return true
      })

      // A spot just freed (or was free all along)? Seat whoever is waiting, oldest first.
      let final = pruned
      if (waitingRef.current.length > 0) {
        const stillWaiting: WaitingAgent[] = []
        for (const info of waitingRef.current) {
          const spot = findSpotFor(final, info.role)
          if (spot) final = [...final, seatAgent(info, spot)]
          else stillWaiting.push(info)
        }
        if (stillWaiting.length !== waitingRef.current.length) {
          setWaiting(stillWaiting)
          runEffects([{ sfx: 'doorOpen' }])
        }
      }

      if (changed || pruned.length !== next.length || final !== pruned) {
        agentsRef.current = final
        setAgentsState(final)
      }

      rafId = requestAnimationFrame(tick)
    }

    rafId = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(rafId)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // ---------------------------------------------------------------------------
  // Random office events — fire every 60-120 seconds
  // ---------------------------------------------------------------------------

  useEffect(() => {
    // Percentage-based target positions for each event type (matching room layout)
    const EVENT_TARGETS: Record<string, { x: number; y: number }> = {
      'fire-drill': { x: 67.5, y: 48.9 },
      'pizza':      { x: 67.5, y: 48.9 },
      'standup':    { x: 28.9, y: 66.0 },
      'birthday':   { x: 73.5, y: 56.7 },
      'printer-jam': { x: 83.8, y: 63 },
    }

    // Silent ambience only: characters move, nothing is posted, no sound plays.
    function fireEvent() {
      const event = pickEvent()

      // Handle event types
      if (event.type === 'all-move') {
        const target = EVENT_TARGETS[event.id] ?? { x: 67.5, y: 48.9 }

        // Move all agents (including boss) to target — except the ones already
        // leaving: resetting a 'completed' agent would walk it back to its desk
        // and keep it there for good.
        updateAgents(prev => prev.map(a => a.state === 'completed' ? a : ({
          ...a,
          state: 'walking-to-desk' as const,
          targetPosition: { ...target },
          activity: event.activity,
          pathQueue: computePath(a.position, target),
        })))

        // After duration, send agents back to their desks (an agent that
        // completed during the event keeps walking to the door)
        setTimeout(() => {
          updateAgents(prev => prev.map(a => a.state === 'completed' ? a : ({
            ...a,
            state: 'walking-to-desk' as const,
            targetPosition: { ...a.deskPosition },
            activity: undefined,
            pathQueue: computePath(a.position, a.deskPosition),
          })))
        }, event.duration)

      } else if (event.type === 'single-agent') {
        const target = EVENT_TARGETS[event.id] ?? { x: 83.8, y: 63 }
        // Pick a random non-boss working agent
        const workers = agentsRef.current.filter(a => a.id !== BOSS_ID && (a.state === 'working' || a.state === 'walking-to-desk'))
        if (workers.length > 0) {
          const chosen = workers[Math.floor(Math.random() * workers.length)]

          // Printer jam: break the printer when agent walks over
          if (event.id === 'printer-jam') {
            setFurnitureStates(prev => ({ ...prev, 'printer-1': 'broken' }))
          }

          updateAgents(prev => prev.map(a => {
            if (a.id !== chosen.id) return a
            return {
              ...a,
              state: 'walking-to-desk' as const,
              targetPosition: { ...target },
              activity: undefined,
              pathQueue: computePath(a.position, target),
            }
          }))
          // Return after duration, fix the printer
          setTimeout(() => {
            if (event.id === 'printer-jam') {
              setFurnitureStates(prev => ({ ...prev, 'printer-1': 'working' }))
            }
            updateAgents(prev => prev.map(a => {
              // completed meanwhile → it is on its way out, leave it alone
              if (a.id !== chosen.id || a.state === 'completed') return a
              return {
                ...a,
                state: 'walking-to-desk' as const,
                targetPosition: { ...a.deskPosition },
                pathQueue: computePath(a.position, a.deskPosition),
              }
            }))
          }, event.duration)
        }

      } else if (event.type === 'visual-only') {
        // Power flicker: add CSS class for flicker animation
        setFlickering(true)
        setTimeout(() => setFlickering(false), event.duration)
      }
    }

    // Schedule first event after 60-120 seconds, then repeat
    function scheduleNext() {
      const delay = 60_000 + Math.random() * 60_000
      return setTimeout(() => {
        fireEvent()
        timerRef = scheduleNext()
      }, delay)
    }

    let timerRef = scheduleNext()
    return () => clearTimeout(timerRef)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [addMsg])

  // ---------------------------------------------------------------------------
  // Ambient office sounds
  // ---------------------------------------------------------------------------

  useEffect(() => {
    // Start ambient hum (only if not muted)
    if (!sfx.isMuted()) {
      // Delay slightly to let AudioContext resume after first user interaction
      const startTimer = setTimeout(() => {
        sfx.playAmbientHum()
      }, 2000)
      return () => {
        clearTimeout(startTimer)
        sfx.stopAmbient()
      }
    }
    return () => sfx.stopAmbient()
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Keyboard clatter every 2-4 seconds when agents are working
  useEffect(() => {
    const interval = setInterval(() => {
      if (sfx.isMuted()) return
      const working = agentsRef.current.filter(a => a.state === 'working')
      if (working.length === 0) return
      sfx.playKeyboardClatter()
    }, 2000 + Math.random() * 2000)
    return () => clearInterval(interval)
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // Stop/start ambient when mute changes
  useEffect(() => {
    if (muted) {
      sfx.stopAmbient()
    } else {
      sfx.playAmbientHum()
    }
  }, [muted])

  // ---------------------------------------------------------------------------
  // Misc handlers
  // ---------------------------------------------------------------------------

  // Effective day phase (respects manual override)
  const effectivePhase: DayPhase = dayNightMode === 'auto' ? dayPhase
    : dayNightMode === 'day' ? 'morning' : 'night'
  const isNight = effectivePhase === 'night' || effectivePhase === 'dusk'

  const [volume, setVolume] = useState(sfx.getVolume())

  const handleToggleMute = useCallback(() => {
    const nowMuted = sfx.toggleMute()
    setMuted(nowMuted)
    setVolume(sfx.getVolume())
  }, [])

  const handleVolumeChange = useCallback((v: number) => {
    sfx.setVolume(v)
    setVolume(v)
    setMuted(v === 0)
  }, [])

  // ---------------------------------------------------------------------------
  // Render — helper mode renders PlacementHelper in place of the full app
  // ---------------------------------------------------------------------------

  if (isHelperMode) {
    return (
      <Suspense fallback={<div style={{ color: '#666', padding: 20 }}>Loading helper...</div>}>
        <PlacementHelper />
      </Suspense>
    )
  }

  return (
    <div className="app-wrapper" style={{ transform: `translate(-50%, -50%) scale(${appScale})` }}>
      <div className="title-bar">
        <div className="title-bar-dot" style={{ background: '#ff5f57' }} />
        <div className="title-bar-dot" style={{ background: '#febc2e' }} />
        <div className="title-bar-dot" style={{ background: '#28c840' }} />
        <span className="title-bar-text">SIMPLEX — AGENT OFFICE</span>
        {waitingCount > 0 && (
          <span className="title-bar-waiting" title="Agents waiting for a free desk">+{waitingCount} waiting</span>
        )}
        <span
          className={`title-bar-conn${isSimMode ? '' : connected ? ' live' : ' down'}`}
          title={isSimMode ? 'Simulation — not connected to a server' : connected ? 'Receiving live agent events' : 'No connection to the server — retrying'}
        >
          {isSimMode ? 'SIM' : connected ? 'LIVE' : 'OFFLINE'}
        </span>
        <button
          className="title-bar-daynight"
          onClick={() => setDayNightMode(prev =>
            prev === 'auto' ? 'day' : prev === 'day' ? 'night' : 'auto'
          )}
          title={`Mode: ${dayNightMode}`}
        >
          {dayNightMode === 'auto' ? 'AUTO' : dayNightMode === 'day' ? 'DAY' : 'NIGHT'}
        </button>
        <span className="title-bar-phase">{getPhaseLabel(effectivePhase)}</span>
      </div>

      <div className="app-body">
      <div className="office-view">
        <div
          className={`room-container${flickering ? ' flickering' : ''}`}
          style={{
            aspectRatio: '4800/3584',
            width: '100%',
            maxHeight: '100%',
            position: 'relative',
          }}
        >
          {/* Room backgrounds — both rendered, night crossfades via opacity. */}
          <div
            className="room-background"
            style={{ backgroundImage: `url(${MAIN_ROOM.background.day})` }}
          />
          <div
            className="room-background room-background-night"
            style={{
              backgroundImage: `url(${MAIN_ROOM.background.night})`,
              opacity: dayNightMode === 'auto' ? nightOpacity : dayNightMode === 'night' ? 1 : 0,
            }}
          />

          {/* Furniture — apply interactive state overrides */}
          <FurnitureRenderer onItemClick={handleFurnitureClick} items={MAIN_ROOM.furniture.map(item => {
            const stateOverride = furnitureStates[item.id]
            if (!stateOverride) return item
            // Swap sprite based on state
            if (item.id === 'coffee' && stateOverride === 'on') {
              return { ...item, sprite: 'coffee-on' }
            }
            if (item.id === 'filing-1' && stateOverride === 'open') {
              return { ...item, sprite: 'filing-open' }
            }
            if (item.id === 'printer-1' && stateOverride === 'broken') {
              return { ...item, sprite: 'printer-broken' }
            }
            return item
          })} />

          {/* Agents */}
          {agents.map(agent => {
            // Use spot zIndex override when agent is at their desk
            const spot = MAIN_ROOM.agentSpots.find(s => s.id === agent.assignedSpotId)
            const atDesk = Math.abs(agent.position.x - agent.deskPosition.x) < 1 &&
                           Math.abs(agent.position.y - agent.deskPosition.y) < 1
            const zOverride = atDesk && spot?.zIndex ? spot.zIndex : undefined

            const meta = agentMetaRef.current.get(agent.id)
            const idleDurationMs =
              agent.state === 'idle' && meta?.idleSince
                ? Date.now() - meta.idleSince
                : 0

            return (
              <Character
                key={agent.id}
                agent={agent}
                idleDurationMs={idleDurationMs}
                zIndex={zOverride}
                isTyping={typingAgents.has(agent.id)}
              />
            )
          })}

          {/* Name labels — own layer so the desks never cover them */}
          {agents.map(agent => {
            const spot = MAIN_ROOM.agentSpots.find(s => s.id === agent.assignedSpotId)
            const atDesk = Math.abs(agent.position.x - agent.deskPosition.x) < 1 &&
                           Math.abs(agent.position.y - agent.deskPosition.y) < 1
            return (
              <CharacterLabel
                key={`label-${agent.id}`}
                agent={agent}
                nameOnly={agent.id === BOSS_ID || agent.id === ASSISTANT_ID}
                above={atDesk && spot?.labelAbove === true}
              />
            )
          })}

          {/* Boss interaction effect */}
          {bossEffect && (() => {
            const boss = agents.find(a => a.id === BOSS_ID)
            if (!boss) return null
            return (
              <div
                className="boss-interaction-effect"
                style={{
                  position: 'absolute',
                  left: `${boss.position.x}%`,
                  top: `${boss.position.y - 8}%`,
                  transform: 'translate(-50%, -100%)',
                  zIndex: 999,
                  pointerEvents: 'none',
                }}
              >
                <img
                  src={bossEffect}
                  alt="interaction"
                  style={{ height: 32, width: 'auto', imageRendering: 'pixelated' }}
                />
              </div>
            )
          })()}

          {/* Day/night overlay */}
          <div className={`day-overlay ${effectivePhase}`} />
        </div>
      </div>

      <SlackChat
        messages={messages}
        muted={muted}
        volume={volume}
        onToggleMute={handleToggleMute}
        onVolumeChange={handleVolumeChange}
        onSendMessage={(text) => {
          // Only the scripted ?video demo "types" here; nothing is sent anywhere.
          const bossCfg = getAgentConfig(BOSS_ROLE)
          addMsg(bossCfg.title, BOSS_ROLE, bossCfg.color, text)
          setAutoTypeText(undefined)
        }}
        autoTypeText={autoTypeText}
        dayPhase={effectivePhase}
        typingUser={chatTypingUser}
        onReaction={(messageId, reactions) => {
          setMessages(prev => prev.map(m =>
            m.id === messageId ? { ...m, reactions } : m
          ))
        }}
      />
      </div>
    </div>
  )
}

export default App
