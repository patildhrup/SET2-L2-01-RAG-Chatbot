import { useState } from 'react';
import { User, Mail, KeyRound, Info } from 'lucide-react';
import PageHeader from '../components/layout/PageHeader';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import Input from '../components/ui/Input';
import Button from '../components/ui/Button';
import Alert from '../components/ui/Alert';
import { useAuthStore } from '../store/authStore';
import { useWorkspaceStore } from '../store/workspaceStore';
import { getErrorMessage } from '../lib/errors';
import { formatDate } from '../lib/format';

export default function SettingsPage() {
  const user = useAuthStore((state) => state.user);
  const updateProfile = useAuthStore((state) => state.updateProfile);
  const activeKnowledgeBase = useWorkspaceStore((state) => state.getActiveKnowledgeBase());

  const [fullName, setFullName] = useState(user?.full_name || '');
  const [isSaving, setIsSaving] = useState(false);
  const [notice, setNotice] = useState(null);

  const handleProfileSubmit = async (event) => {
    event.preventDefault();
    setIsSaving(true);
    setNotice(null);
    try {
      await updateProfile({ full_name: fullName.trim() || null });
      setNotice({ type: 'success', message: 'Your profile was updated.' });
    } catch (error) {
      setNotice({ type: 'error', message: getErrorMessage(error, 'Could not update your profile.') });
    } finally {
      setIsSaving(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Workspace"
        title="Settings"
        description="Manage your account and workspace details."
      />

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(0,420px)]">
        <Card>
          <CardHeader>
            <CardTitle>Profile</CardTitle>
            <CardDescription>Update how your name appears in the workspace.</CardDescription>
          </CardHeader>
          <CardContent>
            <form className="space-y-5" onSubmit={handleProfileSubmit}>
              {notice && (
                <Alert variant={notice.type === 'error' ? 'error' : 'success'}>
                  {notice.message}
                </Alert>
              )}

              <Input
                label="Full name"
                name="fullName"
                type="text"
                autoComplete="name"
                placeholder="Your name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />

              <Input
                label="Email address"
                name="email"
                type="email"
                value={user?.email || ''}
                disabled
                hint="Email changes are not available in this version."
              />

              <div className="flex items-center gap-3">
                <Button type="submit" loading={isSaving}>
                  {isSaving ? 'Savingâ€¦' : 'Save changes'}
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>

        <div className="space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>Account</CardTitle>
              <CardDescription>Your account information.</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="flex items-start gap-3">
                <div className="mt-0.5 flex h-9 w-9 flex-none items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                  <User className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium uppercase tracking-[0.12em] text-slate-500">Name</p>
                  <p className="mt-1 text-sm text-slate-900">{user?.full_name || 'Not set'}</p>
                </div>
              </div>
              <div className="flex items-start gap-3">
                <div className="mt-0.5 flex h-9 w-9 flex-none items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                  <Mail className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium uppercase tracking-[0.12em] text-slate-500">Email</p>
                  <p className="mt-1 break-all text-sm text-slate-900">{user?.email}</p>
                </div>
              </div>
              <div className="flex items-start gap-3">
                <div className="mt-0.5 flex h-9 w-9 flex-none items-center justify-center rounded-lg bg-slate-100 text-slate-600">
                  <KeyRound className="h-4 w-4" aria-hidden="true" />
                </div>
                <div className="min-w-0">
                  <p className="text-xs font-medium uppercase tracking-[0.12em] text-slate-500">Member since</p>
                  <p className="mt-1 text-sm text-slate-900">{formatDate(user?.created_at)}</p>
                </div>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Workspace</CardTitle>
              <CardDescription>The active knowledge base for this account.</CardDescription>
            </CardHeader>
            <CardContent>
              {activeKnowledgeBase ? (
                <div className="space-y-3">
                  <div>
                    <p className="text-xs font-medium uppercase tracking-[0.12em] text-slate-500">Name</p>
                    <p className="mt-1 text-sm font-medium text-slate-900">{activeKnowledgeBase.name}</p>
                  </div>
                  {activeKnowledgeBase.description && (
                    <div>
                      <p className="text-xs font-medium uppercase tracking-[0.12em] text-slate-500">Description</p>
                      <p className="mt-1 text-sm text-slate-700">{activeKnowledgeBase.description}</p>
                    </div>
                  )}
                  <div className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-3">
                    <div className="flex gap-2">
                      <Info className="mt-0.5 h-4 w-4 flex-none text-slate-500" aria-hidden="true" />
                      <p className="text-xs leading-5 text-slate-600">
                        Documents and chat answers are scoped to this workspace. A default workspace is created for your account automatically.
                      </p>
                    </div>
                  </div>
                </div>
              ) : (
                <p className="text-sm text-slate-500">No workspace loaded.</p>
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}


