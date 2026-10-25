import { useId, useRef, useState } from 'react'
import { CheckCircle2, FileText, Loader2, Plus, Upload, UploadCloud, X } from 'lucide-react'
import { uploadDocument, type AccessRule, type DocumentSummary } from '../api/documents'
import { useAuth } from '../auth/useAuth'
import type { Role } from '../auth/context'
import { Button } from './Button'
import {
  ACCEPTED_EXTENSIONS,
  STATUS_LABELS,
  checkFile,
  describeUploadError,
  formatSize,
  normalizeDepartment,
  type LoadProblem,
} from '../screens/documentDisplay'

type RuleRow = {
  key: number
  effect: AccessRule['effect']
  subjectType: 'role' | 'department'
  subjectValue: string
}

const ROLE_OPTIONS: { value: Role; label: string }[] = [
  { value: 'super_admin', label: 'Super Admins' },
  { value: 'manager', label: 'Managers' },
  { value: 'employee', label: 'Employees' },
]

// the same field look as components/Input.tsx
const FIELD = 'min-h-11 w-full rounded border border-line bg-white px-3 text-sm text-ink'
const LABEL = 'text-sm font-semibold text-ink'
// the file input is visually hidden but focusable; its visible stand-in
// shows the keyboard focus ring instead
const PEER_FOCUS =
  'peer-focus-visible:outline peer-focus-visible:outline-2 ' +
  'peer-focus-visible:outline-offset-2 peer-focus-visible:outline-focus'

type Outcome =
  | { kind: 'idle' }
  | { kind: 'uploading' }
  | { kind: 'done'; document: DocumentSummary }
  | { kind: 'failed'; problem: LoadProblem }

function extensionOf(name: string): string {
  const dot = name.lastIndexOf('.')
  return dot >= 0 ? name.slice(dot + 1).toUpperCase() : ''
}

/**
 * Uploads a document to POST /documents (docs/decisions/0013, 0016).
 *
 * Shown only to Super Admins and Managers, but the backend decides: it
 * checks the uploader, the department and every rule, scans the file and
 * sets the status. Access rules are explicit; none are added by default, so
 * a document without rules is visible to nobody else (deny by default).
 * A Manager may only upload into, and write rules for, their own department.
 */
export function UploadForm({ onUploaded }: { onUploaded: (document: DocumentSummary) => void }) {
  const { user, getToken, signOut } = useAuth()
  const isSuperAdmin = user?.role === 'super_admin'
  const ownDepartment = normalizeDepartment(user?.department ?? '')

  const id = useId()
  const fileId = `${id}-file`
  const fileHintId = `${id}-file-hint`
  const fileErrorId = `${id}-file-error`
  const fileRef = useRef<HTMLInputElement>(null)
  const nextKey = useRef(0)
  const [file, setFile] = useState<File | null>(null)
  const [fileError, setFileError] = useState<string | null>(null)
  const [dragging, setDragging] = useState(false)
  const [department, setDepartment] = useState(ownDepartment)
  const [rules, setRules] = useState<RuleRow[]>([])
  const [formError, setFormError] = useState<string | null>(null)
  const [outcome, setOutcome] = useState<Outcome>({ kind: 'idle' })

  const owningDepartment = isSuperAdmin ? normalizeDepartment(department) : ownDepartment

  // a chosen or dropped file is checked at once, so problems show inline
  // before anything is sent; the backend checks it again
  function selectFile(selected: File | null) {
    setFile(selected)
    setFileError(selected ? checkFile(selected) : null)
    setOutcome({ kind: 'idle' })
  }

  function clearFile() {
    selectFile(null)
    if (fileRef.current) fileRef.current.value = ''
  }

  function onDrop(event: React.DragEvent) {
    event.preventDefault()
    setDragging(false)
    const dropped = event.dataTransfer.files
    if (dropped.length > 1) {
      setFileError('Drop one file at a time.')
      return
    }
    if (dropped.length === 1) selectFile(dropped[0])
  }

  function addRule() {
    setRules((current) => [
      ...current,
      { key: nextKey.current++, effect: 'allow', subjectType: 'department', subjectValue: owningDepartment },
    ])
  }

  function updateRule(key: number, change: Partial<RuleRow>) {
    setRules((current) =>
      current.map((rule) => (rule.key === key ? { ...rule, ...change } : rule))
    )
  }

  function removeRule(key: number) {
    setRules((current) => current.filter((rule) => rule.key !== key))
  }

  // the request's rules: department values normalized; a Manager's are
  // always their own department, which is all the backend allows them
  function requestRules(): AccessRule[] {
    return rules.map((rule) => ({
      effect: rule.effect,
      subjectType: rule.subjectType,
      subjectValue:
        rule.subjectType === 'role'
          ? rule.subjectValue
          : isSuperAdmin
            ? normalizeDepartment(rule.subjectValue)
            : ownDepartment,
    }))
  }

  async function submit(event: React.FormEvent) {
    event.preventDefault()
    const problemWithFile = checkFile(file)
    setFileError(problemWithFile)
    const accessRules = requestRules()
    const problem = problemWithFile
      ? null
      : !owningDepartment
        ? 'Enter the department that owns the document.'
        : accessRules.some((rule) => !rule.subjectValue)
          ? 'Complete or remove each access rule.'
          : null
    setFormError(problem)
    if (problemWithFile || problem || !file) return

    setOutcome({ kind: 'uploading' })
    try {
      const document = await uploadDocument(getToken, { file, owningDepartment, accessRules })
      clearFile()
      setRules([])
      setOutcome({ kind: 'done', document })
      onUploaded(document)
    } catch (error: unknown) {
      setOutcome({ kind: 'failed', problem: describeUploadError(error) })
    }
  }

  const busy = outcome.kind === 'uploading'

  return (
    <form onSubmit={submit} className="rounded-md border border-line bg-white" noValidate>
      <div className="border-b border-line px-5 py-4">
        <h3 className="font-semibold">Upload a document</h3>
        <p className="mt-1 text-sm text-muted">
          Every file is scanned for malware before it is stored.
          {isSuperAdmin
            ? ' Your uploads are approved immediately.'
            : ' A Super Admin reviews your upload before it becomes available.'}
        </p>
      </div>

      <div className="flex flex-col gap-6 px-5 py-5">
        {/* file */}
        <div>
          <label htmlFor={fileId} className={LABEL}>File</label>
          <div
            className="relative mt-2"
            onDragEnter={(e) => { e.preventDefault(); setDragging(true) }}
            onDragOver={(e) => e.preventDefault()}
            onDragLeave={(e) => {
              if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false)
            }}
            onDrop={onDrop}
          >
            <input
              id={fileId}
              ref={fileRef}
              type="file"
              accept={ACCEPTED_EXTENSIONS.join(',')}
              onChange={(e) => selectFile(e.target.files?.[0] ?? null)}
              aria-describedby={fileError ? `${fileHintId} ${fileErrorId}` : fileHintId}
              aria-invalid={fileError ? true : undefined}
              className="peer sr-only"
            />
            {file ? (
              <div
                className={`flex flex-wrap items-center gap-3 rounded-md border px-4 py-3 ${
                  dragging ? 'border-brand bg-brand-soft' : fileError ? 'border-deny bg-white' : 'border-line bg-paper'
                } ${PEER_FOCUS}`}
              >
                <FileText size={20} aria-hidden="true" className="shrink-0 text-brand" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-semibold text-ink">{file.name}</p>
                  <p className="text-xs text-muted">
                    {formatSize(file.size)}
                    {extensionOf(file.name) && ` · ${extensionOf(file.name)}`}
                  </p>
                </div>
                <label
                  htmlFor={fileId}
                  className="inline-flex min-h-11 cursor-pointer items-center rounded-md border border-line bg-white px-3 text-sm font-semibold text-ink hover:bg-paper"
                >
                  Replace
                </label>
                <button
                  type="button"
                  onClick={clearFile}
                  aria-label="Remove selected file"
                  className="inline-flex min-h-11 items-center gap-1 rounded-md px-3 text-sm font-semibold text-deny hover:bg-white"
                >
                  <X size={16} aria-hidden="true" />
                  Remove
                </button>
              </div>
            ) : (
              <label
                htmlFor={fileId}
                className={`flex cursor-pointer flex-col items-center justify-center gap-2 rounded-md border-2 border-dashed px-6 py-8 text-center transition-colors ${
                  dragging
                    ? 'border-brand bg-brand-soft'
                    : fileError
                      ? 'border-deny bg-white'
                      : 'border-line bg-paper hover:border-brand hover:bg-brand-soft'
                } ${PEER_FOCUS}`}
              >
                <UploadCloud size={28} aria-hidden="true" className="text-brand" />
                <span className="text-sm font-semibold text-ink">
                  {dragging ? 'Drop the file to select it' : (
                    <>Drag a file here, or <span className="text-brand underline">browse</span></>
                  )}
                </span>
              </label>
            )}
          </div>
          <p id={fileHintId} className="mt-2 text-xs text-muted">
            PDF, TXT, CSV, DOCX, XLSX or PPTX · up to 25 MB · one file at a time
          </p>
          {fileError && (
            <p id={fileErrorId} role="alert" className="mt-1 text-sm text-deny">{fileError}</p>
          )}
          {/* announces the selection to screen readers */}
          <p className="sr-only" aria-live="polite">
            {file && !fileError ? `Selected ${file.name}, ${formatSize(file.size)}.` : ''}
          </p>
        </div>

        {/* department */}
        <div className="max-w-sm">
          <label htmlFor={`${id}-department`} className={LABEL}>Owning department</label>
          {isSuperAdmin ? (
            <input
              id={`${id}-department`}
              value={department}
              onChange={(e) => setDepartment(e.target.value)}
              maxLength={255}
              autoComplete="off"
              aria-describedby={`${id}-department-hint`}
              className={`mt-2 ${FIELD}`}
            />
          ) : (
            <input
              id={`${id}-department`}
              value={ownDepartment}
              readOnly
              aria-describedby={`${id}-department-hint`}
              className={`mt-2 ${FIELD} bg-paper text-muted`}
            />
          )}
          <p id={`${id}-department-hint`} className="mt-1 text-xs text-muted">
            {isSuperAdmin
              ? 'Lowercase department id, for example finance.'
              : 'Managers upload into their own department.'}
          </p>
        </div>

        {/* access rules */}
        <fieldset>
          <legend className={LABEL}>Who can see it once approved</legend>
          <p className="mt-1 text-xs text-muted">
            Access is denied by default; a deny rule overrides an allow rule.
            {!isSuperAdmin && ' You can add rules for your own department.'}
          </p>

          {rules.length === 0 ? (
            <p className="mt-3 rounded-md border border-dashed border-line px-4 py-3 text-sm text-muted">
              No access rules: nobody else can see this document until rules are added.
            </p>
          ) : (
            <ul className="mt-3 flex flex-col gap-2">
              {rules.map((rule, index) => (
                <li
                  key={rule.key}
                  className="grid grid-cols-1 items-center gap-2 rounded-md border border-line bg-paper p-2 sm:grid-cols-[8rem_9rem_minmax(0,1fr)_auto]"
                >
                  <select
                    aria-label={`Rule ${index + 1} effect`}
                    value={rule.effect}
                    onChange={(e) => updateRule(rule.key, { effect: e.target.value as AccessRule['effect'] })}
                    className={FIELD}
                  >
                    <option value="allow">Allow</option>
                    <option value="deny">Deny</option>
                  </select>
                  {isSuperAdmin ? (
                    <select
                      aria-label={`Rule ${index + 1} applies to`}
                      value={rule.subjectType}
                      onChange={(e) => {
                        const subjectType = e.target.value as RuleRow['subjectType']
                        updateRule(rule.key, {
                          subjectType,
                          subjectValue: subjectType === 'role' ? 'employee' : owningDepartment,
                        })
                      }}
                      className={FIELD}
                    >
                      <option value="department">Department</option>
                      <option value="role">Role</option>
                    </select>
                  ) : (
                    <span className="px-3 text-sm text-ink">Department</span>
                  )}
                  {rule.subjectType === 'role' ? (
                    <select
                      aria-label={`Rule ${index + 1} role`}
                      value={rule.subjectValue}
                      onChange={(e) => updateRule(rule.key, { subjectValue: e.target.value })}
                      className={FIELD}
                    >
                      {ROLE_OPTIONS.map((role) => (
                        <option key={role.value} value={role.value}>{role.label}</option>
                      ))}
                    </select>
                  ) : isSuperAdmin ? (
                    <input
                      aria-label={`Rule ${index + 1} department`}
                      value={rule.subjectValue}
                      onChange={(e) => updateRule(rule.key, { subjectValue: e.target.value })}
                      maxLength={255}
                      autoComplete="off"
                      placeholder="department id"
                      className={FIELD}
                    />
                  ) : (
                    <span className="px-3 text-sm font-semibold text-ink">{ownDepartment}</span>
                  )}
                  <button
                    type="button"
                    aria-label={`Remove rule ${index + 1}`}
                    onClick={() => removeRule(rule.key)}
                    className="inline-flex min-h-11 min-w-11 items-center justify-center justify-self-end rounded-md text-muted hover:bg-white hover:text-deny"
                  >
                    <X size={18} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          )}
          <div className="mt-3">
            <Button variant="secondary" onClick={addRule}>
              <Plus size={16} aria-hidden="true" />
              Add access rule
            </Button>
          </div>
        </fieldset>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-5 py-4">
        <div className="min-w-0 flex-1">
          {formError && <p role="alert" className="text-sm text-deny">{formError}</p>}
          {outcome.kind === 'failed' && (
            <div role="alert" className="flex flex-wrap items-center gap-3">
              <p className="text-sm text-deny">{outcome.problem.message}</p>
              {outcome.problem.action === 'sign-in' && (
                <Button variant="secondary" onClick={signOut}>Sign in again</Button>
              )}
            </div>
          )}
          {outcome.kind === 'done' && (
            <p role="status" className="flex items-center gap-2 text-sm text-ok">
              <CheckCircle2 size={16} aria-hidden="true" className="shrink-0" />
              Uploaded “{outcome.document.filename}”: {STATUS_LABELS[outcome.document.status]}.
            </p>
          )}
        </div>
        <Button type="submit" disabled={busy}>
          {busy ? (
            <Loader2 size={16} aria-hidden="true" className="animate-spin" />
          ) : (
            <Upload size={16} aria-hidden="true" />
          )}
          {busy ? 'Uploading…' : 'Upload'}
        </Button>
      </div>
    </form>
  )
}
