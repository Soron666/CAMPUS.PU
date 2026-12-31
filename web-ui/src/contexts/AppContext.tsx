import React, { createContext, useContext, useReducer, useEffect, useCallback, useState } from 'react'
import type { ChatState, User, ConnectorMap, Conversation, Message, Source, Theme } from '../types'

interface AppContextType extends ChatState {
  dispatch: React.Dispatch<any>
  setTheme: (theme: Theme) => void
  theme: Theme
  login: (email: string, password: string) => Promise<void>
  signup: (name: string, email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  unlock: (password: string) => Promise<void>
  createConversation: () => string
  selectConversation: (id: string) => Promise<void>
  refreshConversations: () => Promise<void>
  takeNextQueuedQuestion: () => { question: string; sessionId: string } | null
  clearHandoffQuestion: () => void
  addMessage: (msg: Partial<Message>) => string
  updateMessage: (id: string, patch: Partial<Message>) => void
  setStreaming: (streaming: boolean) => void
  setAccess: (needed: boolean, granted: boolean) => void
  setSources: (sources: Source[]) => void
  setPersonalNotes: (notes: string[]) => void
  fetchMe: () => Promise<void>
  fetchHealth: () => Promise<void>
  fetchCapabilities: () => Promise<void>
  fetchCommands: () => Promise<void>
  fetchConversations: () => Promise<void>
  deleteConversation: (id: string) => Promise<void>
  deleteAllConversations: () => Promise<void>
  runCommand: (name: string, question?: string) => Promise<void>
  queueNextQuestion: (question: string) => void
}

const API = typeof window !== 'undefined' ? (window as any).CAMPUS_PU_API_URL || '' : ''

function escapeHtml(text: string): string {
  const div = document.createElement('div')
  div.textContent = text
  return div.innerHTML
}


const initialState: ChatState = {
  sessionId: '',
  user: null,
  connectors: {},
  conversations: [],
  activeConversationId: null,
  messages: [],
  isStreaming: false,
  sources: [],
  personalNotes: [],
  modeLabel: '',
  modeKind: '',
  accessNeeded: false,
  accessGranted: false,
  isSignedIn: false,
  capabilities: [],
  commands: [],
  corpusStat: 'checking the corpus…',
  busy: false,
  queuedQuestions: [],
  handoffQuestion: null,
}

type Action =
  | { type: 'SET_SESSION'; payload: string }
  | { type: 'SET_USER'; payload: User | null }
  | { type: 'SET_CONNECTORS'; payload: ConnectorMap }
  | { type: 'SET_CONVERSATIONS'; payload: Conversation[] }
  | { type: 'SET_ACTIVE_CONVERSATION'; payload: string | null }
  | { type: 'SET_MESSAGES'; payload: Message[] }
  | { type: 'ADD_MESSAGE'; payload: Message }
  | { type: 'UPDATE_MESSAGE'; payload: { id: string; patch: Partial<Message> } }
  | { type: 'SET_STREAMING'; payload: boolean }
  | { type: 'SET_SOURCES'; payload: Source[] }
  | { type: 'SET_PERSONAL_NOTES'; payload: string[] }
  | { type: 'SET_MODE'; payload: { label: string; kind: string } }
  | { type: 'SET_ACCESS'; payload: { needed: boolean; granted: boolean } }
  | { type: 'SET_CAPABILITIES'; payload: any[] }
  | { type: 'SET_COMMANDS'; payload: any[] }
  | { type: 'SET_CORPUS_STAT'; payload: string }
  | { type: 'SET_BUSY'; payload: boolean }
  | { type: 'QUEUE_QUESTION'; payload: { question: string; sessionId: string } }
  | { type: 'DEQUEUE_QUESTION' }
  | { type: 'QUESTION_HANDOFF'; payload: string }
  | { type: 'CLEAR_HANDOFF' }
  | { type: 'CLEAR_MESSAGES' }

function reducer(state: ChatState, action: Action): ChatState {
  switch (action.type) {
    case 'SET_SESSION': return { ...state, sessionId: action.payload }
    case 'SET_USER': return { ...state, user: action.payload, isSignedIn: !!action.payload }
    case 'SET_CONNECTORS': return { ...state, connectors: action.payload }
    case 'SET_CONVERSATIONS': return { ...state, conversations: action.payload }
    case 'SET_ACTIVE_CONVERSATION': return { ...state, activeConversationId: action.payload }
    case 'SET_MESSAGES': return { ...state, messages: action.payload }
    case 'ADD_MESSAGE': return { ...state, messages: [...state.messages, action.payload] }
    case 'UPDATE_MESSAGE':
      return {
        ...state,
        messages: state.messages.map((m) => (m.id === action.payload.id ? { ...m, ...action.payload.patch } : m)),
      }
    case 'SET_STREAMING': return { ...state, isStreaming: action.payload }
    case 'SET_SOURCES': return { ...state, sources: action.payload }
    case 'SET_PERSONAL_NOTES': return { ...state, personalNotes: action.payload }
    case 'SET_MODE': return { ...state, modeLabel: action.payload.label, modeKind: action.payload.kind }
    case 'SET_ACCESS': return { ...state, accessNeeded: action.payload.needed, accessGranted: action.payload.granted }
    case 'SET_CAPABILITIES': return { ...state, capabilities: action.payload }
    case 'SET_COMMANDS': return { ...state, commands: action.payload }
    case 'SET_CORPUS_STAT': return { ...state, corpusStat: action.payload }
    case 'SET_BUSY': return { ...state, busy: action.payload }
    case 'QUEUE_QUESTION': return { ...state, queuedQuestions: [...state.queuedQuestions, action.payload] }
    case 'DEQUEUE_QUESTION': return { ...state, queuedQuestions: state.queuedQuestions.slice(1) }
    case 'QUESTION_HANDOFF': return { ...state, handoffQuestion: action.payload }
    case 'CLEAR_HANDOFF': return { ...state, handoffQuestion: null }
    case 'CLEAR_MESSAGES': return { ...state, messages: [] }
    default: return state
  }
}

const AppContext = createContext<AppContextType | null>(null)

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [state, dispatch] = useReducer(reducer, initialState)
  const [theme, setThemeState] = useState<Theme>('system')
  const [mounted, setMounted] = useState(false)

  useEffect(() => {
    setMounted(true)
    const stored = localStorage.getItem('campuspu.theme') as Theme | null
    if (stored) setThemeState(stored)
  }, [])

  const setTheme = useCallback((next: Theme) => {
    setThemeState(next)
    try { localStorage.setItem('campuspu.theme', next) } catch {}
    const root = document.documentElement
    if (next === 'system') {
      const dark = window.matchMedia('(prefers-color-scheme: dark)').matches
      root.setAttribute('data-theme', dark ? 'dark' : 'light')
    } else {
      root.setAttribute('data-theme', next)
    }
  }, [])

  useEffect(() => {
    if (!mounted) return
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const handler = () => {
      if (theme === 'system') {
        document.documentElement.setAttribute('data-theme', media.matches ? 'dark' : 'light')
      }
    }
    media.addEventListener('change', handler)
    return () => media.removeEventListener('change', handler)
  }, [theme, mounted])

  const api = useCallback(async (path: string, options: RequestInit = {}): Promise<Response> => {
    const init: RequestInit = {
      method: options.method || 'GET',
      headers: { 'Content-Type': 'application/json', ...options.headers },
    }
    if (options.body && typeof options.body !== 'string') {
      init.body = JSON.stringify(options.body)
    } else if (options.body) {
      init.body = options.body
    }
    return fetch(API + path, init)
  }, [])

  const fetchMe = useCallback(async () => {
    try {
      const res = await api('/me')
      const data = await res.json()
      if (data.signed_in) {
        dispatch({ type: 'SET_USER', payload: data.user || null })
        dispatch({ type: 'SET_CONNECTORS', payload: data.connectors || {} })
      }
    } catch {}
  }, [api])

  const fetchHealth = useCallback(async () => {
    try {
      const res = await api('/health')
      const data = await res.json()
      dispatch({ type: 'SET_MODE', payload: { label: data.provider || 'extractive', kind: data.model || '' } })
      // The corpus stat, exactly as the old app painted it.
      if (data.indexed) {
        const corpus = data.corpus || {}
        dispatch({ type: 'SET_CORPUS_STAT', payload: corpus.documents + ' documents · ' + (corpus.chunks || 0) + ' passages indexed' })
      } else {
        dispatch({ type: 'SET_CORPUS_STAT', payload: 'the corpus has not been indexed yet' })
      }
    } catch {
      dispatch({ type: 'SET_CORPUS_STAT', payload: 'the service is not answering' })
    }
  }, [api])

  const fetchCapabilities = useCallback(async () => {
    try {
      const res = await api('/api/pupa/capabilities')
      const data = await res.json()
      dispatch({ type: 'SET_CAPABILITIES', payload: data.capabilities || [] })
    } catch {}
  }, [api])

  const fetchCommands = useCallback(async () => {
    try {
      const res = await api('/api/commands')
      const data = await res.json()
      dispatch({ type: 'SET_COMMANDS', payload: data.commands || [] })
    } catch {}
  }, [api])

  const fetchConversations = useCallback(async () => {
    try {
      const res = await api('/chat/conversations')
      const data = await res.json()
      dispatch({ type: 'SET_CONVERSATIONS', payload: data.conversations || [] })
    } catch {}
  }, [api])

  const login = useCallback(async (email: string, password: string) => {
    const res = await api('/login', { method: 'POST', body: { email, password } })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || 'Login failed')
    }
    const data = await res.json()
    dispatch({ type: 'SET_USER', payload: data.user || null })
    await fetchConversations()
  }, [api, fetchConversations])

  const signup = useCallback(async (name: string, email: string, password: string) => {
    const res = await api('/signup', { method: 'POST', body: { name, email, password } })
    if (!res.ok) {
      const data = await res.json().catch(() => ({}))
      throw new Error(data.detail || 'Signup failed')
    }
    const data = await res.json()
    dispatch({ type: 'SET_USER', payload: data.user || null })
  }, [api])

  const logout = useCallback(async () => {
    try { await api('/logout', { method: 'POST' }) } catch {}
    dispatch({ type: 'SET_USER', payload: null })
    dispatch({ type: 'CLEAR_MESSAGES' })
    dispatch({ type: 'SET_ACTIVE_CONVERSATION', payload: null })
    dispatch({ type: 'SET_CONVERSATIONS', payload: [] })
  }, [api])

  const unlock = useCallback(async (password: string) => {
    const res = await api('/access', { method: 'POST', body: { password } })
    if (!res.ok) throw new Error('Access denied')
    dispatch({ type: 'SET_ACCESS', payload: { needed: false, granted: true } })
  }, [api])

  const createConversation = useCallback((): string => {
    const id = 'conv_' + Math.random().toString(36).slice(2, 11)
    dispatch({ type: 'SET_SESSION', payload: id })
    dispatch({ type: 'SET_ACTIVE_CONVERSATION', payload: id })
    dispatch({ type: 'CLEAR_MESSAGES' })
    return id
  }, [])

  const selectConversation = useCallback(async (id: string) => {
    dispatch({ type: 'SET_SESSION', payload: id })
    dispatch({ type: 'SET_ACTIVE_CONVERSATION', payload: id })
    try {
      const res = await api('/chat/history?session_id=' + encodeURIComponent(id))
      const data = await res.json()
      const turns = data.turns || []
      const msgs: Message[] = []
      let msgId = 0
      for (const turn of turns) {
        const qAt = turn.question_at ? new Date(turn.question_at).getTime() : Date.now()
        const aAt = turn.answer_at ? new Date(turn.answer_at).getTime() : qAt + 1000
        msgs.push({ id: 'u_' + msgId++, role: 'user', content: turn.question || '', createdAt: qAt, sources: [] })
        msgs.push({ id: 'a_' + msgId++, role: 'assistant', content: turn.answer || '', createdAt: aAt, sources: turn.sources || [], citations: turn.citations || {} })
      }
      dispatch({ type: 'SET_MESSAGES', payload: msgs })
    } catch {}
  }, [api])

  const addMessage = useCallback((msg: Partial<Message>): string => {
    const id = msg.id || 'msg_' + Math.random().toString(36).slice(2, 11)
    const message: Message = {
      id,
      role: msg.role || 'user',
      content: msg.content || '',
      createdAt: msg.createdAt || Date.now(),
      ...msg,
    }
    dispatch({ type: 'ADD_MESSAGE', payload: message })
    return id
  }, [])

  const updateMessage = useCallback((id: string, patch: Partial<Message>) => {
    dispatch({ type: 'UPDATE_MESSAGE', payload: { id, patch } })
  }, [])

  const setStreaming = useCallback((streaming: boolean) => {
    dispatch({ type: 'SET_STREAMING', payload: streaming })
  }, [])

  const setAccess = useCallback((needed: boolean, granted: boolean) => {
    dispatch({ type: 'SET_ACCESS', payload: { needed, granted } })
  }, [])

  const setSources = useCallback((sources: Source[]) => {
    dispatch({ type: 'SET_SOURCES', payload: sources })
  }, [])

  const setPersonalNotes = useCallback((notes: string[]) => {
    dispatch({ type: 'SET_PERSONAL_NOTES', payload: notes })
  }, [])

  // The chat list belongs to the account, so it is read again on every
  // change of who is signed in, exactly as the old app did.
  const refreshConversations = useCallback(async () => {
    try {
      const res = await api('/chat/conversations')
      const data = await res.json()
      dispatch({ type: 'SET_CONVERSATIONS', payload: data.conversations || [] })
    } catch {}
  }, [api])

  const deleteConversation = useCallback(async (id: string) => {
    // **The server is asked first, and the entry goes when it says so.**
    await api('/chat/history?session_id=' + encodeURIComponent(id), { method: 'DELETE' })
    dispatch({ type: 'SET_CONVERSATIONS', payload: state.conversations.filter((c) => c.id !== id) })
    if (id === state.activeConversationId) {
      createConversation()
    }
  }, [api, state.conversations, state.activeConversationId, createConversation])

  const deleteAllConversations = useCallback(async () => {
    const ids = state.conversations.map((c) => c.id)
    await Promise.all(ids.map((id) =>
      api('/chat/history?session_id=' + encodeURIComponent(id), { method: 'DELETE' }).catch(() => {})
    ))
    dispatch({ type: 'SET_CONVERSATIONS', payload: [] })
    createConversation()
  }, [api, state.conversations, createConversation])

  const runCommand = useCallback(async (name: string, question?: string) => {
    // A note on the thread, so that a run which does not show up can be
    // seen rather than guessed at.
    dispatch({ type: 'SET_BUSY', payload: true })
    if (question) {
      addMessage({ role: 'user', content: question })
    }
    const botId = addMessage({
      role: 'assistant',
      content: '',
      running: true,
      stageText: 'Working on it…',
      tag: 'doing it',
    })

    try {
      const res = await api('/api/commands/run', {
        method: 'POST',
        body: JSON.stringify({
          command: name,
          text: question || '',
          question: question || '',
          session_id: state.sessionId || undefined,
        }),
      })
      if (!res.ok) throw new Error('the server answered ' + res.status)
      const data = await res.json()
      if (!data.matched) {
        // The server does not think this is a command after all, so the
        // question is asked the ordinary way.
        dispatch({ type: 'SET_BUSY', payload: false })
        updateMessage(botId, { running: false, stageText: '', tag: '' })
        // Hand off to the chat flow: the stage message is replaced by a
        // normal question turn, and the app sends it.
        dispatch({ type: 'QUESTION_HANDOFF', payload: question || name })
        return
      }
      updateMessage(botId, {
        content: data.text || '',
        running: false,
        stageText: '',
        tag: data.signed_out ? 'sign in to ask' : (data.source || 'done'),
        commandTitle: data.title || name,
      })
      if (data.source) {
        updateMessage(botId, {
          sources: [{ label: data.source, document: data.title || '', snippet: '', authority: 'personal' }],
        })
      }
      dispatch({ type: 'SET_BUSY', payload: false })
      // The command is part of the conversation, so the chips follow it.
      fetchCapabilities().catch(() => {})
    } catch (error: any) {
      updateMessage(botId, {
        content: '<div class="notice notice-warn"><span class="notice-label">That did not work</span>' +
          escapeHtml("I could not run that: " + (error?.message || error)) + '</div>',
        running: false,
        stageText: '',
        tag: 'not done',
      })
      dispatch({ type: 'SET_BUSY', payload: false })
    }
  }, [api, addMessage, updateMessage, fetchCapabilities, state.sessionId])

  const queueNextQuestion = useCallback((question: string) => {
    dispatch({ type: 'QUEUE_QUESTION', payload: { question, sessionId: state.sessionId || '' } })
  }, [state.sessionId])

  const takeNextQueuedQuestion = useCallback(() => {
    const next = state.queuedQuestions[0] || null
    if (next) dispatch({ type: 'DEQUEUE_QUESTION' })
    return next
  }, [state.queuedQuestions])

  const clearHandoffQuestion = useCallback(() => {
    dispatch({ type: 'CLEAR_HANDOFF' })
  }, [])

  const value = {
    ...state,
    theme,
    setTheme,
    dispatch,
    login,
    signup,
    logout,
    unlock,
    createConversation,
    selectConversation,
    refreshConversations,
    deleteConversation,
    deleteAllConversations,
    addMessage,
    updateMessage,
    setStreaming,
    setAccess,
    setSources,
    setPersonalNotes,
    fetchMe,
    fetchHealth,
    fetchCapabilities,
    fetchCommands,
    fetchConversations,
    runCommand,
    queueNextQuestion,
    takeNextQueuedQuestion,
    clearHandoffQuestion,
  }

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>
}

export const useApp = (): AppContextType => {
  const ctx = useContext(AppContext)
  if (!ctx) throw new Error('useApp must be used within AppProvider')
  return ctx
}
