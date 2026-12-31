import React, { useState, useEffect, useRef } from 'react'
import { useApp } from './contexts/AppContext'
import { useChat } from './hooks/useChat'
import { Sidebar } from './components/Sidebar'
import { Topbar, PanelKind } from './components/Topbar'
import { Thread } from './components/Thread'
import { Pupa, outfitForTheDay } from './components/Pupa'
import { Composer } from './components/Composer'
import { Drawer, PanelConfig } from './components/Drawer'
import { AuthGate } from './components/AuthGate'
import { AccountPanel, PupaPanel, TeachPanel, TaughtPanel, ModelPanel } from './components/Panels'

const SUGGESTIONS = [
  { q: 'What is the credit distribution of the BSc in CSE programme?', title: 'Credit distribution', sub: 'How the CSE degree is structured' },
  { q: 'What are the admission requirements for undergraduate programmes?', title: 'Admission requirements', sub: 'What to bring, and what the criteria are' },
  { q: 'What is the tuition fee for the BSc in CSE programme?', title: 'Tuition fees', sub: 'Per credit, and the total' },
  { q: 'Who is the chairman of the Department of Computer Science and Engineering?', title: 'The department', sub: 'Who leads the CSE department' },
  { q: 'What is the library fine for a late book?', title: 'Library rules', sub: 'Borrowing, and what it costs to be late' },
  { q: 'What is the Wi-Fi password on campus?', title: 'Try a question it cannot answer', sub: 'See the refusal for yourself' },
]

const SUGGESTION_ICONS = [
  <svg className="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M21 12a9 9 0 1 1-9-9v9z"/><path d="M15 3.5A9 9 0 0 1 20.5 9H15z"/></svg>,
  <svg className="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M9 3h6a1 1 0 0 1 1 1v2H8V4a1 1 0 0 1 1-1z"/><path d="M8 5H6a1 1 0 0 0-1 1v14a1 1 0 0 0 1 1h12a1 1 0 0 0 1-1V6a1 1 0 0 0-1-1h-2"/><path d="m9 14 2 2 4-4"/></svg>,
  <svg className="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M14.5 9.5c-.5-1-1.5-1.5-2.5-1.5-1.4 0-2.5.8-2.5 2s1 1.7 2.5 2 2.5.8 2.5 2-1.1 2-2.5 2c-1 0-2-.5-2.5-1.5M12 6.5V8m0 8v1.5"/></svg>,
  <svg className="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M3 21h18M5 21V7l7-4 7 4v14M9 21v-6h6v6M9 10h.01M15 10h.01"/></svg>,
  <svg className="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 19V5M9 7h6"/></svg>,
  <svg className="s-icon" viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M9.5 9.5a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .8-1 1.5M12 17h.01"/></svg>,
]

export default function App() {
  const {
    user,
    isSignedIn,
    accessNeeded,
    accessGranted,
    messages,
    isStreaming,
    modeLabel,
    conversations,
    capabilities,
    commands,
    login,
    signup,
    logout,
    unlock,
    createConversation,
    selectConversation,
    refreshConversations,
    deleteConversation,
    deleteAllConversations,
    connectors,
    fetchMe,
    fetchHealth,
    fetchCapabilities,
    fetchCommands,
    fetchConversations,
    runCommand,
    queueNextQuestion,
    sessionId,
    takeNextQueuedQuestion,
    handoffQuestion,
    clearHandoffQuestion,
    busy,
    queuedQuestions,
    theme,
    setTheme,
    corpusStat,
  } = useApp()

  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [sidebarCollapsed, setSidebarCollapsed] = useState(() => {
    try { return localStorage.getItem('campus-pu-sidebar') === 'collapsed' } catch { return false }
  })
  const [drawerOpen, setDrawerOpen] = useState(false)
  const [panel, setPanel] = useState<PanelConfig | null>(null)
  const [selectedSource, setSelectedSource] = useState<any>(null)
  const [inputValue, setInputValue] = useState('')
  const [showWelcome, setShowWelcome] = useState(true)
  const [authError, setAuthError] = useState('')
  const [pupaState, setPupaState] = useState<'idle' | 'thinking' | 'searching' | 'reading' | 'talking' | 'happy' | 'waving' | 'sleeping' | 'sitting' | 'licking' | 'dancing' | 'stretch'>('idle')
  const [pupaCostume, setPupaCostume] = useState<'everyday' | 'welcome' | 'teacher' | 'engineer' | 'accountant' | 'librarian' | 'reader' | 'sweater' | 'raincoat' | 'nightcap'>('everyday')
  const [pupaMessage, setPupaMessage] = useState('')
  const [gateOpening, setGateOpening] = useState(false)
  const [opened, setOpened] = useState(false)
  const [remeasure, setRemeasure] = useState(0)
  const [suggestions, setSuggestions] = useState<Array<{ question: string; title: string; sub: string }>>([])
  const threadRef = useRef<HTMLDivElement>(null)

  // ── the opening: PUPA comes first, then the boxes ───────────
  useEffect(() => {
    if (!isSignedIn && !opened) {
      setGateOpening(true)
      setOpened(true)
      const calm = !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches)
      const t1 = window.setTimeout(() => setGateOpening(false), calm ? 60 : 1400)
      const t2 = window.setTimeout(() => {
        if (!isSignedIn) {
          setPupaCostume(outfitForTheDay())
          setPupaState('idle')
          setRemeasure((n) => n + 1)
        }
      }, calm ? 600 : 6000)
      return () => { clearTimeout(t1); clearTimeout(t2) }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSignedIn])

  // The greeting: a new student is met by PUPA in her party hat.
  const greeted = useRef(false)
  useEffect(() => {
    if (isSignedIn && user && !greeted.current) {
      greeted.current = true
      setPupaCostume('welcome')
      setPupaState('happy')
      setPupaMessage('Hello, ' + user.name + '. I am PUPA — ask me anything.')
      window.setTimeout(() => {
        setPupaCostume(outfitForTheDay())
        setPupaMessage('')
        if (pupaState === 'happy') setPupaState('idle')
      }, 9000)
    }
    if (!isSignedIn) greeted.current = false
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isSignedIn, user])

  const { send, stop } = useChat({
    // Sources arrive as part of the answer. They belong in the collapsed
    // source list below it; they should not open the detail drawer by themselves.
    onStateChange: (state, message) => {
      setPupaState(state as any)
      setPupaMessage(message || '')
    },
    onFinish: () => {
      // Queue draining is driven by the streaming state below so it always
      // sees the latest queue, even when questions arrive mid-response.
      refreshConversations()
    },
  })

  // A command that does not match hands the original question to chat. Clear
  // the handoff before sending so the same question can be tried again later.
  useEffect(() => {
    if (!handoffQuestion) return
    const question = handoffQuestion
    clearHandoffQuestion()
    void send(question)
  }, [handoffQuestion, clearHandoffQuestion, send])

  // Drain queued questions only after the current answer has finished. Taking
  // the item first prevents duplicate sends if React renders again.
  useEffect(() => {
    if (isStreaming || busy || handoffQuestion || queuedQuestions.length === 0) return
    const next = takeNextQueuedQuestion()
    if (!next) return
    setShowWelcome(false)
    void send(next.question, false, next.sessionId)
  }, [isStreaming, busy, handoffQuestion, queuedQuestions, takeNextQueuedQuestion, send])

  // While a command is running, PUPA walks the floor like the old app.
  useEffect(() => {
    if (busy) {
      setPupaState('walking')
      setPupaMessage('On it.')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [busy])

  // Load personalized follow-up chips after an answer finishes, exactly
  // as the old app did: the chips follow the chat and change with the
  // student's record and the conversation they are in.
  useEffect(() => {
    if (!isSignedIn || !sessionId || isStreaming) return
    const controller = new AbortController()
    const load = async () => {
      try {
        const res = await fetch('/api/suggestions?session_id=' + encodeURIComponent(sessionId), {
          headers: { Accept: 'application/json' },
          signal: controller.signal,
        })
        const data = await res.json()
        if (data.chips && data.chips.length > 0) {
          // The server already knows the session; we just replace the
          // static suggestions with the dynamic ones.
          setSuggestions(data.chips)
        }
      } catch {}
    }
    load()
    return () => controller.abort()
  }, [isSignedIn, sessionId, isStreaming, messages.length])

  useEffect(() => {
    fetchMe()
    fetchHealth()
    fetchCapabilities()
    fetchCommands()
    fetchConversations()
  }, [fetchMe, fetchHealth, fetchCapabilities, fetchCommands, fetchConversations])

  // Persist sidebar collapse preference
  useEffect(() => {
    try { localStorage.setItem('campus-pu-sidebar', sidebarCollapsed ? 'collapsed' : 'open') } catch {}
  }, [sidebarCollapsed])

  // Listen for sidebar toggle from Topbar
  useEffect(() => {
    const handleToggle = () => setSidebarCollapsed(c => !c)
    window.addEventListener('sidebar-toggle', handleToggle)
    return () => window.removeEventListener('sidebar-toggle', handleToggle)
  }, [])

  // The room moves when a message arrives: she is told about it.
  useEffect(() => {
    if (messages.length > 0) setRemeasure((n) => n + 1)
  }, [messages.length])

  useEffect(() => {
    if (threadRef.current) {
      threadRef.current.scrollTo({ top: threadRef.current.scrollHeight, behavior: 'smooth' })
    }
  }, [messages, isStreaming])

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault()
    const q = inputValue.trim()
    if (!q) return
    setShowWelcome(false)
    setInputValue('')
    if (isStreaming) {
      queueNextQuestion(q)
      return
    }
    // A new question starts a fresh turn: the source drawer from the last
    // one goes away, the way the old page had nothing open when a question
    // was asked.
    closeDrawer()
    send(q)
  }

  const handleSuggestionClick = (q: string) => {
    // Clicking a chip asks the question straight away, without leaving the
    // previous draft in the composer.
    setInputValue('')
    setShowWelcome(false)
    if (isStreaming) queueNextQuestion(q)
    else send(q)
  }

  const handleCommandClick = (cmd: any) => {
    runCommand(cmd.name || cmd)
    setShowWelcome(false)
  }

  const handleThemeToggle = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    setTheme(next)
  }

  const handleSignInClick = () => {
    setShowWelcome(false)
  }

  const handleCitationClick = (label: string) => {
    const src = messages.flatMap(m => m.sources || []).find(s => s.label === label)
    if (src) {
      setSelectedSource(src)
      setPanel({ kind: 'source', kicker: 'Source ' + (src.label || ''), title: src.document || src.title || 'Source' })
      setDrawerOpen(true)
    }
  }

  const handleLogin = (email: string, password: string) => {
    setAuthError('')
    login(email, password).catch((e) => setAuthError(e.message))
  }

  const handleSignup = (name: string, email: string, password: string) => {
    setAuthError('')
    signup(name, email, password).catch((e) => setAuthError(e.message))
  }

  const handleUnlock = (password: string) => {
    setAuthError('')
    unlock(password).catch(() => setAuthError('Incorrect password'))
  }

  // ── the topbar buttons, exactly as the old HTML wired them ──
  const handleOpenPanel = (kind: PanelKind) => {
    // The PUPA button opens the account panel when nobody is signed
    // in: what she knows about you needs an account first.
    if (kind === 'pupa' && !isSignedIn) {
      setPanel({ kind: 'account', kicker: 'Account', title: 'Sign in to CAMPUS.PU' })
      setDrawerOpen(true)
      return
    }
    const configs: Record<PanelKind, PanelConfig> = {
      account: { kind: 'account', kicker: 'Account', title: user ? user.name : 'Sign in to CAMPUS.PU' },
      pupa: { kind: 'pupa', kicker: 'PUPA', title: 'What she knows about you' },
      teach: { kind: 'teach', kicker: 'Teach it', title: 'Give it something it does not know' },
      taught: { kind: 'taught', kicker: 'What you taught it', title: 'Everything you have taught it' },
      model: { kind: 'model', kicker: 'AI model', title: 'Choose the model that answers' },
    }
    setPanel(configs[kind])
    setDrawerOpen(true)
  }

  const closeDrawer = () => {
    setDrawerOpen(false)
    setPanel(null)
  }

  return (
    <div className={`app ${!isSignedIn ? 'signed-out' : ''} ${sidebarOpen ? 'sidebar-open' : ''} ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      <Sidebar
        open={sidebarOpen}
        onClose={() => setSidebarOpen(false)}
        onNewChat={() => {
          createConversation()
          setShowWelcome(true)
          setSidebarOpen(false)
        }}
        onSelectConversation={(id) => {
          selectConversation(id)
          setShowWelcome(false)
          setSidebarOpen(false)
        }}
        onSignInClick={handleSignInClick}
        onOpenAccount={() => handleOpenPanel('account')}
        onDeleteConversation={(id) => { deleteConversation(id).catch(() => {}) }}
        onDeleteAll={() => { if (window.confirm('Delete all your chats?')) deleteAllConversations().catch(() => {}) }}
        isSignedIn={isSignedIn}
        user={user}
        conversations={conversations}
        activeConversationId={null}
        corpusStat={corpusStat}
      />

      <main className="main">
        <Topbar
          onMenuClick={() => setSidebarOpen(true)}
          modeLabel={modeLabel}
          isSignedIn={isSignedIn}
          user={user}
          onSignIn={handleSignInClick}
          onThemeToggle={handleThemeToggle}
          theme={theme}
          onOpenPanel={handleOpenPanel}
          sidebarCollapsed={sidebarCollapsed}
        />

        <div className="thread" ref={threadRef} role="log" aria-live="polite" aria-label="Conversation">
          {accessNeeded && !accessGranted ? (
            <AuthGate
              accessNeeded={accessNeeded}
              accessGranted={accessGranted}
              onUnlock={handleUnlock}
              onLogin={handleLogin}
              onSignup={handleSignup}
              modeLabel={modeLabel}
              error={authError}
            />
          ) : (
            <>
              {!isSignedIn && (
                <AuthGate
                  accessNeeded={false}
                  accessGranted={false}
                  onUnlock={handleUnlock}
                  onLogin={handleLogin}
                  onSignup={handleSignup}
                  modeLabel={modeLabel}
                  error={authError}
                  opening={gateOpening}
                  opened={opened}
                />
              )}

              {isSignedIn && (
                showWelcome ? (
                  <section className="welcome">
                    <img className="welcome-mark" src="/static/logo.svg" alt="" width="72" height="72" />
                    <h1>Ask anything about Presidency University</h1>
                    <p className="welcome-sub">
                      Admissions, curriculum, credit distribution, fees, examinations,
                      library, hostels — answered from the university's own documents,
                      with the source attached.
                    </p>
                    <div className="welcome-badges">
                      <span>Your corpus stays on your laptop</span>
                      <span>Every answer cites its source</span>
                      <span>Says so when it does not know</span>
                    </div>

                    {capabilities.length > 0 && (
                      <div className="capabilities">
                        <div className="capabilities-head">What I can answer</div>
                        <div className="capability-groups">
                          {capabilities.map((cap: any, i: number) => (
                            <div key={i} className="capability-group">
                              <div className="capability-group-title">{cap.title || cap.name}</div>
                              {cap.description && <div className="capability-group-blurb">{cap.description}</div>}
                              <div className="capability-chips">
                                {(cap.examples || cap.questions || []).slice(0, 4).map((ex: string, j: number) => (
                                  <button key={j} className="capability-chip" onClick={() => handleSuggestionClick(ex)}>
                                    {ex}
                                  </button>
                                ))}
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {commands.length > 0 && (
                      <div className="capabilities" style={{ marginTop: '20px' }}>
                        <div className="capabilities-head">Ask PUPA to…</div>
                        <div className="capability-chips" style={{ marginTop: '12px' }}>
                          {commands.slice(0, 8).map((cmd: any, i: number) => (
                            <button key={i} className="capability-chip" onClick={() => handleCommandClick(cmd)}>
                              {cmd.title || cmd.name}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    <div className="suggestions">
                      {(suggestions.length > 0 ? suggestions : SUGGESTIONS).map((s, i) => (
                        <button key={i} className="suggestion" onClick={() => handleSuggestionClick(s.q)}>
                          {suggestions.length > 0 ? null : SUGGESTION_ICONS[i]}
                          <span className="s-title">{s.title}</span>
                          <span className="s-sub">{s.sub}</span>
                        </button>
                      ))}
                    </div>
                  </section>
                ) : messages.length === 0 ? (
                  <div className="msg-bot" style={{ textAlign: 'center', padding: '80px 20px' }}>
                    <p style={{ color: 'var(--text-muted)' }}>Ready when you are</p>
                    <p style={{ color: 'var(--text-faint)', fontSize: '12px', marginTop: '8px' }}>Ask a question to get started</p>
                  </div>
                ) : (
                  <Thread
                    messages={messages}
                    onSources={(srcs) => { setSelectedSource(srcs[0]); setPanel({ kind: 'source', kicker: 'Source ' + (srcs[0].label || ''), title: srcs[0].document || srcs[0].title || 'Source' }); setDrawerOpen(true) }}
                    onCitationClick={handleCitationClick}
                    onLastAnswer={(el) => { if (el) { setPupaState('pointing'); setPupaMessage('Here is the answer.') ; window.setTimeout(() => { setPupaState('idle'); setPupaMessage('') }, 3600) } }}
                  />
                )
              )}
            </>
          )}
        </div>

        <Pupa
          state={pupaState}
          costume={pupaCostume}
          message={pupaMessage}
          remeasure={remeasure}
          gateOpening={gateOpening}
        />

        {isSignedIn && (
          <Composer
            inputValue={inputValue}
            setInputValue={setInputValue}
            isStreaming={isStreaming}
            queuedCount={queuedQuestions.length}
            onSend={handleSend}
            onStop={stop}
          />
        )}
      </main>

      <Drawer
        open={drawerOpen}
        onClose={closeDrawer}
        panel={panel}
        sources={selectedSource ? [selectedSource] : []}
        onSelectSource={(s) => setSelectedSource(s)}
      >
        {panel?.kind === 'account' && (
          <AccountPanel
            user={user}
            connectors={connectors}
            onSignIn={login}
            onSignUp={signup}
            onLogout={logout}
            onConnectorsChanged={() => { fetchMe(); fetchConversations() }}
          />
        )}
        {panel?.kind === 'pupa' && (
          <PupaPanel onDeleteConversation={(id) => {
            fetch('/chat/conversations/' + encodeURIComponent(id), { method: 'DELETE' }).catch(() => {})
          }} />
        )}
        {panel?.kind === 'teach' && (
          <TeachPanel onTaught={() => { fetchHealth(); fetchCapabilities(); fetchCommands() }} />
        )}
        {panel?.kind === 'taught' && <TaughtPanel />}
        {panel?.kind === 'model' && (
          <ModelPanel onSaved={() => { fetchHealth(); fetchConversations() }} />
        )}
      </Drawer>
    </div>
  )
}
