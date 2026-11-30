import { useEffect, useState } from 'react'
import { Check, Save } from 'lucide-react'
import { getMyProfile, setMyJobTitle, type Profile as ProfileData } from '../api/profile'
import { ApiError } from '../api/http'
import { useAuth } from '../auth/useAuth'
import { Button } from '../components/Button'
import { Input } from '../components/Input'
import { ROLE_LABELS } from '../auth/roleLabels'
import { formatDepartment } from './documentDisplay'

// the same limits as the backend's normalize_job_title (docs/decisions/0015);
// the backend checks again
const MAX_TITLE_LENGTH = 100

// U+0000–U+001F and U+007F, as the backend's CONTROL_CHARACTERS
function hasControlCharacter(text: string): boolean {
  return [...text].some((c) => {
    const code = c.codePointAt(0) ?? 0
    return code < 0x20 || code === 0x7f
  })
}

// the backend's fixed validation messages, translated; anything else gets
// generic text
const TITLE_DETAILS: Record<string, string> = {
  'Job title cannot be blank': 'Enter a job title, or leave the field empty to remove it.',
  'Job title is too long': `Use at most ${MAX_TITLE_LENGTH} characters.`,
  'Job title contains invalid characters': 'Remove line breaks and other control characters.',
}

type Load =
  | { kind: 'loading' }
  | { kind: 'ready'; profile: ProfileData }
  | { kind: 'error'; message: string; signIn: boolean }

type Save =
  | { kind: 'idle' }
  | { kind: 'saving' }
  | { kind: 'saved'; note: string | null }
  | { kind: 'failed'; message: string; signIn: boolean }

// trimmed; empty means "remove the title". Returns an error message or the
// value to send
function checkTitle(raw: string): { error: string } | { value: string | null } {
  const title = raw.trim()
  if (title === '') return { value: null }
  if ([...title].length > MAX_TITLE_LENGTH) return { error: TITLE_DETAILS['Job title is too long'] }
  if (hasControlCharacter(title)) return { error: TITLE_DETAILS['Job title contains invalid characters'] }
  return { value: title }
}

function isExpired(error: unknown): boolean {
  return error instanceof ApiError && (error.kind === 'no-token' || error.status === 401)
}

function describeSaveError(error: unknown): string {
  if (isExpired(error)) return 'Your session has expired. Sign in again to save your job title.'
  if (error instanceof ApiError) {
    if (error.kind === 'network') return 'Could not reach the server. Your job title may not have been saved.'
    if (error.status === 403) return 'Only a Super Admin can change job titles.'
    if (error.status === 422 && error.detail && TITLE_DETAILS[error.detail]) {
      return TITLE_DETAILS[error.detail]
    }
  }
  return 'Your job title could not be saved. Please try again.'
}

/**
 * The signed-in user's own profile (docs/decisions/0018). Role and
 * department are shown, never edited: they are security settings managed
 * through provisioning (0007). The job title is display data only (0015);
 * a Super Admin can change their own here, everyone else sees it read-only.
 * The user id sent comes only from GET /identity/me.
 */
export function Profile() {
  const { user, getToken, signOut, refreshUser } = useAuth()
  const [load, setLoad] = useState<Load>({ kind: 'loading' })
  const [attempt, setAttempt] = useState(0)
  const [title, setTitle] = useState('')
  const [invalid, setInvalid] = useState<string | null>(null)
  const [save, setSave] = useState<Save>({ kind: 'idle' })

  useEffect(() => {
    let cancelled = false
    getMyProfile(getToken)
      .then((profile) => {
        if (cancelled) return
        setLoad({ kind: 'ready', profile })
        setTitle(profile.jobTitle ?? '')
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setLoad(
          isExpired(error)
            ? { kind: 'error', message: 'Your session has expired. Sign in again to see your profile.', signIn: true }
            : { kind: 'error', message: 'Could not load your profile. Please try again.', signIn: false }
        )
      })
    return () => {
      cancelled = true
    }
  }, [getToken, attempt])

  if (load.kind === 'loading') {
    return <p className="text-sm text-muted">Loading your profile…</p>
  }

  if (load.kind === 'error') {
    return (
      <div role="alert" className="flex flex-col items-start gap-3">
        <p className="text-sm text-deny">{load.message}</p>
        {load.signIn ? (
          <Button variant="secondary" onClick={signOut}>Sign in again</Button>
        ) : (
          <Button
            variant="secondary"
            onClick={() => {
              setLoad({ kind: 'loading' })
              setAttempt((n) => n + 1)
            }}
          >
            Try again
          </Button>
        )}
      </div>
    )
  }

  const profile = load.profile
  const canEditTitle = profile.role === 'super_admin'
  const saving = save.kind === 'saving'

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    if (saving) return
    const checked = checkTitle(title)
    if ('error' in checked) {
      setInvalid(checked.error)
      setSave({ kind: 'idle' })
      return
    }
    setInvalid(null)
    setSave({ kind: 'saving' })
    let saved: ProfileData
    try {
      saved = await setMyJobTitle(getToken, profile, checked.value)
    } catch (error: unknown) {
      setSave({ kind: 'failed', message: describeSaveError(error), signIn: isExpired(error) })
      return
    }
    setLoad({ kind: 'ready', profile: saved })
    setTitle(saved.jobTitle ?? '')
    // the header reads the signed-in user from the auth context
    let note: string | null = null
    try {
      await refreshUser()
    } catch {
      note = 'Reload the page to see it in the header.'
    }
    setSave({ kind: 'saved', note })
  }

  return (
    <div className="flex max-w-2xl flex-col gap-6">
      <h2 className="text-xl font-semibold">Profile</h2>

      <section aria-labelledby="account-heading" className="rounded-md border border-line bg-white p-5">
        <h3 id="account-heading" className="font-semibold">Account</h3>
        <dl className="mt-3 grid grid-cols-1 gap-4 text-sm sm:grid-cols-2">
          <Field label="Name">{user?.name ?? '—'}</Field>
          <Field label="Email">{user?.email || '—'}</Field>
          <Field label="Job title">{profile.jobTitle ?? 'Not set'}</Field>
          <Field label="Department">{formatDepartment(profile.department)}</Field>
          <Field label="Security role">{ROLE_LABELS[profile.role]}</Field>
        </dl>
        <p className="mt-4 text-xs text-muted">
          Your security role and department decide what you can access. They are managed by a
          Super Admin and cannot be changed here. Your job title is shown to others and never
          changes your access.
        </p>
      </section>

      <section aria-labelledby="title-heading" className="rounded-md border border-line bg-white p-5">
        <h3 id="title-heading" className="font-semibold">Change job title</h3>
        {canEditTitle ? (
          <form onSubmit={submit} noValidate className="mt-3 flex flex-col gap-4">
            <Input
              label="Job title"
              value={title}
              onChange={(value) => {
                setTitle(value)
                setInvalid(null)
              }}
              error={invalid ?? undefined}
              autoComplete="organization-title"
            />
            <p className="-mt-2 text-xs text-muted">
              For example CEO or Finance Lead, up to {MAX_TITLE_LENGTH} characters. Leave it empty
              to remove your title.
            </p>
            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={saving}>
                <Save size={16} aria-hidden="true" />
                {saving ? 'Saving…' : 'Save job title'}
              </Button>
              {save.kind === 'saved' && (
                <p role="status" className="flex items-center gap-2 text-sm text-ok">
                  <Check size={16} aria-hidden="true" className="shrink-0" />
                  Job title saved.{save.note && ` ${save.note}`}
                </p>
              )}
            </div>
            {save.kind === 'failed' && (
              <div role="alert" className="flex flex-wrap items-center gap-3">
                <p className="text-sm text-deny">{save.message}</p>
                {save.signIn && (
                  <Button variant="secondary" onClick={signOut}>Sign in again</Button>
                )}
              </div>
            )}
          </form>
        ) : (
          <p className="mt-2 text-sm text-muted">
            Only a Super Admin can change job titles. Ask your administrator if yours is missing
            or out of date.
          </p>
        )}
      </section>
    </div>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs font-semibold uppercase tracking-wide text-faint">{label}</dt>
      <dd className="mt-0.5 text-ink">{children}</dd>
    </div>
  )
}
