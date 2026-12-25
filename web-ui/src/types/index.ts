export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  createdAt: number;
  sources?: Source[];
  citations?: Record<string, any>;
  refused?: boolean;
  personal?: boolean;
  personalNotes?: string[];
  streaming?: boolean;
  retrievedDocuments?: any[];
  running?: boolean;
  stageText?: string;
  tag?: string;
  commandTitle?: string;
  question?: string;
}

export interface Source {
  label: string;
  title: string;
  snippet: string;
  authority: 'official' | 'university' | 'personal' | 'supplied';
  document?: string;
}

export interface Conversation {
  id: string;
  title: string;
  at: number;
  messageCount?: number;
}

export interface User {
  id: number;
  name: string;
  email: string;
  created_at?: string;
  last_login_at?: string;
}

export interface ConnectorStatus {
  connected: boolean;
  signin?: { status: string; step: string; detail: string; reason: string };
}

export interface ConnectorMap {
  [key: string]: ConnectorStatus;
}

export interface ChatState {
  sessionId: string;
  user: User | null;
  connectors: ConnectorMap;
  conversations: Conversation[];
  activeConversationId: string | null;
  messages: Message[];
  isStreaming: boolean;
  sources: Source[];
  personalNotes: string[];
  modeLabel: string;
  modeKind: string;
  accessNeeded: boolean;
  accessGranted: boolean;
  isSignedIn: boolean;
  capabilities: any[];
  commands: any[];
  corpusStat: string;
  busy: boolean;
  queuedQuestions: Array<{ question: string; sessionId: string }>;
  handoffQuestion: string | null;
  queueNextQuestion: (question: string) => void;
}

export type Theme = 'light' | 'dark' | 'system';
