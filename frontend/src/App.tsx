import { Button } from './components/Button'

function App() {
  return (
    <div className="min-h-screen bg-paper text-ink p-8">
      <h1 className="text-3xl font-bold text-brand">NexaKnow</h1>
      <p className="text-muted mt-2">Secure Enterprise AI Copilot</p>

      <div className="mt-8 flex gap-3">
        <Button onClick={() => alert('Primary clicked')}>Sign in</Button>
        <Button variant="secondary" onClick={() => alert('Secondary clicked')}>
          Cancel
        </Button>
      </div>
    </div>
  )
}

export default App