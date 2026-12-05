import { useRef, useState } from 'react';
import { UploadCloud, FileText, X } from 'lucide-react';
import Button from '../ui/Button';
import Alert from '../ui/Alert';
import { cn } from '../../lib/cn';
import { ACCEPTED_DOCUMENTS, MAX_UPLOAD_MB } from '../../lib/config';
import { formatBytes } from '../../lib/format';

const ACCEPTED_EXTENSIONS = ['.pdf', '.txt'];

function validateFile(file) {
  const name = file.name || '';
  const lower = name.toLowerCase();
  const hasValidExt = ACCEPTED_EXTENSIONS.some((ext) => lower.endsWith(ext));
  if (!hasValidExt) {
    return 'Only PDF and TXT files are supported.';
  }
  const maxBytes = MAX_UPLOAD_MB * 1024 * 1024;
  if (file.size > maxBytes) {
    return `File is too large. Maximum size is ${MAX_UPLOAD_MB} MB.`;
  }
  if (file.size === 0) {
    return 'The selected file is empty.';
  }
  return null;
}

export default function DocumentUpload({ onUpload, disabled = false }) {
  const inputRef = useRef(null);
  const [dragActive, setDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState(null);
  const [progress, setProgress] = useState(0);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState(null);

  const resetSelection = () => {
    setSelectedFile(null);
    setProgress(0);
    setError(null);
    if (inputRef.current) inputRef.current.value = '';
  };

  const handleFile = (file) => {
    if (!file) return;
    const validationError = validateFile(file);
    if (validationError) {
      setError(validationError);
      setSelectedFile(null);
      return;
    }
    setError(null);
    setSelectedFile(file);
    setProgress(0);
  };

  const onDragOver = (event) => {
    event.preventDefault();
    if (!disabled && !isUploading) setDragActive(true);
  };
  const onDragLeave = (event) => {
    event.preventDefault();
    setDragActive(false);
  };
  const onDrop = (event) => {
    event.preventDefault();
    setDragActive(false);
    if (disabled || isUploading) return;
    const file = event.dataTransfer.files?.[0];
    handleFile(file);
  };

  const onInputChange = (event) => {
    const file = event.target.files?.[0];
    handleFile(file);
  };

  const handleUpload = async () => {
    if (!selectedFile || isUploading) return;
    setIsUploading(true);
    setError(null);
    setProgress(0);
    try {
      await onUpload(selectedFile, setProgress);
      resetSelection();
    } catch (err) {
      const message =
        err?.response?.data?.error?.message ||
        err?.message ||
        'Upload failed. Please try again.';
      setError(message);
      setProgress(0);
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <div className="space-y-4">
      <div
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        className={cn(
          'relative rounded-xl border border-dashed px-6 py-8 text-center transition-colors',
          dragActive ? 'border-slate-400 bg-slate-50' : 'border-slate-300 bg-white',
          (disabled || isUploading) && 'opacity-60',
        )}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ACCEPTED_DOCUMENTS}
          onChange={onInputChange}
          className="sr-only"
          id="document-upload-input"
          disabled={disabled || isUploading}
        />
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-slate-100 text-slate-600">
          <UploadCloud className="h-6 w-6" aria-hidden="true" />
        </div>
        <h3 className="mt-4 text-sm font-semibold text-slate-900">
          Upload a document
        </h3>
        <p className="mt-1 text-sm text-slate-500">
          Drag and drop a PDF or TXT file here, or choose a file from your computer.
        </p>
        <div className="mt-5 flex items-center justify-center gap-3">
          <Button
            type="button"
            variant="secondary"
            onClick={() => inputRef.current?.click()}
            disabled={disabled || isUploading}
          >
            Choose file
          </Button>
          <span className="text-xs text-slate-500">PDF or TXT, up to {MAX_UPLOAD_MB} MB</span>
        </div>
      </div>

      {selectedFile && (
        <div className="rounded-xl border border-slate-200 bg-slate-50/70 p-4">
          <div className="flex items-start justify-between gap-4">
            <div className="flex min-w-0 items-start gap-3">
              <div className="mt-0.5 flex h-9 w-9 flex-none items-center justify-center rounded-lg bg-white text-slate-600 ring-1 ring-slate-200">
                <FileText className="h-4 w-4" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                <p className="truncate text-sm font-medium text-slate-900">{selectedFile.name}</p>
                <p className="mt-0.5 text-xs text-slate-500">{formatBytes(selectedFile.size)}</p>
              </div>
            </div>
            {!isUploading && (
              <button
                type="button"
                onClick={resetSelection}
                className="rounded-md p-1.5 text-slate-400 hover:bg-slate-200/70 hover:text-slate-700"
                aria-label="Remove selected file"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>

          {isUploading && (
            <div className="mt-4">
              <div className="mb-1.5 flex items-center justify-between text-xs text-slate-500">
                <span>Uploading…</span>
                <span>{progress}%</span>
              </div>
              <div className="h-2 overflow-hidden rounded-full bg-slate-200">
                <div
                  className="h-full rounded-full bg-slate-800 transition-all duration-200"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          <div className="mt-4 flex items-center gap-3">
            <Button type="button" onClick={handleUpload} loading={isUploading} disabled={disabled}>
              {isUploading ? 'Uploading…' : 'Upload document'}
            </Button>
            {!isUploading && (
              <Button type="button" variant="ghost" onClick={resetSelection}>
                Cancel
              </Button>
            )}
          </div>
        </div>
      )}

      {error && <Alert variant="error">{error}</Alert>}
    </div>
  );
}
