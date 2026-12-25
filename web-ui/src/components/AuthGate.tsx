import React, { useState } from 'react'

interface AuthGateProps {
  accessNeeded: boolean
  accessGranted: boolean
  onUnlock: (password: string) => void
  onLogin: (email: string, password: string) => void
  onSignup: (name: string, email: string, password: string) => void
  modeLabel: string
  error?: string
  /** The gate is arriving: PUPA comes first and the boxes after. */
  opening?: boolean
  /** The boxes have come down. */
  opened?: boolean
}

export const AuthGate: React.FC<AuthGateProps> = ({
  accessNeeded,
  accessGranted,
  onUnlock,
  onLogin,
  onSignup,
  modeLabel,
  error,
  opening = false,
  opened = false,
}) => {
  const [mode, setMode] = useState<'login' | 'signup'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [accessPassword, setAccessPassword] = useState('')
  const [localError, setLocalError] = useState('')

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault()
    setLocalError('')
    if (accessNeeded && !accessGranted) {
      onUnlock(accessPassword)
    } else if (mode === 'login') {
      onLogin(email, password)
    } else {
      onSignup(name, email, password)
    }
  }

  // The access gate: a service behind a password.  It comes before
  // anything else happens.
  if (accessNeeded && !accessGranted) {
    return (
      <section className="gate access-gate">
        <div className="gate-card">
          <h1>This service is behind a password</h1>
          <p className="gate-sub">
            It was started with a password, so it only answers to whoever has it.
            Type it here and this browser will be let in.
          </p>
          <form className="account-form gate-form" autoComplete="off" onSubmit={handleSubmit}>
            <label htmlFor="accessPassword">Password</label>
            <input
              id="accessPassword"
              name="password"
              type="password"
              placeholder="••••••••"
              value={accessPassword}
              onChange={(e) => setAccessPassword(e.target.value)}
              autoComplete="off"
            />
            {(error || localError) && <div className="account-message" style={{ color: 'var(--danger)' }}>{error || localError}</div>}
            <div className="correction-row">
              <button className="mini-btn primary" type="submit">Let me in</button>
            </div>
          </form>
          <p className="gate-note">
            Whoever started this service gave you the password. It is checked by the
            service itself, and this page does not keep it.
          </p>
        </div>
      </section>
    )
  }

  // The gate.  An account is needed before anything can be asked, and
  // PUPA is here to say hello while it is made.
  return (
    <section className={'gate' + (opening ? ' opening' : '') + (opened ? ' opened' : '')}>
      <div className="gate-card">
        <h1>Hello — I'm PUPA</h1>
        <p className="gate-sub">
          Your university assistant for Presidency University. Sign in and I will
          answer for <em>you</em> — your attendance, your results, your assignments —
          and the university's own documents, with the source attached.
        </p>
        <form className="account-form gate-form" autoComplete="off" onSubmit={handleSubmit}>
          {mode === 'signup' && (
            <>
              <label htmlFor="gateName">Full name</label>
              <input
                id="gateName"
                name="name"
                type="text"
                placeholder="Md. Ragib Shahriyar Soron"
                value={name}
                onChange={(e) => setName(e.target.value)}
                autoComplete="off"
              />
            </>
          )}
          <label htmlFor="gateEmail">Email address</label>
          <input
            id="gateEmail"
            name="email"
            type="email"
            placeholder="you@pu.edu.bd"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            autoComplete="off"
          />
          <label htmlFor="gatePassword">Password</label>
          <input
            id="gatePassword"
            name="password"
            type="password"
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete="off"
          />
          {(error || localError) && <div className="account-message" style={{ color: 'var(--danger)' }}>{error || localError}</div>}
          <div className="correction-row">
            <button className="mini-btn primary" type="submit" id="gateSignIn">Sign in</button>
            <button
              className="mini-btn"
              type="button"
              onClick={() => setMode(mode === 'login' ? 'signup' : 'login')}
            >
              Create an account
            </button>
          </div>
        </form>
        <p className="gate-note">
          The account is yours alone and it lives on this machine. Your record is
          read with your own credentials and is never sent anywhere else.
          <br />
          <span className="gate-where" data-service-where>{modeLabel || 'local corpus · Gemini'}</span>
        </p>
      </div>
    </section>
  )
}
