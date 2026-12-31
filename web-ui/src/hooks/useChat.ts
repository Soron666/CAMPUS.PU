import { useCallback, useRef, useState } from 'react'
import { useApp } from '../contexts/AppContext'
import type { Message, Source } from '../types'
import { escapeHtml } from '../utils/markdown'

interface UseChatOptions {
  onMessage?: (msg: Message) => void
  onSources?: (sources: Source[]) => void
  onFinish?: (answer: any) => void
  onStateChange?: (state: string, message?: string) => void
}

export function useChat({ onMessage, onSources, onFinish, onStateChange }: UseChatOptions = {}) {
  const { sessionId, setStreaming, addMessage, updateMessage, setSources, setPersonalNotes } = useApp()
  const controllerRef = useRef<AbortController | null>(null)
  const [isStreaming, setIsStreaming] = useState(false)
  const currentMessageIdRef = useRef<string | null>(null)
  const contentRef = useRef<string>('')

  const send = useCallback(
    async (question: string, replace = false, sessionIdOverride?: string) => {
      if (isStreaming) return
      setIsStreaming(true)
      setStreaming(true)
      onStateChange?.('thinking', 'Let me think about that…')

      controllerRef.current = new AbortController()

      const userMsgId = addMessage({ role: 'user', content: question })
      currentMessageIdRef.current = null
      contentRef.current = ''

      try {
        const res = await fetch('/chat', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ question, session_id: sessionIdOverride ?? sessionId, replace }),
          signal: controllerRef.current.signal,
        })

        if (!res.ok || !res.body) {
          throw new Error('Server responded with ' + res.status)
        }

        onStateChange?.('searching', 'Searching the corpus…')

        const reader = res.body.getReader()
        const decoder = new TextDecoder('utf-8')
        let buffer = ''

        const pump = (): Promise<void> => {
          return reader.read().then((result) => {
            if (result.done) {
              buffer += decoder.decode()
              const tail = parseSSE(buffer)
              tail.events.forEach(handleEvent)
              if (currentMessageIdRef.current) {
                updateMessage(currentMessageIdRef.current, { streaming: false })
              }
              setIsStreaming(false)
              setStreaming(false)
              onStateChange?.('idle')
              return
            }
            buffer += decoder.decode(result.value, { stream: true })
            const parsed = parseSSE(buffer)
            buffer = parsed.tail
            parsed.events.forEach(handleEvent)
            return pump()
          })
        }

        await pump()
      } catch (err: any) {
        if (err.name === 'AbortError') {
          setIsStreaming(false)
          setStreaming(false)
          onStateChange?.('idle')
          return
        }
        console.error('Chat error:', err)
        addMessage({
          role: 'assistant',
          content:
            'I could not reach the assistant. Please make sure the service is running and try again.',
          refused: true,
        })
        setIsStreaming(false)
        setStreaming(false)
        onStateChange?.('idle')
      }
    },
    [sessionId, isStreaming, addMessage, updateMessage, setStreaming, setSources, setPersonalNotes, onStateChange]
  )

  const stop = useCallback(() => {
    if (controllerRef.current) {
      controllerRef.current.abort()
    }
    setIsStreaming(false)
    setStreaming(false)
    onStateChange?.('idle')
  }, [])

  const handleEvent = (event: { name: string; data: any }) => {
    const { name, data: d } = event
    if (name === 'meta') {
      setSources(d.sources || [])
      if (d.personal_notes) setPersonalNotes(d.personal_notes)
      contentRef.current = ''
      currentMessageIdRef.current = addMessage({
        role: 'assistant',
        content: '',
        sources: d.sources || [],
        streaming: true,
        personal: d.personal || false,
        personalNotes: d.personal_notes || [],
      })
      onSources?.(d.sources || [])
      onStateChange?.('reading', `Reading ${d.sources?.length || 0} source${d.sources?.length === 1 ? '' : 's'}…`)
    } else if (name === 'delta') {
      contentRef.current += d.text || ''
      if (currentMessageIdRef.current) {
        updateMessage(currentMessageIdRef.current, { content: contentRef.current })
      }
      onStateChange?.('talking')
    } else if (name === 'done') {
      const answer = d.answer || {}
      if (currentMessageIdRef.current) {
        const patch: Partial<Message> = {
          streaming: false,
          citations: answer.citations || {},
          refused: answer.refused || false,
          personal: answer.personal || false,
        }
        if (answer.failed) {
          patch.failed = true
          patch.error = answer.error || ''
          patch.content = '<div class="notice notice-refusal"><span class="notice-label">The model backend failed</span>' +
            escapeHtml('I could not reach the model: ' + (answer.error || 'unknown error')) + '</div>'
        }
        if (answer.backend_notes) {
          patch.backendNotes = answer.backend_notes
        }
        updateMessage(currentMessageIdRef.current, patch)
      }
      currentMessageIdRef.current = null
      contentRef.current = ''
      onFinish?.(answer)
      setIsStreaming(false)
      setStreaming(false)
      if (answer.failed) {
        onStateChange?.('idle')
      } else {
        onStateChange?.('happy', 'Here is what I found!')
        setTimeout(() => onStateChange?.('idle'), 3000)
      }
    }
  }

  return { send, stop, isStreaming }
}

function parseSSE(text: string): { events: Array<{ name: string; data: any }>; tail: string } {
  const events: Array<{ name: string; data: any }> = []
  const parts = text.split('\n\n')
  const tail = parts.pop() || ''
  for (const part of parts) {
    let name = ''
    let data = ''
    for (const line of part.split('\n')) {
      if (line.startsWith('event:')) name = line.slice(6).trim()
      if (line.startsWith('data:')) data += (data ? '\n' : '') + line.slice(5).trim()
    }
    if (name) {
      try {
        events.push({ name, data: JSON.parse(data) })
      } catch {
        events.push({ name, data: data })
      }
    }
  }
  return { events, tail }
}
