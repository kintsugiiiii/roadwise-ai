import { useCallback, useEffect, useState } from 'react';
import { ChevronDown, ChevronLeft, ChevronRight, ExternalLink, RefreshCw, Rss, Search } from 'lucide-react';
import { API_BASE_URL, getAuthHeaders } from '../lib/api';

export type OpportunityCategory = 'events' | 'technology' | 'investment';

interface OpportunityItem {
  id: string;
  title: string;
  summary: string;
  url: string;
  source: string;
  publishedAt: string;
  authors?: string[];
  industry?: string;
  fundingAmount?: string | null;
  fundingRound?: string | null;
}

interface OpportunityResponse {
  items: OpportunityItem[];
  updatedAt: string;
  sources: string[];
  industries?: string[];
  heatmap?: { industries: { name: string; count: number; score: number }[]; subIndustries: { name: string; count: number; score: number }[] };
  errors?: string[];
}

const meta: Record<OpportunityCategory, { title: string; description: string; accent: string }> = {
  events: { title: '赛事机会', description: '发现正在进行的竞赛、创新创业赛事和报名机会。', accent: '#315fb6' },
  technology: { title: '技术热点', description: '跟踪人工智能领域的最新研究和技术进展。', accent: '#6f57c8' },
  investment: { title: '投资热点', description: '了解融资事件、资本关注方向和创业赛道动态。', accent: '#0b8f82' },
};

function formatDate(value: string) {
  if (!value) return '时间未知';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('zh-CN');
}

function parsePublishedAt(value: string) {
  const timestamp = Date.parse(value);
  return Number.isFinite(timestamp) ? timestamp : 0;
}

function IndustryRadar({ items }: { items: { name: string; score: number }[] }) {
  const axes = items.slice(0, 6);
  const center = 150;
  const radius = 92;
  const point = (index: number, value: number) => {
    const angle = -Math.PI / 2 + (index * Math.PI * 2) / Math.max(axes.length, 1);
    const distance = radius * value / 100;
    return [center + Math.cos(angle) * distance, center + Math.sin(angle) * distance];
  };
  const polygon = (value: number) => axes.map((_, index) => point(index, value).join(',')).join(' ');
  const values = axes.map((item, index) => point(index, item.score).join(',')).join(' ');
  return <div className="mt-3 rounded-xl bg-[#fbfaf9] p-2"><svg viewBox="0 0 300 300" className="mx-auto h-[250px] w-full max-w-[330px]" role="img" aria-label="产业热度雷达图"><polygon points={polygon(100)} fill="none" stroke="#d9dde2" /><polygon points={polygon(75)} fill="none" stroke="#e7e5e4" /><polygon points={polygon(50)} fill="none" stroke="#e7e5e4" /><polygon points={polygon(25)} fill="none" stroke="#e7e5e4" />{axes.map((item, index) => { const [x, y] = point(index, 100); const [labelX, labelY] = point(index, 116); return <g key={item.name}><line x1={center} y1={center} x2={x} y2={y} stroke="#e7e5e4" /><text x={labelX} y={labelY} textAnchor="middle" dominantBaseline="middle" className="fill-[#52637c] text-[9px] font-bold">{item.name}</text></g>; })}<polygon points={values} fill="#e8b8b5" fillOpacity="0.5" stroke="#1f568c" strokeWidth="2" />{axes.map((item, index) => { const [x, y] = point(index, item.score); return <circle key={`${item.name}-point`} cx={x} cy={y} r="3.5" fill="#1f568c" />; })}</svg><div className="flex flex-wrap justify-center gap-x-3 gap-y-1 text-[10px] text-[#52637c]">{axes.map((item) => <span key={`${item.name}-legend`}>{item.name} {item.score}</span>)}</div></div>;
}

function CapitalWorkspace({ data, loading, error, refreshing, onRefresh }: { data: OpportunityResponse | null; loading: boolean; error: string; refreshing: boolean; onRefresh: () => void }) {
  const [channel, setChannel] = useState('全部渠道');
  const [industry, setIndustry] = useState('全部行业');
  const [round, setRound] = useState('全部轮次');
  const [range, setRange] = useState('近30日');
  const [sortMode, setSortMode] = useState<'newest' | 'hot'>('newest');
  const [query, setQuery] = useState('');
  const [page, setPage] = useState(0);
  const items = data?.items || [];
  const channels = Array.from(new Set(items.map((item) => item.source).filter(Boolean)));
  const industries = Array.from(new Set([...(data?.industries || []), ...items.map((item) => item.industry).filter(Boolean)])) as string[];
  const disclosed = items.filter((item) => item.fundingAmount || item.fundingRound);
  const now = Date.now();
  const startOfYear = new Date(new Date().getFullYear(), 0, 1).getTime();
  const rangeDays = range === '近30日' ? 30 : range === '近90日' ? 90 : null;
  const normalizeRound = (value: string | null | undefined) => (value || '').toLowerCase().replace(/[+\s-]/g, '');
  const filtered = disclosed.filter((item) => {
    const publishedAt = parsePublishedAt(item.publishedAt);
    const matchesRange = range === '今年以来' ? publishedAt >= startOfYear : !rangeDays || (publishedAt > 0 && publishedAt >= now - rangeDays * 24 * 60 * 60 * 1000);
    const matchesRound = round === '全部轮次' || normalizeRound(item.fundingRound).includes(normalizeRound(round));
    const searchable = `${item.title} ${item.summary} ${item.source} ${item.industry || ''}`.toLowerCase();
    return (!query.trim() || searchable.includes(query.trim().toLowerCase())) && (channel === '全部渠道' || item.source === channel) && (industry === '全部行业' || item.industry === industry) && matchesRound && matchesRange;
  });
  const displayItems = industry === '全部行业' ? (() => {
    const groups = Array.from(new Set(filtered.map((item) => item.industry || '其他行业'))).map((name) => filtered.filter((item) => (item.industry || '其他行业') === name));
    const balanced: OpportunityItem[] = [];
    for (let index = 0; groups.some((group) => group[index]); index += 1) groups.forEach((group) => { if (group[index]) balanced.push(group[index]); });
    return balanced;
  })() : filtered;
  const fundingHeatScore = (item: OpportunityItem) => {
    const amountText = (item.fundingAmount || '').replace(/,/g, '').toLowerCase();
    const amountMatch = amountText.match(/[\d.]+/);
    const amount = amountMatch ? Number(amountMatch[0]) : 0;
    const unitMultiplier = amountText.includes('亿') ? 100000000 : amountText.includes('千万') ? 10000000 : amountText.includes('万') ? 10000 : 1;
    const publishedAt = parsePublishedAt(item.publishedAt);
    const ageDays = publishedAt ? Math.max(0, (Date.now() - publishedAt) / (24 * 60 * 60 * 1000)) : 365;
    return Math.log10(Math.max(1, amount * unitMultiplier)) * 10 + Math.max(0, 30 - ageDays);
  };
  const sortedItems = [...displayItems].sort((left, right) => sortMode === 'newest'
    ? parsePublishedAt(right.publishedAt) - parsePublishedAt(left.publishedAt)
    : fundingHeatScore(right) - fundingHeatScore(left));
  const pageSize = 6;
  const pageCount = Math.max(1, Math.ceil(displayItems.length / pageSize));
  const currentPage = Math.min(page, pageCount - 1);
  const visibleItems = sortedItems.slice(currentPage * pageSize, (currentPage + 1) * pageSize);
  useEffect(() => { setPage(0); }, [channel, industry, round, range, query, sortMode]);

  const filterSelectClass = 'h-10 max-w-full appearance-none rounded-full border border-[#e1e6f0] bg-white pl-4 pr-8 text-[12px] font-bold text-[#64748a] shadow-[0_2px_8px_rgba(46,67,101,0.04)]';
  const filterChevronClass = 'pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#7895d0]';

  if (loading) return <main className="opportunity-page h-full min-h-0 overflow-y-auto px-8 py-8"><div className="opportunity-content mx-auto max-w-6xl"><div className="h-10 w-48 animate-pulse rounded bg-white" /><div className="mt-8 grid gap-5 lg:grid-cols-[minmax(0,1.55fr)_minmax(280px,0.85fr)]"><div className="h-[520px] animate-pulse rounded-2xl bg-white" /><div className="h-[520px] animate-pulse rounded-2xl bg-white" /></div></div></main>;

  return <main className="opportunity-page h-full min-h-0 overflow-y-auto px-8 py-8"><div className="opportunity-content mx-auto max-w-6xl">
    <header className="flex items-center justify-between gap-4"><div className="opportunity-title-in flex items-center gap-3"><h1 className="opportunity-title text-[32px] leading-tight">资本风向</h1></div><button type="button" onClick={onRefresh} disabled={refreshing} className="inline-flex items-center gap-2 rounded-xl border border-[#dfe5f2] bg-white px-4 py-2 text-xs font-bold text-[#5f6f86] shadow-sm disabled:opacity-50"><RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} />同步数据</button></header>
    {error && <div className="mt-5 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">{error}</div>}
    <div className="mt-8 grid gap-5 lg:grid-cols-[minmax(0,1.55fr)_minmax(280px,0.85fr)]">
      <section className="min-w-0 rounded-2xl border border-[#e1e6ef] bg-white p-5 shadow-[0_2px_8px_rgba(46,67,101,0.04)]">
        <h2 className="text-xl font-black text-[#253858]">融资动态</h2>
        <div className="mt-4 flex flex-col gap-3">
          <label className="flex h-10 w-full max-w-[430px] items-center gap-2 rounded-full border border-[#e1e6f0] bg-white px-4 text-[#71839f] shadow-[0_2px_8px_rgba(46,67,101,0.04)]">
            <Search aria-hidden="true" className="h-4 w-4 shrink-0" />
            <input aria-label="搜索企业、融资事件" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索企业、融资事件" className="min-w-0 flex-1 bg-transparent text-[13px] outline-none placeholder:text-[#9aa7ba]" />
          </label>
          <div className="flex flex-wrap items-center gap-1.5 pb-1">
            <label className="relative max-w-full">
              <select aria-label="行业" value={industry} onChange={(event) => setIndustry(event.target.value)} className={filterSelectClass}>
                <option>全部行业</option>
                {industries.map((item) => <option key={item}>{item}</option>)}
              </select>
              <ChevronDown aria-hidden="true" className={filterChevronClass} />
            </label>
            <label className="relative max-w-[min(100%,12rem)]">
              <select aria-label="渠道" title={channel} value={channel} onChange={(event) => setChannel(event.target.value)} className={`${filterSelectClass} truncate`}>
                <option>全部渠道</option>
                {channels.map((item) => <option key={item}>{item}</option>)}
              </select>
              <ChevronDown aria-hidden="true" className={filterChevronClass} />
            </label>
            <label className="relative max-w-full">
              <select aria-label="融资轮次" value={round} onChange={(event) => setRound(event.target.value)} className={filterSelectClass}>
                <option>全部轮次</option>
                <option>天使轮</option>
                <option>A轮</option>
                <option>Pre-A轮</option>
                <option>战略投资</option>
              </select>
              <ChevronDown aria-hidden="true" className={filterChevronClass} />
            </label>
            <label className="relative max-w-full">
              <select aria-label="时间范围" value={range} onChange={(event) => setRange(event.target.value)} className={filterSelectClass}>
                <option>近30日</option>
                <option>近90日</option>
                <option>今年以来</option>
              </select>
              <ChevronDown aria-hidden="true" className={filterChevronClass} />
            </label>
            <label className="relative max-w-full">
              <select aria-label="排序方式" value={sortMode} onChange={(event) => setSortMode(event.target.value as 'newest' | 'hot')} className={filterSelectClass}>
                <option value="newest">时间由新到旧</option>
                <option value="hot">热度从高到低</option>
              </select>
              <ChevronDown aria-hidden="true" className={filterChevronClass} />
            </label>
          </div>
        </div>
        <div className="mt-5 overflow-hidden"><div className="grid grid-cols-[minmax(0,1.6fr)_90px_100px_78px] gap-3 bg-[#f3f5f9] px-3 py-2 text-[11px] font-bold text-[#8290a4]"><span>企业 / 行业</span><span>来源</span><span>融资信息</span><span>时间</span></div>{visibleItems.map((item) => <button type="button" key={item.id} onClick={() => window.open(item.url, '_blank', 'noopener,noreferrer')} className="grid w-full grid-cols-[minmax(0,1.6fr)_90px_100px_78px] gap-3 border-b border-[#edf0f5] px-3 py-3 text-left transition hover:bg-[#f8faff]"><span className="min-w-0"><strong className="block truncate text-sm font-bold text-[#34445f]">{item.title}</strong><small className="mt-1 block truncate text-[11px] text-[#9aa5b6]">{item.industry || '其他行业'} · {item.summary || '产业动态'}</small></span><span className="truncate text-xs text-[#718096]">{item.source}</span><span className="truncate text-xs text-[#52637c]">{[item.fundingRound, item.fundingAmount].filter(Boolean).join(' · ')}</span><span className="text-xs text-[#9aa5b6]">{formatDate(item.publishedAt)}</span></button>)}{!filtered.length && <div className="p-10 text-center text-sm text-[#8793a8]">暂时没有识别到已披露融资金额或轮次的记录</div>}</div><div className="mt-4 flex items-center justify-between text-xs text-[#9aa5b6]"><span>当前筛选 {filtered.length} 条</span><div className="flex items-center gap-1"><button type="button" aria-label="上一页" onClick={() => setPage((value) => Math.max(0, value - 1))} disabled={currentPage === 0} className="grid h-7 w-7 place-items-center rounded-md border border-[#e1e6ef] disabled:opacity-40"><ChevronLeft className="h-4 w-4" /></button>{Array.from({ length: pageCount }, (_, index) => <button type="button" key={index} onClick={() => setPage(index)} className={`grid h-7 min-w-7 place-items-center rounded-md px-2 ${currentPage === index ? 'bg-[#edf3ff] font-bold text-[#315fb6]' : 'hover:bg-[#f3f6fb]'}`}>{index + 1}</button>)}<button type="button" aria-label="下一页" onClick={() => setPage((value) => Math.min(pageCount - 1, value + 1))} disabled={currentPage === pageCount - 1} className="grid h-7 w-7 place-items-center rounded-md border border-[#e1e6ef] disabled:opacity-40"><ChevronRight className="h-4 w-4" /></button></div></div></section>
      <aside className="space-y-5"><section className="rounded-2xl border border-[#e1e6ef] bg-white p-5"><div className="flex items-center justify-between"><h2 className="text-xl font-black text-[#253858]">产业热度</h2><span className="text-xs text-[#9aa5b6]">实时统计</span></div><IndustryRadar items={(data?.heatmap?.industries || []).map(({ name, score }) => ({ name, score }))} /></section><section className="rounded-2xl border border-[#e1e6ef] bg-white p-5"><h2 className="text-xl font-black text-[#253858]">细分领域热度</h2><div className="mt-3 space-y-2">{(data?.heatmap?.subIndustries || []).slice(0, 7).map((item, index) => { const colors = ['#1f568c', '#e8a6a1', '#d7a7a4', '#a9c9b5', '#8db99e', '#d8c7a5', '#9cb6d0']; return <div key={item.name} className="flex items-center gap-2 text-xs"><span className="w-28 shrink-0 truncate text-[#52637c]">{item.name}</span><div className="h-2 flex-1 overflow-hidden rounded-full bg-[#f0f0ef]"><div className="h-full rounded-full" style={{ width: `${item.score}%`, backgroundColor: colors[index % colors.length] }} /></div><span className="w-6 text-right text-[#8b98ab]">{item.count}</span></div>; })}</div></section></aside>
    </div>
  </div></main>;
}

export default function OpportunityHubView({ category }: { category: OpportunityCategory }) {
  const [data, setData] = useState<OpportunityResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');
  const current = meta[category];

  const load = useCallback(async (force = false) => {
    setError('');
    force ? setRefreshing(true) : setLoading(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/opportunities/${category}${force ? '?refresh=true' : ''}`, { headers: getAuthHeaders() });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || `加载失败（${response.status}）`);
      setData(payload);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '暂时无法获取信息');
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, [category]);

  useEffect(() => { void load(); }, [load]);

  if (category === 'investment') return <CapitalWorkspace data={data} loading={loading} error={error} refreshing={refreshing} onRefresh={() => void load(true)} />;

  return (
    <main className="h-full min-h-0 overflow-y-auto bg-[#f8f9fd] px-8 py-8">
      <div className="mx-auto max-w-6xl">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 text-sm font-bold" style={{ color: current.accent }}>
              <Rss className="h-4 w-4" /> 实时信息中心
            </div>
            <h1 className="mt-2 text-3xl font-black tracking-tight text-[#253858]">{current.title}</h1>
            <p className="mt-2 text-sm text-[#718096]">{current.description}</p>
          </div>
          <button type="button" onClick={() => void load(true)} disabled={loading || refreshing} className="inline-flex items-center gap-2 rounded-xl border border-[#dfe5f2] bg-white px-4 py-2 text-sm font-bold text-[#5f6f86] shadow-sm hover:border-[#b9c7e4] disabled:opacity-50">
            <RefreshCw className={`h-4 w-4 ${refreshing ? 'animate-spin' : ''}`} /> 刷新信息
          </button>
        </div>

        <div className="mt-6 rounded-2xl border border-[#e4e9f3] bg-white/80 p-4 shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#8793a8]">
            <span>来源：{data?.sources?.join('、') || '公开信息源'}</span>
            <span>{data?.updatedAt ? `更新于 ${formatDate(data.updatedAt)}` : '正在同步'}</span>
          </div>
        </div>

        {error && <div className="mt-5 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm font-semibold text-amber-800">{error}。请确认 FastAPI 服务已启动，或稍后重试。</div>}
        {loading ? <div className="mt-6 grid gap-4 md:grid-cols-2"><div className="h-40 animate-pulse rounded-2xl bg-white" /><div className="h-40 animate-pulse rounded-2xl bg-white" /></div> : (
          <div className="mt-6 grid gap-4 md:grid-cols-2">
            {(data?.items || []).map((item) => (
              <article key={item.id} className="rounded-2xl border border-[#e4e9f3] bg-white p-5 shadow-sm transition-shadow hover:shadow-md">
                <div className="flex items-start justify-between gap-3">
                  <span className="rounded-full bg-[#f1f4fb] px-2.5 py-1 text-[11px] font-bold text-[#718096]">{item.source}</span>
                  <span className="shrink-0 text-xs text-[#9aa5b6]">{formatDate(item.publishedAt)}</span>
                </div>
                <h2 className="mt-4 line-clamp-2 text-lg font-black leading-7 text-[#253858]">{item.title}</h2>
                <p className="mt-3 line-clamp-3 text-sm leading-6 text-[#718096]">{item.summary || '该信息暂无摘要。'}</p>
                {item.authors?.length ? <p className="mt-3 truncate text-xs text-[#9aa5b6]">作者：{item.authors.join('、')}</p> : null}
                <div className="mt-5 flex justify-end">
                  <a href={item.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-xs font-bold text-[#315fb6] hover:underline">查看原文 <ExternalLink className="h-3.5 w-3.5" /></a>
                </div>
              </article>
            ))}
          </div>
        )}
        {!loading && !error && data?.items.length === 0 && <div className="mt-6 rounded-2xl border border-dashed border-[#ccd5e6] bg-white p-10 text-center text-sm text-[#8793a8]">暂时没有获取到内容，请点击“刷新信息”重试。</div>}
      </div>
    </main>
  );
}
