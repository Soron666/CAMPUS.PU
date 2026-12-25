import React, { useEffect, useRef } from 'react'
import type { Message } from '../types'
import { renderAnswer } from '../utils/markdown'

interface ThreadProps {
  messages: Message[]
  onSources?: (sources: any[]) => void
  onCitationClick?: (label: string) => void
  /** Called with the last replayed answer element, so PUPA can point at it. */
  onLastAnswer?: (el: HTMLElement | null) => void
}

export const Thread: React.FC<ThreadProps> = ({ messages, onSources, onCitationClick, onLastAnswer }) => {
  const lastAnswerRef = useRef<HTMLDivElement | null>(null)

  const handleCitationClick = (e: React.MouseEvent) => {
    const target = e.target as HTMLElement
    if (target.classList.contains('cite')) {
      const label = target.getAttribute('data-label')
      if (label && onCitationClick) {
        onCitationClick(label)
      }
    }
  }

  // A replay: when the messages change because an old chat was opened,
  // PUPA is shown the last answer in it, exactly as she does when an
  // answer arrives.
  useEffect(() => {
    if (onLastAnswer && messages.length > 0) {
      // Wait for the paint, the way the old setTimeout(300) did.
      const t = window.setTimeout(() => {
        const answers = document.querySelectorAll('.msg-bot .answer')
        onLastAnswer(answers.length ? (answers[answers.length - 1] as HTMLElement) : null)
      }, 300)
      return () => clearTimeout(t)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [messages.length])

  return (
    <div className="thread-content">
      {messages.map((msg) => (
        <div key={msg.id} className={`msg ${msg.role === 'user' ? 'msg-user' : 'msg-bot'}`}>
          {msg.role === 'user' ? (
            <>
              <div className="user-head">
                <span className="msg-time">{new Date(msg.createdAt).toLocaleTimeString()}</span>
              </div>
              <div className="bubble">{msg.content}</div>
            </>
          ) : (
            <>
              <div className="bot-head">
                <span className="bot-mark">PUPA</span>
                <span className="bot-name">PUPA</span>
                {/* Tag under the answer, exactly as the old app painted it:
                    "doing it" while running, "answered"/"not in the corpus"
                    when finished, plus anything the command set. */}
                <span className="bot-tag" data-tag={msg.running ? 'doing-it' : msg.refused ? 'refused' : msg.tag || 'answered'}>
                  {msg.running ? 'doing it' : msg.stageText ? msg.stageText : msg.refused ? 'not in the corpus' : msg.tag ? msg.tag : 'answered'}
                </span>
                <span className="msg-time">{new Date(msg.createdAt).toLocaleTimeString()}</span>
              </div>
              {msg.running && msg.stageText ? (
                <div className="stage">
                  <span className="stage-dot"></span>
                  <span className="stage-text">{msg.stageText}</span>
                </div>
              ) : null}
              <div
                ref={msg === messages[messages.length - 1] ? lastAnswerRef : undefined}
                className="answer"
                onClick={handleCitationClick}
                dangerouslySetInnerHTML={{ __html: renderAnswer(msg.content) }}
              />
              {msg.sources && msg.sources.length > 0 && (
                <div className="sources open">
                  <div className="sources-head" onClick={() => onSources?.(msg.sources!)}>
                    <span className="chev">▶</span> Sources ({msg.sources.length})
                  </div>
                  <div className="sources-list">
                    {msg.sources.map((src, j) => (
                      <div key={j} className="cite" onClick={() => onSources?.([src])}>
                        <span className="cite-label">{src.document || src.title || 'Source'}</span>
                        <span className="cite-snippet">{src.snippet}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}
              {msg.personalNotes && msg.personalNotes.length > 0 && (
                <div className="correction">
                  <div className="correction-title">Your record</div>
                  {msg.personalNotes.map((note, j) => (
                    <div key={j} className="correction-note">{note}</div>
                  ))}
                </div>
              )}
            </>
          )}
        </div>
      ))}
    </div>
  )
}
