import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import AuthLayout from '../components/layout/AuthLayout';
import Input from '../components/ui/Input';
import Button from '../components/ui/Button';
import Alert from '../components/ui/Alert';
import { useAuthStore } from '../store/authStore';
import { firebaseEnabled } from '../lib/firebase';

export default function RegisterPage() {
  const navigate = useNavigate();
  const register = useAuthStore((state) => state.register);
  const registerWithFirebase = useAuthStore((state) => state.registerWithFirebase);
  const loginWithGoogle = useAuthStore((state) => state.loginWithGoogle);
  const status = useAuthStore((state) => state.status);
  const error = useAuthStore((state) => state.error);
  const clearError = useAuthStore((state) => state.clearError);

  const [form, setForm] = useState({
    fullName: '',
    email: '',
    password: '',
    confirmPassword: '',
  });
  const [fieldErrors, setFieldErrors] = useState({});
  const loading = status === 'loading';

  const validate = () => {
    const next = {};
    if (!form.email.trim()) next.email = 'Email is required.';
    if (!form.password) next.password = 'Password is required.';
    else if (form.password.length < 8) {
      next.password = 'Password must be at least 8 characters.';
    }
    if (!form.confirmPassword) next.confirmPassword = 'Please confirm your password.';
    else if (form.password !== form.confirmPassword) {
      next.confirmPassword = 'Passwords do not match.';
    }
    setFieldErrors(next);
    return Object.keys(next).length === 0;
  };

  const handleChange = (event) => {
    const { name, value } = event.target;
    setForm((prev) => ({ ...prev, [name]: value }));
    if (fieldErrors[name]) setFieldErrors((prev) => ({ ...prev, [name]: undefined }));
    if (error) clearError();
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    if (!validate()) return;
    try {
      if (firebaseEnabled) {
        await registerWithFirebase({
          email: form.email.trim(),
          password: form.password,
          fullName: form.fullName.trim(),
        });
      } else {
        await register({
          email: form.email.trim(),
          password: form.password,
          full_name: form.fullName.trim() || null,
        });
      }
      navigate('/app', { replace: true });
    } catch {
      // Store handles the error state.
    }
  };

  const handleGoogle = async () => {
    try {
      await loginWithGoogle();
      navigate('/app', { replace: true });
    } catch {
      // Store handles the error state.
    }
  };

  return (
    <AuthLayout
      eyebrow="Get started"
      title="Create your account"
      description="Set up a workspace to upload documents and start asking questions."
      footer={
        <p className="text-sm text-slate-500">
          Already have an account?{' '}
          <Link to="/login" className="font-medium text-slate-900 underline underline-offset-4">
            Sign in
          </Link>
        </p>
      }
    >
      <form className="space-y-5" onSubmit={handleSubmit} noValidate>
        {error && <Alert variant="error">{error}</Alert>}

        <Input
          label="Full name"
          name="fullName"
          type="text"
          autoComplete="name"
          placeholder="Ada Lovelace"
          value={form.fullName}
          onChange={handleChange}
          hint="Optional. You can add this later."
        />
        <Input
          label="Email address"
          name="email"
          type="email"
          autoComplete="email"
          placeholder="you@company.com"
          value={form.email}
          onChange={handleChange}
          error={fieldErrors.email}
          required
        />
        <Input
          label="Password"
          name="password"
          type="password"
          autoComplete="new-password"
          placeholder="At least 8 characters"
          value={form.password}
          onChange={handleChange}
          error={fieldErrors.password}
          required
        />
        <Input
          label="Confirm password"
          name="confirmPassword"
          type="password"
          autoComplete="new-password"
          placeholder="Re-enter your password"
          value={form.confirmPassword}
          onChange={handleChange}
          error={fieldErrors.confirmPassword}
          required
        />

        <Button type="submit" className="w-full" loading={loading}>
          {loading ? 'Creating account…' : 'Create account'}
        </Button>

        {firebaseEnabled && (
          <>
            <div className="relative">
              <div className="absolute inset-0 flex items-center" aria-hidden="true">
                <div className="w-full border-t border-slate-200" />
              </div>
              <div className="relative flex justify-center">
                <span className="bg-white px-3 text-xs font-medium uppercase tracking-[0.14em] text-slate-400">
                  Or
                </span>
              </div>
            </div>

            <Button
              type="button"
              variant="secondary"
              className="w-full"
              onClick={handleGoogle}
              disabled={loading}
            >
              <svg viewBox="0 0 24 24" className="h-4 w-4" aria-hidden="true">
                <path fill="#4285F4" d="M21.805 10.023h-9.79v3.955h5.627c-.243 1.36-.98 2.513-2.083 3.287v2.73h3.37c1.972-1.815 3.11-4.492 3.11-7.668 0-.74-.067-1.452-.191-2.137l-.043-.167Z"/>
                <path fill="#34A853" d="M12.015 22c2.82 0 5.186-.934 6.914-2.527l-3.37-2.73c-.934.626-2.129.996-3.544.996-2.726 0-5.036-1.841-5.86-4.315H2.676v2.818A9.996 9.996 0 0 0 12.015 22Z"/>
                <path fill="#FBBC05" d="M6.155 13.424A6.01 6.01 0 0 1 5.842 11.5c0-.667.115-1.313.313-1.924V6.758H2.676A9.996 9.996 0 0 0 1.61 11.5c0 1.614.386 3.142 1.066 4.492l3.479-2.568Z"/>
                <path fill="#EA4335" d="M12.015 5.958c1.534 0 2.91.527 3.994 1.563l2.997-2.997C17.196 2.79 14.83 1.75 12.015 1.75A9.996 9.996 0 0 0 2.676 6.758l3.479 2.818c.824-2.474 3.134-4.315 5.86-4.315Z"/>
              </svg>
              Continue with Google
            </Button>
          </>
        )}

        <p className="text-xs leading-5 text-slate-500">
          By creating an account, you agree to use this workspace responsibly and keep
          your credentials secure.
        </p>
      </form>
    </AuthLayout>
  );
}
