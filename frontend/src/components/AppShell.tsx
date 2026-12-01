import { useEffect, useRef, useState } from 'react'
import { useAuth } from '../auth/useAuth'
import { formatDepartment } from '../screens/documentDisplay'
import { useScreenTitle } from '../a11y/useScreenTitle'
import { RoleBadge } from './RoleBadge'
import {
  LayoutDashboard,
  MessageSquare,
  FileText,
  Users,
  ScrollText,
  PanelLeftClose,
  PanelLeftOpen,
  UserCircle,
  Menu,
  LogOut,
} from 'lucide-react'

export type Screen = 'dashboard' | 'chat' | 'documents' | 'users' | 'audit' | 'profile'

type NavItem = {
  id: Screen
  label: string
  Icon: typeof LayoutDashboard
  adminOnly?: boolean
}

const NAV: NavItem[] = [
  { id: 'dashboard', label: 'Dashboard', Icon: LayoutDashboard },
  { id: 'chat', label: 'Copilot', Icon: MessageSquare },
  { id: 'documents', label: 'Documents', Icon: FileText },
  { id: 'users', label: 'Users', Icon: Users, adminOnly: true },
  { id: 'audit', label: 'Audit log', Icon: ScrollText, adminOnly: true },
  { id: 'profile', label: 'Profile', Icon: UserCircle },
]

// up to two initials from the person's name; decorative, the name itself is
// always printed or announced beside it
function initials(name: string | undefined): string {
  const words = (name ?? '').trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return ''
  const letters = words.length === 1 ? [words[0]] : [words[0], words[words.length - 1]]
  return letters.map((word) => [...word][0].toUpperCase()).join('')
}

function Avatar({ name }: { name: string | undefined }) {
  return (
    <span
      aria-hidden="true"
      className="inline-flex size-8 shrink-0 items-center justify-center rounded-full bg-brand text-xs font-semibold text-white"
    >
      {initials(name)}
    </span>
  )
}

export function AppShell({
  screen,
  onNavigate,
  children,
}: {
  screen: Screen
  onNavigate: (s: Screen) => void
  children: React.ReactNode
}) {
  const { user, signOut } = useAuth()
  const [mobileOpen, setMobileOpen] = useState(false)
  const [collapsed, setCollapsed] = useState(false)

  const items = NAV.filter((i) => !i.adminOnly || user?.role === 'super_admin')
  const width = collapsed ? 'w-16' : 'w-[228px]'
  const label = NAV.find((i) => i.id === screen)?.label
  useScreenTitle(label)

  const asideRef = useRef<HTMLElement>(null)
  const menuButtonRef = useRef<HTMLButtonElement>(null)
  const wasOpen = useRef(false)

  // On narrow screens the drawer covers the page, and the page behind it is
  // made inert (see the content wrapper below) so Tab cannot reach it. That
  // means focus has to be moved deliberately: into the drawer when it opens,
  // and back to the button that opened it when it closes. Without this, the
  // Menu button itself goes inert while still focused and focus is lost to
  // the document body.
  //
  // wasOpen stops the close branch firing on first mount, when mobileOpen is
  // already false and nothing has been opened yet.
  useEffect(() => {
    if (mobileOpen) {
      asideRef.current?.focus()
    } else if (wasOpen.current) {
      menuButtonRef.current?.focus()
    }
    wasOpen.current = mobileOpen
  }, [mobileOpen])

  // Escape closes the drawer. Anything that covers the screen has to be
  // dismissable from the keyboard, or a keyboard user who opens it is stuck.
  useEffect(() => {
    if (!mobileOpen) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setMobileOpen(false)
    }
    document.addEventListener('keydown', onKeyDown)
    return () => document.removeEventListener('keydown', onKeyDown)
  }, [mobileOpen])

  const userLine = [user?.jobTitle, user?.department && formatDepartment(user.department)]
    .filter(Boolean)
    .join(' · ')

  return (
    // on wider screens the shell fills the window and the content card
    // scrolls; on phones the page scrolls as a whole
    <div className="flex min-h-screen flex-col bg-paper text-ink md:h-screen">
      {/* inert while the drawer is open, like the page content: it sits
          outside the drawer, so Shift+Tab from the drawer's first control
          would otherwise land here and focus would escape the open menu */}
      <a
        href="#main"
        inert={mobileOpen}
        className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:rounded focus:border-2 focus:border-[var(--color-focus)] focus:bg-white focus:px-3 focus:py-2 focus:text-sm focus:font-semibold"
      >
        Skip to main content
      </a>

      {/* SC 4.1.3 — navigating in an SPA is silent for screen reader users.
          This region stays mounted for the life of the shell, so only its
          text changes, and that change is what gets announced. */}
      <div aria-live="polite" className="sr-only">
        {label} screen
      </div>

      <div className="flex min-h-0 flex-1">
        <aside
          ref={asideRef}
          tabIndex={-1}
          aria-label="Sidebar"
          className={
            'fixed inset-y-0 left-0 z-40 flex shrink-0 flex-col overflow-y-auto bg-paper ' +
            'transition-all duration-200 md:static md:translate-x-0 ' +
            width + ' ' +
            (mobileOpen ? 'translate-x-0 shadow-xl md:shadow-none' : '-translate-x-full')
          }
        >
          <div
            className={
              'flex gap-2 px-3 pb-2 pt-4 ' +
              (collapsed ? 'flex-col items-center' : 'items-center justify-between')
            }
          >
            <div className="flex min-w-0 items-center gap-2.5">
              <span
                aria-hidden="true"
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg bg-brand text-sm font-bold text-white"
              >
                N
              </span>
              {!collapsed && (
                <p className="truncate font-wordmark text-base font-bold tracking-tight text-ink">
                  NexaKnow
                </p>
              )}
            </div>
            <button
              type="button"
              onClick={() => setCollapsed((c) => !c)}
              aria-expanded={!collapsed}
              aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              className="inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg text-muted hover:bg-brand-soft hover:text-ink md:min-h-9 md:min-w-9"
            >
              {collapsed ? <PanelLeftOpen size={18} /> : <PanelLeftClose size={18} />}
            </button>
          </div>

          <nav aria-label="Main" className="px-2 py-2">
            <ul className="flex flex-col gap-0.5">
              {items.map((item) => {
                const current = screen === item.id
                const Icon = item.Icon
                return (
                  <li key={item.id}>
                    <button
                      type="button"
                      aria-current={current ? 'page' : undefined}
                      title={collapsed ? item.label : undefined}
                      onClick={() => {
                        onNavigate(item.id)
                        setMobileOpen(false)
                      }}
                      className={
                        'flex min-h-11 w-full items-center gap-3 rounded-lg px-3 py-2 text-left text-sm md:min-h-9 ' +
                        (collapsed ? 'justify-center ' : '') +
                        (current
                          ? 'bg-brand-soft font-semibold text-ink'
                          : 'text-ink hover:bg-brand-soft')
                      }
                    >
                      <Icon size={16} aria-hidden="true" className="shrink-0 text-muted" />
                      {collapsed ? (
                        <span className="sr-only">{item.label}</span>
                      ) : (
                        <span>{item.label}</span>
                      )}
                    </button>
                  </li>
                )
              })}
            </ul>
          </nav>

          {/* the signed-in person, moved from the old top header */}
          <div
            className={
              'mt-auto flex flex-col gap-3 border-t border-card-border px-3 py-4 ' +
              (collapsed ? 'items-center' : '')
            }
          >
            <div className="flex min-w-0 items-center gap-2.5">
              <Avatar name={user?.name} />
              {/* collapsed, the details stay available to screen readers */}
              <div className={collapsed ? 'sr-only' : 'min-w-0'}>
                <p className="truncate text-sm font-semibold leading-tight">{user?.name}</p>
                {/* job title is profile data from the backend; the badge
                    below shows the security role */}
                {userLine && <p className="truncate text-[13px] text-muted">{userLine}</p>}
              </div>
            </div>
            {user && (
              <div className={collapsed ? 'sr-only' : ''}>
                <RoleBadge role={user.role} />
              </div>
            )}
            <button
              type="button"
              onClick={signOut}
              title={collapsed ? 'Sign out' : undefined}
              className={
                'inline-flex min-h-11 items-center gap-2 rounded-lg border border-line px-3 text-sm text-ink hover:bg-brand-soft md:min-h-9 ' +
                (collapsed ? 'justify-center' : 'self-start')
              }
            >
              <LogOut size={16} aria-hidden="true" className="shrink-0" />
              {collapsed ? <span className="sr-only">Sign out</span> : <span>Sign out</span>}
            </button>
          </div>
        </aside>

        {/* A plain div, not a button. As a full-screen button it sat in the tab
            order as one enormous control with nothing visible to look at.
            Keyboard users dismiss the drawer with Escape instead, so this only
            has to serve the mouse. */}
        {mobileOpen && (
          <div
            aria-hidden="true"
            onClick={() => setMobileOpen(false)}
            className="fixed inset-0 z-30 bg-ink/30 md:hidden"
          />
        )}

        {/* inert while the drawer is open: SC 2.4.11. Tabbing past the last nav
            item used to move focus into this content, which the overlay covers
            completely, so the focused element was invisible. */}
        <div className="flex min-w-0 flex-1 flex-col" inert={mobileOpen}>
          <header className="flex items-center gap-3 px-3 pt-3 md:hidden">
            <button
              type="button"
              ref={menuButtonRef}
              onClick={() => setMobileOpen(true)}
              aria-expanded={mobileOpen}
              className="inline-flex min-h-11 items-center gap-2 rounded-lg border border-line bg-card px-3 text-sm font-semibold text-ink hover:bg-brand-soft"
            >
              <Menu size={18} aria-hidden="true" />
              Menu
            </button>

            <p className="min-w-0 flex-1 truncate text-base font-semibold">{label}</p>

            <Avatar name={user?.name} />
          </header>

          <main
            id="main"
            tabIndex={-1}
            className="m-3 min-w-0 flex-1 rounded-[10px] border border-card-border bg-card p-4 md:overflow-y-auto md:p-6"
          >
            {children}
          </main>
        </div>
      </div>
    </div>
  )
}
