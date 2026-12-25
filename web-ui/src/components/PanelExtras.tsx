
import React, { useState, useEffect, useCallback } from 'react'

// The same fetch helper the other panels use.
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

// ── a connector card, exactly as the old connectorCard() built it ──
interface ConnectorField {
  label: string
  id: string
  type: string
  placeholder: string
}

interface ConnectorCardProps {
  name: string
  title: string
  description: string
  connected?: boolean
  hint?: string
  fields: ConnectorField[]
  onConnect: (values: Record<string, string>, setMessage: (m: string) => void) => Promise<void>
  extraButton?: { label: string; onClick: (setHint: (h: string) => void) => Promise<void> }
  onChanged: () => void
}

export const ConnectorCard: React.FC<ConnectorCardProps> = ({
  name, title, description, connected, hint, fields, onConnect, extraButton, onChanged,
}) => {
  const [values, setValues] = useState<Record<string, string>>({})
  const [message, setMessage] = useState('')
  const [hintText, setHintText] = useState(hint || '')
  const [busy, setBusy] = useState(false)

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    setMessage('')
    setBusy(true)
    try {
      await onConnect(values, setMessage)
      onChanged()
    } catch (error: any) {
      setMessage(error?.message || 'it could not be connected')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={`connector ${connected ? 'on' : ''}`}>
      <div className="connector-head">
        <span className="connector-title">{title}</span>
        <span className={`connector-badge ${connected ? 'on' : ''}`}>{connected ? 'connected' : 'not connected'}</span>
      </div>
      <div className="connector-desc">{description}</div>

      {connected ? (
        <div className="connector-connected">
          <span>{hintText || hint || 'Connected'}</span>
          {extraButton && (
            <button className="mini-btn" type="button" onClick={() => extraButton.onClick(setHintText)}>
              {extraButton.label}
            </button>
          )}
          <button
            className="mini-btn"
            type="button"
            onClick={async () => {
              await api('/me/connectors/' + name, { method: 'DELETE' }).catch(() => {})
              onChanged()
            }}
          >
            Disconnect
          </button>
        </div>
      ) : (
        <form className="connector-form" onSubmit={submit}>
          {fields.map((f) => (
            <React.Fragment key={f.id}>
              <label htmlFor={f.id}>{f.label}</label>
              <input
                id={f.id}
                type={f.type}
                placeholder={f.placeholder}
                value={values[f.id] || ''}
                onChange={(e) => setValues({ ...values, [f.id]: e.target.value })}
                autoComplete="off"
              />
            </React.Fragment>
          ))}
          {message && <div className="account-message">{message}</div>}
          <div className="correction-row">
            <button className="mini-btn primary" type="submit" disabled={busy}>Connect</button>
          </div>
        </form>
      )}
    </div>
  )
}

// ── the WhatsApp card: link by QR code ───────────────────────
export const WhatsAppCard: React.FC<{ connected?: boolean; onChanged: () => void }> = ({ connected, onChanged }) => {
  const [state, setState] = useState<any>(null)
  const [status, setStatus] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)

  const refresh = useCallback(async () => {
    try {
      const res = await api('/api/whatsapp/link')
      const data = await res.json()
      setState(data)
      setStatus(data.detail || '')
      if (data.state === 'not-installed' || data.state === 'error') return
      // Keep asking while there is something to wait for.
      window.setTimeout(refresh, 2500)
    } catch {}
  }, [])

  useEffect(() => { refresh() }, [refresh])

  const link = async () => {
    setBusy(true)
    setStatus('Starting the bridge...')
    try {
      const res = await api('/api/whatsapp/link', { method: 'POST' })
      const data = await res.json()
      setState(data)
      setStatus(data.detail || '')
      setShow(true)
      refresh()
    } catch (error: any) {
      setStatus(error.message)
      setBusy(false)
    }
  }

  const unlink = async () => {
    try {
      await api('/api/whatsapp/link', { method: 'DELETE' })
      setState(null)
      setStatus('')
      onChanged()
    } catch (error: any) {
      setStatus(error.message)
    }
  }

  return (
    <div className={`connector ${state?.linked || connected ? 'on' : ''}`}>
      <div className="connector-head">
        <span className="connector-title">WhatsApp</span>
        <span className={`connector-badge ${state?.linked || connected ? 'on' : ''}`}>
          {state?.linked || connected ? 'linked' : 'not linked'}
        </span>
      </div>
      <div className="connector-desc">
        Link your phone by scanning a code in WhatsApp, and the assistant
        answers there too -- the same corpus, the same sources.
      </div>
      {(state?.qr && show) && (
        <div className="whatsapp-qr"><img alt="WhatsApp QR code" src={state.qr} /></div>
      )}
      <div className="connector-connected">
        {status && <span>{status}</span>}
        {!(state?.linked || connected) ? (
          <button className="mini-btn" type="button" disabled={busy} onClick={link}>Show the code</button>
        ) : (
          <button className="mini-btn" type="button" onClick={unlink}>Unlink</button>
        )}
      </div>
    </div>
  )
}

// ── what is stored on this machine ───────────────────────────
export const StoredSection: React.FC = () => {
  const [data, setData] = useState<any>(null)
  const [error, setError] = useState('')

  const load = useCallback(() => {
    api('/api/pupa/cached').then((r) => r.json()).then((d) => {
      setData(d)
      setError('')
    }).catch((e) => setError(e.message || 'The list could not be loaded.'))
  }, [])

  useEffect(() => { load() }, [load])

  if (error) return <div className="stored"><div className="section-head">What is stored on this machine</div><div className="record-empty">{error}</div></div>
  if (!data) return <div className="stored"><div className="section-head">What is stored on this machine</div><div className="record-empty">Reading…</div></div>

  const cached = data.cached || []
  const attached = data.attached || []

  return (
    <div className="stored">
      <div className="section-head">What is stored on this machine</div>
      {(!cached.length && !attached.length) ? (
        <div className="record-empty">Nothing is stored for this account yet.</div>
      ) : (
        <>
          {attached.length > 0 && (
            <div className="stored-group">
              <div className="stored-group-head">Attached accounts</div>
              {attached.map((item: any, i: number) => (
                <div key={i} className="stored-row">
                  <div className="stored-text">
                    <strong>{item.title}</strong>
                    <div className="stored-when">{item.account || 'connected'}</div>
                  </div>
                  <button
                    className="mini-btn"
                    type="button"
                    onClick={async () => {
                      await api('/me/connectors/' + encodeURIComponent(item.name), { method: 'DELETE' }).catch(() => {})
                      load()
                    }}
                  >
                    Detach
                  </button>
                </div>
              ))}
            </div>
          )}
          {cached.length > 0 && (
            <div className="stored-group">
              <div className="stored-group-head">Cached copies</div>
              {cached.map((item: any, i: number) => (
                <div key={i} className="stored-row">
                  <div className="stored-text">
                    <strong>{item.title}</strong>
                    <div className="stored-when">
                      {item.detail}{item.count ? ' · ' + item.count + (item.count === 1 ? ' thing' : ' things') : ''}
                    </div>
                  </div>
                  <button
                    className="mini-btn"
                    type="button"
                    onClick={async () => {
                      await api('/api/pupa/cached/' + encodeURIComponent(item.key), { method: 'DELETE' }).catch(() => {})
                      load()
                    }}
                  >
                    Remove
                  </button>
                </div>
              ))}
              <button
                className="mini-btn"
                type="button"
                onClick={async () => {
                  await api('/api/pupa/cached', { method: 'DELETE' }).catch(() => {})
                  load()
                }}
              >
                Clear the cached copies
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
