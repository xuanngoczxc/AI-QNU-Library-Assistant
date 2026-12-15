import type {
  FacultiesResponse,
  BrowseDocumentResponse,
  BookSource,
  FollowUpSuggestion,
  ActiveDocumentInfo,
  CrossRecommendResult,
  DigitalBook,
  DigitalLibraryResponse,
  BatchTestCase,
  BatchTestResult,
  BatchTestParseResponse,
  BatchTestExecuteResponse
} from '../types';

export interface StreamChatCallbacks {
  onChunk: (chunk: string) => void;
  onSources?: (sources: BookSource[]) => void;
  onTotalFound?: (total: number) => void;
  onFollowUps?: (followUps: FollowUpSuggestion[]) => void;
  onDone?: () => void;
  onError?: (errorMsg: string) => void;
}

export interface ModelOption {
  id: string;
  label: string;
  provider?: string;
}

export async function fetchAvailableModels(): Promise<{ default_model: string; models: ModelOption[] }> {
  const res = await fetch('/api/models');
  if (!res.ok) throw new Error('Không thể tải danh sách model');
  return res.json();
}

export async function fetchChatStream(
  query: string,
  sessionId: string,
  signal: AbortSignal,
  callbacks: StreamChatCallbacks,
  activeDocId?: string,
  model?: string
): Promise<void> {
  const response = await fetch('/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      query,
      session_id: sessionId,
      active_doc_id: activeDocId,
      model,
      client_ip: '',
      user_agent: navigator.userAgent,
    }),
    signal,
  });

  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new Error(err.detail || `HTTP ${response.status}`);
  }

  const contentType = response.headers.get('content-type') || '';

  if (contentType.includes('text/event-stream')) {
    if (!response.body) throw new Error('Response body is null');
    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n');
      buffer = lines.pop() || '';

      for (const line of lines) {
        if (!line.startsWith('data: ')) continue;
        const jsonStr = line.slice(6).trim();
        if (!jsonStr) continue;

        try {
          const payload = JSON.parse(jsonStr);
          if (payload.type === 'chunk') {
            callbacks.onChunk(payload.text || '');
          } else if (payload.type === 'sources') {
            callbacks.onSources?.(payload.sources || []);
          } else if (payload.type === 'total_found') {
            callbacks.onTotalFound?.(payload.total_found || 0);
          } else if (payload.type === 'follow_ups') {
            callbacks.onFollowUps?.(payload.follow_up_suggestions || []);
          } else if (payload.type === 'done') {
            callbacks.onDone?.();
          } else if (payload.type === 'error') {
            callbacks.onError?.(payload.message || 'Lỗi xử lý phản hồi');
          }
        } catch {
          // Ignore json parse error for partial lines
        }
      }
    }
  } else {
    // Non-streaming JSON fallback
    const data = await response.json();
    callbacks.onChunk(data.answer || 'Xin lỗi, không có phản hồi.');
    callbacks.onSources?.(data.sources || []);
    callbacks.onTotalFound?.(data.total_found || data.sources?.length || 0);
    callbacks.onFollowUps?.(data.follow_up_suggestions || []);
    callbacks.onDone?.();
  }
}

export async function fetchFaculties(): Promise<FacultiesResponse> {
  const res = await fetch('/api/faculties');
  if (!res.ok) throw new Error('Không thể tải danh sách khoa');
  return res.json();
}

export async function fetchBrowseDocuments(page: number, limit = 20): Promise<BrowseDocumentResponse> {
  const res = await fetch(`/documents?page=${page}&limit=${limit}`);
  if (!res.ok) throw new Error('Không thể tải danh mục tài liệu');
  return res.json();
}

export async function searchDocuments(query: string, sessionId: string): Promise<{ sources: BookSource[] }> {
  const res = await fetch('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, session_id: sessionId }),
  });
  if (!res.ok) throw new Error('Tìm kiếm thất bại');
  return res.json();
}

export async function transcribeVoiceAudio(audioBlob: Blob, ext = 'webm'): Promise<{ text: string; language?: string }> {
  const formData = new FormData();
  formData.append('audio', audioBlob, `voice.${ext}`);
  formData.append('language', 'vi');

  const res = await fetch('/api/voice/transcribe', {
    method: 'POST',
    body: formData,
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Lỗi nhận dạng: HTTP ${res.status}`);
  }

  return res.json();
}

export async function loginAdmin(password: string): Promise<{ token: string; status: string }> {
  const res = await fetch('/api/admin/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ password }),
  });

  if (!res.ok) {
    throw new Error('Sai mật khẩu!');
  }

  return res.json();
}

export async function fetchAdminDashboard(token: string) {
  const res = await fetch('/api/admin/dashboard', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });
  if (!res.ok) throw new Error('Không thể tải thông tin admin');
  return res.json();
}

export async function uploadAdminData(token: string, file: File) {
  const fd = new FormData();
  fd.append('token', token);
  fd.append('file', file);
  const res = await fetch('/api/admin/upload-data', {
    method: 'POST',
    body: fd,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Upload thất bại');
  return data;
}

export async function deleteAdminFile(token: string, fileName: string) {
  const res = await fetch('/api/admin/delete-file', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, file_name: fileName }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Xóa thất bại');
  return data;
}

export async function fetchAdminDigitalDocs(token: string): Promise<DigitalLibraryResponse> {
  const res = await fetch('/api/admin/digital-docs', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Không thể tải danh mục tài liệu số');
  }
  return res.json();
}

export async function uploadAdminDigitalDoc(token: string, file: File): Promise<{ status: string; book: DigitalBook }> {
  const fd = new FormData();
  fd.append('token', token);
  fd.append('file', file);
  const res = await fetch('/api/admin/digital-docs/upload', {
    method: 'POST',
    body: fd,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Upload tài liệu số thất bại');
  return data;
}

export async function syncAdminDigitalDocs(token: string): Promise<DigitalLibraryResponse> {
  const res = await fetch('/api/admin/digital-docs/sync', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Đồng bộ tài liệu số thất bại');
  }
  return res.json();
}

export async function deleteAdminDigitalDoc(token: string, docId: string): Promise<{ status: string }> {
  const res = await fetch('/api/admin/digital-docs/delete', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, doc_id: docId }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || 'Xóa tài liệu số thất bại');
  return data;
}

export async function fetchAdminDigitalDocDetail(token: string, docId: string): Promise<{ status: string; book: DigitalBook }> {
  const res = await fetch('/api/admin/digital-docs/detail', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, doc_id: docId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || 'Không thể lấy chi tiết tài liệu');
  }
  return res.json();
}

export function getAdminDigitalDocRawUrl(token: string, docId: string, download?: boolean): string {
  const dlParam = download ? '&download=1' : '';
  return `/api/admin/digital-docs/raw/${encodeURIComponent(docId)}?token=${encodeURIComponent(token)}${dlParam}`;
}

export function getDigitalDocViewUrl(docId: string, page?: number): string {
  const pageHash = page && page > 1 ? `page=${page}&` : '';
  return `/api/digital-docs/view/${encodeURIComponent(docId)}#${pageHash}toolbar=0&navpanes=0&scrollbar=1`;
}

export async function fetchUsageAnalytics(dateFrom?: string, dateTo?: string) {
  let url = '/api/usage/analytics';
  const params: string[] = [];
  if (dateFrom) params.push(`date_from=${dateFrom}`);
  if (dateTo) params.push(`date_to=${dateTo}`);
  if (params.length) url += `?${params.join('&')}`;

  const res = await fetch(url);
  if (!res.ok) throw new Error('Không thể tải dữ liệu phân tích');
  return res.json();
}

export async function fetchRecentActivity(limit = 10) {
  const res = await fetch(`/api/usage/recent?n=${limit}`);
  if (!res.ok) throw new Error('Không thể tải hoạt động gần đây');
  return res.json();
}

export async function uploadDocument(
  file: File,
  sessionId: string
): Promise<{ status: string; doc_id: string; meta: ActiveDocumentInfo; docs?: ActiveDocumentInfo[]; message: string }> {
  const fd = new FormData();
  fd.append('file', file);
  fd.append('session_id', sessionId);
  const res = await fetch('/api/documents/upload', {
    method: 'POST',
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Upload failed with HTTP ${res.status}`);
  }
  return res.json();
}

export async function fetchSessionDocument(
  sessionId: string
): Promise<{ status: string; active_doc: ActiveDocumentInfo | null }> {
  const res = await fetch(`/api/documents/session/${sessionId}`);
  if (!res.ok) throw new Error('Không thể lấy thông tin tài liệu hiện tại');
  return res.json();
}

export async function removeSessionDocument(
  sessionId: string,
  docId?: string
): Promise<{ status: string; cleared: boolean }> {
  const qs = docId ? `?doc_id=${encodeURIComponent(docId)}` : '';
  const res = await fetch(`/api/documents/session/${sessionId}${qs}`, {
    method: 'DELETE',
  });
  if (!res.ok) throw new Error('Không thể gỡ tài liệu khỏi phiên làm việc');
  return res.json();
}

export async function getCrossRecommendations(
  docId: string,
  sessionId?: string
): Promise<CrossRecommendResult> {
  const res = await fetch('/api/documents/cross-recommend', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ doc_id: docId, session_id: sessionId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Gợi ý thất bại với HTTP ${res.status}`);
  }
  return res.json();
}

// ═══════════════════════════════════════════════════════════════
// Batch Test Runner API
// ═══════════════════════════════════════════════════════════════

export async function parseBatchTestFile(token: string, file: File): Promise<BatchTestParseResponse> {
  const fd = new FormData();
  fd.append('token', token);
  fd.append('file', file);
  const res = await fetch('/api/admin/batch-test/parse-file', {
    method: 'POST',
    body: fd,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Lỗi tải file kiểm thử (HTTP ${res.status})`);
  }
  return res.json();
}

export async function loadBatchTestPreset(token: string): Promise<BatchTestParseResponse> {
  const res = await fetch('/api/admin/batch-test/load-preset', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Lỗi nạp bộ câu hỏi chuẩn (HTTP ${res.status})`);
  }
  return res.json();
}

export async function executeSingleBatchTest(
  token: string,
  testCase: BatchTestCase,
  sessionId?: string
): Promise<BatchTestExecuteResponse> {
  const res = await fetch('/api/admin/batch-test/execute-single', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, case: testCase, session_id: sessionId }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Lỗi thực thi ca test (HTTP ${res.status})`);
  }
  return res.json();
}

export async function exportBatchTestExcel(token: string, results: BatchTestResult[]): Promise<Blob> {
  const res = await fetch('/api/admin/batch-test/export-excel', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ token, results }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || `Lỗi xuất file Excel (HTTP ${res.status})`);
  }
  return res.blob();
}



