import React from 'react'
import type { User } from '../types'

export type PanelKind = 'account' | 'pupa' | 'teach' | 'taught' | 'model'

interface TopbarProps {
  onMenuClick: () => void
  modeLabel: string
  isSignedIn: boolean
  user: User | null
  onSignIn: () => void
  onThemeToggle: () => void
  theme: 'light' | 'dark' | 'system'
  onOpenPanel: (kind: PanelKind) => void
  sidebarCollapsed: boolean
}

export const Topbar: React.FC<TopbarProps> = ({
  onMenuClick, modeLabel, isSignedIn, user, onSignIn, onThemeToggle, theme, onOpenPanel, sidebarCollapsed,
}) => {
  const [clock, setClock] = React.useState(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }))
  const [live, setLive] = React.useState<'unknown' | 'live' | 'stale' | 'dead'>('unknown')

  React.useEffect(() => {
    const timer = setInterval(() => {
      setClock(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }))
    }, 60000)
    return () => clearInterval(timer)
  }, [])

  React.useEffect(() => {
    const poll = async () => {
      try {
        const res = await fetch('/api/live', { headers: { Accept: 'application/json' } })
        const data = await res.json()
        if (data.live === true) setLive('live')
        else if (data.live === false) setLive('stale')
        else setLive('dead')
      } catch {
        setLive('dead')
      }
    }
    poll()
    const timer = setInterval(poll, 10000)
    return () => clearInterval(timer)
  }, [])

  const liveClass = live === 'live' ? 'live-bar live' : live === 'stale' ? 'live-bar stale' : 'live-bar'

  return (
    <header className="topbar">
      <button className="icon-btn menu-btn" onClick={onMenuClick} title="Menu" aria-label="Open menu">
        &#9776;
      </button>
      <button className="icon-btn" onClick={() => { setSidebarCollapsed(c => !c) }} title="Collapse sidebar" aria-label="Collapse sidebar">
        &#9776;
      </button>
      <div className="topbar-title">
        <strong>CAMPUS.PU</strong>
        <span>{modeLabel || 'local corpus · Gemini'}</span>
      </div>
      <div className="topbar-right">
        <span className="pill" id="clock" title="Current date and time">{clock}</span>
        <button className="theme-btn" id="themeBtn" onClick={onThemeToggle} title="Switch the theme" aria-label="Switch between light and dark mode">
          <svg id="themeIcon" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            {theme === 'dark' ? (
              <>
                <circle cx="12" cy="12" r="5"/>
                <path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"/>
              </>
            ) : (
              <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/>
            )}
          </svg>
        </button>
        <button className="mini-btn" id="modelBtn" title="Choose the AI model (Gemini API key)" onClick={() => onOpenPanel('model')}>AI model</button>
        <button className="mini-btn" id="teachItBtn" title="Teach it something it does not know" onClick={() => onOpenPanel('teach')}>Teach it</button>
        <button className="mini-btn" id="teachBtn" title="Everything you have taught it" onClick={() => onOpenPanel('taught')}>What I taught it</button>
        <button className="mini-btn" id="pupaBtn" title="What PUPA knows about you, your reminders and what matters" onClick={() => onOpenPanel('pupa')}>PUPA</button>
        {!isSignedIn ? (
          <button className="mini-btn primary" id="accountBtn" title="Your account and your connections" onClick={onSignIn}>
            Sign in
          </button>
        ) : (
          <button className="mini-btn primary" id="accountBtn" title="Your account" onClick={() => onOpenPanel('account')}>
            {user?.name || 'Account'}
          </button>
        )}
        <span className={liveClass} id="liveBar" role="status" aria-live="polite">
          <span className="live-dot" id="liveDot" aria-hidden="true"></span>
          <span className="live-text" id="liveText">{live === 'live' ? 'live' : live === 'stale' ? 'stale' : 'offline'}</span>
        </span>
      </div>
    </header>
  )
}
