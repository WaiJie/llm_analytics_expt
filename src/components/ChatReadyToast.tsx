import { useEffect, useRef, useState } from 'react'
import { Check, TriangleAlert, X } from 'lucide-react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useChat } from '../context/ChatContext'
import { FOCUS_RING } from '../lib/ui'

interface ReadyNotice {
  conversationId: string | null
  failed: boolean
  title: string
  origin: 'local' | 'remote'
}

const CHANNEL_NAME = 'chat-ready'

// One shared context, primed on the first real user gesture: browsers only
// start audio after an interaction, and a fresh context created at answer time
// can be left suspended (silent).
let audioContext: AudioContext | null = null

function getAudioContext(): AudioContext | null {
  try {
    const AudioCtx =
      window.AudioContext ??
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
    if (!AudioCtx) return null
    audioContext ??= new AudioCtx()
    if (audioContext.state === 'suspended') void audioContext.resume()
    return audioContext
  } catch {
    return null
  }
}

/** Soft two-note chime, synthesized so no audio asset is needed. */
function playReadyChime() {
  const ctx = getAudioContext()
  if (!ctx) return
  const now = ctx.currentTime
  for (const [index, frequency] of [880, 1318.5].entries()) {
    const start = now + index * 0.14
    const osc = ctx.createOscillator()
    const gain = ctx.createGain()
    osc.type = 'sine'
    osc.frequency.value = frequency
    gain.gain.setValueAtTime(0.0001, start)
    gain.gain.exponentialRampToValueAtTime(0.15, start + 0.02)
    gain.gain.exponentialRampToValueAtTime(0.0001, start + 0.22)
    osc.connect(gain).connect(ctx.destination)
    osc.start(start)
    osc.stop(start + 0.26)
  }
}

/**
 * Bottom-right notice shown when a chat answer finishes while the reader is
 * looking at another tab (Dashboard, Data viewer, or another browser tab of the
 * app). The run itself keeps streaming in ChatProvider, so navigating away
 * never cancels it.
 */
export function ChatReadyToast() {
  const { busy, currentId, conversations, messages, error, select } = useChat()
  const location = useLocation()
  const navigate = useNavigate()
  const wasBusy = useRef(false)
  const channelRef = useRef<BroadcastChannel | null>(null)
  const [notice, setNotice] = useState<ReadyNotice | null>(null)

  const onChat = location.pathname.startsWith('/chat')
  // The Dashboard and Ask AI pages have a composer pinned to the bottom, so
  // the notice sits above it instead of covering its send button.
  const hasComposer = onChat || location.pathname === '/'

  useEffect(() => {
    const prime = () => getAudioContext()
    window.addEventListener('pointerdown', prime, { once: true })
    window.addEventListener('keydown', prime, { once: true })
    return () => {
      window.removeEventListener('pointerdown', prime)
      window.removeEventListener('keydown', prime)
    }
  }, [])

  // Let every open tab of the app know when an answer lands, so the notice
  // shows up wherever the reader happens to be.
  useEffect(() => {
    if (typeof BroadcastChannel === 'undefined') return
    const channel = new BroadcastChannel(CHANNEL_NAME)
    channelRef.current = channel
    channel.onmessage = (event: MessageEvent) => {
      const data = event.data as {
        type?: string
        conversationId?: string | null
        failed?: boolean
        title?: string
      } | null
      if (data?.type !== CHANNEL_NAME) return
      setNotice({
        conversationId: data.conversationId ?? null,
        failed: Boolean(data.failed),
        title: data.title || 'New conversation',
        origin: 'remote',
      })
    }
    return () => {
      channelRef.current = null
      channel.close()
    }
  }, [])

  useEffect(() => {
    if (busy) {
      wasBusy.current = true
      return
    }
    if (!wasBusy.current) return
    wasBusy.current = false
    if (onChat) return
    // The sidebar list refreshes only after the run ends, so a brand-new chat
    // may not have a title yet: fall back to the question that was asked.
    const question = [...messages].reverse().find((m) => m.role === 'user')?.content ?? ''
    const listed = conversations.find((c) => c.id === currentId)?.title
    const title =
      listed && listed !== 'New conversation' ? listed : question || 'New conversation'
    setNotice({ conversationId: currentId, failed: Boolean(error), title, origin: 'local' })
    channelRef.current?.postMessage({
      type: CHANNEL_NAME,
      conversationId: currentId,
      failed: Boolean(error),
      title,
    })
  }, [busy, onChat, currentId, conversations, messages, error])

  // Reading the conversation makes the notice pointless.
  useEffect(() => {
    if (onChat) setNotice((current) => (current?.origin === 'local' ? null : current))
  }, [onChat])

  useEffect(() => {
    if (!notice) return
    playReadyChime()
    const timer = window.setTimeout(() => setNotice(null), 8000)
    return () => window.clearTimeout(timer)
  }, [notice])

  if (!notice) return null

  function openConversation() {
    if (!notice) return
    const id = notice.conversationId
    setNotice(null)
    navigate('/chat')
    if (id) void select(id)
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className={`fixed right-4 z-50 w-[min(160px,calc(100vw-2rem))] ${
        hasComposer ? 'bottom-[88px] [@media(min-width:1400px)]:bottom-4' : 'bottom-4'
      }`}
    >
      <div className="relative overflow-hidden rounded-[3px] border border-line bg-surface shadow-pop">
        <button
          type="button"
          onClick={openConversation}
          title={notice.title}
          className={`block w-full px-3 py-2.5 pr-7 text-left transition-colors hover:bg-surface-muted ${FOCUS_RING}`}
        >
          <span className="flex items-center gap-1.5">
            <span
              className={`grid h-4 w-4 shrink-0 place-items-center rounded-[2px] ${
                notice.failed ? 'bg-rose-50 text-rose-600' : 'bg-accent-soft text-accent'
              }`}
            >
              {notice.failed ? (
                <TriangleAlert size={10} />
              ) : (
                <Check size={10} strokeWidth={2.8} />
              )}
            </span>
            <span className="text-[12px] font-medium leading-none text-ink">
              {notice.failed ? 'Answer failed' : 'Answer ready'}
            </span>
          </span>
          <span className="mt-1 block truncate text-[11.5px] leading-snug text-muted">
            {notice.title}
          </span>
        </button>
        <button
          type="button"
          aria-label="Dismiss notification"
          onClick={() => setNotice(null)}
          className={`absolute right-1 top-1 grid h-5 w-5 place-items-center rounded-[2px] text-muted transition-colors hover:bg-surface-muted hover:text-ink ${FOCUS_RING}`}
        >
          <X size={10} />
        </button>
      </div>
    </div>
  )
}
