import { create } from 'zustand';
import { STORAGE_KEYS } from '../lib/config';
import { readJson, writeJson } from '../lib/storage';
import { getErrorMessage } from '../lib/errors';
import * as knowledgeBaseService from '../services/knowledgeBaseService';

export const useWorkspaceStore = create((set, get) => ({
  knowledgeBases: [],
  activeKnowledgeBaseId: readJson(STORAGE_KEYS.activeKnowledgeBaseId),
  status: 'idle', // idle | loading | ready | error
  error: null,
  hasLoaded: false,

  fetchKnowledgeBases: async ({ force = false } = {}) => {
    if (get().status === 'loading') return get().knowledgeBases;
    if (get().hasLoaded && !force) return get().knowledgeBases;

    set({ status: 'loading', error: null });
    try {
      const response = await knowledgeBaseService.listKnowledgeBases();
      const items = response.items ?? [];
      let activeId = get().activeKnowledgeBaseId;

      const activeExists = items.some((kb) => kb.id === activeId);
      if (!activeExists) {
        activeId = items[0]?.id ?? null;
      }

      if (activeId) writeJson(STORAGE_KEYS.activeKnowledgeBaseId, activeId);

      set({
        knowledgeBases: items,
        activeKnowledgeBaseId: activeId,
        status: 'ready',
        hasLoaded: true,
        error: null,
      });
      return items;
    } catch (error) {
      const message = getErrorMessage(error, 'Unable to load workspaces.');
      set({ status: 'error', error: message, hasLoaded: true });
      return [];
    }
  },

  setActiveKnowledgeBase: (id) => {
    writeJson(STORAGE_KEYS.activeKnowledgeBaseId, id);
    set({ activeKnowledgeBaseId: id });
  },

  getActiveKnowledgeBase: () => {
    const { knowledgeBases, activeKnowledgeBaseId } = get();
    return knowledgeBases.find((kb) => kb.id === activeKnowledgeBaseId) ?? null;
  },

  createKnowledgeBase: async (payload) => {
    const knowledgeBase = await knowledgeBaseService.createKnowledgeBase(payload);
    set((state) => ({
      knowledgeBases: [knowledgeBase, ...state.knowledgeBases],
      activeKnowledgeBaseId: knowledgeBase.id,
      status: 'ready',
    }));
    writeJson(STORAGE_KEYS.activeKnowledgeBaseId, knowledgeBase.id);
    return knowledgeBase;
  },

  reset: () => {
    set({
      knowledgeBases: [],
      activeKnowledgeBaseId: null,
      status: 'idle',
      error: null,
      hasLoaded: false,
    });
  },
}));
