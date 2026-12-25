import React from 'react'
import { Badge } from './Badge'
import { Loader2, Mic, StopCircle, FileText, User, ShieldAlert } from 'lucide-react'
import type { Message, Source } from '../types'

interface MessageProps {
  message: Message
  onSources?: (sources: Source[]) => void
}

const authorityConfig: Record<string, { label: string; variant: 'official' | 'personal' | 'supplied' }> = {
  official: { label: 'Official document', variant: 'official' },
  university: { label: 'University document', variant: 'official' },
  personal: { label: 'Your record', variant: 'personal' },
  supplied: { label: 'Supplied by you', variant: 'supplied' },
}

function formatTime(timestamp: number): string {
  return new Date(timestamp).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })
}

export const Message: React.FC<MessageProps> = ({ message, onSources }) => {
  const isUser = message.role === 'user'
  const sources = message.sources || []

  return (
    <div className="flex gap-3 mb-6 relative" data-msg-id={message.id}>
      {isUser ? (
        <>
          <div className="shrink-0 mt-1">
            <Avatar label="You" size="sm" />
          </div>
          <div className="flex-1">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-medium text-gray-500 dark:text-gray-400">You</span>
              <span className="text-xs text-gray-400 dark:text-gray-500">{formatTime(message.createdAt)}</span>
            </div>
            <div className="bg-brand-600 text-white rounded-2xl rounded-tr-none px-4 py-3 text-sm leading-relaxed shadow-medium max-w-[85%]">
              {message.content}
            </div>
          </div>
        </>
      ) : (
        <>
          <div className="shrink-0 mt-1">
            <div className="w-8 h-8 rounded-full bg-gray-100 dark:bg-gray-700 flex items-center justify-center text-brand-600 dark:text-brand-400 text-sm font-medium shadow-small">
              <User size={16} />
            </div>
          </div>
          <div className="flex-1">
            <div className="flex items-center gap-2 mb-1">
              <span className="text-xs font-medium text-gray-700 dark:text-gray-200">PUPA</span>
              {message.streaming && (
                <span className="flex items-center gap-1 px-2 py-0.5 rounded-full bg-gray-100 dark:bg-gray-700 text-xs">
                  <Loader2 className="w-3 h-3 animate-spin" />
                  <span className="text-gray-500 dark:text-gray-400">writing…</span>
                </span>
              )}
              <span className="text-xs text-gray-400 dark:text-gray-500">{formatTime(message.createdAt)}</span>
            </div>
            <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-600 rounded-2xl rounded-tl-none px-4 py-3 text-sm leading-relaxed shadow-small max-w-[85%] relative">
              {message.content}
              {message.refused && (
                <div className="mt-2 pt-2 border-t border-gray-100 dark:border-gray-700">
                  <ShieldAlert className="w-4 h-4 mr-1.5 text-amber-500" /> <span className="text-xs text-amber-600 dark:text-amber-400 font-medium">I could not find this in the Presidency University documents I have.</span>
                </div>
              )}
              {sources.length > 0 && (
                <div className="mt-3 pt-3 border-t border-gray-50 dark:border-gray-700/30">
                  <span className="text-xs font-semibold text-gray-500 dark:text-gray-400 mb-2 block uppercase tracking-wider">Sources</span>
                  <div className="flex flex-wrap gap-2">
                    {sources.map((src) => {
                      const cfg = authorityConfig[src.authority] || authorityConfig.official
                      return (
                        <button
                          key={src.label}
                          onClick={() => onSources?.([src])}
                          className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-700/50 transition-colors text-xs"
                        >
                          <FileText className="w-3 h-3" />
                          <span className="font-medium text-gray-700 dark:text-gray-200">{src.title}</span>
                          <Badge variant={cfg.variant}>{cfg.label}</Badge>
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}
            </div>
            {message.personalNotes && message.personalNotes.length > 0 && (
              <div className="mt-2">
                {message.personalNotes.map((note, i) => (
                  <div key={i} className="text-xs text-gray-500 dark:text-gray-400 italic bg-gray-50 dark:bg-gray-800/30 px-3 py-2 rounded-lg border border-gray-100 dark:border-gray-700/30">
                    {note}
                  </div>
                ))}
              </div>
            )}
          </div>
        </>
      )}
    </div>
  )
}