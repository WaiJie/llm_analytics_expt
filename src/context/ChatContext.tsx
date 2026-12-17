import { createContext, useContext, useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import {
  createConversation,
  deleteAllConversations,
  deleteConversation,
  getConversation,
  listConversations,
  streamChat,
  syncDemoConversations,
} from '../lib/api'
import type { ChatMessage, ConversationSummary } from '../lib/types'

interface ChatContextValue {
  conversations: ConversationSummary[]
  currentId: string | null
  messages: ChatMessage[]
  pending: ChatMessage | null
  busy: boolean
  error: string | null
  send: (text: string, options?: { newConversation?: boolean }) => Promise<void>
  select: (id: string) => Promise<void>
  newChat: () => void
  remove: (id: string) => Promise<void>
  clearAll: () => Promise<void>
}

const ChatContext = createContext<ChatContextValue | null>(null)

export function useChat(): ChatContextValue {
  const value = useContext(ChatContext)
  if (!value) throw new Error('useChat must be used inside ChatProvider')
  return value
}

export function ChatProvider({ children }: { children: ReactNode }) {
  const [conversations, setConversations] = useState<ConversationSummary[]>([])
  const [currentId, setCurrentId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [pending, setPending] = useState<ChatMessage | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  function refresh() {
    listConversations().then(setConversations).catch(() => undefined)
  }

  useEffect(() => {
    // Demo chats live in SQLite and are copied into the conversation store on
    // every full page load: a deleted example reappears after a reload, while
    // real conversations stay JSON-only.
    syncDemoConversations()
      .catch(() => undefined)
      .finally(refresh)
  }, [])

  async function send(text: string, options?: { newConversation?: boolean }) {
    const question = text.trim()
    if (!question || busy) return
    setError(null)
    setBusy(true)

    const userMessage: ChatMessage = { role: 'user', content: question }
    // A forced new conversation must also clear the messages left over from the
    // previously viewed chat, otherwise the fresh chat looks like it continued
    // the old one. Do this before creating the conversation so the stale chat
    // never flashes while the request is in flight.
    if (options?.newConversation) {
      setCurrentId(null)
      setMessages([userMessage])
    } else {
      setMessages((prev) => [...prev, userMessage])
    }
    setPending({ role: 'assistant', content: '', reasoning: '', artifacts: [], steps: [] })

    let id = options?.newConversation ? null : currentId
    try {
      if (!id) {
        id = (await createConversation()).id
        setCurrentId(id)
      }

      await streamChat(question, id, (event) => {
        switch (event.type) {
          case 'conversation':
            setCurrentId(event.conversation_id)
            break
          case 'token':
            setPending((p) => (p ? { ...p, content: p.content + event.text } : p))
            break
          case 'reasoning':
            setPending((p) => (p ? { ...p, reasoning: (p.reasoning ?? '') + event.text } : p))
            break
          case 'step_start':
            setPending((p) =>
              p
                ? {
                    ...p,
                    steps: [
                      ...(p.steps ?? []),
                      {
                        id: event.id,
                        tool: event.tool,
                        args: event.args,
                        status: 'running' as const,
                        summary: 'Running…',
                        duration_ms: 0,
                      },
                    ],
                  }
                : p,
            )
            break
          case 'step':
            setPending((p) =>
              p
                ? {
                    ...p,
                    steps: (p.steps ?? []).map((step) =>
                      step.id === event.id
                        ? {
                            ...step,
                            args: event.args,
                            status: event.status,
                            summary: event.summary,
                            duration_ms: event.duration_ms,
                          }
                        : step,
                    ),
                  }
                : p,
            )
            break
          case 'message':
            setPending(null)
            setMessages((prev) => [...prev, event])
            break
          case 'error':
            setError(event.message)
            setPending((p) => (p ? { ...p, content: p.content || `Error: ${event.message}` } : p))
            break
        }
      })
      refresh()
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    } finally {
      setPending(null)
      setBusy(false)
    }
  }

  async function select(id: string) {
    if (busy || id === currentId) return
    try {
      const detail = await getConversation(id)
      setCurrentId(id)
      setMessages(detail.messages)
      setPending(null)
      setError(null)
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e))
    }
  }

  function newChat() {
    if (busy) return
    setCurrentId(null)
    setMessages([])
    setPending(null)
    setError(null)
  }

  async function remove(id: string) {
    await deleteConversation(id).catch(() => undefined)
    if (id === currentId) {
      setCurrentId(null)
      setMessages([])
    }
    refresh()
  }

  async function clearAll() {
    if (busy) return
    await deleteAllConversations().catch(() => undefined)
    setCurrentId(null)
    setMessages([])
    setPending(null)
    setError(null)
    refresh()
  }

  return (
    <ChatContext.Provider
      value={{
        conversations,
        currentId,
        messages,
        pending,
        busy,
        error,
        send,
        select,
        newChat,
        remove,
        clearAll,
      }}
    >
      {children}
    </ChatContext.Provider>
  )
}
