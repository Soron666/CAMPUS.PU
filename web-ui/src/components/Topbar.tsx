import React from 'react'
import type { User } from '../types'

interface TopbarProps {
  onMenuClick: () => void
  modeLabel: string
  isSignedIn: boolean
  user: User | null
  onSignIn: () => void
  onThemeToggle: () => void
  theme: 'light' | 'dark' | 'system'
}

export const Topbar: React.FC<TopbarProps> = ({ onMenuClick, modeLabel, isSignedIn, user, onSignIn, onThemeToggle, theme }) => {
  const [clock, setClock] = React.useState(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }))

  React.useEffect(() => {
    const timer = setInterval(() => {
      setClock(new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }))
    }, 60000)
    return () => clearInterval(timer)
  }, [])

  return (
    <header className="topbar">
      <button className="icon-btn menu-btn" onClick={onMenuClick} title="Menu" aria-label="Open menu">
        &#9776;
      </button>
      <div className="topbar-title">
        <strong>CAMPUS.PU</strong>
        <span>{modeLabel || 'local corpus · Gemini'}</span>
      </div>
      <div className="topbar-right">
        <span className="pill" title="Current date and time">{clock}</span>
        <button className="theme-btn" onClick={onThemeToggle} title="Switch the theme" aria-label="Switch between light and dark mode">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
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
        <button className="mini-btn" title="Choose the AI model">AI model</button>
        <button className="mini-btn" title="Teach it something it does not know">Teach it</button>
        <button className="mini-btn" title="Everything you have taught it">What I taught it</button>
        <button className="mini-btn" title="What PUPA knows about you">PUPA</button>
        {!isSignedIn ? (
          <button className="mini-btn primary" onClick={onSignIn} title="Your account and your connections">
            Sign in
          </button>
        ) : (
          <button className="mini-btn primary" title="Your account">
            {user?.name || 'Account'}
          </button>
        )}
        <span className="live-bar live" role="status" aria-live="polite">
          <span className="live-dot" aria-hidden="true"></span>
          <span className="live-text">live</span>
        </span>
      </div>
    </header>
  )
}
