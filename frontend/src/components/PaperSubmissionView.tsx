import { useEffect, useMemo, useState } from 'react';
import { ChevronDown, Search } from 'lucide-react';
import { API_BASE_URL, getAuthHeaders } from '../lib/api';
import './paper-submission.css';

type PaperCall = {
  id: string;
  title: string;
  acronym: string;
  area: string;
  source: string;
  sourceUrl: string;
  officialUrl: string | null;
  deadline: string | null;
  estimatedDeadline?: string;
  estimateBasis?: string[];
  conferenceDate: string;
  location: string;
  rank: string;
  tags: string[];
  verification: string;
  status?: string;
  audience?: string;
  audienceUrl?: string;
};

const areaOptions = ['全部方向', '人工智能', '经管'];

const topicTones = new Map([
  ['CCF', 'blue'],
  ['AI', 'mint'],
  ['人工智能', 'mint'],
  ['经管', 'coral'],
  ['经济', 'coral'],
  ['待核验', 'yellow'],
]);

function topicTone(tag: string) {
  return topicTones.get(tag) ?? 'lilac';
}

function formatDate(value: string | null) {
  if (!value) return '待公布';
  const date = new Date(`${value}T00:00:00`);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString('zh-CN', { year: 'numeric', month: 'short', day: 'numeric' });
}

function sourceName(value: string) {
  return value.split(' · ')[0];
}

export default function PaperSubmissionView() {
  const [items, setItems] = useState<PaperCall[]>([]);
  const [area, setArea] = useState('全部方向');
  const [query, setQuery] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    async function loadCalls() {
      try {
        const response = await fetch(`${API_BASE_URL}/api/paper-calls`, { headers: getAuthHeaders() });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.detail || '征稿信息加载失败');
        setItems(Array.isArray(payload.items) ? payload.items : []);
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : '征稿信息加载失败');
      } finally {
        setLoading(false);
      }
    }

    void loadCalls();
  }, []);

  const filteredItems = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    return items.filter((item) => {
      const searchable = `${item.title} ${item.acronym} ${item.location} ${item.tags.join(' ')} ${item.source} ${item.audience ?? ''}`.toLowerCase();
      return (area === '全部方向' || item.area === area)
        && (!normalized || searchable.includes(normalized));
    });
  }, [area, items, query]);

  const cell = 'border border-[#d9e0eb] px-2.5 py-1.5 align-middle';
  const headerCell = 'border border-[#d9e0eb] px-2.5 py-2 text-left font-semibold';

  return (
    <main className="h-full min-h-0 overflow-y-auto bg-[#f4f6fa] px-4 py-5 text-[#334760] sm:px-6">
      <div className="mx-auto max-w-[1440px]">
        <header className="opportunity-title-in mb-4">
          <h1 className="opportunity-title text-[32px] leading-tight">论文投稿</h1>
        </header>

        <section aria-labelledby="paper-calls-heading">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <label className="flex h-10 w-full max-w-[340px] items-center gap-2.5 rounded-full border border-[#e1e6f0] bg-white px-4 text-[#71839f] shadow-[0_2px_8px_rgba(46,67,101,0.04)] focus-within:border-[#9eb7e4]">
              <Search aria-hidden="true" className="h-4 w-4 shrink-0" />
              <input
                type="search"
                aria-label="搜索征稿"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                placeholder="搜索会议、地点或主题"
                className="min-w-0 flex-1 bg-transparent text-[14px] outline-none placeholder:text-[#9aa7ba]"
              />
            </label>
            <div className="relative ml-auto">
              <select
                aria-label="研究方向"
                value={area}
                onChange={(event) => setArea(event.target.value)}
                className="h-10 appearance-none rounded-full border border-[#e1e6f0] bg-white pl-4 pr-9 text-[11px] font-bold text-[#64748a] shadow-[0_2px_8px_rgba(46,67,101,0.04)] outline-none transition hover:border-[#c7d5eb] focus:border-[#9eb7e4]"
              >
                {areaOptions.map((item) => <option key={item} value={item}>{item}</option>)}
              </select>
              <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#7895d0]" />
            </div>
          </div>
          <div className="paper-calls-toolbar flex flex-wrap items-center gap-2 border border-[#d9e0eb] px-2.5 py-2">
            <h2 id="paper-calls-heading" className="text-sm font-semibold">征稿信息</h2>
            <span className="text-xs tabular-nums text-[#5e7089]" role="status">
              {loading ? '加载中…' : `${filteredItems.length} 条`}
            </span>
          </div>

          {error && <p role="alert" className="border-x border-[#d9e0eb] bg-amber-50 px-3 py-2 text-xs text-amber-900">{error}</p>}

          <div className="-mt-px overflow-x-auto">
            <table aria-labelledby="paper-calls-heading" aria-busy={loading} className="paper-calls-table w-full min-w-[740px] table-fixed border-collapse text-[13px] leading-[1.45]">
              <thead className="bg-[#e3e9f2] text-xs text-[#455a76]">
                <tr>
                  <th scope="col" className={`${headerCell} w-[29%]`}>会议名称</th>
                  <th scope="col" className={`${headerCell} w-[13%]`}>地点</th>
                  <th scope="col" className={`${headerCell} w-[13%]`}>投稿截止</th>
                  <th scope="col" className={`${headerCell} w-[13%]`}>会议时间</th>
                  <th scope="col" className={`${headerCell} w-[16%]`}>征稿对象</th>
                  <th scope="col" className={headerCell}>研究主题</th>
                </tr>
              </thead>
              <tbody className="[overflow-wrap:anywhere]">
                {filteredItems.map((item) => (
                  <tr key={item.id}>
                    <td className={cell}>
                      <a href={item.officialUrl || item.sourceUrl} target="_blank" rel="noreferrer" className="font-medium underline decoration-[#9eb3d1] underline-offset-2">{item.title}</a>
                      <div className="mt-0.5 text-xs text-[#5e7089]">
                        {item.acronym && !item.title.toLowerCase().includes(item.acronym.toLowerCase()) && <>{item.acronym} · </>}
                        {item.rank} · {sourceName(item.source)}
                      </div>
                    </td>
                    <td className={cell}>{item.location}</td>
                    <td className={`${cell} tabular-nums`}>
                      {item.estimatedDeadline ? (
                        <>
                          <span title={item.estimateBasis?.join('、')}>预计 {item.estimatedDeadline.slice(0, 7).replace('-', ' 年 ')} 月</span>
                          <span className="block text-xs text-[#5e7089]">官方尚未公布</span>
                        </>
                      ) : (
                        <>
                          {formatDate(item.deadline)}
                          {item.status && <span className="block text-xs text-[#5e7089]">{item.status}</span>}
                        </>
                      )}
                    </td>
                    <td className={cell}>{item.conferenceDate}</td>
                    <td className={cell}>
                      {item.audience || (item.estimatedDeadline ? '本届征稿对象待公布' : '本届投稿资格待核实')}
                      {item.audienceUrl && (
                        <a href={item.audienceUrl} target="_blank" rel="noreferrer" className="mt-0.5 block text-xs text-[#315b93] underline underline-offset-2">
                          查看资格原文
                        </a>
                      )}
                    </td>
                    <td className={cell}>
                      <div className="flex flex-wrap gap-1">
                        {item.tags.slice(0, 5).map((tag) => (
                          <span key={tag} data-tone={topicTone(tag)} className="paper-calls-topic rounded border px-1.5 py-0.5 text-xs">{tag}</span>
                        ))}
                      </div>
                    </td>
                  </tr>
                ))}
                {!filteredItems.length && (
                  <tr className="bg-[#eef2f8]">
                    <td colSpan={6} className={`${cell} py-6 text-center text-[#5e7089]`}>
                      {loading ? '正在加载征稿信息…' : error ? '加载失败，可重新进入页面重试。' : '没有匹配的征稿信息。'}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-[#5e7089]">仅展示未来一年内尚未截止的征稿。预计月份参考往届截稿日期，列在已公布日期之后。</p>
        </section>
      </div>
    </main>
  );
}
