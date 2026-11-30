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
  const width = collapsed ? 'w-16' : 'w-60'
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

  return (
    <div className="flex min-h-screen bg-paper text-ink">
      <a
        href="#main"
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

      <aside
        ref={asideRef}
        tabIndex={-1}
        aria-label="Sidebar"
        className={
          'fixed inset-y-0 left-0 z-40 shrink-0 border-r border-line bg-white ' +
          'transition-all duration-200 md:static md:translate-x-0 ' +
          width + ' ' +
          (mobileOpen ? 'translate-x-0' : '-translate-x-full')
        }
      >
        <div className="flex items-center justify-between border-b border-line px-3 py-4">
          {!collapsed && (
            <div className="min-w-0">
              <p className="font-wordmark text-xl font-bold tracking-tight text-brand">
                NexaKnow
              </p>
              <p className="mt-0.5 truncate text-xs text-faint">
                Secure Enterprise AI Copilot
              </p>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-expanded={!collapsed}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="rounded border border-line px-2 py-1 text-xs text-muted hover:bg-paper"
          >
            {collapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
        </div>

        <nav aria-label="Main" className="p-2">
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
                      'flex w-full items-center gap-3 rounded px-3 py-2 text-left text-sm ' +
                      (collapsed ? 'justify-center ' : '') +
                      (current
                        ? 'bg-brand-soft font-semibold text-brand'
                        : 'text-ink hover:bg-paper')
                    }
                  >
                    <Icon size={16} aria-hidden="true" className="shrink-0" />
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
        <header className="flex items-center justify-between gap-4 border-b border-line bg-white px-4 py-3">
          <button
            type="button"
            ref={menuButtonRef}
            onClick={() => setMobileOpen(true)}
            aria-expanded={mobileOpen}
            className="rounded border border-line px-3 py-1.5 text-sm md:hidden"
          >
            Menu
          </button>

          <p className="truncate text-sm font-semibold">{label}</p>

          <div className="flex items-center gap-3">
            <div className="hidden text-right sm:block">
              <p className="text-sm font-semibold leading-tight">{user?.name}</p>
              {/* job title is profile data from the backend; the badge
                  beside it shows the security role */}
              <p className="text-xs text-muted">
                {[user?.jobTitle, user?.department && formatDepartment(user.department)].filter(Boolean).join(' · ')}
              </p>
            </div>
            {user && <RoleBadge role={user.role} />}
            <button
              type="button"
              onClick={signOut}
              className="rounded border border-line px-3 py-1.5 text-sm hover:bg-paper"
            >
              Sign out
            </button>
          </div>
        </header>

        <main id="main" tabIndex={-1} className="min-w-0 flex-1 p-4 md:p-6">
          {children}
        </main>
      </div>
    </div>
  )
}
