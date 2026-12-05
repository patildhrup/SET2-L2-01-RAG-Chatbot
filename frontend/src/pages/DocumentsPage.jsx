import { useState } from 'react';
import { RefreshCw } from 'lucide-react';
import PageHeader from '../components/layout/PageHeader';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Alert from '../components/ui/Alert';
import DocumentUpload from '../components/documents/DocumentUpload';
import DocumentTable from '../components/documents/DocumentTable';
import { useWorkspaceStore } from '../store/workspaceStore';
import { useDocuments } from '../hooks/useDocuments';
import * as documentService from '../services/documentService';
import { getErrorMessage } from '../lib/errors';

export default function DocumentsPage() {
  const activeId = useWorkspaceStore((state) => state.activeKnowledgeBaseId);
  const workspaceStatus = useWorkspaceStore((state) => state.status);
  const { documents, stats, status, error, isRefreshing, hasPending, refresh, removeDocument } =
    useDocuments(activeId);
  const [uploadNotice, setUploadNotice] = useState(null);

  const handleUpload = async (file, onProgress) => {
    setUploadNotice(null);
    try {
      const doc = await documentService.uploadDocument(activeId, file, { onProgress });
      setUploadNotice({
        type: 'success',
        message: `"${doc.filename}" was uploaded and is being processed.`,
      });
      await refresh();
      return doc;
    } catch (err) {
      const message = getErrorMessage(err, 'Upload failed. Please try again.');
      setUploadNotice({ type: 'error', message });
      throw err;
    }
  };

  const handleDelete = async (documentId) => {
    await removeDocument(documentId);
    setUploadNotice({ type: 'success', message: 'Document deleted.' });
  };

  return (
    <div>
      <PageHeader
        eyebrow="Knowledge base"
        title="Documents"
        description="Upload and manage the documents your assistant uses to answer questions."
        actions={
          <Button
            variant="secondary"
            onClick={refresh}
            disabled={isRefreshing || status === 'loading'}
          >
            <RefreshCw className={`h-4 w-4 ${isRefreshing ? 'animate-spin' : ''}`} aria-hidden="true" />
            Refresh
          </Button>
        }
      />

      {uploadNotice && (
        <div className="mb-6">
          <Alert variant={uploadNotice.type === 'error' ? 'error' : 'success'}>
            {uploadNotice.message}
          </Alert>
        </div>
      )}

      <div className="grid gap-6 xl:grid-cols-[minmax(0,420px)_minmax(0,1fr)]">
        <Card className="self-start">
          <CardHeader>
            <CardTitle>Upload a document</CardTitle>
            <CardDescription>
              Supported formats: PDF and TXT. Documents are processed in the background.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <DocumentUpload
              onUpload={handleUpload}
              disabled={!activeId || workspaceStatus === 'loading'}
            />
            {hasPending && (
              <p className="mt-4 text-xs text-slate-500">
                Processing is in progress. This list will refresh automatically.
              </p>
            )}
          </CardContent>
        </Card>

        <Card className="min-w-0">
          <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <CardTitle>All documents</CardTitle>
              <CardDescription>
                {stats ? `${stats.total} document${stats.total === 1 ? '' : 's'} in this workspace.` : 'Documents in this workspace.'}
              </CardDescription>
            </div>
            {stats && (
              <div className="flex flex-wrap gap-2 text-xs text-slate-500">
                <span className="rounded-full bg-slate-100 px-2.5 py-1">Ready: {stats.completed}</span>
                <span className="rounded-full bg-slate-100 px-2.5 py-1">Processing: {stats.processing + stats.uploaded}</span>
                <span className="rounded-full bg-slate-100 px-2.5 py-1">Failed: {stats.failed}</span>
              </div>
            )}
          </CardHeader>
          <CardContent className="p-0 sm:p-0">
            <DocumentTable
              documents={documents}
              isLoading={status === 'loading' && documents.length === 0}
              error={status === 'error' ? error : null}
              onDelete={handleDelete}
              onRetry={refresh}
            />
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
