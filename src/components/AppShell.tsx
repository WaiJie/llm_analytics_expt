import { useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { LucideIcon } from 'lucide-react'
import {
  BarChart3,
  ChevronsLeft,
  ChevronsRight,
  Database,
  Loader2,
  Menu,
  MessageSquare,
  Plus,
  ShoppingCart,
  Trash2,
  X,
} from 'lucide-react'
import { NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useChat } from '../context/ChatContext'
import { FOCUS_RING_SIDEBAR } from '../lib/ui'
import { ChatReadyToast } from './ChatReadyToast'

function BrandMark({ size = 'md' }: { size?: 'sm' | 'md' }) {
  return (
    <span
      aria-hidden="true"
      className={`grid shrink-0 place-items-center rounded-[3px] bg-brand text-sidebar shadow-sm ${
        size === 'md' ? 'h-9 w-9' : 'h-7 w-7'
      }`}
    >
      <ShoppingCart size={size === 'md' ? 18 : 14} strokeWidth={2.2} />
    </span>
  )
}

function navClass(isActive: boolean): string {
  return `group flex min-h-11 items-center gap-3 rounded-[3px] px-3 text-[13px] font-medium tracking-[-0.005em] transition-colors ${FOCUS_RING_SIDEBAR} ${
    isActive
      ? 'bg-sidebar-raised text-sidebar-ink ring-1 ring-inset ring-sidebar-line'
      : 'text-sidebar-muted hover:bg-sidebar-raised/60 hover:text-sidebar-ink'
  }`
}

function SidebarNavLink({
  to,
  end,
  icon: Icon,
  label,
  onNavigate,
}: {
  to: string
  end?: boolean
  icon: LucideIcon
  label: string
  onNavigate?: () => void
}) {
  return (
    <NavLink to={to} end={end} onClick={onNavigate} className={({ isActive }) => navClass(isActive)}>
      {({ isActive }) => (
        <>
          <Icon
            size={17}
            strokeWidth={1.9}
            className={`shrink-0 transition-colors ${
              isActive ? 'text-accent' : 'text-sidebar-muted group-hover:text-sidebar-ink'
            }`}
          />
          {label}
        </>
      )}
    </NavLink>
  )
}

function CollapsedNavLink({
  to,
  end,
  icon: Icon,
  label,
}: {
  to: string
  end?: boolean
  icon: LucideIcon
  label: string
}) {
  return (
    <NavLink
      to={to}
      end={end}
      title={label}
      aria-label={label}
      className={({ isActive }) =>
        `grid h-10 w-10 place-items-center rounded-[3px] transition-colors ${FOCUS_RING_SIDEBAR} ${
          isActive
            ? 'bg-sidebar-raised text-sidebar-accent ring-1 ring-inset ring-sidebar-line'
            : 'text-sidebar-muted hover:bg-sidebar-raised/60 hover:text-sidebar-ink'
        }`
      }
    >
      <Icon size={18} strokeWidth={1.9} />
    </NavLink>
  )
}

function CollapsedSidebar({ onExpand }: { onExpand: () => void }) {
  return (
    <div className="flex h-full min-h-0 flex-col items-center">
      <div className="flex w-full flex-col items-center gap-1.5 border-b border-sidebar-line px-2 pb-3 pt-4">
        <NavLink
          to="/"
          title="Superstore"
          aria-label="Superstore"
          className={`grid place-items-center rounded-[3px] p-1 transition-colors hover:bg-sidebar-raised ${FOCUS_RING_SIDEBAR}`}
        >
          <BrandMark />
        </NavLink>
        <button
          type="button"
          onClick={onExpand}
          aria-label="Expand sidebar"
          title="Expand sidebar"
          className={`grid h-8 w-8 place-items-center rounded-[3px] text-sidebar-muted transition-colors hover:bg-sidebar-raised hover:text-sidebar-ink ${FOCUS_RING_SIDEBAR}`}
        >
          <ChevronsRight size={16} />
        </button>
      </div>
      <nav aria-label="Primary" className="flex w-full flex-col items-center gap-1 px-2 pt-3">
        <CollapsedNavLink to="/" end icon={BarChart3} label="Dashboard" />
        <CollapsedNavLink to="/chat" icon={MessageSquare} label="Ask AI" />
        <CollapsedNavLink to="/data" icon={Database} label="Data viewer" />
      </nav>
    </div>
  )
}

function SidebarContent({
  onNavigate,
  onCollapse,
}: {
  onNavigate?: () => void
  onCollapse?: () => void
}) {
  const { conversations, currentId, busy, newChat, select, remove, clearAll } = useChat()
  const navigate = useNavigate()
  const [confirmClear, setConfirmClear] = useState(false)

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div
        className={`flex items-center gap-1.5 border-b border-sidebar-line px-3 pb-4 pt-4 ${
          onNavigate ? 'pr-14' : ''
        }`}
      >
        <NavLink
          to="/"
          onClick={onNavigate}
          className={`flex min-w-0 flex-1 items-center gap-2.5 rounded-[3px] px-1.5 py-1.5 transition-colors hover:bg-sidebar-raised/60 ${FOCUS_RING_SIDEBAR}`}
        >
          <BrandMark />
          <span className="truncate font-display text-[17px] font-semibold tracking-[-0.015em] text-sidebar-ink">
            Superstore
          </span>
        </NavLink>
        {onCollapse && (
          <button
            type="button"
            onClick={onCollapse}
            aria-label="Collapse sidebar"
            title="Collapse sidebar"
            className={`grid h-7 w-7 shrink-0 place-items-center rounded-[3px] text-sidebar-muted transition-colors hover:bg-sidebar-raised hover:text-sidebar-ink ${FOCUS_RING_SIDEBAR}`}
          >
            <ChevronsLeft size={16} />
          </button>
        )}
      </div>

      <nav aria-label="Primary" className="px-3 pt-4">
        <div className="mb-2 px-3 font-mono text-[9.5px] font-medium uppercase tracking-[0.22em] text-sidebar-muted">
          Workspace
        </div>
        <div className="flex flex-col gap-1">
          <SidebarNavLink to="/" end icon={BarChart3} label="Dashboard" onNavigate={onNavigate} />
          <SidebarNavLink to="/chat" icon={MessageSquare} label="Ask AI" onNavigate={onNavigate} />
          <SidebarNavLink to="/data" icon={Database} label="Data viewer" onNavigate={onNavigate} />
        </div>
      </nav>

      <div className="mt-5 flex min-h-0 flex-1 flex-col border-t border-sidebar-line px-3 pt-4">
        <div className="pb-3">
          <button
            type="button"
            onClick={() => {
              newChat()
              navigate('/chat')
              onNavigate?.()
            }}
            disabled={busy}
            className={`group flex min-h-10 w-full items-center justify-center gap-2 rounded-[3px] bg-sidebar-accent px-3 text-[12.5px] font-semibold text-sidebar transition-colors hover:bg-brand disabled:cursor-not-allowed disabled:opacity-50 ${FOCUS_RING_SIDEBAR}`}
          >
            <Plus size={15} className="shrink-0" />
            New conversation
          </button>
        </div>
        <div className="sidebar-scroll flex-1 overflow-y-auto pb-4">
          <div className="flex items-center justify-between px-3 pb-2 font-mono text-[9.5px] font-medium uppercase tracking-[0.22em] text-sidebar-muted">
            <span>Recent</span>
            <span className="tabular-nums text-sidebar-accent">{conversations.length || ''}</span>
          </div>
          {conversations.length === 0 && (
            <p className="px-3 py-1 text-[12.5px] leading-relaxed text-sidebar-muted">
              No conversations yet
            </p>
          )}
          {conversations.map((c) => {
            const active = c.id === currentId
            const running = active && busy
            return (
              <div
                key={c.id}
                className={`group mb-1 flex items-center rounded-[3px] transition-colors ${
                  active
                    ? 'bg-sidebar-raised text-sidebar-ink ring-1 ring-inset ring-sidebar-line'
                    : 'text-sidebar-muted hover:bg-sidebar-raised/60 hover:text-sidebar-ink'
                }`}
              >
                <button
                  type="button"
                  onClick={() => {
                    void select(c.id)
                    navigate('/chat')
                    onNavigate?.()
                  }}
                  title={running ? `${c.title} (working…)` : c.title}
                  className={`flex min-h-10 min-w-0 flex-1 items-center gap-2.5 rounded-[3px] px-2.5 py-2 text-left text-[13px] ${FOCUS_RING_SIDEBAR}`}
                >
                  {running ? (
                    <Loader2
                      size={13}
                      aria-hidden="true"
                      className="shrink-0 animate-spin text-sidebar-accent"
                    />
                  ) : (
                    <span
                      aria-hidden="true"
                      className={`h-1.5 w-1.5 shrink-0 rounded-full transition-colors ${
                        active ? 'bg-sidebar-accent' : 'bg-sidebar-line group-hover:bg-sidebar-muted'
                      }`}
                    />
                  )}
                  <span className="truncate">{c.title}</span>
                  {c.kind === 'demo' && (
                    <span className="ml-auto shrink-0 rounded-[2px] border border-sidebar-line px-1 py-0.5 font-mono text-[8px] font-medium uppercase tracking-[0.08em] text-sidebar-accent">
                      Guided
                    </span>
                  )}
                </button>
                <button
                  type="button"
                  aria-label={`Delete conversation ${c.title}`}
                  onClick={() => void remove(c.id)}
                  className={`mr-1.5 grid h-7 w-7 shrink-0 place-items-center rounded-[3px] text-sidebar-muted opacity-0 transition-colors hover:bg-rose-400/15 hover:text-rose-200 group-hover:opacity-100 focus-visible:opacity-100 [@media(hover:none)]:opacity-100 ${FOCUS_RING_SIDEBAR}`}
                >
                  <Trash2 size={13} />
                </button>
              </div>
            )
          })}
          {busy && !conversations.some((c) => c.id === currentId) && (
            <div
              aria-live="polite"
              className="mb-1 flex items-center gap-2.5 rounded-[3px] bg-sidebar-raised/60 px-2.5 py-2 text-[13px] text-sidebar-ink"
            >
              <Loader2
                size={13}
                aria-hidden="true"
                className="shrink-0 animate-spin text-sidebar-accent"
              />
              <span className="truncate">Working…</span>
            </div>
          )}
        </div>
      </div>

      {conversations.length > 0 && (
        <div className="mt-auto border-t border-sidebar-line px-3 py-3">
          {confirmClear ? (
            <div className="flex items-center gap-1.5 rounded-[3px] border border-rose-300/25 bg-rose-400/10 px-2.5 py-2">
              <span className="min-w-0 flex-1 truncate text-[11.5px] text-rose-100">
                Delete all {conversations.length} chats?
              </span>
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  setConfirmClear(false)
                  void clearAll()
                }}
                className={`shrink-0 rounded-[2px] bg-rose-500 px-2.5 py-1 text-[11px] font-medium text-white transition-colors hover:bg-rose-400 disabled:opacity-50 ${FOCUS_RING_SIDEBAR}`}
              >
                Delete
              </button>
              <button
                type="button"
                onClick={() => setConfirmClear(false)}
                className={`shrink-0 rounded-[2px] px-2 py-1 text-[11px] text-sidebar-muted transition-colors hover:text-sidebar-ink ${FOCUS_RING_SIDEBAR}`}
              >
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              disabled={busy}
              onClick={() => setConfirmClear(true)}
              className={`flex min-h-9 w-full items-center gap-2.5 rounded-[3px] px-3 text-[12px] text-sidebar-muted transition-colors hover:bg-rose-400/10 hover:text-rose-200 disabled:opacity-50 ${FOCUS_RING_SIDEBAR}`}
            >
              <Trash2 size={13} className="shrink-0" />
              Clear all chats
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const location = useLocation()
  const [navOpen, setNavOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try {
      return localStorage.getItem('sidebar-collapsed') === '1'
    } catch {
      return false
    }
  })
  const menuButtonRef = useRef<HTMLButtonElement>(null)
  const closeButtonRef = useRef<HTMLButtonElement>(null)
  const drawerRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    setNavOpen(false)
  }, [location.pathname])

  useEffect(() => {
    try {
      localStorage.setItem('sidebar-collapsed', sidebarCollapsed ? '1' : '0')
    } catch {
      // Storage can be unavailable (private mode); the toggle still works.
    }
  }, [sidebarCollapsed])

  useEffect(() => {
    if (!navOpen) return
    closeButtonRef.current?.focus()
    const previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'

    function onKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setNavOpen(false)
        menuButtonRef.current?.focus()
        return
      }
      if (event.key !== 'Tab' || !drawerRef.current) return
      const focusable = Array.from(
        drawerRef.current.querySelectorAll<HTMLElement>(
          'a[href], button:not([disabled]):not([tabindex="-1"])',
        ),
      ).filter((el) => el.offsetParent !== null)
      if (focusable.length === 0) return
      const first = focusable[0]
      const last = focusable[focusable.length - 1]
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault()
        last.focus()
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault()
        first.focus()
      }
    }

    window.addEventListener('keydown', onKeyDown)
    return () => {
      window.removeEventListener('keydown', onKeyDown)
      document.body.style.overflow = previousOverflow
    }
  }, [navOpen])

  function closeNav() {
    setNavOpen(false)
    menuButtonRef.current?.focus()
  }

  return (
    <div className="flex h-screen overflow-hidden bg-app">
      <aside
        className={`hidden shrink-0 flex-col overflow-hidden border-r border-sidebar-line bg-sidebar transition-[width] duration-200 ease-out motion-reduce:transition-none lg:flex ${
          sidebarCollapsed ? 'w-16' : 'w-[260px]'
        }`}
      >
        {sidebarCollapsed ? (
          <CollapsedSidebar onExpand={() => setSidebarCollapsed(false)} />
        ) : (
          <SidebarContent onCollapse={() => setSidebarCollapsed(true)} />
        )}
      </aside>

      {navOpen && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-ink/55" onClick={closeNav} aria-hidden="true" />
          <div
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-label="Navigation"
            className="absolute inset-y-0 left-0 flex w-[280px] max-w-[85vw] flex-col border-r border-sidebar-line bg-sidebar shadow-pop"
          >
            <button
              ref={closeButtonRef}
              type="button"
              aria-label="Close navigation"
              onClick={closeNav}
              className={`absolute right-3 top-4 grid h-9 w-9 place-items-center rounded-[3px] text-sidebar-muted transition-colors hover:bg-sidebar-raised hover:text-sidebar-ink ${FOCUS_RING_SIDEBAR}`}
            >
              <X size={17} />
            </button>
            <SidebarContent onNavigate={closeNav} />
          </div>
        </div>
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center gap-2 border-b border-sidebar-line bg-sidebar px-3 py-2 lg:hidden">
          <button
            ref={menuButtonRef}
            type="button"
            aria-label="Open navigation"
            aria-expanded={navOpen}
            onClick={() => setNavOpen(true)}
            className={`grid h-10 w-10 place-items-center rounded-[3px] text-sidebar-ink transition-colors hover:bg-sidebar-raised ${FOCUS_RING_SIDEBAR}`}
          >
            <Menu size={18} />
          </button>
          <NavLink to="/" className={`flex items-center gap-2 rounded-[3px] ${FOCUS_RING_SIDEBAR}`}>
            <BrandMark size="sm" />
            <span className="font-display text-[14px] font-semibold tracking-[-0.02em] text-sidebar-ink">
              Superstore
            </span>
          </NavLink>
        </header>
        <main className="min-w-0 flex-1 overflow-hidden">{children}</main>
      </div>
      <ChatReadyToast />
    </div>
  )
}
