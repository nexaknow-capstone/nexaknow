import { Chat } from './screens/Chat'

function App() {
  return (
    <div className="min-h-screen bg-paper text-ink p-8">
      <h1 className="font-wordmark text-4xl font-bold text-brand tracking-tight">
        NexaKnow
      </h1>
      <p className="text-muted mt-2 mb-8">Secure Enterprise AI Copilot</p>

      <Chat />
    </div>
  )
}

export default App