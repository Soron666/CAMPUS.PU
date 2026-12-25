import React from 'react'
import type { User, Conversation } from '../types'

interface SidebarProps {
  open: boolean
  onClose: () => void
  onNewChat: () => void
  onSelectConversation: (id: string) => void
  onSignInClick: () => void
  onLogout: () => void
  onOpenAccount: () => void
  isSignedIn: boolean
  user: User | null
  conversations: Conversation[]
  activeConversationId: string | null
  corpusStat: string
}

export const Sidebar: React.FC<SidebarProps> = ({
  open, onClose, onNewChat, onSelectConversation, onSignInClick, onLogout,
  onOpenAccount, isSignedIn, user, conversations, activeConversationId, corpusStat,
}) => {
  return (
    <aside className={`sidebar ${open ? 'open' : ''}`}>
      <div className="sidebar-head">
        <div className="brand">
          <img className="brand-mark" src="/static/logo.svg" alt="CAMPUS.PU" width="36" height="36" />
          <div className="brand-text">
            <strong>CAMPUS.PU</strong>
            <span>Presidency University · CSE</span>
          </div>
        </div>
        <button className="icon-btn sidebar-close" onClick={onClose} title="Close menu" aria-label="Close menu">
          &#10005;
        </button>
      </div>

      <button className="new-chat" id="newChat" onClick={onNewChat}>
        <span className="plus">+</span> New chat
      </button>

      <div className="history" id="history" aria-label="Conversation">
        {conversations.length === 0 ? (
          <div className="history-empty">No conversations yet</div>
        ) : (
          conversations.map((conv) => (
            <div
              key={conv.id}
              className={`history-row ${conv.id === activeConversationId ? 'active' : ''}`}
              onClick={() => onSelectConversation(conv.id)}
            >
              <div className="history-item">
                <div className="history-title">{conv.title}</div>
                <div className="history-meta">{new Date(conv.at).toLocaleDateString()}</div>
              </div>
            </div>
          ))
        )}
      </div>

      <div className="sidebar-foot">
        <div className="corpus-stat" id="corpusStat">{corpusStat}</div>
        <button className="account-chip" id="sidebarAccount" onClick={isSignedIn ? onOpenAccount : onSignInClick}>
          <span className={`account-avatar ${isSignedIn && user ? 'on' : ''}`} id="sidebarAvatar">
            {isSignedIn && user ? (user.name || '?').charAt(0).toUpperCase() : '?'}
          </span>
          <span className="account-chip-text">
            <strong id="sidebarName">{isSignedIn && user ? user.name : 'Sign in'}</strong>
            <small id="sidebarRole">{isSignedIn && user ? user.email : 'to use your own record'}</small>
          </span>
        </button>
        <div className="disclaimer">
          Answers come only from Presidency University documents, and each one
          names its source. When the corpus is silent, it says so.
        </div>
      </div>
    </aside>
  )
}
