export function getErrorMessage(error, fallback = 'Something went wrong. Please try again.') {
  if (!error) return fallback;

  const apiMessage = error.response?.data?.error?.message;
  if (typeof apiMessage === 'string' && apiMessage.trim()) return apiMessage;

  // Axios/fetch network failures (no response from server)
  if (error.code === 'ERR_NETWORK' || error.message === 'Network Error') {
    return 'Unable to reach the server. Check your connection and try again.';
  }

  if (typeof error.message === 'string' && error.message.trim()) {
    return error.message;
  }

  return fallback;
}

export function getErrorCode(error) {
  return error?.response?.data?.error?.code ?? null;
}

export function isUnauthorized(error) {
  return error?.response?.status === 401;
}
