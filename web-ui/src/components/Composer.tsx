import React from 'react'

interface ComposerProps {
  inputValue: string
  setInputValue: (v: string) => void
  isStreaming: boolean
  onSend: (e: React.FormEvent) => void
  onStop: () => void
}

export const Composer: React.FC<ComposerProps> = ({
  inputValue,
  setInputValue,
  isStreaming,
  onSend,
  onStop,
}) => {
  const [micOn, setMicOn] = React.useState(false)
  const [speakerOn, setSpeakerOn] = React.useState(false)

  return (
    <div className="composer-wrap">
      <form className="composer" onSubmit={onSend}>
        <button
          className={`voice-btn mic ${micOn ? 'on' : ''}`}
          type="button"
          title="Speak your question"
          aria-label="Speak your question"
          onClick={() => setMicOn(!micOn)}
        >
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <rect x="9" y="2.5" width="6" height="11" rx="3"/>
            <path d="M5 11a7 7 0 0 0 14 0M12 18v3.5"/>
          </svg>
        </button>
        <button className="voice-btn lang" type="button" title="The language the microphone listens for" aria-label="Recognition language: English">
          <span aria-hidden="true">EN</span>
        </button>
        <textarea
          value={inputValue}
          onChange={(e) => setInputValue(e.target.value)}
          rows={1}
          placeholder="Ask about Presidency University…"
          autoComplete="off"
          onKeyDown={(e) => {
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault()
              onSend(e as any)
            }
          }}
        />
        <button
          className={`voice-btn speaker ${speakerOn ? 'speaking' : ''}`}
          type="button"
          title="Read the answers out loud"
          aria-label="Read the answers out loud"
          aria-pressed={speakerOn}
          onClick={() => setSpeakerOn(!speakerOn)}
        >
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M4 9.5h3.5L12 5.5v13L7.5 14.5H4z"/>
            <path d="M16 9a4 4 0 0 1 0 6"/>
            <path d="M18.6 6.4a8 8 0 0 1 0 11.2"/>
          </svg>
        </button>
        <button
          className={`send ${isStreaming ? 'is-stop' : ''}`}
          type="submit"
          title={isStreaming ? 'Stop' : 'Send'}
          aria-label={isStreaming ? 'Stop' : 'Send'}
          onClick={isStreaming ? (e) => { e.preventDefault(); onStop() } : undefined}
        >
          <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
            <path className="send-icon-send" d="M12 4l7 7-1.4 1.4L13 7.8V20h-2V7.8L6.4 12.4 5 11z" fill="currentColor"/>
            <rect className="send-icon-stop" x="7" y="7" width="10" height="10" rx="2" fill="currentColor"/>
          </svg>
          <span className="send-label" aria-hidden="true">{isStreaming ? 'Stop' : 'Send'}</span>
        </button>
      </form>
      <div className="composer-note">
        University answers use official documents; everyday greetings are answered normally.
        When the documents do not cover a question, CAMPUS.PU says so.
      </div>
    </div>
  )
}
