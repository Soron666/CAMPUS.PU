import React from 'react'
import type { Source } from '../types'

interface SourcesDrawerProps {
  open: boolean
  onClose: () => void
  sources: Source[]
  onSelectSource: (source: Source) => void
}

export const SourcesDrawer: React.FC<SourcesDrawerProps> = ({ open, onClose, sources, onSelectSource }) => {
  if (!open) return null

  const src = sources[0]

  return (
    <>
      <div className="scrim on" onClick={onClose}></div>
      <aside className="drawer open" aria-hidden="false">
        <div className="drawer-head">
          <div>
            <div className="drawer-kicker">Source {src?.label || ''}</div>
            <div className="drawer-title">{src?.document || src?.title || 'Source'}</div>
          </div>
          <button className="icon-btn" onClick={onClose} title="Close" aria-label="Close">
            &times;
          </button>
        </div>
        <div className="drawer-body">
          {src ? (
            <>
              <h4>The passage</h4>
              <div className="quote">{src.snippet}</div>
              <div className="drawer-meta">
                {src.section && <>Section: {src.section}<br /></>}
                {src.locator && <>Locator: {src.locator}<br /></>}
                {src.authority && <>Authority: {src.authority}<br /></>}
                {src.page && <>Page {src.page}<br /></>}
                {src.url && (
                  <a href={src.url} target="_blank" rel="noopener noreferrer">
                    {src.url}
                  </a>
                )}
              </div>
              {src.alt_urls && src.alt_urls.length > 0 && (
                <>
                  <h4>Also at</h4>
                  <div className="drawer-meta">
                    {src.alt_urls.map((url, i) => (
                      <a key={i} href={url} target="_blank" rel="noopener noreferrer">
                        {url}
                      </a>
                    ))}
                  </div>
                </>
              )}
            </>
          ) : (
            <p style={{ color: 'var(--text-muted)', textAlign: 'center', padding: '40px 20px' }}>
              No source selected
            </p>
          )}
        </div>
      </aside>
    </>
  )
}
