import { useEffect, useRef, useState } from 'react'
import { ArrowUpRight, ChevronRight, Sparkles } from 'lucide-react'
import { useChat } from '../context/ChatContext'
import { MessageItem } from '../components/MessageItem'
import { AskComposer } from '../components/ui/AskComposer'
import { FOCUS_RING } from '../lib/ui'

const EXAMPLE_GROUPS = [
  {
    label: 'Verify',
    marker: 'bg-brand',
    examples: [
      'What are total sales and profit for each product category?',
      'Which states have the highest sales?',
    ],
  },
  {
    label: 'Explore',
    marker: 'bg-accent',
    examples: [
      'How have monthly sales and profit trended over time?',
      'Which sub-categories have negative profit, and how large is their average discount?',
    ],
  },
] as const

function EmptyState({ onPick }: { onPick: (question: string) => void }) {
  return (
    <div className="flex min-h-[70vh] flex-col justify-center py-10">
      <div className="max-w-3xl">
        <h1 className="text-balance font-display text-[40px] font-semibold leading-[0.98] tracking-[-0.03em] text-ink sm:text-[56px]">
          Ask anything about your data
        </h1>
        <p className="mt-4 max-w-lg text-pretty font-serif text-[15px] italic leading-relaxed text-ink-soft">
          The assistant inspects the schema, runs read-only SQL, and turns the result into a chart,
          table or metric.
        </p>
      </div>

      <div className="mt-12 grid gap-x-10 gap-y-8 sm:grid-cols-2">
        {EXAMPLE_GROUPS.map((group) => (
          <section key={group.label} className="flex flex-col">
            <div className="mb-2.5 flex items-center gap-2.5 px-0.5">
              <span aria-hidden="true" className={`h-1.5 w-1.5 ${group.marker}`} />
              <span className="font-mono text-[9.5px] font-medium uppercase tracking-[0.22em] text-ink-soft">
                {group.label}
              </span>
              <span aria-hidden="true" className="h-px flex-1 bg-line" />
            </div>
            <div className="flex flex-1 flex-col border-t border-ink/80">
              {group.examples.map((example) => (
                <button
                  key={example}
                  type="button"
                  onClick={() => onPick(example)}
                  className={`group flex min-h-[3.5rem] w-full flex-1 items-center gap-3 border-b border-line px-1 py-3.5 text-left text-[13.5px] leading-snug text-ink transition-colors hover:bg-surface-muted/60 ${FOCUS_RING}`}
                >
                  <ArrowUpRight
                    size={15}
                    strokeWidth={2}
                    className="shrink-0 text-accent transition-transform group-hover:-translate-y-0.5 group-hover:translate-x-0.5"
                  />
                  <span className="min-w-0 flex-1 text-pretty">{example}</span>
                  <ChevronRight
                    size={15}
                    className="shrink-0 text-muted transition-all group-hover:translate-x-0.5 group-hover:text-ink"
                  />
                </button>
              ))}
            </div>
          </section>
        ))}
      </div>
    </div>
  )
}

export function Chat() {
  const { messages, pending, busy, error, send, currentId, conversations, newChat, select } =
    useChat()
  const [input, setInput] = useState('')
  const bottomRef = useRef<HTMLDivElement>(null)
  const autoStarted = useRef(false)
  const current = conversations.find((conversation) => conversation.id === currentId)
  const demo = current?.kind === 'demo'
  const demoExample = conversations.find((conversation) => conversation.kind === 'demo')

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, pending])

  useEffect(() => {
    const params = new URLSearchParams(window.location.search)
    const prompt = params.get('prompt')
    if (prompt && !autoStarted.current) {
      autoStarted.current = true
      window.history.replaceState({}, '', window.location.pathname)
      void send(prompt, { newConversation: params.get('new') === '1' })
    }
  }, [])

  const empty = messages.length === 0 && !pending

  function startQuestion(text: string) {
    if (!text.trim() || busy) return
    setInput('')
    void send(text)
  }

  return (
    <div className="flex h-full min-w-0 flex-1 flex-col overflow-hidden bg-app">
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto w-full max-w-3xl px-5 py-4 md:px-7">
          {empty && <EmptyState onPick={startQuestion} />}

          {demo && (
            <div className="mb-2 flex flex-wrap items-center gap-x-2 gap-y-1.5 rounded-[2px] border border-accent/25 bg-accent-soft px-3.5 py-2.5 text-[12px] leading-relaxed text-ink-soft">
              <Sparkles size={13} className="shrink-0 text-accent" />
              <span className="font-medium text-ink">Guided example</span>
              <span>
                Precomputed walkthrough - SQL, results and the chart are stored, not generated live.
              </span>
              <button
                type="button"
                onClick={newChat}
                className={`ml-auto rounded-[2px] border border-accent/30 bg-surface px-2.5 py-1 text-[11px] font-medium text-ink transition-colors hover:bg-accent hover:text-surface ${FOCUS_RING}`}
              >
                Ask your own question
              </button>
            </div>
          )}

          {messages.map((message, i) => (
            <MessageItem key={i} message={message} defaultOpenSteps={demo} />
          ))}
          {pending && <MessageItem message={pending} streaming />}
          <div ref={bottomRef} className="h-4" />
        </div>
      </div>

      <div className="shrink-0 px-5 pb-4 pt-2 md:px-7">
        <div className="mx-auto max-w-3xl">
          {error && (
            <div className="mb-2 flex flex-wrap items-center gap-2 rounded-[2px] border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-600">
              <span className="min-w-0 flex-1">{error}</span>
              {demoExample && (
                <button
                  type="button"
                  onClick={() => void select(demoExample.id)}
                  className={`shrink-0 rounded-[2px] border border-rose-300 bg-white px-2 py-1 text-[11px] font-medium text-rose-700 transition-colors hover:bg-rose-100 ${FOCUS_RING}`}
                >
                  Open a guided example
                </button>
              )}
            </div>
          )}
          <AskComposer
            value={input}
            onChange={setInput}
            onSubmit={startQuestion}
            busy={busy || demo}
            readOnly={demo}
            placeholder={
              demo
                ? 'Guided example - start a new conversation to ask your own question'
                : 'Ask a question about the dataset…'
            }
            ariaLabel="Ask a question about the dataset"
          />
          <div className="mt-2 flex justify-end font-mono text-[9.5px] uppercase tracking-[0.12em] text-muted sm:tracking-[0.16em]">
            {demo ? 'Guided example · read-only' : 'Enter to send · Shift+Enter for a new line'}
          </div>
        </div>
      </div>
    </div>
  )
}
