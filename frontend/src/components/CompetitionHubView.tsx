import { useEffect, useState } from 'react';
import { CalendarDays, ChevronDown, ChevronRight, Clock3, ExternalLink, Grid2X2, List, Search, Star } from 'lucide-react';
import { API_BASE_URL, getAuthHeaders } from '../lib/api';

interface Competition {
  id: string;
  name: string;
  level: string;
  recognition: string;
  registrationDeadline: string | null;
  registrationLabel: string;
  competitionPeriod: string;
  competitionPeriodDisplay?: string;
  usualRegistrationPeriod: string;
  usualCompetitionPeriod: string;
  officialUrl: string | null;
  noticeUrl: string | null;
  logoUrl: string | null;
  sourceName: string;
  status: '正在报名' | '即将报名' | '待官方通知' | '本年度报名已结束';
  tags: string[];
}

function formatDeadline(value: string | null) {
  if (!value) return '待官方通知';
  return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' });
}

function formatDateRange(value: string) {
  return value.replace(/至/g, ' – ');
}

function registrationDateParts(value: string | null) {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return { day: date.toLocaleDateString('en-US', { day: '2-digit', timeZone: 'Asia/Shanghai' }), month: date.toLocaleDateString('en-US', { month: 'short', timeZone: 'Asia/Shanghai' }).toUpperCase(), year: date.toLocaleDateString('en-US', { year: 'numeric', timeZone: 'Asia/Shanghai' }) };
}

function remainingDays(value: string | null) {
  if (!value) return null;
  const deadline = new Date(value).getTime();
  if (!Number.isFinite(deadline)) return null;
  return Math.max(0, Math.ceil((deadline - Date.now()) / 86400000));
}

function statusTone(status: Competition['status']) {
  if (status === '正在报名') return { bar: 'border-[#dbe9e4] bg-[#fbfdfc] text-[#507a6b]', dot: 'bg-[#5d9a85]' };
  if (status === '即将报名') return { bar: 'border-[#eee2c9] bg-[#fffdf8] text-[#9a7542]', dot: 'bg-[#c3944c]' };
  return { bar: 'border-[#e1e6ef] bg-[#fbfcfe] text-[#73829a]', dot: 'bg-[#8999b5]' };
}

interface CompetitionCardProps {
  item: Competition;
  key?: string;
  compact?: boolean;
  isFavorite: boolean;
  onToggleFavorite: (id: string) => void;
}

function CompetitionCard({ item, compact = false, isFavorite, onToggleFavorite }: CompetitionCardProps) {
  const tone = statusTone(item.status);
  const [logoFailed, setLogoFailed] = useState(false);
  const [logoLoaded, setLogoLoaded] = useState(false);
  return <article className={`group flex flex-col rounded-2xl border border-[#e4e9f1] bg-white shadow-[0_2px_8px_rgba(46,67,101,0.05)] transition hover:-translate-y-0.5 hover:shadow-[0_8px_24px_rgba(46,67,101,0.12)] ${compact ? 'min-h-0 p-4' : 'min-h-[360px] p-5'}`}>
    <div className="flex items-start justify-between gap-3">
      <div className="flex min-w-0 items-center gap-3">
        <div className="relative grid h-11 w-14 shrink-0 place-items-center overflow-hidden rounded-lg bg-[#f5f8fd] text-[#315fb6]"><span className={`absolute text-[12px] font-black tracking-tight text-[#315fb6] ${logoLoaded && !logoFailed ? 'opacity-0' : ''}`}>{item.name.slice(0, 2)}</span>{item.logoUrl && !logoFailed ? <img src={item.logoUrl} alt="" className="relative z-10 h-9 w-12 object-contain" onLoad={() => setLogoLoaded(true)} onError={() => setLogoFailed(true)} /> : null}</div>
        <span className="rounded-full bg-[#edf3ff] px-3 py-1 text-[10px] font-bold text-[#315fb6]">{item.level || '国家级'}</span>
      </div>
      <button type="button" aria-label={isFavorite ? `取消收藏${item.name}` : `收藏${item.name}`} aria-pressed={isFavorite} onClick={() => onToggleFavorite(item.id)} className={`text-[#7e8da4] transition hover:text-[#315fb6] ${isFavorite ? 'text-[#e2a52e]' : ''}`}><Star className="h-6 w-6" fill={isFavorite ? 'currentColor' : 'none'} strokeWidth={1.7} /></button>
    </div>
    <h2 className={`${compact ? 'mt-3 min-h-0' : 'mt-4 min-h-[48px]'} text-[16px] font-black leading-6 text-[#14243d]`}>{item.name}</h2>
    {item.status === '正在报名' && registrationDateParts(item.registrationDeadline) ? <div className="mt-3 flex items-center gap-3 rounded-md border border-[#dfe5e9] bg-white px-3 py-2.5 text-[#52637c]"><div className="w-16 shrink-0 text-center leading-none"><strong className="block text-[25px] font-black tracking-tight text-[#1d2d43]">{registrationDateParts(item.registrationDeadline)?.day}</strong><span className="mt-1 block text-[9px] font-bold tracking-[0.14em] text-[#7c8796]">{registrationDateParts(item.registrationDeadline)?.month}</span><span className="mt-1 block text-[9px] text-[#9aa5b6]">{registrationDateParts(item.registrationDeadline)?.year}</span></div><div className="h-12 w-px bg-[#d7dde4]" /><div className="min-w-0"><strong className="block text-[15px] font-black text-[#253858]">报名开放</strong><span className="mt-1 flex items-center gap-1 text-[11px] font-medium text-[#7b8796]"><Clock3 className="h-3.5 w-3.5" />距离截止还有 {remainingDays(item.registrationDeadline) ?? '--'} 天</span></div></div> : <div className={`competition-status-notice mt-3 grid grid-cols-[auto_minmax(0,1fr)] items-start gap-3 rounded-md border px-3 py-2 text-[11px] font-bold ${tone.bar}`}><span className="flex min-w-0 items-center gap-2 whitespace-nowrap"><i className={`h-2.5 w-2.5 shrink-0 rounded-full ${tone.dot}`} />{item.status}</span><span className="min-w-0 text-right font-medium leading-5">{item.registrationLabel}</span></div>}
    <div className={`${compact ? 'mt-3' : 'mt-4'} space-y-2.5 text-[12px] font-semibold text-[#6d7c92]`}>
      <p className="flex items-center gap-3"><CalendarDays className="h-4 w-4 shrink-0 text-[#71839f]" /><span className="w-16 shrink-0">报名截止</span><strong className="text-[#52637c]">{formatDeadline(item.registrationDeadline)}</strong></p>
      <p className="flex items-center gap-3"><CalendarDays className="h-4 w-4 shrink-0 text-[#71839f]" /><span className="w-16 shrink-0">比赛时间</span><strong className="text-[#52637c]">{formatDateRange(item.competitionPeriodDisplay || item.competitionPeriod)}</strong></p>
    </div>
    <div className={`${compact ? 'mt-3' : 'mt-4'} flex min-h-7 flex-wrap gap-2`}>
      {item.tags.slice(0, 4).map((tag) => <span key={tag} className="rounded-lg bg-[#f0f4fb] px-3 py-1.5 text-[11px] font-semibold text-[#617493]">{tag}</span>)}
    </div>
    <div className={`${compact ? 'mt-4 pt-3' : 'mt-auto pt-4'} flex items-center justify-between border-t border-[#edf0f5]`}>
      {item.noticeUrl ? <a href={item.noticeUrl} target="_blank" rel="noreferrer" className="text-[12px] font-black text-[#315fb6] hover:underline">查看详情</a> : <span className="text-[12px] font-bold text-[#9aa5b6]">待官方通知</span>}
      {item.officialUrl ? <a href={item.officialUrl} target="_blank" rel="noreferrer" className="inline-flex items-center gap-2 rounded-full bg-[#edf3ff] px-5 py-2.5 text-[13px] font-bold text-[#2862bf] transition hover:bg-[#e2ecff]">前往官网 <ExternalLink className="h-4 w-4" /></a> : null}
    </div>
  </article>;
}

export default function CompetitionHubView() {
  const competitionFavoritesStorage = 'roadwise-competition-favorites-v1';
  const [view, setView] = useState<'registering' | 'upcoming' | 'all'>('registering');
  const [items, setItems] = useState<Competition[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [query, setQuery] = useState('');
  const [layout, setLayout] = useState<'grid' | 'list'>('grid');
  const [directionFilter, setDirectionFilter] = useState('全部方向');
  const [levelFilter, setLevelFilter] = useState('全部级别');
  const [periodFilter, setPeriodFilter] = useState('全部时间');
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [favoriteIds, setFavoriteIds] = useState<Set<string>>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(competitionFavoritesStorage) || '[]');
      return new Set(Array.isArray(saved) ? saved.filter((value): value is string => typeof value === 'string') : []);
    } catch {
      return new Set();
    }
  });

  useEffect(() => {
    localStorage.setItem(competitionFavoritesStorage, JSON.stringify([...favoriteIds]));
  }, [favoriteIds]);

  function toggleFavorite(id: string) {
    setFavoriteIds((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    fetch(`${API_BASE_URL}/api/competitions?view=${view}`, { headers: getAuthHeaders() })
      .then(async (response) => {
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || '赛事信息加载失败');
        if (!cancelled) setItems(payload.items || []);
      })
      .catch((cause) => { if (!cancelled) setError(cause instanceof Error ? cause.message : '赛事信息加载失败'); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [view]);

  const directionOptions = ['计算机类', '人工智能', '软件工程', '电子信息类', '数学类', '机械工程类', '经济管理类', '生物医学类', '建筑设计类', '语言文学类', '艺术设计类', '法学类', '不限专业'];
  const levelOptions = Array.from(new Set<string>(items.map((item) => item.level).filter(Boolean))).sort((a, b) => a.localeCompare(b, 'zh-CN'));
  const directionKeywords: Record<string, string[]> = {
    计算机类: ['计算机', '程序设计', '编程', '算法', '网络', '信息技术', '数据分析'],
    人工智能: ['人工智能', '智能', '机器人', '自动驾驶', '机器学习', '深度学习'],
    软件工程: ['软件', '程序设计', '编程', '软件工程', '信息系统'],
    电子信息类: ['电子', '电路', '通信', '嵌入式', '芯片', '信息技术', '集成电路'],
    数学类: ['数学', '数学建模', '统计', '数据分析', '建模'],
    机械工程类: ['机械', '制造', '汽车', '机器人', '结构设计', '工程设计'],
    经济管理类: ['经济', '管理', '市场', '营销', '调查', '金融', '会计', '财会', '财务', '审计', '税务'],
    生物医学类: ['生物', '医学', '医药', '生命科学', '化学', '医疗'],
    建筑设计类: ['建筑', '土木', '结构设计', '工程设计', '城乡规划'],
    语言文学类: ['英语', '语言', '演讲', '写作', '文学', '翻译'],
    艺术设计类: ['设计', '艺术', '数字媒体', '广告', '创意'],
    法学类: ['法律', '法学', '知识产权', '合规'],
  };

  function directionMatches(item: Competition, direction: string) {
    if (direction === '全部方向') return true;
    const keywords = directionKeywords[direction] || [];
    const searchable = `${item.name} ${item.tags.join(' ')}`;
    const unrestricted = ['创新创业', '创业', '商业计划', '挑战杯', '创意'].some((keyword) => searchable.includes(keyword));
    if (direction === '不限专业') return unrestricted;
    if (unrestricted) return true;
    return keywords.some((keyword) => searchable.includes(keyword));
  }

  const normalizedQuery = query.trim().toLowerCase();
  const filteredItems = items.filter((item) => {
    const matchesQuery = !normalizedQuery || `${item.name} ${item.tags.join(' ')} ${item.sourceName}`.toLowerCase().includes(normalizedQuery);
    const matchesDirection = directionMatches(item, directionFilter);
    const matchesLevel = levelFilter === '全部级别' || item.level === levelFilter;
    const matchesFavorites = !favoriteOnly || favoriteIds.has(item.id);
    return matchesQuery && matchesDirection && matchesLevel && periodMatches(item, periodFilter) && matchesFavorites;
  });

  const selectClass = 'h-10 appearance-none rounded-full border border-[#e1e6f0] bg-white pl-4 pr-9 text-[11px] font-bold text-[#64748a] shadow-[0_2px_8px_rgba(46,67,101,0.04)] outline-none transition hover:border-[#c7d5eb] focus:border-[#9eb7e4]';

  return <main className="opportunity-page h-full min-h-0 overflow-y-auto px-8 py-8">
    <div className="opportunity-content mx-auto max-w-6xl">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="opportunity-title-in flex items-center gap-3">
          <h1 className="opportunity-title text-[32px] leading-tight">赛事机会</h1>
        </div>
        <div className="flex w-full flex-wrap items-center gap-2 md:w-auto">
          <div className="flex h-9 overflow-hidden rounded-full bg-[#f5f8fd]"><button type="button" aria-label="网格视图" onClick={() => setLayout('grid')} className={`grid w-10 place-items-center ${layout === 'grid' ? 'bg-[#edf3ff] text-[#315fb6]' : 'text-[#65758d]'}`}><Grid2X2 className="h-4 w-4" /></button><button type="button" aria-label="列表视图" onClick={() => setLayout('list')} className={`grid w-10 place-items-center ${layout === 'list' ? 'bg-[#edf3ff] text-[#315fb6]' : 'text-[#65758d]'}`}><List className="h-4 w-4" /></button></div>
          <button type="button" aria-label="只看星标赛事" aria-pressed={favoriteOnly} onClick={() => setFavoriteOnly((value) => !value)} className={`grid h-9 w-10 place-items-center rounded-full transition focus:outline-none focus:ring-2 focus:ring-[#d7e1f2] ${favoriteOnly ? 'bg-[#edf2ff] text-[#315fb6]' : 'bg-white text-[#65758d]'}`}><Star className="h-4 w-4" fill={favoriteOnly ? 'currentColor' : 'none'} /></button>
          {[
            ['registering', '正在报名'],
            ['upcoming', '即将报名'],
            ['all', '全部赛事与赛历'],
          ].map(([value, label]) => (
            <button key={value} type="button" onClick={() => setView(value as 'registering' | 'upcoming' | 'all')} className={`flex h-9 shrink-0 items-center gap-1.5 rounded-full px-4 text-[11px] font-bold focus:outline-none focus:ring-2 focus:ring-[#d7e1f2] ${view === value ? 'bg-[#edf2ff] text-[#2859c4]' : 'bg-white text-[#64748a]'}`}>
              {label}
              <ChevronRight className="h-3.5 w-3.5 text-[#7895d0]" />
            </button>
          ))}
        </div>
      </div>
      <div className="mt-5 flex flex-wrap items-center justify-between gap-3">
        <label className="flex h-12 w-full max-w-[470px] items-center gap-3 rounded-full border border-[#e1e6f0] bg-white px-5 text-[#71839f] shadow-[0_2px_8px_rgba(46,67,101,0.04)]"><Search className="h-5 w-5" /><input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索赛事名称、关键词" className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#9aa7ba]" /></label>
        <div className="flex flex-wrap items-center justify-end gap-2">
          <label className="relative"><span className="sr-only">按专业方向筛选</span><select value={directionFilter} onChange={(event) => setDirectionFilter(event.target.value)} className={selectClass}><option>全部方向</option>{directionOptions.map((option) => <option key={option}>{option}</option>)}</select><ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#7895d0]" /></label>
          <label className="relative"><span className="sr-only">按赛事级别筛选</span><select value={levelFilter} onChange={(event) => setLevelFilter(event.target.value)} className={selectClass}><option>全部级别</option>{levelOptions.map((option) => <option key={option}>{option}</option>)}</select><ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#7895d0]" /></label>
          <label className="relative"><span className="sr-only">按通常举行时间筛选</span><select value={periodFilter} onChange={(event) => setPeriodFilter(event.target.value)} className={`${selectClass} pr-8`}><option value="全部时间">通常举行时间</option>{periodOptions.slice(1).map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select><ChevronDown className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#7895d0]" /></label>
        </div>
      </div>
      {error && <div className="mt-5 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</div>}
      {loading ? <div className="mt-6 grid gap-4 md:grid-cols-2 lg:grid-cols-3"><div className="h-80 animate-pulse rounded-2xl bg-white" /><div className="h-80 animate-pulse rounded-2xl bg-white" /><div className="h-80 animate-pulse rounded-2xl bg-white" /></div> : <div className={`mt-6 grid gap-4 ${layout === 'grid' ? 'md:grid-cols-2 lg:grid-cols-3' : 'grid-cols-1'}`}>{filteredItems.map((item) => <CompetitionCard key={item.id} item={item} compact={layout === 'list'} isFavorite={favoriteIds.has(item.id)} onToggleFavorite={toggleFavorite} />)}</div>}
      {!loading && !filteredItems.length && <div className="mt-6 rounded-2xl border border-dashed border-[#ccd5e6] bg-white p-10 text-center text-sm text-[#8793a8]">没有匹配的赛事，换一个关键词或筛选条件试试。</div>}
    </div>
  </main>;
}
  const periodOptions = [
    { value: '全部时间', label: '通常举行时间' },
    { value: '1-3月', label: '1–3 月' },
    { value: '4-6月', label: '4–6 月' },
    { value: '7-9月', label: '7–9 月' },
    { value: '10-12月', label: '10–12 月' },
  ];

  function periodMatches(item: Competition, value: string) {
    if (value === '全部时间') return true;
    const period = `${item.usualCompetitionPeriod} ${item.competitionPeriod}`;
    const months = Array.from(period.matchAll(/(1[0-2]|[1-9])月/g), (match) => Number(match[1]));
    if (!months.length) return true;
    const [start, end] = value.split('-').map((month) => Number(month.replace('月', '')));
    return months.some((month) => month >= start && month <= end);
  }
