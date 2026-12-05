import { create } from 'zustand';
import { STORAGE_KEYS } from '../lib/config';
import { readJson, removeItem, writeJson } from '../lib/storage';
import { getErrorMessage } from '../lib/errors';
import * as authService from '../services/authService';
import * as firebaseAuthService from '../services/firebaseAuthService';
import { setUnauthorizedHandler } from '../services/http';

const storedToken = readJson(STORAGE_KEYS.token);
const storedUser = readJson(STORAGE_KEYS.user);

function persistSession(result) {
  writeJson(STORAGE_KEYS.token, result.access_token);
  writeJson(STORAGE_KEYS.user, result.user);
}

function clearSession() {
  removeItem(STORAGE_KEYS.token);
  removeItem(STORAGE_KEYS.user);
  removeItem(STORAGE_KEYS.activeKnowledgeBaseId);
}

function toMessage(error, fallback) {
  const code = error?.code || '';
  if (code.startsWith('auth/')) return firebaseAuthService.getFirebaseErrorMessage(error, fallback);
  return getErrorMessage(error, fallback);
}

export const useAuthStore = create((set, get) => ({
  token: storedToken,
  user: storedUser,
  status: 'idle', // idle | loading | authenticated | anonymous
  error: null,
  sessionMessage: null,
  isInitialized: false,

  initialize: async () => {
    if (get().isInitialized) return;
    const token = get().token;
    if (!token) {
      set({ status: 'anonymous', isInitialized: true, user: null });
      return;
    }

    set({ status: 'loading', error: null });
    try {
      const user = await authService.getCurrentUser();
      writeJson(STORAGE_KEYS.user, user);
      set({ user, status: 'authenticated', isInitialized: true, sessionMessage: null });
    } catch {
      clearSession();
      await firebaseAuthService.firebaseSignOut();
      set({
        token: null,
        user: null,
        status: 'anonymous',
        isInitialized: true,
        sessionMessage: 'Your session expired. Please sign in again.',
      });
    }
  },

  login: async (credentials) => {
    set({ status: 'loading', error: null, sessionMessage: null });
    try {
      const result = await authService.login(credentials);
      persistSession(result);
      set({
        token: result.access_token,
        user: result.user,
        status: 'authenticated',
        error: null,
        isInitialized: true,
      });
      return result;
    } catch (error) {
      const message = toMessage(error, 'Unable to sign in.');
      set({ status: 'anonymous', error: message, token: null, user: null });
      throw error;
    }
  },

  loginWithFirebase: async (credentials) => {
    set({ status: 'loading', error: null, sessionMessage: null });
    try {
      const firebaseResult = await firebaseAuthService.loginWithEmail(credentials);
      const result = await authService.firebaseLogin({
        id_token: firebaseResult.idToken,
        full_name: firebaseResult.fullName,
      });
      persistSession(result);
      set({
        token: result.access_token,
        user: result.user,
        status: 'authenticated',
        error: null,
        isInitialized: true,
      });
      return result;
    } catch (error) {
      await firebaseAuthService.firebaseSignOut();
      const message = toMessage(error, 'Unable to sign in with Firebase.');
      set({ status: 'anonymous', error: message, token: null, user: null });
      throw error;
    }
  },

  loginWithGoogle: async () => {
    set({ status: 'loading', error: null, sessionMessage: null });
    try {
      const firebaseResult = await firebaseAuthService.loginWithGoogle();
      const result = await authService.firebaseLogin({
        id_token: firebaseResult.idToken,
        full_name: firebaseResult.fullName,
      });
      persistSession(result);
      set({
        token: result.access_token,
        user: result.user,
        status: 'authenticated',
        error: null,
        isInitialized: true,
      });
      return result;
    } catch (error) {
      await firebaseAuthService.firebaseSignOut();
      const message = toMessage(error, 'Unable to sign in with Google.');
      set({ status: 'anonymous', error: message, token: null, user: null });
      throw error;
    }
  },

  register: async (payload) => {
    set({ status: 'loading', error: null, sessionMessage: null });
    try {
      const result = await authService.register(payload);
      persistSession(result);
      set({
        token: result.access_token,
        user: result.user,
        status: 'authenticated',
        error: null,
        isInitialized: true,
      });
      return result;
    } catch (error) {
      const message = toMessage(error, 'Unable to create your account.');
      set({ status: 'anonymous', error: message });
      throw error;
    }
  },

  registerWithFirebase: async (payload) => {
    set({ status: 'loading', error: null, sessionMessage: null });
    try {
      const firebaseResult = await firebaseAuthService.registerWithEmail(payload);
      const result = await authService.firebaseLogin({
        id_token: firebaseResult.idToken,
        full_name: payload.fullName?.trim() || firebaseResult.fullName,
      });
      persistSession(result);
      set({
        token: result.access_token,
        user: result.user,
        status: 'authenticated',
        error: null,
        isInitialized: true,
      });
      return result;
    } catch (error) {
      await firebaseAuthService.firebaseSignOut();
      const message = toMessage(error, 'Unable to create your account with Firebase.');
      set({ status: 'anonymous', error: message });
      throw error;
    }
  },

  updateProfile: async (payload) => {
    const user = await authService.updateProfile(payload);
    writeJson(STORAGE_KEYS.user, user);
    set({ user });
    return user;
  },

  logout: async () => {
    try {
      await authService.logout();
      await firebaseAuthService.firebaseSignOut();
    } finally {
      clearSession();
      set({
        token: null,
        user: null,
        status: 'anonymous',
        error: null,
        sessionMessage: null,
        isInitialized: true,
      });
    }
  },

  clearError: () => set({ error: null }),
  clearSessionMessage: () => set({ sessionMessage: null }),

  handleUnauthorized: () => {
    const hadToken = Boolean(get().token);
    clearSession();
    void firebaseAuthService.firebaseSignOut();
    set({
      token: null,
      user: null,
      status: 'anonymous',
      isInitialized: true,
      sessionMessage: hadToken
        ? 'Your session expired. Please sign in again.'
        : 'Please sign in to continue.',
    });
  },
}));

// Wire Axios 401 handling to the store.
setUnauthorizedHandler(() => {
  useAuthStore.getState().handleUnauthorized();
});
