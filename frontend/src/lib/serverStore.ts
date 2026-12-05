import { apiListProjects, apiSaveProject } from './api';

const memory = new Map<string, string>();
const currentProjectKey = 'roadwise.project-state.current-project.v1';
const projectCollectionKey = 'roadwise.project-states.v1';
let projectStates: any[] = [];

function syncMemory() {
  const current = projectStates.find((item) => item?.projectId === 'current-project') || null;
  if (current) memory.set(currentProjectKey, JSON.stringify(current));
  memory.set(projectCollectionKey, JSON.stringify(projectStates));
}

export async function hydrateServerStore() {
  try {
    const result = await apiListProjects();
    projectStates = Array.isArray(result.projects) ? result.projects : [];
    syncMemory();
    window.dispatchEvent(new Event('roadwise-project-state-updated'));
  } catch {
    // The UI can still render its bundled demo data while the API is offline.
  }
}

export const serverStore = {
  getItem(key: string) {
    return memory.get(key) ?? null;
  },
  setItem(key: string, value: string) {
    memory.set(key, value);
    if (key === currentProjectKey) {
      try {
        const state = JSON.parse(value);
        projectStates = [...projectStates.filter((item) => item?.projectId !== 'current-project'), state];
        syncMemory();
        void apiSaveProject('current-project', state);
      } catch { /* invalid UI state is ignored */ }
    } else if (key === projectCollectionKey) {
      try {
        projectStates = JSON.parse(value);
        syncMemory();
        projectStates.forEach((state) => state?.projectId && void apiSaveProject(state.projectId, state));
      } catch { /* invalid UI state is ignored */ }
    }
  },
  removeItem(key: string) {
    memory.delete(key);
    if (key === currentProjectKey) {
      projectStates = projectStates.filter((item) => item?.projectId !== 'current-project');
      syncMemory();
    }
  },
};

void hydrateServerStore();
