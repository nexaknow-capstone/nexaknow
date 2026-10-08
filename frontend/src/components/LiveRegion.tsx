type LiveRegionProps = {
  children: React.ReactNode
  /** 'polite' waits for a pause; 'assertive' interrupts. */
  urgency?: 'polite' | 'assertive'
  label?: string
}

export function LiveRegion({
  children,
  urgency = 'polite',
  label,
}: LiveRegionProps) {
  return (
    <div
      role={urgency === 'assertive' ? 'alert' : 'log'}
      aria-live={urgency}
      aria-relevant="additions"
      aria-label={label}
    >
      {children}
    </div>
  )
}