import React, { useEffect, useRef, useState } from 'react'
import type { Message } from '../types'
import { renderAnswer, decorateCitations } from '../utils/markdown'

interface ThreadProps {
  messages: Message[]
  onSources?: (sources: any[]) => void
  onCitationClick?: (label: string) => void
  /** Called with the last replayed answer element, so PUPA can point at it. */
  onLastAnswer?: (el: HTMLElement | null) => void
}

// The same rule the Python answerer keeps: a note is "already said"
// if the whole note or the note without its parenthetical reason
// appears in the answer text.
function theNoteIsAlreadySaid(note: string, text: string): boolean {
  function plain(value: string): string {
    return String(value == null ? '' : value)
      .toLowerCase()
      .replace(/\([^)]*\)/g, ' ')
      .replace(/[^a-z0-9 ]+/g, ' ')
      .replace(/\s+/g, ' ')
      .trim();
  }
  const said = plain(text)
  if (!said) return false
  const whole = plain(note)
  if (whole && said.indexOf(whole) >= 0) return true
  const core = plain(String(note == null ? '' : note).split('(')[0])
  return !!core && said.indexOf(core) >= 0
}

export const Thread: React.FC<ThreadProps> = ({ messages, onSources, onCitationClick, onLastAnswer }) => {
  const lastAnswerRef = useRef<HTMLDivElement | null>(null)
  // The old app replayed source lists collapsed; each answer can be
  // expanded independently by its Sources button.
  const [openSources, setOpenSources] = useState<Record<string, boolean>>({})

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
                <span className="msg-time">${new Date(msg.createdAt).toLocaleTimeString()}</span>
              </div>
              <div className="bubble">${msg.content}</div>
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
                <span className="msg-time">${new Date(msg.createdAt).toLocaleTimeString()}</span>
              </div>
              {msg.running && msg.stageText ? (
                <div className="stage">
                  <span className="stage-dot"></span>
                  <span className="stage-text">${msg.stageText}</span>
                </div>
              ) : null}
              {msg.failed && msg.error ? (
                <div className="notice notice-refusal">
                  <span className="notice-label">The model backend failed</span>
                  ${msg.error}
                </div>
              ) : (
                <div
                  ref={msg === messages[messages.length - 1] ? lastAnswerRef : undefined}
                  className="answer"
                  onClick={handleCitationClick}
                  dangerouslySetInnerHTML={{ __html: renderAnswer(msg.content) }}
                />
              )}
              {msg.backendNotes && msg.backendNotes.length > 0 && (
                <div className="notice notice-warn">
                  <span className="notice-label">Notes from the backend</span>
                  {msg.backendNotes.map((note, j) => (
                    <div key={j} className="notice-detail">${note}</div>
                  ))}
                </div>
              )}
              {msg.sources && msg.sources.length > 0 && (
                <div className={`sources ${openSources[msg.id] ? 'open' : ''}`}>
                  <button
                    className="sources-head"
                    type="button"
                    aria-expanded={!!openSources[msg.id]}
                    onClick={() => setOpenSources((current) => ({ ...current, [msg.id]: !current[msg.id] }))}
                  >
                    <span className="chev">▶</span> Sources (${msg.sources.length})
                  </button>
                  <div className="sources-list">
                    {msg.sources.map((src, j) => {
                      const personal = (src.authority || '').toLowerCase() === 'personal'
                      return (
                        <button
                          key={src.label || j}
                          className={`source-row ${personal ? 'personal' : ''}`}
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation()
                            onSources?.([src])
                          }}
                        >
                          <span className="src-label">${src.label || 'S' + (j + 1)}</span>
                          <span className="src-body">
                            <span className="src-title">${src.document || src.title || ''}</span>
                            <span className="src-snip">${src.snippet || ''}</span>
                            {personal ? (
                              <span className="src-meta">from your own record</span>
                            ) : src.url ? (
                              <span className="src-meta">${src.url}</span>
                            ) : null}
                          </span>
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}
              {msg.personalNotes && msg.personalNotes.length > 0 && (
                <div className="correction">
                  <div className="correction-title">Your record</div>
                  {msg.personalNotes
                    .filter((note) => !theNoteIsAlreadySaid(note, msg.content || ''))
                    .map((note, j) => (
                      <div key={j} className="correction-note">${note}</div>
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
