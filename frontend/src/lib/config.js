const rawBaseUrl = import.meta.env.VITE_API_BASE_URL?.trim();

export const API_BASE_URL =
  rawBaseUrl && rawBaseUrl.length > 0
    ? rawBaseUrl.replace(/\/$/, '')
    : 'http://localhost:8000/api/v1';

export const APP_NAME = 'DocChat';

export const STORAGE_KEYS = {
  token: 'docchat.auth.token',
  user: 'docchat.auth.user',
  activeKnowledgeBaseId: 'docchat.workspace.activeKnowledgeBaseId',
};

export const DOCUMENT_STATUS = {
  UPLOADED: 'uploaded',
  PROCESSING: 'processing',
  COMPLETED: 'completed',
  FAILED: 'failed',
};

export const POLL_INTERVAL_MS = 4000;
export const MAX_UPLOAD_MB = 25;
export const ACCEPTED_DOCUMENTS = '.pdf,.txt,text/plain,application/pdf';

export const FIREBASE_CONFIG = {
  apiKey: import.meta.env.VITE_FIREBASE_API_KEY,
  authDomain: import.meta.env.VITE_FIREBASE_AUTH_DOMAIN,
  projectId: import.meta.env.VITE_FIREBASE_PROJECT_ID,
  storageBucket: import.meta.env.VITE_FIREBASE_STORAGE_BUCKET,
  messagingSenderId: import.meta.env.VITE_FIREBASE_MESSAGING_SENDER_ID,
  appId: import.meta.env.VITE_FIREBASE_APP_ID,
};

export const isFirebaseConfigured = Object.values(FIREBASE_CONFIG).every(
  (value) => typeof value === 'string' && value.trim().length > 0,
);
