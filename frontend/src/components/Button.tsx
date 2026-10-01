type ButtonProps = {
  children: React.ReactNode
  onClick?: () => void
  variant?: 'primary' | 'secondary'
  type?: 'button' | 'submit'
}

export function Button({
  children,
  onClick,
  variant = 'primary',
  type = 'button',
}: ButtonProps) {
  const base =
    'inline-flex items-center gap-2 rounded-md px-4 py-2 text-sm font-semibold min-h-11'

  const styles =
    variant === 'primary'
      ? 'bg-brand text-white hover:opacity-90'
      : 'bg-white text-ink border border-line hover:bg-paper'

  return (
    <button type={type} onClick={onClick} className={`${base} ${styles}`}>
      {children}
    </button>
  )
}