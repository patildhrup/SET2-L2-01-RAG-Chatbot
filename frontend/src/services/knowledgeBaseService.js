import http from './http';

export async function listKnowledgeBases() {
  const { data } = await http.get('/knowledge-bases');
  return data;
}

export async function createKnowledgeBase(payload) {
  const { data } = await http.post('/knowledge-bases', payload);
  return data;
}

export async function deleteKnowledgeBase(knowledgeBaseId) {
  await http.delete(`/knowledge-bases/${knowledgeBaseId}`);
}
