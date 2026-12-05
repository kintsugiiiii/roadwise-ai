import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { ArrowUp, ChevronDown, ChevronLeft, ChevronRight, Folder, MoreHorizontal, Paperclip, MessageSquare, Plus, X } from 'lucide-react';
import roadwiseLogo from '../assets/roadwise-logo.png?inline';
import { beginSharedAgentTurn, deleteSharedAgentSession, hydrateSharedAgentState, isSharedAgentSessionDeleted, isSharedAgentTurnPending, newSharedAgentSessionId, readSharedAgentMessages, readSharedAgentSessions, sessionTitleForDisplay, subscribeSharedAgentMessages, updateSharedAgentSession, SharedAgentMessage, SharedAgentSession } from '../lib/agentSession';
import { API_BASE_URL, getAuthHeaders } from '../lib/api';

interface ChatHomeAgent {
  id: string;
  name: string;
  role: string;
  avatarText: string;
}

interface ChatHomeViewProps {
  agents: ChatHomeAgent[];
  onSelectAgent: (id: string) => void;
  showSessionHistory?: boolean;
  sessionId?: string | null;
  sessionTitleOverride?: string;
  onSessionChange?: (id: string) => void;
}

const quickPrompts = [
  { title: '创建项目计划', prompt: '请根据我的目标和材料，制定分阶段的项目计划，并列出每个阶段的任务。', skill: 'project_create' },
  { title: '询问具体意见', prompt: '请结合当前项目内容，给出具体、可执行的改进意见。' },
  { title: '调整项目计划', prompt: '请根据我的要求调整项目阶段、任务或优先级。', skill: 'project_edit' },
  { title: '进行项目评审', prompt: '请评审我提供的材料，指出主要问题和改进建议。如果材料含进度记录，再检查完成情况。', skill: 'project_review' },
];
const skillSuggestions = [
  { name: 'project_create', description: '制定项目计划，拆分阶段和任务' },
  { name: 'project_edit', description: '调整项目阶段、任务和优先级' },
  { name: 'project_review', description: '结合项目进度和成果材料进行评审' },
  { name: 'grill-me', description: '严格挑战方案、假设、风险和实施可行性' },
  { name: 'web-search', description: '联网检索公开网页和最新资料，并返回来源' },
  { name: 'roadwise-data', description: '查询技术前沿、资本风向和赛事机会数据' },
];

const readFileAsDataUrl = (file: File) => new Promise<string>((resolve, reject) => {
  const reader = new FileReader();
  reader.onload = () => resolve(String(reader.result));
  reader.onerror = () => reject(reader.error);
  reader.readAsDataURL(file);
});

function StructuredAgentText({ text }: { text: string }) {
  const blocks = text.replace(/\s+【/g, '\n【').replace(/；\s*/g, '；\n').replace(/(?<!\d)\s+(?=stage[-_]\d)/gi, '\n').split(/\n+/).map((item) => item.trim()).filter(Boolean);
  return <div className="space-y-2.5">{blocks.map((block, index) => {
    const section = block.match(/^【([^】]+)】[：:]?\s*(.*)$/s);
    const list = block.match(/^(\d+)[.、]\s*(.*)$/s);
    if (section) return <p key={index} className="leading-7"><strong className="mr-1 font-bold text-[#234b82]">{section[1]}</strong>{section[2]}</p>;
    if (list) return <p key={index} className="pl-1 leading-7"><span className="mr-1 font-semibold text-[#315fb6]">{list[1]}.</span>{list[2]}</p>;
    return <p key={index} className="leading-7">{block}</p>;
  })}</div>;
}

function AgentSources({ result }: { result: unknown }) {
  if (!result || typeof result !== 'object' || !Array.isArray((result as { sources?: unknown }).sources)) return null;
  const sources = (result as { sources: unknown[] }).sources.filter((item): item is { title?: string; url?: string } => Boolean(item && typeof item === 'object' && typeof (item as { url?: unknown }).url === 'string')).slice(0, 6);
  if (!sources.length) return null;
  return <div className="mt-3 border-t border-[#e7ebf1] pt-2 text-[11px] text-[#64748b]"><div className="mb-1 font-bold text-[#315ca9]">来源</div>{sources.map((source, index) => <a key={`${source.url}-${index}`} href={source.url} target="_blank" rel="noreferrer" className="block truncate hover:text-[#315ca9] hover:underline">{index + 1}. {source.title || source.url}</a>)}</div>;
}

function AgentProjectPlan({ result }: { result: unknown }) {
  const value = (result as { stages?: unknown } | null)?.stages;
  const stages = Array.isArray(value) ? value.filter((stage) => typeof stage?.name === 'string') : [];
  if (!stages.length) return null;

  return (
    <section aria-label="项目计划" className="mt-3 border-t border-[#e7ebf1] pt-3">
      <h2 className="font-semibold text-[#234b82]">项目计划</h2>
      <ol className="ml-5 mt-2 list-decimal space-y-3">
        {stages.map((stage, index) => (
          <li key={index}>
            <strong>{stage.name}</strong>
            {typeof stage.description === 'string' && stage.description && <p>{stage.description}</p>}
            <ul className="ml-5 list-disc">
              {Array.isArray(stage.tasks) && stage.tasks.filter((task) => typeof task === 'string').map((task, taskIndex) => <li key={taskIndex}>{task}</li>)}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function ChatHomeView({ agents, onSelectAgent, showSessionHistory = true, sessionId, sessionTitleOverride, onSessionChange }: ChatHomeViewProps) {
  const [localSessionId, setLocalSessionId] = useState(newSharedAgentSessionId);
  const activeSessionId = sessionId || localSessionId;
  const changeSession = onSessionChange || setLocalSessionId;
  const [promptText, setPromptText] = useState('');
  const [showSkillSuggestions, setShowSkillSuggestions] = useState(false);
  const [selectedSkillTag, setSelectedSkillTag] = useState<string | null>(null);
  const [sessionError, setSessionError] = useState('');
  const [model, setModel] = useState('deepseek-v4-flash');
  const [attachments, setAttachments] = useState<{ name: string; type: string; content?: string; dataUrl?: string; files?: unknown[]; isFolder?: boolean; fileCount?: number }[]>([]);
  const [sessionHistoryCollapsed, setSessionHistoryCollapsed] = useState(true);
  const [openSessionMenu, setOpenSessionMenu] = useState<string | null>(null);
  const [editingSessionId, setEditingSessionId] = useState<string | null>(null);
  const [editingSessionTitle, setEditingSessionTitle] = useState('');
  const folderInputRef = useRef<HTMLInputElement>(null);
  const isComposingRef = useRef(false);
  const draftGeneration = useRef(0);
  const [messages, setMessages] = useState<SharedAgentMessage[]>(() => readSharedAgentMessages(activeSessionId));
  const [sessions, setSessions] = useState<SharedAgentSession[]>(readSharedAgentSessions);
  const activeSession = sessions.find((session) => session.id === activeSessionId);
  const hasStartedConversation = messages.length > 0 || Boolean(activeSession?.started);
  const isSending = isSharedAgentTurnPending(activeSessionId);

  useLayoutEffect(() => {
    setPromptText('');
    setAttachments([]);
    setSelectedSkillTag(null);
    setShowSkillSuggestions(false);
    setOpenSessionMenu(null);
    isComposingRef.current = false;
    return () => { draftGeneration.current += 1; };
  }, [activeSessionId]);


  useEffect(() => {
    const sync = () => {
      if (isSharedAgentSessionDeleted(activeSessionId) && !sessionId) changeSession(newSharedAgentSessionId());
      setMessages(readSharedAgentMessages(activeSessionId));
      setSessions(readSharedAgentSessions());
    };
    sync();
    setSessionError('');
    const unsubscribe = subscribeSharedAgentMessages(sync);
    void hydrateSharedAgentState(activeSessionId).catch(() => undefined);
    return unsubscribe;
  }, [activeSessionId, changeSession, sessionId]);
  useEffect(() => {
    fetch(`${API_BASE_URL}/api/project-agent/config`, { headers: getAuthHeaders() }).then((response) => response.json()).then((config) => {
      if (config.model) setModel(config.model);
    }).catch(() => undefined);
  }, []);
  useEffect(() => {
    const input = folderInputRef.current;
    if (!input) return;
    input.setAttribute('webkitdirectory', '');
    input.setAttribute('directory', '');
  }, []);
  const orderedSessions = [...sessions].sort((a, b) => Number(Boolean(b.pinned)) - Number(Boolean(a.pinned)));
  const currentSessionTitle = activeSession ? sessionTitleForDisplay(activeSession) : sessionTitleOverride || '新会话';
  const beginRename = (id: string, title: string) => {
    setEditingSessionId(id);
    setEditingSessionTitle(title);
    setOpenSessionMenu(null);
  };
  const finishRename = (id: string, fallback: string) => {
    const title = editingSessionTitle.trim() || fallback;
    void updateSharedAgentSession(id, { title }).catch(() => setSessionError('会话重命名失败，请重试。'));
    setEditingSessionId(null);
  };

  const togglePinSession = (id: string) => {
    const session = readSharedAgentSessions().find((item) => item.id === id);
    if (session) void updateSharedAgentSession(id, { pinned: !session.pinned }).catch(() => setSessionError('会话置顶状态保存失败，请重试。'));
    setOpenSessionMenu(null);
  };

  const selectSession = (session: SharedAgentSession) => {
    setOpenSessionMenu(null);
    changeSession(session.id);
  };

  const deleteSession = async (id: string) => {
    setOpenSessionMenu(null);
    try {
      await deleteSharedAgentSession(id);
    } catch {
      setSessionError('会话删除失败，请重试。');
    }
  };

  const handleSubmit = async () => {
    const value = promptText.trim();
    if (!value || isSending) return;
    const currentSessions = readSharedAgentSessions();
    const existingSession = currentSessions.find((session) => session.id === activeSessionId);
    const autoTitle = value
      .replace(/^\/(project_create|project_edit|project_review)\s*/i, '')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 24) || '新会话';
    const shouldAutoTitle = !existingSession || !existingSession.title || existingSession.title === '新会话';
    const currentSession = existingSession
      ? { ...existingSession, title: shouldAutoTitle ? autoTitle : existingSession.title, time: '刚刚', started: true }
      : { id: activeSessionId, title: autoTitle, time: '刚刚', started: true };
    const skillMatch = value.match(/^\/(project_create|project_edit|project_review|grill-me)\b/i);
    const selectedSkills = selectedSkillTag ? [selectedSkillTag] : skillMatch ? [skillMatch[1].toLowerCase()] : undefined;
    const agentAction = selectedSkills?.[0] === 'project_create' ? 'generate' : selectedSkills?.[0] === 'project_edit' ? 'update' : selectedSkills?.[0] === 'project_review' ? 'review' : 'chat';
    const finish = beginSharedAgentTurn(currentSession, {
      role: 'user',
      text: value,
      skills: selectedSkills,
      attachments: attachments.map(({ name, isFolder, fileCount }) => ({ name, isFolder, fileCount })),
    });
    if (!finish) return;
    setSessionError('');
    setPromptText('');
    setSelectedSkillTag(null);
    setAttachments([]);
    const generation = draftGeneration.current;
    try {
      const response = await fetch(`${API_BASE_URL}/api/project-agent`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...getAuthHeaders() },
        body: JSON.stringify({ action: agentAction, sessionId: activeSessionId, sessionTitle: currentSession.title, displayMessage: value, message: value.replace(/^\/(project_create|project_edit|project_review)\s*/i, ''), skills: selectedSkills, attachments }),
      });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || `后端请求失败（${response.status}）`);
      if (agentAction !== 'chat') {
        window.dispatchEvent(new Event('roadwise-project-state-updated'));
      }
      finish(Array.isArray(payload.sessionMessages) ? payload.sessionMessages : undefined);
    } catch (error) {
      finish();
      if (generation === draftGeneration.current && !isSharedAgentSessionDeleted(activeSessionId)) setSessionError(`Agent 暂时无法响应：${error instanceof Error ? error.message : '未知错误'}`);
    }
  };

  return (
    <div onClick={() => setOpenSessionMenu(null)} className="flex h-full flex-1 overflow-hidden bg-[linear-gradient(135deg,#f2f1fb_0%,#f8fbfd_50%,#eef8f7_100%)] select-none">
      {showSessionHistory && <aside className={`${sessionHistoryCollapsed ? 'w-[48px]' : 'w-[156px]'} relative z-30 shrink-0 border-r border-white/80 bg-white/35 px-2 pt-5 backdrop-blur-md transition-[width] duration-200`}>
        <div className={`flex items-center ${sessionHistoryCollapsed ? 'justify-center' : 'justify-between'} px-1 text-[11px] font-black text-[#65738b]`}>
          {!sessionHistoryCollapsed && <span>会话</span>}
          {sessionHistoryCollapsed && <MessageSquare className="h-4 w-4 text-[#7b879a]" />}
          {!sessionHistoryCollapsed && <span className="rounded-md bg-[#e8eaf2] px-1.5 py-0.5 text-[9px] text-[#7b879a]">{orderedSessions.length}</span>}
        </div>
        {!sessionHistoryCollapsed && <button type="button" onClick={() => {
          changeSession(newSharedAgentSessionId());
        }} className="mt-3 flex w-full items-center justify-center gap-1 rounded-lg border border-[#e4def5] bg-white/70 px-2 py-2 text-[10px] font-bold text-[#6f57c8] hover:bg-white">
          <Plus className="h-3.5 w-3.5" /> 新建会话
        </button>}
        {!sessionHistoryCollapsed && (orderedSessions.length > 0 ? (
          <div className="mt-3 space-y-1.5">
            {orderedSessions.map((session) => {
              const displayTitle = sessionTitleForDisplay(session);
              return <div key={session.id} onClick={(event) => { event.stopPropagation(); void selectSession(session); }} className={`relative rounded-xl bg-[#f2effb] px-3 py-2.5 text-[10px] font-bold text-[#6f57c8] ${activeSessionId === session.id ? 'ring-1 ring-[#c9baf0]' : ''}`} title={displayTitle}>
                <div className="flex items-center gap-2">
                  {editingSessionId === session.id ? <input autoFocus value={editingSessionTitle} onChange={(event) => setEditingSessionTitle(event.target.value)} onBlur={() => finishRename(session.id, session.title)} onKeyDown={(event) => { if (event.key === 'Enter') finishRename(session.id, session.title); if (event.key === 'Escape') setEditingSessionId(null); }} className="min-w-0 flex-1 rounded border border-[#b9a9ec] bg-white px-1 text-[10px] font-normal text-[#4b5563] outline-none" /> : <div className="min-w-0 flex-1 truncate">{displayTitle}</div>}
                  <button type="button" aria-label="会话操作" onClick={(event) => { event.stopPropagation(); setOpenSessionMenu((current) => current === session.id ? null : session.id); }} className="shrink-0 text-[#9a91bd] hover:text-[#6f57c8]"><MoreHorizontal className="h-3.5 w-3.5" /></button>
                </div>
                {openSessionMenu === session.id && !sessionHistoryCollapsed && (
                  <div onClick={(event) => event.stopPropagation()} className="absolute left-[calc(100%+6px)] top-0 z-[100] w-20 rounded-lg border border-[#e5e1f0] bg-white p-1 text-[9px] font-bold text-[#65738b] shadow-lg">
                    <button type="button" className="w-full rounded px-2 py-1.5 text-left hover:bg-[#f4f1fb]" onClick={() => {
                      togglePinSession(session.id);
                    }}>{session.pinned ? '取消置顶' : '置顶'}</button>
                    <button type="button" className="w-full rounded px-2 py-1.5 text-left hover:bg-[#f4f1fb]" onClick={() => {
                      beginRename(session.id, session.title);
                    }}>重命名</button>
                    <button type="button" className="w-full rounded px-2 py-1.5 text-left text-red-500 hover:bg-red-50" onClick={() => {
                      void deleteSession(session.id);
                    }}>删除</button>
                  </div>
                )}
              </div>;
            })}
          </div>
        ) : (
          <div className="mt-3 px-2 text-[9px] font-semibold leading-relaxed text-[#9aa5b6]">暂无会话</div>
        ))}
        <button
          type="button"
          onClick={() => setSessionHistoryCollapsed((collapsed) => !collapsed)}
          className="absolute right-[-11px] top-5 z-10 flex h-5 w-5 items-center justify-center rounded-full border border-[#e2e5ed] bg-white text-[#7b879a] shadow-sm hover:text-[#5f4cc3]"
          aria-label={sessionHistoryCollapsed ? '展开会话记录' : '折叠会话记录'}
        >
          {sessionHistoryCollapsed ? <ChevronRight className="h-3 w-3" /> : <ChevronLeft className="h-3 w-3" />}
        </button>
      </aside>}
      <div className={`relative h-full min-h-0 min-w-0 flex-1 flex flex-col items-center overflow-y-auto overflow-x-hidden px-4 ${hasStartedConversation ? 'pt-14' : 'pt-24'} pb-6 lg:px-8`}>
        {hasStartedConversation && <div className="absolute left-6 right-6 top-3 flex items-center gap-3 border-b border-[#e5e8ef] pb-3" title={currentSessionTitle}>
          {editingSessionId === activeSessionId ? <input autoFocus value={editingSessionTitle} onChange={(event) => setEditingSessionTitle(event.target.value)} onBlur={() => finishRename(activeSessionId, currentSessionTitle)} onKeyDown={(event) => { if (event.key === 'Enter') finishRename(activeSessionId, currentSessionTitle); if (event.key === 'Escape') setEditingSessionId(null); }} className="min-w-0 flex-1 rounded border border-[#b9a9ec] bg-white px-1 text-sm font-normal text-[#1f2937] outline-none" /> : <div className="truncate text-left text-sm font-normal text-[#1f2937]">{currentSessionTitle}</div>}
          <button type="button" aria-label="会话操作" onClick={(event) => { event.stopPropagation(); setOpenSessionMenu((current) => current === activeSessionId ? null : activeSessionId); }} className="relative shrink-0 text-[#8b95a5] hover:text-[#5f6b7d]"><MoreHorizontal className="h-5 w-5" />
            {openSessionMenu === activeSessionId && sessionHistoryCollapsed && <div onClick={(event) => event.stopPropagation()} className="absolute left-0 top-6 z-[100] w-20 rounded-lg border border-[#e5e1f0] bg-white p-1 text-[9px] font-bold text-[#65738b] shadow-lg">
              {(() => { const activeSession = sessions.find((session) => session.id === activeSessionId); return <>
                <button type="button" className="w-full rounded px-2 py-1.5 text-left hover:bg-[#f4f1fb]" onClick={() => { togglePinSession(activeSessionId); }}>{activeSession?.pinned ? '取消置顶' : '置顶'}</button>
                <button type="button" className="w-full rounded px-2 py-1.5 text-left hover:bg-[#f4f1fb]" onClick={() => beginRename(activeSessionId, currentSessionTitle)}>重命名</button>
                <button type="button" className="w-full rounded px-2 py-1.5 text-left text-red-500 hover:bg-red-50" onClick={() => { void deleteSession(activeSessionId); }}>删除</button>
              </>; })()}
            </div>}
          </button>
        </div>}
        {!hasStartedConversation && <>
          <img src={roadwiseLogo} alt="Roadwise" className="mb-4 h-auto w-[150px] object-contain" />
          <h1 className="text-[24px] leading-tight font-black tracking-normal text-[#111827]">你好！我是你的项目助手</h1>
          <p className="mt-3 text-xs font-medium text-gray-500">帮你制定项目计划、拆解任务，并结合成果材料评审进展。</p>
        </>}

        {hasStartedConversation && <div className="mb-2 flex min-h-0 w-full max-w-[930px] flex-1 flex-col gap-3 overflow-y-auto pt-3">
          {messages.map((message, index) => (
            <div key={`${message.role}-${index}`} className={`flex ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
              <div className={`select-text cursor-text max-w-[82%] break-words [overflow-wrap:anywhere] rounded-2xl px-4 py-3 text-sm leading-relaxed ${message.role === 'user' ? 'bg-[#dceeff] text-[#16365d]' : 'border border-white/80 bg-white/75 text-[#475569] shadow-sm'}`}>
                {message.skills?.length ? <div className="mb-2 flex items-center gap-1.5 text-xs font-semibold text-[#7054c6]"><span>⬡</span><span>{message.skills.join(', ')}</span></div> : null}
                {message.attachments?.length ? <div className="mb-2 space-y-1.5">{message.attachments.map((attachment, attachmentIndex) => <div key={`${attachment.name}-${attachmentIndex}`} className="flex items-center gap-2 rounded-lg bg-white/65 px-2.5 py-2 text-xs"><span>{attachment.isFolder ? '📁' : '📎'}</span><span className="max-w-[220px] truncate">{attachment.name}</span>{attachment.isFolder && <span className="text-[10px] opacity-70">{attachment.fileCount} 个文件</span>}</div>)}</div> : null}
                {message.role === 'agent' ? <><StructuredAgentText text={message.text} /><AgentProjectPlan result={message.result} /><AgentSources result={message.result} /></> : message.text}
              </div>
            </div>
          ))}
          {isSending && <div className="self-start rounded-2xl bg-white/75 px-4 py-3 text-xs text-gray-400">Agent 正在处理…</div>}
        </div>}

        {sessionError && <p role="alert" className="mb-2 w-full max-w-[930px] text-sm text-red-700">{sessionError}</p>}

        <div className={`sticky bottom-0 z-10 ${hasStartedConversation ? 'mt-2' : 'mt-8'} mb-2 box-border w-full max-w-[930px] min-w-0 shrink-0 rounded-3xl bg-white/85 px-1 border border-white/80 shadow-[0_18px_60px_rgba(82,94,120,0.10)] overflow-visible backdrop-blur-xl focus-within:border-white focus-within:ring-0`}>
          {selectedSkillTag && <div className="flex items-center gap-1.5 px-5 pt-3 text-sm font-semibold text-[#7054c6]"><span className="text-[15px] leading-none">⬡</span><span>{selectedSkillTag}</span><button type="button" aria-label="移除 skill" onClick={() => setSelectedSkillTag(null)} className="ml-1 text-base leading-none text-[#9b88d5] hover:text-[#7054c6]">×</button></div>}
          {attachments.length > 0 && <div className="flex gap-2 overflow-x-auto border-b border-gray-100/70 px-4 pt-3">
            {attachments.map((attachment, index) => <div key={`${attachment.name}-${index}`} className="flex min-w-[180px] shrink-0 items-center gap-2 rounded-xl bg-white/80 px-3 py-2 text-[11px] text-gray-600" title={attachment.name}>
              {attachment.isFolder ? <Folder className="h-5 w-5 shrink-0 text-[#64748b]" /> : <Paperclip className="h-5 w-5 shrink-0 text-[#64748b]" />}
              <div className="min-w-0 flex-1"><div className="truncate font-semibold">{attachment.name}</div><div className="text-[9px] text-gray-400">{attachment.isFolder ? `Folder · ${attachment.fileCount} 个文件` : 'File'}</div></div>
              <button type="button" aria-label="移除附件" onClick={() => setAttachments((current) => current.filter((_, itemIndex) => itemIndex !== index))}><X className="h-4 w-4 text-gray-400 hover:text-gray-700" /></button>
            </div>)}
          </div>}
          <textarea
            value={promptText}
            onChange={(event) => { const next = event.target.value; setPromptText(next); setShowSkillSuggestions(/^\/\w*$/.test(next.trimStart())); }}
            onCompositionStart={() => { isComposingRef.current = true; }}
            onCompositionEnd={() => { isComposingRef.current = false; }}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey && !isComposingRef.current && !event.nativeEvent.isComposing) {
                event.preventDefault();
                void handleSubmit();
              }
            }}
            placeholder="输入问题，或使用 / 调用能力"
            className="box-border w-full h-[88px] resize-none bg-transparent px-5 py-4 text-sm text-gray-700 placeholder-gray-400 outline-none"
            style={{ outline: 'none', border: 0, boxShadow: 'none' }}
          />
          {showSkillSuggestions && <div className="absolute bottom-[calc(100%-1px)] left-4 z-40 mb-2 w-[min(330px,calc(100%-2rem))] rounded-xl border border-[#dfe5ef] bg-white p-1.5 shadow-lg">{skillSuggestions.map((skill) => <button key={skill.name} type="button" onClick={() => { setSelectedSkillTag(skill.name); setPromptText(''); setShowSkillSuggestions(false); }} className="flex w-full flex-col rounded-lg px-3 py-2 text-left hover:bg-[#f3f6fb]"><span className="text-xs font-bold text-[#315ca9]">/{skill.name}</span><span className="text-[10px] text-[#7d899b]">{skill.description}</span></button>)}</div>}
          <div className="h-11 border-t border-gray-100/70 px-4 flex items-center justify-between">
            <div className="flex items-center gap-3 text-[11px] font-semibold text-gray-400">
              <input id="roadwise-chat-file" type="file" multiple className="hidden" onChange={async (event) => {
                const files = Array.from(event.target.files || []) as File[];
                event.target.value = '';
                if (!files.length) return;
                const generation = draftGeneration.current;
                const nextAttachments = await Promise.all(files.map(async (file) => {
                  const isText = file.type.startsWith('text/') || /\.(md|txt|json|csv|xml|yaml|yml)$/i.test(file.name);
                  return { name: file.name, type: file.type || 'application/octet-stream', ...(isText ? { content: await file.text() } : { dataUrl: await readFileAsDataUrl(file) }) };
                }));
                if (generation === draftGeneration.current) setAttachments((current) => [...current, ...nextAttachments]);
              }} />
              <input ref={folderInputRef} id="roadwise-chat-folder" type="file" multiple className="hidden" onChange={async (event) => {
                const files = Array.from(event.target.files || []) as File[];
                event.target.value = '';
                if (!files.length) return;
                const generation = draftGeneration.current;
                const firstPath = (files[0] as File & { webkitRelativePath?: string }).webkitRelativePath || files[0].name;
                const folderName = firstPath.split('/')[0];
                const folderFiles = await Promise.all(files.map(async (file) => {
                  const isText = file.type.startsWith('text/') || /\.(md|txt|json|csv|xml|yaml|yml)$/i.test(file.name);
                  return { name: (file as File & { webkitRelativePath?: string }).webkitRelativePath || file.name, type: file.type || 'application/octet-stream', ...(isText ? { content: await file.text() } : { dataUrl: await readFileAsDataUrl(file) }) };
                }));
                if (generation === draftGeneration.current) {
                  setAttachments((current) => [...current, { name: folderName, type: 'folder', isFolder: true, fileCount: files.length, files: folderFiles }]);
                }
              }} />
              <label htmlFor="roadwise-chat-file" aria-label="附加文件" title="选择文件" className="flex cursor-pointer items-center gap-1.5 hover:text-gray-600 transition-colors">
                <Paperclip className="w-4 h-4" />
              </label>
              <label htmlFor="roadwise-chat-folder" aria-label="附加文件夹" title="选择文件夹" className="flex cursor-pointer items-center gap-1.5 hover:text-gray-600 transition-colors">
                <Folder className="h-4 w-4" />
              </label>
            </div>

            <div className="flex min-w-0 items-center gap-2">
              <select value={model} onChange={async (event) => {
                const nextModel = event.target.value;
                setModel(nextModel);
                await fetch(`${API_BASE_URL}/api/project-agent/model`, { method: 'POST', headers: { 'Content-Type': 'application/json', ...getAuthHeaders() }, body: JSON.stringify({ model: nextModel }) }).catch(() => undefined);
              }} className="min-w-0 w-[118px] max-w-[118px] truncate bg-transparent text-[11px] font-semibold text-gray-600 outline-none sm:w-[150px] sm:max-w-[150px]">
                <option value="deepseek-v4-flash">DeepSeek V4 Flash</option>
                <option value="deepseek-v4-pro">DeepSeek V4 Pro</option>
              </select>
              <button
                onClick={handleSubmit}
                disabled={isSending}
                className="h-8 w-8 shrink-0 rounded-full bg-gray-400 text-white flex items-center justify-center transition-colors hover:bg-gray-600 disabled:cursor-wait disabled:opacity-60"
                aria-label="发送"
              >
                <ArrowUp className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        {!hasStartedConversation && <div className="w-full max-w-[930px] mt-7">
          <div className="mb-3 text-xs font-bold text-gray-500">你可以这样开始</div>
          <div className="grid grid-cols-2 gap-3">
            {quickPrompts.map((item) => (
              <button key={item.title} type="button" onClick={() => { setSelectedSkillTag(item.skill ?? null); setPromptText(item.prompt); }} className="rounded-2xl border border-white/80 bg-white/58 px-4 py-3 text-left text-xs font-bold text-gray-600 transition-all hover:border-[#c9c0f4] hover:bg-white hover:shadow-md">
                {item.title}
                <span className="mt-1 block text-[10px] font-medium text-gray-400">{item.prompt}</span>
              </button>
            ))}
          </div>
        </div>}
      </div>
    </div>
  );
}
