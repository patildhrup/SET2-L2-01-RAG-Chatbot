import { useState } from 'react';
import { FileText, Trash2 } from 'lucide-react';
import DocumentStatusBadge from './DocumentStatusBadge';
import Button from '../ui/Button';
import EmptyState from '../ui/EmptyState';
import Modal from '../ui/Modal';
import Alert from '../ui/Alert';
import Spinner from '../ui/Spinner';
import { formatBytes, formatDateTime } from '../../lib/format';

export default function DocumentTable({
  documents,
  isLoading,
  error,
  onDelete,
  onRetry,
}) {
  const [pendingDelete, setPendingDelete] = useState(null);
  const [isDeleting, setIsDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState(null);

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setIsDeleting(true);
    setDeleteError(null);
    try {
      await onDelete(pendingDelete.id);
      setPendingDelete(null);
    } catch (err) {
      setDeleteError(
        err?.response?.data?.error?.message || 'Could not delete the document. Please try again.',
      );
    } finally {
      setIsDeleting(false);
    }
  };

  if (isLoading) {
    return (
      <div className="flex items-center justify-center py-16">
        <div className="flex flex-col items-center gap-3">
          <Spinner size="lg" label="Loading documents" />
          <p className="text-sm text-slate-500">Loading documents…</p>
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-4 py-4">
        <Alert variant="error" title="Could not load documents">
          {error}
        </Alert>
        {onRetry && (
          <Button variant="secondary" onClick={onRetry}>
            Try again
          </Button>
        )}
      </div>
    );
  }

  if (!documents.length) {
    return (
      <EmptyState
        icon={FileText}
        title="No documents yet"
        description="Upload a PDF or TXT file to build your knowledge base. Once processed, you can ask questions about it in chat."
      />
    );
  }

  return (
    <>
      <div className="overflow-x-auto">
        <table className="min-w-full divide-y divide-slate-200">
          <thead>
            <tr className="text-left text-xs font-semibold uppercase tracking-[0.12em] text-slate-500">
              <th className="px-5 py-3 sm:px-6">Document</th>
              <th className="px-5 py-3">Status</th>
              <th className="px-5 py-3">Size</th>
              <th className="px-5 py-3">Chunks</th>
              <th className="px-5 py-3">Uploaded</th>
              <th className="px-5 py-3 sm:px-6">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100 bg-white">
            {documents.map((doc) => (
              <tr key={doc.id} className="hover:bg-slate-50/60">
                <td className="px-5 py-4 sm:px-6">
                  <div className="flex min-w-0 items-center gap-3">
                    <div className="flex h-9 w-9 flex-none items-center justify-center rounded-lg bg-slate-100 text-slate-500">
                      <FileText className="h-4 w-4" aria-hidden="true" />
                    </div>
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-slate-900" title={doc.filename}>
                        {doc.filename}
                      </p>
                      {doc.error_message && (
                        <p className="mt-0.5 truncate text-xs text-rose-600" title={doc.error_message}>
                          {doc.error_message}
                        </p>
                      )}
                    </div>
                  </div>
                </td>
                <td className="whitespace-nowrap px-5 py-4">
                  <DocumentStatusBadge status={doc.status} />
                </td>
                <td className="whitespace-nowrap px-5 py-4 text-sm text-slate-600">
                  {formatBytes(doc.size_bytes)}
                </td>
                <td className="whitespace-nowrap px-5 py-4 text-sm text-slate-600">
                  {doc.chunk_count ?? '—'}
                </td>
                <td className="whitespace-nowrap px-5 py-4 text-sm text-slate-600">
                  {formatDateTime(doc.created_at)}
                </td>
                <td className="whitespace-nowrap px-5 py-4 text-right sm:px-6">
                  <button
                    type="button"
                    onClick={() => {
                      setDeleteError(null);
                      setPendingDelete(doc);
                    }}
                    className="inline-flex items-center rounded-lg p-2 text-slate-400 transition hover:bg-rose-50 hover:text-rose-600 focus-visible:outline focus-visible:outline-2 focus-visible:outline-rose-500"
                    aria-label={`Delete ${doc.filename}`}
                    title="Delete document"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <Modal
        open={Boolean(pendingDelete)}
        onClose={() => {
          if (!isDeleting) {
            setPendingDelete(null);
            setDeleteError(null);
          }
        }}
        title="Delete document"
        description="This will remove the document, its stored file, and its indexed content from the knowledge base. This action cannot be undone."
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => {
                setPendingDelete(null);
                setDeleteError(null);
              }}
              disabled={isDeleting}
            >
              Cancel
            </Button>
            <Button variant="danger" onClick={confirmDelete} loading={isDeleting}>
              {isDeleting ? 'Deleting…' : 'Delete document'}
            </Button>
          </>
        }
      >
        {pendingDelete && (
          <div className="space-y-4">
            <p className="text-sm text-slate-700">
              Are you sure you want to delete{' '}
              <span className="font-medium text-slate-900">{pendingDelete.filename}</span>?
            </p>
            {deleteError && <Alert variant="error">{deleteError}</Alert>}
          </div>
        )}
      </Modal>
    </>
  );
}
