import { initializeApp, getApps } from 'firebase/app';
import { getAuth } from 'firebase/auth';
import { FIREBASE_CONFIG, isFirebaseConfigured } from './config';

const app = isFirebaseConfigured
  ? (getApps()[0] ?? initializeApp(FIREBASE_CONFIG))
  : null;

export const firebaseAuth = app ? getAuth(app) : null;
export const firebaseEnabled = Boolean(app);
