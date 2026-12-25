import React from 'react'
import type { Source } from '../types'

export interface PanelConfig {
  kind: 'source' | 'account' | 'pupa' | 'teach' | 'taught' | 'model'
  kicker: string
  title: string
}

interface DrawerProps {
  open: boolean
  onClose: () => void
  panel: PanelConfig | null
  sources: Source[]
  onSelectSource: (source: Source) => void
  /** Renders the panel body for the non-source panels. */
  children?: React.ReactNode
}

export const Drawer: React.FC<DrawerProps> = ({ open, onClose, panel, sources, onSelectSource, children }) => {
  if (!open || !panel) return null

  const src = sources[0]

  return (
    <>
      <div className="scrim on" onClick={onClose}></div>
      <aside className="drawer open" aria-hidden="false">
        <div className="drawer-head">
          <div>
            <div className="drawer-kicker">{panel.kicker}</div>
            <div className="drawer-title">{panel.title}</div>
          </div>
          <button className="icon-btn" onClick={onClose} title="Close" aria-label="Close">
            &times;
          </button>
        </div>
        <div className="drawer-body">
          {panel.kind === 'source' && src ? (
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
            children
          )}
        </div>
      </aside>
    </>
  )
}
