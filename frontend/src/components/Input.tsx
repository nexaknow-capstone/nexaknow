import { useId } from 'react'

type InputProps = {
  label: string
  value: string
  onChange: (value: string) => void
  type?: 'text' | 'email' | 'password'
  error?: string
  autoComplete?: string
}

export function Input({
  label,
  value,
  onChange,
  type = 'text',
  error,
  autoComplete,
}: InputProps) {
  const id = useId()
  const errorId = `${id}-error`

  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-semibold text-ink">
        {label}
      </label>
      <input
        id={id}
        type={type}
        value={value}
        autoComplete={autoComplete}
        onChange={(e) => onChange(e.target.value)}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        // 16px text on phones, 14px from the small breakpoint (design guide)
        className="rounded-lg border border-line bg-card px-3 py-2 text-base text-ink min-h-11 sm:text-sm"
      />
      {error && (
        <p id={errorId} className="text-sm text-deny">
          {error}
        </p>
      )}
    </div>
  )
}