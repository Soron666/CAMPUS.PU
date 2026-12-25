import React, { useState, useEffect, useCallback } from 'react'
import type { User } from '../types'
import { ConnectorCard, WhatsAppCard, StoredSection } from './PanelExtras'

// ── helpers ──────────────────────────────────────────────────
function api(path: string, options: RequestInit = {}): Promise<Response> {
  const init: RequestInit = {
    method: options.method || 'GET',
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
  }
  if (options.body && typeof options.body !== 'string') {
    init.body = JSON.stringify(options.body)
  } else if (options.body) {
    init.body = options.body
  }
  return fetch(path, init)
}

function momentOf(stamp: number | string): string {
  const when = new Date(Number(stamp) * 1000)
  if (isNaN(when.getTime())) return 'no time'
  return when.toLocaleString(undefined, {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
  })
}

// ── the account panel ────────────────────────────────────────
interface AccountPanelProps {
  user: User | null
  connectors: Record<string, any>
  onSignIn: (email: string, password: string) => Promise<void>
  onSignUp: (name: string, email: string, password: string) => Promise<void>
  onLogout: () => Promise<void>
  onConnectorsChanged: () => void
}

function simsHint(sims: any): string {
  const parts: string[] = []
  if (sims.account) parts.push(sims.account)
  if (!sims.last_fetched_at) {
    parts.push('the record has not been read yet')
  } else {
    parts.push('last read ' + momentOf(sims.last_fetched_at))
    parts.push(sims.facts_read + ' records')
    if (sims.last_error) parts.push('last error: ' + sims.last_error)
  }
  return parts.join(' · ')
}

export const AccountPanel: React.FC<AccountPanelProps> = ({ user, connectors, onSignIn, onSignUp, onLogout, onConnectorsChanged }) => {
  const [mode, setMode] = useState<'signin' | 'signup'>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  if (user) {
    // The signed-in panel, exactly as the old app built it: the head
    // with the avatar and the Sign out button, the quick links, the
    // connectors, and what is stored on this machine.
    const status = connectors || {}
    const links: Array<[string, string]> = [
      ['Meet', 'meet'], ['Zoom', 'zoom'], ['Classroom', 'classroom'], ['SIMS', 'sms'],
    ]
    const serviceLinks: Record<string, string> = {
      meet: 'https://meet.google.com/',
      zoom: 'https://zoom.us/',
      classroom: 'https://classroom.google.com/',
      sms: 'https://sims.presidency.edu.bd/',
    }
    return (
      <div className="account">
        <div className="account-head">
          <div className="account-avatar big">{(user.name || '?').charAt(0).toUpperCase()}</div>
          <div className="account-who">
            <strong>{user.name}</strong>
            <span>{user.email}</span>
          </div>
          <button className="mini-btn" type="button" onClick={onLogout}>Sign out</button>
        </div>

        <div className="quick-links">
          <div className="section-head">Open</div>
          <div className="link-row">
            {links.map(([label, key]) => (
              <a key={key} className="quick-link" href={serviceLinks[key]} target="_blank" rel="noopener noreferrer">
                {label}
              </a>
            ))}
          </div>
        </div>

        <div className="connectors">
          <div className="section-head">Your connections</div>

          {/* SIMS */}
          <ConnectorCard
            name="sims"
            title="SIMS"
            description="Your own student record: attendance, results, schedule and fees."
            connected={status.sims?.connected}
            hint={status.sims?.connected ? simsHint(status.sims) : undefined}
            fields={[
              { label: 'SIMS username', id: 'simsAccount', type: 'text', placeholder: 'your SIMS username' },
              { label: 'SIMS password', id: 'simsSecret', type: 'password', placeholder: 'your SIMS password' },
            ]}
            onConnect={async (values, setMessage) => {
              const res = await api('/me/connectors/sims', { method: 'PUT', body: { account: values.simsAccount, secret: values.simsSecret } })
              if (!res.ok) {
                const data = await res.json().catch(() => ({}))
                throw new Error(data.detail || 'it could not be connected')
              }
            }}
            extraButton={status.sims?.connected ? {
              label: 'Test now',
              onClick: async (setHint) => {
                setHint('Reading the record…')
                try {
                  const res = await api('/me/connectors/sims/test', { method: 'POST' })
                  const data = await res.json()
                  setHint(simsHint((data && data.sims) || {}))
                } catch (error: any) {
                  setHint(error.message)
                }
              },
            } : undefined}
            onChanged={onConnectorsChanged}
          />

          {/* Google */}
          <ConnectorCard
            name="google"
            title="Google Classroom & Calendar"
            description="Your coursework and your calendar, with your own Google accounts. Add more than one if you are in more than one classroom -- the answer is read from all of them."
            connected={status.google?.connected}
            hint={status.google?.connected ? 'connected' : undefined}
            fields={[
              { label: 'Google address', id: 'googleEmail', type: 'text', placeholder: 'the Gmail you use for the classroom' },
              { label: 'Google password', id: 'googlePassword', type: 'password', placeholder: 'your Google password' },
            ]}
            onConnect={async (values, setMessage) => {
              const res = await api('/me/connectors/google', { method: 'PUT', body: { account: values.googleEmail, secret: values.googlePassword } })
              const data = await res.json().catch(() => ({}))
              if (!res.ok) throw new Error(data.detail || 'it could not be connected')
              setMessage(data.detail || 'A browser window has opened.')
            }}
            onChanged={onConnectorsChanged}
          />

          {/* WhatsApp */}
          <WhatsAppCard connected={status.whatsapp?.connected} onChanged={onConnectorsChanged} />
        </div>

        <StoredSection />
      </div>
    )
  }

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setMessage('')
    try {
      if (mode === 'signin') {
        await onSignIn(email.trim(), password)
      } else {
        await onSignUp(name.trim(), email.trim(), password)
      }
      setMessage('')
    } catch (err: any) {
      setMessage(err?.message || 'Something went wrong')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="account">
      <div className="account-note">
        An account is what lets the assistant answer for <em>you</em>: your
        attendance, your results, your schedule and your assignments. The
        university's own documents are answered without one.
      </div>
      <form className="account-form" onSubmit={submit}>
        <label htmlFor="panelName">Your name</label>
        <input id="panelName" type="text" placeholder="Soron" value={name} onChange={(e) => setName(e.target.value)} autoComplete="off" />
        <label htmlFor="panelEmail">Email address</label>
        <input id="panelEmail" type="email" placeholder="you@pu.edu.bd" value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="off" />
        <label htmlFor="panelPassword">Password</label>
        <input id="panelPassword" type="password" placeholder="••••••••" value={password} onChange={(e) => setPassword(e.target.value)} autoComplete="off" />
        {message && <div className="account-message">{message}</div>}
        <div className="correction-row">
          <button className="mini-btn primary" type="submit" disabled={busy}>
            {mode === 'signin' ? 'Sign in' : 'Create account'}
          </button>
          <button className="mini-btn" type="button" onClick={() => setMode(mode === 'signin' ? 'signup' : 'signin')}>
            {mode === 'signin' ? 'Create an account' : 'Sign in'}
          </button>
        </div>
      </form>
    </div>
  )
}

// ── the PUPA panel ───────────────────────────────────────────
interface PupaPanelData {
  profile?: Array<{ key: string; value: string }>
  reminders?: Array<{ id: string; text: string; at: number; done?: boolean }>
  important?: Array<{ title: string; why?: string; link?: string }>
  chats?: Array<{ id: string; title?: string }>
}

interface PupaPanelProps {
  onDeleteConversation: (id: string) => void
}

export const PupaPanel: React.FC<PupaPanelProps> = ({ onDeleteConversation }) => {
  const [data, setData] = useState<PupaPanelData | null>(null)
  const [error, setError] = useState('')
  const [remindWhat, setRemindWhat] = useState('')
  const [remindWhen, setRemindWhen] = useState('')
  const [remindMessage, setRemindMessage] = useState('')

  const load = useCallback(() => {
    api('/api/pupa/panel').then((r) => r.json()).then((d) => {
      setData(d)
      setError('')
    }).catch(() => setError('The service is not answering.'))
  }, [])

  useEffect(() => {
    load()
    const timer = window.setInterval(load, 120000)
    return () => clearInterval(timer)
  }, [load])

  if (error) return <div className="pupa-empty">{error}</div>
  if (!data) return <div className="pupa-empty">Loading...</div>

  const facts = data.profile || []
  const waiting = (data.reminders || []).filter((r) => !r.done)
  const important = data.important || []
  const chats = data.chats || []

  const forgetFact = (key: string) => {
    api('/api/profile?key=' + encodeURIComponent(key), { method: 'DELETE' }).then(load).catch(() => {})
  }
  const forgetReminder = (id: string) => {
    api('/api/reminders/' + encodeURIComponent(id), { method: 'DELETE' }).then(load).catch(() => {})
  }
  const setReminder = (e: React.FormEvent) => {
    e.preventDefault()
    setRemindMessage('')
    api('/api/reminders', { method: 'POST', body: { text: remindWhat.trim(), when: remindWhen.trim() } })
      .then((r) => r.json())
      .then((d) => {
        setRemindWhat('')
        setRemindWhen('')
        if (d && d.detail) setRemindMessage(d.detail)
        load()
      })
      .catch((err) => setRemindMessage(err?.message || 'The reminder could not be set.'))
  }

  return (
    <div className="pupa-panel">
      <div className="pupa-block">
        <div className="pupa-block-head">What I know about you</div>
        {facts.length === 0 ? (
          <div className="pupa-empty">Nothing yet. Tell me -- "remember my name is Rasel" -- and I will keep it.</div>
        ) : (
          facts.map((fact) => (
            <div key={fact.key} className="pupa-item pupa-reminder">
              <div className="pupa-reminder-body">
                <strong>{fact.key}</strong> is {fact.value}
              </div>
              <button className="mini-btn" type="button" onClick={() => forgetFact(fact.key)}>Forget</button>
            </div>
          ))
        )}
      </div>

      <div className="pupa-block">
        <div className="pupa-block-head">Your reminders</div>
        {waiting.length === 0 ? (
          <div className="pupa-empty">No reminders are waiting. Set one below.</div>
        ) : (
          waiting.map((reminder) => (
            <div key={reminder.id} className="pupa-item pupa-reminder">
              <div className="pupa-reminder-body">
                <strong>{reminder.text}</strong>
                <div className="pupa-when">{momentOf(reminder.at)}</div>
              </div>
              <button className="mini-btn" type="button" onClick={() => forgetReminder(reminder.id)}>Forget</button>
            </div>
          ))
        )}
        <form className="account-form" onSubmit={setReminder}>
          <label htmlFor="pupaRemindWhat">Remind me to</label>
          <input id="pupaRemindWhat" type="text" placeholder="submit the ENG 105 assignment" value={remindWhat} onChange={(e) => setRemindWhat(e.target.value)} autoComplete="off" />
          <label htmlFor="pupaRemindWhen">When</label>
          <input id="pupaRemindWhen" type="text" placeholder="tomorrow at 11" value={remindWhen} onChange={(e) => setRemindWhen(e.target.value)} autoComplete="off" />
          {remindMessage && <div className="account-message">{remindMessage}</div>}
          <div className="correction-row">
            <button className="mini-btn primary" type="submit">Set the reminder</button>
          </div>
        </form>
      </div>

      <div className="pupa-block">
        <div className="pupa-block-head">What matters right now</div>
        {important.length === 0 ? (
          <div className="pupa-empty">Nothing stands out -- no deadline, no exam and no notice in your classrooms or your groups.</div>
        ) : (
          important.slice(0, 8).map((item, i) => (
            <div key={i} className="pupa-item">
              <strong>{item.title}</strong>
              {item.why && <div className="pupa-why">{item.why}</div>}
              {item.link && (
                <a className="pupa-link" href={item.link} target="_blank" rel="noopener noreferrer">open it</a>
              )}
            </div>
          ))
        )}
      </div>

      <div className="pupa-block">
        <div className="pupa-block-head">Earlier chats</div>
        {chats.length === 0 ? (
          <div className="pupa-empty">There are no earlier chats yet.</div>
        ) : (
          chats.slice(0, 8).map((chat) => (
            <div key={chat.id} className="pupa-item pupa-reminder">
              <div className="pupa-reminder-body">
                <strong>{chat.title || '(no title)'}</strong>
              </div>
              <button className="mini-btn" type="button" onClick={() => { onDeleteConversation(chat.id); load() }}>Delete</button>
            </div>
          ))
        )}
      </div>
    </div>
  )
}

// ── the teach panel ──────────────────────────────────────────
interface TeachPanelProps {
  onTaught: () => void
}

export const TeachPanel: React.FC<TeachPanelProps> = ({ onTaught }) => {
  const [chosen, setChosen] = useState<File | null>(null)
  const [title, setTitle] = useState('')
  const [text, setText] = useState('')
  const [source, setSource] = useState('')
  const [note, setNote] = useState('This does not train the model. It adds a document the assistant can read and cite, labelled as yours -- never as an official university document. The index is rebuilt afterwards, which takes a few seconds, so the next question can reach it.')
  const [noteKind, setNoteKind] = useState('correction-note')
  const [busy, setBusy] = useState(false)

  const takeFile = (file: File) => {
    setChosen(file)
    setNote('Chosen: ' + file.name)
    setNoteKind('correction-note')
  }

  const upload = () => {
    if (!chosen) {
      setNote('Choose a file first -- drop one on the box above, or use the button.')
      setNoteKind('correction-note error')
      return
    }
    const data = new FormData()
    data.append('file', chosen)
    data.append('title', title.trim())
    data.append('source', source.trim())
    setBusy(true)
    setNote(chosen.type.indexOf('image') === 0
      ? 'Reading the picture -- that needs a model that can see, and it takes a moment.'
      : 'Saving the file, and rebuilding the index...')
    setNoteKind('correction-note')
    fetch('/knowledge/upload', { method: 'POST', body: data })
      .then((r) => r.json().then((body) => {
        if (!r.ok) throw new Error(body.detail || 'it could not be saved')
        return body
      }))
      .then((body) => {
        setNote(body.message || 'Saved. The index is being rebuilt now, so the next question can reach it.')
        setNoteKind('correction-note saved')
        setChosen(null)
        setTitle('')
        setSource('')
        onTaught()
      })
      .catch((error) => {
        setNote('It could not be uploaded: ' + (error?.message || error))
        setNoteKind('correction-note error')
      })
      .finally(() => setBusy(false))
  }

  const saveText = () => {
    const payload = { text: text.trim(), title: title.trim(), source: source.trim() }
    if (!payload.text) {
      setNote('It needs the material itself before it can save.')
      setNoteKind('correction-note error')
      return
    }
    setBusy(true)
    fetch('/knowledge', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    }).then((r) => r.json().then((data) => {
      if (!r.ok) throw new Error(data.detail || 'it could not be saved')
      return data
    })).then((data) => {
      setNote(data.message || 'Saved. The index is being rebuilt now, so the next question can reach it.')
      setNoteKind('correction-note saved')
      setText('')
      setTitle('')
      setSource('')
      onTaught()
    }).catch((error) => {
      setNote('It could not be saved: ' + (error?.message || error))
      setNoteKind('correction-note error')
    }).finally(() => setBusy(false))
  }

  return (
    <div className="correction">
      <div className="correction-title">Teach it something</div>
      <div className={noteKind} id="teachPanelNote">{note}</div>

      <label>A file</label>
      <div
        className="teach-drop"
        id="teachPanelDrop"
        onDragOver={(e) => { e.preventDefault(); e.stopPropagation() }}
        onDrop={(e) => {
          e.preventDefault()
          e.stopPropagation()
          const files = e.dataTransfer?.files
          if (files && files.length) takeFile(files[0])
        }}
      >
        <div className="teach-drop-text">
          <strong>Drop a file here</strong><br />
          or choose one &mdash; PDF, Excel, Word, CSV, TXT, Markdown, PNG, JPG
        </div>
        <input
          id="teachPanelFile"
          type="file"
          style={{ display: 'none' }}
          onChange={(e) => { const f = e.target.files?.[0]; if (f) takeFile(f) }}
        />
        <button className="mini-btn" type="button" id="teachPanelChoose" onClick={() => document.getElementById('teachPanelFile')?.click()}>
          Choose a file
        </button>
      </div>

      <label htmlFor="teachPanelTitle">What is it? (optional)</label>
      <input id="teachPanelTitle" type="text" placeholder="CSE 322 course outline, the exam notice..." value={title} onChange={(e) => setTitle(e.target.value)} autoComplete="off" />

      <label htmlFor="teachPanelText">Or paste the material</label>
      <textarea id="teachPanelText" placeholder="Paste the notice, the note, the table, the rule..." value={text} onChange={(e) => setText(e.target.value)} rows={5} autoComplete="off" />

      <label htmlFor="teachPanelSource">Where did it come from? (optional)</label>
      <input id="teachPanelSource" type="text" placeholder="A notice, a handbook, a lecturer's slide..." value={source} onChange={(e) => setSource(e.target.value)} autoComplete="off" />

      <div className="correction-row">
        <button className="mini-btn primary" type="button" id="teachPanelUpload" disabled={busy} onClick={upload}>Upload the file</button>
        <button className="mini-btn" type="button" id="teachPanelSave" disabled={busy} onClick={saveText}>Save the text</button>
      </div>
    </div>
  )
}

// ── the "what I taught it" panel ─────────────────────────────
export const TaughtPanel: React.FC = () => {
  const [items, setItems] = useState<any[] | null>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    fetch('/knowledge').then((r) => r.json()).then((data) => {
      setItems(data.items || [])
    }).catch(() => setError('The list could not be loaded.'))
  }, [])

  if (error) return <div className="drawer-meta">{error}</div>
  if (!items) return <div className="pupa-empty">Loading...</div>

  return (
    <div className="knowledge">
      <div className="knowledge-note">
        This does not train the model. These are documents the assistant can
        read and cite, with their provenance recorded.
      </div>
      {items.length === 0 ? (
        <div className="knowledge-empty">
          Nothing yet. When an answer is wrong, press "That's wrong" under it
          and the correction is saved here.
        </div>
      ) : (
        <div className="knowledge-list">
          {items.map((item, i) => (
            <div key={i} className="knowledge-item">
              <div className="knowledge-kind">{item.kind}</div>
              <div className="knowledge-title">{item.title}</div>
              <div className="knowledge-authority">
                Authority: {item.authority}{item.official ? '' : ' — not an official document'}
              </div>
              {item.source && <div className="knowledge-source">{item.source}</div>}
              {item.supplied_by && (
                <div className="knowledge-by">
                  by {item.supplied_by}{item.supplied_at ? ' on ' + item.supplied_at.slice(0, 10) : ''}
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

// ── the model panel ──────────────────────────────────────────
interface ModelPanelProps {
  onSaved: () => void
}

export const ModelPanel: React.FC<ModelPanelProps> = ({ onSaved }) => {
  const [data, setData] = useState<any>(null)
  const [apiKey, setApiKey] = useState('')
  const [message, setMessage] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    api('/settings/llm').then((r) => r.json()).then(setData).catch(() => {})
  }, [])

  useEffect(() => { load() }, [load])

  const save = (e: React.FormEvent) => {
    e.preventDefault()
    setMessage('Checking the key with Google...')
    setBusy(true)
    api('/settings/llm', { method: 'PUT', body: { api_key: apiKey.trim() } })
      .then((r) => r.json())
      .then((d) => {
        setApiKey('')
        setMessage('Saved. Gemini is answering now.')
        setData(d)
        onSaved()
      })
      .catch((err) => setMessage(err?.message || 'Something went wrong'))
      .finally(() => setBusy(false))
  }

  const remove = () => {
    api('/settings/llm', { method: 'DELETE' }).then((r) => r.json()).then((d) => {
      setMessage('Key removed.')
      setData(d)
      onSaved()
    }).catch(() => setMessage('The key could not be removed.'))
  }

  return (
    <div className="account">
      <div className="account-note" id="modelStatus">
        {data?.gemini_configured
          ? <>Answers come from <strong>Google Gemini</strong> ({data.gemini_model}).</>
          : 'Answers come from the offline grounded fallback, which quotes the documents it finds. Paste a Gemini API key to have Google write them instead.'}
      </div>
      <form className="account-form" onSubmit={save}>
        <label htmlFor="modelKey">Gemini API key</label>
        <input id="modelKey" type="password" placeholder="paste your key" value={apiKey} onChange={(e) => setApiKey(e.target.value)} autoComplete="off" />
        {message && <div className="account-message">{message}</div>}
        <div className="correction-row">
          <button className="mini-btn primary" type="submit" disabled={busy}>Save and use Gemini</button>
          {data?.gemini_saved_here && (
            <button className="mini-btn" type="button" onClick={remove}>Remove key</button>
          )}
        </div>
      </form>
      <div className="account-note">
        Get a free key at <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener">aistudio.google.com/apikey</a>.
        The key is stored encrypted on this computer and is never shown again.
        While it is on, your questions and the passages found for them are sent to Google.
      </div>
    </div>
  )
}
