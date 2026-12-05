import http from './http';

export async function register(payload) {
  const { data } = await http.post('/auth/register', payload);
  return data;
}

export async function login(payload) {
  const { data } = await http.post('/auth/login', payload);
  return data;
}

export async function firebaseLogin(payload) {
  const { data } = await http.post('/auth/firebase', payload);
  return data;
}

export async function getCurrentUser() {
  const { data } = await http.get('/auth/me');
  return data;
}

export async function updateProfile(payload) {
  const { data } = await http.patch('/auth/me', payload);
  return data;
}

export async function logout() {
  // Backend endpoint is stateless; local session cleanup happens in the store.
  try {
    await http.post('/auth/logout');
  } catch {
    // Ignore network/logout errors; client-side sign-out is authoritative.
  }
}
