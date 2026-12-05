export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:4000';
export const getAuthHeaders = () => {
  const token = localStorage.getItem('roadwise.accessToken') || import.meta.env.VITE_ROADWISE_TOKEN;
  return token ? { Authorization: `Bearer ${token}` } : {};
};
export const API_AUTH_HEADERS = getAuthHeaders();

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...getAuthHeaders(), ...(init?.headers || {}) },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `请求失败（${response.status}）`);
  return payload as T;
}

export const apiRequest = request;

export const apiGetSession = (id: string) => request<{ sessionId: string; messages: any[]; deleted?: boolean }>(`/api/project-agent/sessions/${encodeURIComponent(id)}`);
export const apiListSessions = () => request<{ sessions: any[] }>('/api/project-agent/sessions');
export const apiSaveSession = (id: string, payload: { title?: string; pinned?: boolean; messages?: unknown[] }) => request(`/api/project-agent/sessions/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(payload) });
export const apiDeleteSession = (id: string) => request(`/api/project-agent/sessions/${encodeURIComponent(id)}`, { method: 'DELETE' });
export const apiGetProject = (id: string) => request<any>(`/api/project-agent/projects/${encodeURIComponent(id)}`);
export const apiListProjects = () => request<{ projects: any[] }>('/api/project-agent/projects');
export const apiSaveProject = (id: string, state: any) => request(`/api/project-agent/projects/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(state) });
