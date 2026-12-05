import { apiDeleteSession, apiGetSession, apiListSessions, apiSaveSession } from './api';

export type SharedAgentMessage = { role: 'user' | 'agent'; text: string; skills?: string[]; attachments?: { name: string; isFolder?: boolean; fileCount?: number }[]; result?: unknown };
export type SharedAgentSession = { id: string; title: string; time: string; pinned?: boolean; started?: boolean };

const EVENT_NAME = 'roadwise-agent-session-updated';
const messageCache = new Map<string, SharedAgentMessage[]>();
const deletedSessionIds = new Set<string>();
const pendingTurns = new Set<string>();
const pendingWrites = new Map<string, Promise<unknown>>();
let sessionCache: SharedAgentSession[] = [];
let generation = 0;
let revision = 0;
let hydrationSequence = 0;
let appliedListSequence = 0;
const appliedMessageSequences = new Map<string, number>();

export const newSharedAgentSessionId = () => `chat-${crypto.randomUUID()}`;
export const isSharedAgentSessionDeleted = (id: string) => deletedSessionIds.has(id);
export const isSharedAgentTurnPending = (id: string) => pendingTurns.has(id);

function notify() {
  revision += 1;
  window.dispatchEvent(new Event(EVENT_NAME));
}

export function sessionTitleForDisplay(session: SharedAgentSession) {
  if (session.title && session.title !== '新会话' && !/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}/.test(session.title)) return session.title;
  const first = messageCache.get(session.id)?.find((message) => message.role === 'user')?.text.trim();
  return first?.replace(/\s+/g, ' ').slice(0, 24) || '新会话';
}

export function readSharedAgentMessages(sessionId = 'shared-agent-session'): SharedAgentMessage[] {
  return messageCache.get(sessionId) || [];
}

export function readSharedAgentSessions(): SharedAgentSession[] {
  return [...sessionCache].sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));
}

export function subscribeSharedAgentMessages(callback: () => void) {
  window.addEventListener(EVENT_NAME, callback);
  return () => window.removeEventListener(EVENT_NAME, callback);
}

export function clearSharedAgentState() {
  generation += 1;
  messageCache.clear();
  sessionCache = [];
  pendingTurns.clear();
  pendingWrites.clear();
  deletedSessionIds.clear();
  appliedMessageSequences.clear();
  notify();
}

function queueWrite(id: string, payload: { title?: string; pinned?: boolean; messages?: SharedAgentMessage[] }) {
  const ownerGeneration = generation;
  const previous = pendingWrites.get(id) || Promise.resolve();
  const next = previous.catch(() => undefined).then(() => {
    if (generation === ownerGeneration && !deletedSessionIds.has(id)) return apiSaveSession(id, payload);
  });
  pendingWrites.set(id, next);
  const cleanup = () => {
    if (pendingWrites.get(id) === next) {
      pendingWrites.delete(id);
      notify();
    }
  };
  void next.then(cleanup, cleanup);
  return next;
}

export async function updateSharedAgentSession(id: string, changes: { title?: string; pinned?: boolean }) {
  if (deletedSessionIds.has(id)) return;
  const before = sessionCache.find((session) => session.id === id);
  if (!before) return;
  const updated = { ...before, ...changes };
  sessionCache = sessionCache.map((session) => session.id === id ? updated : session);
  notify();
  try {
    await queueWrite(id, changes);
  } catch (error) {
    sessionCache = sessionCache.map((session) => session === updated ? before : session);
    notify();
    throw error;
  }
}

export async function deleteSharedAgentSession(id: string) {
  if (deletedSessionIds.has(id)) return;
  const ownerGeneration = generation;
  const before = sessionCache.find((session) => session.id === id);
  deletedSessionIds.add(id);
  sessionCache = sessionCache.filter((session) => session.id !== id);
  notify();
  try {
    await (pendingWrites.get(id) || Promise.resolve()).catch(() => undefined);
    if (ownerGeneration !== generation) return;
    await apiDeleteSession(id);
    messageCache.delete(id);
  } catch (error) {
    if (ownerGeneration === generation) {
      deletedSessionIds.delete(id);
      if (before) sessionCache = [before, ...sessionCache];
      notify();
      void hydrateSharedAgentState(id).catch(() => undefined);
    }
    throw error;
  }
}

// Used by the standalone audit view. Chat turns are saved by the Agent endpoint.
export function writeSharedAgentMessages(messages: SharedAgentMessage[], id = 'shared-agent-session') {
  if (deletedSessionIds.has(id)) return;
  messageCache.set(id, messages);
  notify();
  void queueWrite(id, { messages }).catch(() => undefined);
}

export function beginSharedAgentTurn(session: SharedAgentSession, message: SharedAgentMessage) {
  const id = session.id;
  if (deletedSessionIds.has(id) || pendingTurns.has(id)) return null;
  const ownerGeneration = generation;
  const previousMessages = readSharedAgentMessages(id);
  pendingTurns.add(id);
  messageCache.set(id, [...previousMessages, message]);
  sessionCache = [session, ...sessionCache.filter((item) => item.id !== id)];
  notify();

  return (messages?: SharedAgentMessage[]) => {
    if (ownerGeneration !== generation) return;
    pendingTurns.delete(id);
    if (!deletedSessionIds.has(id) && messages) messageCache.set(id, messages);
    notify();
    if (!deletedSessionIds.has(id)) void hydrateSharedAgentState(id).catch(() => undefined);
  };
}

export async function hydrateSharedAgentState(id?: string) {
  const ownerGeneration = generation;
  const observedRevision = revision;
  const sequence = ++hydrationSequence;
  const [sessionList, sessionResult] = await Promise.all([
    apiListSessions(),
    id && !deletedSessionIds.has(id) ? apiGetSession(id).catch(() => undefined) : undefined,
  ]);
  if (ownerGeneration !== generation || observedRevision !== revision) return;

  if (id && sessionResult && !deletedSessionIds.has(id) && !pendingTurns.has(id)
      && !pendingWrites.has(id) && sequence >= (appliedMessageSequences.get(id) || 0)) {
    if (sessionResult.deleted) {
      deletedSessionIds.add(id);
      messageCache.delete(id);
      sessionCache = sessionCache.filter((session) => session.id !== id);
    } else {
      messageCache.set(id, Array.isArray(sessionResult.messages) ? sessionResult.messages : []);
    }
    appliedMessageSequences.set(id, sequence);
  }
  if (sequence >= appliedListSequence && Array.isArray(sessionList.sessions)) {
    const fromServer = sessionList.sessions.filter((session) => !deletedSessionIds.has(session.id));
    const local = sessionCache.filter((session) => pendingTurns.has(session.id) || pendingWrites.has(session.id));
    const localIds = new Set(local.map((session) => session.id));
    sessionCache = [...local, ...fromServer.filter((session) => !localIds.has(session.id))];
    appliedListSequence = sequence;
  }
  window.dispatchEvent(new Event(EVENT_NAME));
}
