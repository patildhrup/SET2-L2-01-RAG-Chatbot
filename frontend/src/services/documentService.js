import http from './http';

export async function listDocuments(knowledgeBaseId, { limit = 50, offset = 0 } = {}) {
  const { data } = await http.get(`/knowledge-bases/${knowledgeBaseId}/documents`, {
    params: { limit, offset },
  });
  return data;
}

export async function getDocument(knowledgeBaseId, documentId) {
  const { data } = await http.get(
    `/knowledge-bases/${knowledgeBaseId}/documents/${documentId}`,
  );
  return data;
}

export async function getDocumentStats(knowledgeBaseId) {
  const { data } = await http.get(
    `/knowledge-bases/${knowledgeBaseId}/documents/stats`,
  );
  return data;
}

export async function uploadDocument(knowledgeBaseId, file, { onProgress } = {}) {
  const formData = new FormData();
  formData.append('file', file);

  const { data } = await http.post(
    `/knowledge-bases/${knowledgeBaseId}/documents`,
    formData,
    {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 120000,
      onUploadProgress: (event) => {
        if (!onProgress || !event.total) return;
        const percent = Math.round((event.loaded / event.total) * 100);
        onProgress(percent);
      },
    },
  );
  return data;
}

export async function deleteDocument(knowledgeBaseId, documentId) {
  await http.delete(`/knowledge-bases/${knowledgeBaseId}/documents/${documentId}`);
}
