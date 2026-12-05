import { useCallback, useEffect, useMemo, useState } from 'react';
import { ArrowUpRight, ChevronDown, ExternalLink, Search } from 'lucide-react';
import { API_BASE_URL, getAuthHeaders } from '../lib/api';

type TechnologyItem = { id: string; title: string; summary: string; url: string; source: string; kind: string; tags: string[]; metric?: string; publishedAt?: string; primaryCategory?: string | null; subCategory?: string | null; imageUrl?: string };
type TechnologySource = { id: string; name: string; description: string; url: string; logoUrl?: string };
type TechnologyData = { categories: string[]; featured: TechnologyItem; trends: { name: string; score: number }[]; items: TechnologyItem[]; sources: TechnologySource[]; updatedAt: string; notice?: string; errors?: string[] };

const kindLabel: Record<string, string> = { RESEARCH: 'RESEARCH', 'OPEN SOURCE': 'OPEN SOURCE', MODEL: 'MODEL', COMMUNITY: 'COMMUNITY' };
export default function TechnologyFrontierView() {
  const [data, setData] = useState<TechnologyData | null>(null);
  const [tab, setTab] = useState('全部');
  const [query, setQuery] = useState('');
  const [sortMode, setSortMode] = useState<'hot' | 'newest' | 'oldest'>('hot');
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState('');

  const load = useCallback(async (refresh = false) => {
    setError('');
    setRefreshing(true);
    try {
      const response = await fetch(`${API_BASE_URL}/api/technology-frontier${refresh ? '?refresh=true' : ''}`, { headers: getAuthHeaders() });
      const payload = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(payload.detail || `加载失败（${response.status}）`);
      setData(payload);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : '暂时无法获取技术前沿数据');
    } finally { setRefreshing(false); }
  }, []);

  useEffect(() => { void load(); }, [load]);

  const filteredItems = useMemo(() => {
    const uniqueItems: TechnologyItem[] = Array.from(new Map<string, TechnologyItem>((data?.items || []).map((item) => [item.title.trim().toLowerCase(), item])).values());
    const items = uniqueItems.filter((item) => {
    const text = `${item.title} ${item.summary} ${item.source} ${item.metric || ''} ${item.tags.join(' ')}`.toLowerCase();
    const matchesQuery = !query.trim() || text.includes(query.trim().toLowerCase());
    const matchesTab = tab === '全部' || (tab === '前沿论文' && item.kind === 'RESEARCH') || (tab === '开源项目' && item.kind === 'OPEN SOURCE') || (tab === '模型与工具' && ['MODEL', 'TOOL'].includes(item.kind)) || (tab === '科技新闻' && item.kind === 'COMMUNITY');
    return matchesQuery && matchesTab;
    });
    return [...items].sort((left, right) => {
      if (sortMode === 'newest' || sortMode === 'oldest') {
        const leftTime = new Date(left.publishedAt || 0).getTime();
        const rightTime = new Date(right.publishedAt || 0).getTime();
        return sortMode === 'newest' ? rightTime - leftTime : leftTime - rightTime;
      }
      const number = (value?: string) => Number((value || '').replace(/[^0-9]/g, '')) || 0;
      return number(right.metric) - number(left.metric);
    });
  }, [data?.items, query, sortMode, tab]);

  return <main className="opportunity-page h-full min-h-0 overflow-y-auto px-8 py-8">
    <div className="opportunity-content mx-auto max-w-6xl">
      <header className="opportunity-title-in flex items-center gap-3"><h1 className="opportunity-title text-[32px] leading-tight">技术前沿</h1></header>

      <section className="mt-8"><div className="flex flex-wrap gap-7 border-b border-[#e1e6ef] text-sm font-bold text-[#7a879b]">{['全部', '前沿论文', '开源项目', '模型与工具', '科技新闻'].map((item) => <button key={item} type="button" onClick={() => setTab(item)} className={`border-b-2 pb-3 ${tab === item ? 'border-[#315fb6] text-[#315fb6]' : 'border-transparent'}`}>{item}</button>)}</div><div className="mt-4 flex flex-wrap items-center gap-3"><label className="flex h-10 min-w-[240px] flex-1 items-center gap-2 rounded-xl border border-[#dfe5f2] bg-white px-4 text-sm text-[#92a0b4]"><Search className="h-4 w-4" /><input type="search" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="搜索技术、论文、项目" aria-label="搜索技术、论文、项目" className="w-full bg-transparent outline-none placeholder:text-[#a7b2c3]" /></label><label className="relative inline-flex h-10 min-w-[160px] items-center justify-between gap-3 rounded-full border border-[#dfe5f2] bg-white px-5 text-sm font-semibold text-[#718096] shadow-sm"><span>{sortMode === 'hot' ? '热度排序' : sortMode === 'newest' ? '时间由新到旧' : '时间由旧到新'}</span><select aria-label="排序方式" value={sortMode} onChange={(event) => setSortMode(event.target.value as 'hot' | 'newest' | 'oldest')} className="absolute inset-0 cursor-pointer opacity-0"><option value="hot">热度排序</option><option value="newest">时间由新到旧</option><option value="oldest">时间由旧到新</option></select><ChevronDown className="h-4 w-4" /></label></div><p className="mt-2 text-xs text-[#94a2b7]">{query.trim() ? `检索到 ${filteredItems.length} 条匹配结果` : `共 ${filteredItems.length} 条技术信息`}</p>
        {error && <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">{error}</div>}
        <div className="mt-4 overflow-hidden rounded-2xl border border-[#e1e6ef] bg-white">{filteredItems.map((item) => <article key={item.id} className="grid gap-4 border-b border-[#edf0f5] p-4 last:border-0 md:grid-cols-[140px_1fr_auto] md:items-center"><div className="flex h-16 items-center justify-center overflow-hidden rounded-xl bg-[#f0f3f8] p-3">{item.imageUrl ? <img src={item.imageUrl} alt={item.source} className="h-full w-full object-contain" onError={(event) => { event.currentTarget.style.display = 'none'; }} /> : <span className="text-center text-xs font-bold tracking-[0.12em] text-[#7186a8]">{kindLabel[item.kind] || item.source}</span>}</div><div><h3 className="font-bold text-[#253858]">{item.title}</h3><p className="mt-1 text-xs text-[#91a0b4]">{item.source} · {item.tags.join(' · ')}{item.metric ? ` · ${item.metric}` : ''}</p><p className="mt-2 line-clamp-1 text-sm text-[#718096]">{item.summary}</p></div><a href={item.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sm font-bold text-[#315fb6] hover:underline">分析机会 <ExternalLink className="h-4 w-4" /></a></article>)}{!refreshing && filteredItems.length === 0 && <div className="p-10 text-center text-sm text-[#8793a8]">没有匹配的技术信息</div>}</div>
      </section>

      <p className="mt-4 text-center text-sm font-medium text-[#94a2b7]">仅展示最近一个月技术风向</p>
      <section className="mt-3 rounded-2xl border border-[#e1e6ef] bg-white p-5"><h2 className="text-lg font-black text-[#253858]">信息源</h2><div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{(data?.sources || []).map((source) => <a key={source.id} href={source.url} target="_blank" rel="noreferrer" className="flex items-center justify-between rounded-xl border border-[#edf0f5] p-4 hover:border-[#bfd0ee]"><div className="flex min-w-0 items-center gap-3"><div className="flex h-10 w-10 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-[#f0f3f8]">{source.logoUrl ? <img src={source.logoUrl} alt={source.name} className="h-full w-full object-cover" /> : <span className="text-xs font-bold text-[#7186a8]">{source.name.slice(0, 1)}</span>}</div><div><p className="font-bold text-[#253858]">{source.name}</p><p className="mt-1 text-xs text-[#8b98ab]">{source.description}</p></div></div><ArrowUpRight className="h-4 w-4 shrink-0 text-[#8292aa]" /></a>)}</div></section>
    </div>
  </main>;
}
