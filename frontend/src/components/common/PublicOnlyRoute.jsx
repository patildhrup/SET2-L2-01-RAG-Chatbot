import { Navigate, Outlet } from 'react-router-dom';
import { useAuthStore } from '../../store/authStore';

export default function PublicOnlyRoute() {
  const status = useAuthStore((state) => state.status);
  const isInitialized = useAuthStore((state) => state.isInitialized);

  if (isInitialized && status === 'authenticated') {
    return <Navigate to="/" replace />;
  }

  return <Outlet />;
}
