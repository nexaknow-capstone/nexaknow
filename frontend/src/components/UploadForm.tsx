import { useRef, useState } from 'react'
import { Button } from './Button'
import { mockApi } from '../api/mock'
import type { UploadResult } from '../api/types'
import { useAuth } from '../auth/useAuth'

const DEPARTMENTS = ['All', 'Finance', 'IT', 'Operations', 'HR']

const FILE_BUTTON =
  'inline-flex min-h-11 cursor-pointer items-center rounded-md ' +
  'border border-brand px-4 text-sm font-semibold text-brand ' +
  'hover:bg-brand-soft'

export function UploadForm({ onUploaded }: { onUploaded: () => void }) {
  const { user } = useAuth()
  const fileRef = useRef<HTMLInputElement>(null)
  const [fileName, setFileName] = useState<string | null>(null)
  const [department, setDepartment] = useState(user?.department ?? 'All')
  const [sensitivity, setSensitivity] = useState<
    'general' | 'internal' | 'confidential'
  >('internal')
  const [busy, setBusy] = useState(false)
  const [result, setResult] = useState<UploadResult | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    const file = fileRef.current?.files?.[0]
    if (!file) {
      setResult({ id: '', name: '', status: 'failed', message: 'Choose a file first.' })
      return
    }

    setBusy(true)
    setResult(null)
    const outcome = await mockApi.uploadDocument(
      { file, department, sensitivity },
      { role: user?.role ?? 'employee', department: user?.department ?? '' }
    )
    setResult(outcome)
    setBusy(false)
    if (outcome.status !== 'failed') {
      if (fileRef.current) fileRef.current.value = ''
      setFileName(null)
      onUploaded()
    }
  }

  return (
    <form onSubmit={submit} className="rounded-md border border-line bg-white p-4">
      <h3 className="font-semibold">Add a document</h3>
      <p className="mt-1 text-sm text-muted">
        Classification decides who can retrieve this document in chat.
      </p>

      <div className="mt-4 flex flex-wrap items-end gap-4">
        <div className="flex flex-col gap-1">
          <span className="text-sm font-semibold">File</span>
          <label htmlFor="file" className={FILE_BUTTON}>
            {fileName ?? 'Choose file…'}
            <input
              id="file"
              ref={fileRef}
              type="file"
              accept=".pdf,.docx,.txt,.md"
              onChange={(e) => setFileName(e.target.files?.[0]?.name ?? null)}
              className="sr-only"
            />
          </label>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="department" className="text-sm font-semibold">
            Department
          </label>
          <select
            id="department"
            value={department}
            onChange={(e) => setDepartment(e.target.value)}
            className="min-h-11 rounded border border-line px-2 text-sm"
          >
            {DEPARTMENTS.map((d) => (
              <option key={d} value={d}>{d}</option>
            ))}
          </select>
        </div>

        <div className="flex flex-col gap-1">
          <label htmlFor="sensitivity" className="text-sm font-semibold">
            Sensitivity
          </label>
          <select
            id="sensitivity"
            value={sensitivity}
            onChange={(e) => setSensitivity(e.target.value as typeof sensitivity)}
            className="min-h-11 rounded border border-line px-2 text-sm"
          >
            <option value="general">General — everyone</option>
            <option value="internal">Internal — department only</option>
            <option value="confidential">Confidential — managers only</option>
          </select>
        </div>

        <Button type="submit">{busy ? 'Uploading…' : 'Upload'}</Button>
      </div>

      <div role="status" aria-live="polite" className="mt-3 text-sm">
        {busy && <span className="text-muted">Uploading…</span>}
        {result && (
          <span className={result.status === 'failed' ? 'text-deny' : 'text-ok'}>
            {result.message}
          </span>
        )}
      </div>
    </form>
  )
}
