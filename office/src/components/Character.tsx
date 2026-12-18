import React, { useRef, useState, useEffect } from 'react'
import { Agent, AgentState } from '../types'
import SpeechBubble from './SpeechBubble'
import EffectBubble from './EffectBubble'
import { getEffect } from '../agentManager'
import { getSpritePath } from '../config'
import { getAgentConfig } from '../types'

interface CharacterProps {
  agent: Agent
  /** Milliseconds the agent has been in the 'idle' state (for sleeping bubble) */
  idleDurationMs?: number
  /** Override z-index (for agents sitting behind desks) */
  zIndex?: number
  /** Show typing indicator (about to post a Slack message) */
  isTyping?: boolean
}

// Movement direction → sprite variant
// front-left  = moving up-right
// front-right = moving up-left
// rear-left   = moving down-right
// rear-right  = not used for walking (idle/sitting only)
type SpriteDirection = 'front-left' | 'front-right' | 'rear-left' | 'rear-right'

function getDirectionFromDelta(dx: number, dy: number): SpriteDirection {
  // In isometric view:
  //   up-right   → front-left
  //   up-left    → front-right
  //   down-right → rear-left
  //   down-left  → front-left (facing camera, moving left)
  if (dy < 0 && dx >= 0)  return 'front-left'   // up-right
  if (dy < 0 && dx < 0)   return 'front-right'  // up-left
  if (dy >= 0 && dx >= 0)  return 'rear-left'    // down-right
  return 'front-left'                             // down-left
}

function getAnimState(state: AgentState): string {
  switch (state) {
    case 'working':             return 'working'
    case 'walking-to-manager':
    case 'walking-to-desk':     return 'walking'
    case 'talking-to-manager':  return 'talking'
    case 'coffee-break':        return 'coffee'
    case 'new-hire':            return 'new-hire'
    default:                    return 'idle'
  }
}

// Speech bubble only shown briefly when statusText changes (like posting to Slack)
function shouldShowBubble(state: AgentState): boolean {
  return state === 'talking-to-manager'
}

// Opposite direction for random "looking around"
const OPPOSITE: Record<SpriteDirection, SpriteDirection> = {
  'front-left': 'rear-right',
  'front-right': 'rear-left',
  'rear-left': 'front-right',
  'rear-right': 'front-left',
}

const Character: React.FC<CharacterProps> = ({ agent, idleDurationMs = 0, zIndex, isTyping }) => {
  const prevPosRef = useRef({ x: agent.position.x, y: agent.position.y })
  const directionRef = useRef<SpriteDirection>(agent.spriteFacing ?? 'front-right')
  const [turnedAround, setTurnedAround] = useState(false)

  const isMoving = agent.state === 'new-hire' || agent.state === 'walking-to-desk' ||
    agent.state === 'coffee-break' || agent.state === 'completed' || agent.state === 'changing-room'

  // Calculate movement direction when walking
  const dx = agent.position.x - prevPosRef.current.x
  const dy = agent.position.y - prevPosRef.current.y

  if (isMoving && (Math.abs(dx) > 0.005 || Math.abs(dy) > 0.005)) {
    directionRef.current = getDirectionFromDelta(dx, dy)
  } else if (!isMoving && agent.spriteFacing) {
    // At a spot — use the spot's facing direction (or opposite if turned around)
    directionRef.current = turnedAround ? OPPOSITE[agent.spriteFacing] : agent.spriteFacing
  }
  prevPosRef.current = { x: agent.position.x, y: agent.position.y }

  // Randomly turn around while working at desk for random durations
  useEffect(() => {
    if (agent.state !== 'working') {
      setTurnedAround(false)
      return
    }

    // cancelledRef prevents stale callbacks from firing after cleanup
    const cancelledRef = { current: false }
    let timeout: ReturnType<typeof setTimeout>

    const scheduleTurn = () => {
      if (cancelledRef.current) return
      // Wait 3–15 seconds before turning
      const waitTime = 3000 + Math.random() * 12000
      timeout = setTimeout(() => {
        if (cancelledRef.current) return
        setTurnedAround(prev => !prev)
        // Stay turned for 1–6 seconds then maybe turn back
        const stayTime = 1000 + Math.random() * 5000
        timeout = setTimeout(() => {
          if (cancelledRef.current) return
          setTurnedAround(prev => !prev)
          scheduleTurn()
        }, stayTime)
      }, waitTime)
    }

    scheduleTurn()
    return () => {
      cancelledRef.current = true
      clearTimeout(timeout)
    }
  }, [agent.state])

  const animState = getAnimState(agent.state)
  const spriteSrc = getSpritePath(agent.role, directionRef.current)

  const effectSrc = isTyping
    ? '/sprites/effects/typing.png'
    : getEffect(agent.state, idleDurationMs, agent.activity)

  return (
    <div
      className={`character-wrapper state-${animState}`}
      style={{
        left: `${agent.position.x}%`,
        top: `${agent.position.y}%`,
        transform: 'translate(-50%, -100%)',
        zIndex: zIndex ?? Math.round(agent.position.y),
      }}
    >
      {effectSrc && <EffectBubble src={effectSrc} alt={agent.state} />}

      {shouldShowBubble(agent.state) && agent.statusText && (
        <SpeechBubble key={agent.statusText} text={agent.statusText} />
      )}

      <div className="char-body-group">
        <div className="char-shadow" />
        <img
          src={spriteSrc}
          alt={agent.name}
          className="char-sprite"
          style={{
            height: agent.id.startsWith('boss-') ? 85 : 78,
            width: 'auto',
            filter: `drop-shadow(0 0 1px ${agent.color}) drop-shadow(0 0 0.5px #000)`,
            animationDelay: `${(agent.id.charCodeAt(0) * 0.37) % 3}s`,
          }}
          draggable={false}
        />
      </div>
    </div>
  )
}

export default Character

// ---------------------------------------------------------------------------
// Name label — drawn under a character's feet
// ---------------------------------------------------------------------------

/** How much of the status the label shows before it is cut with an ellipsis. */
const LABEL_STATUS_CHARS = 34

function clip(text: string, limit: number): string {
  const flat = text.replace(/\s+/g, ' ').trim()
  // Array.from keeps emoji / surrogate pairs whole
  const chars = Array.from(flat)
  return chars.length > limit ? `${chars.slice(0, limit - 1).join('')}…` : flat
}

interface CharacterLabelProps {
  agent: Agent
  /** The permanent boss and lead assistant show their name only. */
  nameOnly?: boolean
  /** Draw the label above the head instead of under the feet (see AgentSpot.labelAbove). */
  above?: boolean
}

/**
 * Small text label under a character: the role title, and under it what the
 * agent is doing right now — the latest status the server reported, empty
 * until the first one arrives. The task is the label's tooltip (three blocks
 * of text under every character would not fit between the desks).
 *
 * Rendered by App in its own layer above the furniture — inside the character
 * wrapper it would be hidden behind the desk for the spots where the agent
 * stands behind one.
 */
export const CharacterLabel: React.FC<CharacterLabelProps> = ({ agent, nameOnly = false, above = false }) => {
  const title = nameOnly ? agent.name : getAgentConfig(agent.role).title
  const status = nameOnly || !agent.statusText ? '' : clip(agent.statusText, LABEL_STATUS_CHARS)
  const tooltip = nameOnly
    ? undefined
    : [agent.role, agent.task, agent.statusText].filter(Boolean).join('\n')
  return (
    <div
      className={`char-label${above ? ' char-label-above' : ''}`}
      style={{ left: `${agent.position.x}%`, top: `${agent.position.y}%` }}
      title={tooltip}
    >
      <span className="char-label-role" style={{ color: agent.color }}>{title}</span>
      {status && <span className="char-label-status">{status}</span>}
    </div>
  )
}
