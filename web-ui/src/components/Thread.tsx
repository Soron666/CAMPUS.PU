import React from 'react'
import type { Message } from '../types'
import { renderAnswer } from '../utils/markdown'

interface ThreadProps {
  messages: Message[]
  onSources?: (sources: any[]) => void
  onCitationClick?: (label: string) => void
}

export const Thread: React.FC<ThreadProps> = ({ messages, onSources, onCitationClick }) => {
  const handleCitationClick = (e: React.MouseEvent) => {
    const target = e.target as HTMLElement
    if (target.classList.contains('cite')) {
      const label = target.getAttribute('data-label')
      if (label && onCitationClick) {
        onCitationClick(label)
      }
    }
  }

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
                <span className="bot-tag">{msg.streaming ? 'writing…' : ''}</span>
                <span className="msg-time">{new Date(msg.createdAt).toLocaleTimeString()}</span>
              </div>
              <div
                className="answer"
                onClick={handleCitationClick}
                dangerouslySetInnerHTML={{ __html: renderAnswer(msg.content) }}
              />
              {msg.sources && msg.sources.length > 0 && (
                <div className="sources open">
                  <div className="sources-head">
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
