type ButtonProps = {
  children: React.ReactNode
  onClick?: () => void
  variant?: 'primary' | 'secondary'
  type?: 'button' | 'submit'
  disabled?: boolean
}

export function Button({
  children,
  onClick,
  variant = 'primary',
  type = 'button',
  disabled = false,
}: ButtonProps) {
  const base =
    'inline-flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-semibold min-h-11 ' +
    'disabled:cursor-not-allowed disabled:opacity-60'

  // one filled graphite button per screen; everything else is a text
  // button with a thin border
  const styles =
    variant === 'primary'
      ? 'bg-brand text-white hover:bg-brand-hover'
      : 'bg-transparent text-ink border border-line hover:bg-brand-soft'

  return (
    <button type={type} onClick={onClick} disabled={disabled} className={`${base} ${styles}`}>
      {children}
    </button>
  )
}
