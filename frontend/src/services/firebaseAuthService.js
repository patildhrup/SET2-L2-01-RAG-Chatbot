import {
  createUserWithEmailAndPassword,
  signInWithEmailAndPassword,
  signOut,
  updateProfile as updateFirebaseProfile,
  GoogleAuthProvider,
  signInWithPopup,
  sendPasswordResetEmail,
} from 'firebase/auth';
import { firebaseAuth, firebaseEnabled } from '../lib/firebase';

function requireFirebase() {
  if (!firebaseEnabled || !firebaseAuth) {
    throw new Error(
      'Firebase authentication is not configured. Add VITE_FIREBASE_* values to the frontend environment.',
    );
  }
  return firebaseAuth;
}

export function getFirebaseErrorMessage(error, fallback = 'Authentication failed. Please try again.') {
  const code = error?.code || '';
  const map = {
    'auth/invalid-email': 'Enter a valid email address.',
    'auth/missing-password': 'Password is required.',
    'auth/invalid-credential': 'Incorrect email or password.',
    'auth/user-not-found': 'No account found with this email.',
    'auth/wrong-password': 'Incorrect email or password.',
    'auth/email-already-in-use': 'An account with this email already exists.',
    'auth/weak-password': 'Password should be at least 6 characters.',
    'auth/too-many-requests': 'Too many attempts. Please wait a moment and try again.',
    'auth/popup-closed-by-user': 'Sign-in was cancelled.',
    'auth/popup-blocked': 'The sign-in popup was blocked. Please allow popups and try again.',
    'auth/network-request-failed': 'Network error. Check your connection and try again.',
    'auth/unauthorized-domain': 'This domain is not authorized for Firebase sign-in.',
  };
  if (map[code]) return map[code];
  if (typeof error?.message === 'string' && error.message.startsWith('Firebase:')) {
    return fallback;
  }
  return error?.message || fallback;
}

export async function registerWithEmail({ email, password, fullName }) {
  const auth = requireFirebase();
  const credential = await createUserWithEmailAndPassword(auth, email, password);
  if (fullName) {
    await updateFirebaseProfile(credential.user, { displayName: fullName });
  }
  const idToken = await credential.user.getIdToken();
  return {
    idToken,
    email: credential.user.email ?? email,
    fullName: fullName || credential.user.displayName || null,
  };
}

export async function loginWithEmail({ email, password }) {
  const auth = requireFirebase();
  const credential = await signInWithEmailAndPassword(auth, email, password);
  const idToken = await credential.user.getIdToken();
  return {
    idToken,
    email: credential.user.email ?? email,
    fullName: credential.user.displayName || null,
  };
}

export async function loginWithGoogle() {
  const auth = requireFirebase();
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({ prompt: 'select_account' });
  const credential = await signInWithPopup(auth, provider);
  const idToken = await credential.user.getIdToken();
  return {
    idToken,
    email: credential.user.email,
    fullName: credential.user.displayName || null,
  };
}

export async function getCurrentIdToken(forceRefresh = false) {
  const auth = requireFirebase();
  const user = auth.currentUser;
  if (!user) return null;
  return user.getIdToken(forceRefresh);
}

export async function firebaseSignOut() {
  if (!firebaseEnabled || !firebaseAuth) return;
  try {
    await signOut(firebaseAuth);
  } catch {
    // ignore
  }
}

export async function resetPassword(email) {
  const auth = requireFirebase();
  await sendPasswordResetEmail(auth, email);
}
