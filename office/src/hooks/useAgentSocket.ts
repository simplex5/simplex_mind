/**
 * useAgentSocket — React hook for the Agent Office event stream.
 *
 * Opens GET /events on the page's own origin (Server-Sent Events) and hands
 * every message to `onEvent`. Each message is one JSON object:
 *
 *   {"type":"snapshot","activeAgents":[...],"mcpServers":[],"timestamp":...}
 *   {"type":"agent_spawned","agent":{...},"timestamp":...}
 *   {"type":"agent_working","agentId":"...","status":"...","timestamp":...}
 *   {"type":"agent_completed","agentId":"...","result":"...","timestamp":...}
 *
 * The server sends a snapshot on every (re)connect; the App reconciles the
 * office against it, so nothing here has to remember what was on screen.
 *
 * Reconnecting: EventSource retries by itself after a dropped connection. It
 * gives up for good (readyState CLOSED) when the server answers with an HTTP
 * error or the wrong content type — e.g. a dev proxy returning 502 while the
 * server is down — so that one case is retried here with a back-off.
 */

import { useEffect, useRef, useState } from 'react'
import { OfficeEvent } from '../types'

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

export interface AgentSocketOptions {
  /** Called for every incoming event. Stable reference recommended (useCallback). */
  onEvent?: (event: OfficeEvent) => void
  /** Event stream URL — relative, so it always targets the page's own origin */
  url?: string
  /** Disable connection entirely (sim mode). Defaults to false. */
  disabled?: boolean
}

export interface AgentSocketResult {
  /** Whether the event stream is currently open */
  connected: boolean
  /** True if the server has never been reachable since mount */
  offline: boolean
}

// ---------------------------------------------------------------------------
// Constants
// ---------------------------------------------------------------------------

const EVENTS_URL      = '/events'
const BACKOFF_INITIAL = 1000   // ms
const BACKOFF_MAX     = 30_000 // ms
const BACKOFF_FACTOR  = 2

const EVENT_TYPES = new Set(['snapshot', 'agent_spawned', 'agent_working', 'agent_completed'])

// ---------------------------------------------------------------------------
// Hook
// ---------------------------------------------------------------------------

export function useAgentSocket(options: AgentSocketOptions = {}): AgentSocketResult {
  const {
    onEvent,
    url      = EVENTS_URL,
    disabled = false,
  } = options

  const [connected, setConnected] = useState(false)
  const [offline, setOffline]     = useState(false)

  // Ref so the stream handlers always call the latest callback
  const onEventRef = useRef(onEvent)
  useEffect(() => { onEventRef.current = onEvent }, [onEvent])

  useEffect(() => {
    if (disabled) return

    let source: EventSource | null = null
    let retryTimer: ReturnType<typeof setTimeout> | null = null
    let retryCount = 0
    let everOpened = false
    let cancelled = false

    const connect = () => {
      if (cancelled) return
      const es = new EventSource(url)
      source = es

      es.onopen = () => {
        if (cancelled) return
        retryCount = 0
        everOpened = true
        setConnected(true)
        setOffline(false)
      }

      es.onmessage = (evt) => {
        if (cancelled) return
        let msg: OfficeEvent
        try {
          msg = JSON.parse(evt.data)
        } catch {
          return
        }
        if (!msg || typeof msg !== 'object' || !EVENT_TYPES.has(msg.type)) return
        onEventRef.current?.(msg)
      }

      es.onerror = () => {
        if (cancelled) return
        setConnected(false)
        if (!everOpened) setOffline(true)

        // CONNECTING = the browser is already retrying by itself. CLOSED = it
        // gave up, so open a fresh stream after a back-off.
        if (es.readyState === EventSource.CLOSED) {
          es.close()
          if (source === es) source = null
          const delay = Math.min(BACKOFF_INITIAL * Math.pow(BACKOFF_FACTOR, retryCount), BACKOFF_MAX)
          retryCount += 1
          if (retryTimer) clearTimeout(retryTimer)
          retryTimer = setTimeout(connect, delay)
        }
      }
    }

    connect()

    return () => {
      cancelled = true
      if (retryTimer) clearTimeout(retryTimer)
      if (source) source.close()
      setConnected(false)
    }
  }, [url, disabled])

  return { connected, offline }
}
