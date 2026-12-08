import { useState, useRef, useCallback } from 'react';
import type { ChatMessage, BookSource, FollowUpSuggestion, ActiveDocumentInfo } from '../types';
import { fetchChatStream, uploadDocument, removeSessionDocument } from '../services/api';

function getCurrentTime(): string {
  return new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
}

export function useChatStream() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const [statusText, setStatusText] = useState<string>('Sẵn sàng');
  const [statusType, setStatusType] = useState<'ok' | 'loading' | 'error'>('ok');
  const [sessionId] = useState<string>(() => 'session_' + Date.now() + '_' + Math.random().toString(36).substring(2, 7));
  const [activeDoc, setActiveDoc] = useState<ActiveDocumentInfo | null>(null);
  const [isUploadingDoc, setIsUploadingDoc] = useState<boolean>(false);

  const abortControllerRef = useRef<AbortController | null>(null);

  const uploadDoc = useCallback(async (file: File) => {
    setIsUploadingDoc(true);
    const userMsg: ChatMessage = {
      id: 'user_' + Date.now(),
      sender: 'user',
      text: `📎 Đã tải lên tài liệu: **${file.name}** (${(file.size / 1024).toFixed(1)} KB)`,
      timestamp: getCurrentTime(),
    };
    const botMsgId = 'bot_' + Date.now();
    const botMsgPlaceholder: ChatMessage = {
      id: botMsgId,
      sender: 'bot',
      text: '⏳ Đang chuyển đổi định dạng Markdown và lập chỉ mục nội dung...',
      timestamp: getCurrentTime(),
      isStreaming: true,
    };
    setMessages((prev) => [...prev, userMsg, botMsgPlaceholder]);

    try {
      const res = await uploadDocument(file, sessionId);
      setActiveDoc(res.meta);
      const meta = res.meta;
      const title = meta.title || meta.original_filename;
      const introText = `Đã phân tích tài liệu **${title}** thành công! 📄\n\n- **Định dạng:** ${meta.format || 'Văn bản'}\n- **Quy mô:** ${meta.total_pages || 1} trang (${meta.total_chunks || 0} đoạn trích)\n\nBạn có thể đặt câu hỏi về nội dung tài liệu (câu trả lời sẽ có trích dẫn [Trang X, Mục Y]), hoặc nhấn nút bên dưới để tìm tài liệu liên quan tại thư viện QNU.`;

      const docSrc: BookSource = {
        doc_id: res.doc_id,
        title: title,
        format: meta.format || 'PDF',
        location: `Tài liệu tải lên (${meta.total_pages || 1} trang)`,
        is_uploaded: true,
      };

      const followUps: FollowUpSuggestion[] = [
        { label: '🔍 Tìm sách liên quan tại Thư viện QNU', query: `tìm sách liên quan đến bài viết ${title}` },
        { label: '📑 Tóm tắt nội dung chính', query: 'tóm tắt các điểm chính của tài liệu này' },
        { label: '🎯 Phương pháp & kết quả chính', query: 'phương pháp và kết quả chính trong tài liệu là gì?' },
      ];

      setMessages((prev) =>
        prev.map((m) =>
          m.id === botMsgId
            ? {
                ...m,
                text: introText,
                isStreaming: false,
                sources: [docSrc],
                totalFound: 1,
                followUps,
              }
            : m
        )
      );
    } catch (err: any) {
      const errMsg = err.message || 'Lỗi xử lý tài liệu';
      setMessages((prev) =>
        prev.map((m) =>
          m.id === botMsgId
            ? {
                ...m,
                text: `⚠️ Không thể xử lý tệp: ${errMsg}`,
                isStreaming: false,
                isError: true,
              }
            : m
        )
      );
      throw err;
    } finally {
      setIsUploadingDoc(false);
    }
  }, [sessionId]);

  const removeDoc = useCallback(async () => {
    try {
      await removeSessionDocument(sessionId);
    } catch {
      // Ignore
    }
    setActiveDoc(null);
  }, [sessionId]);

  const sendMessage = useCallback(async (queryText: string) => {
    const trimmed = queryText.trim();
    if (!trimmed || isStreaming) return;

    // Display formatted query if list-topic marker
    let displayQuery = trimmed;
    const listTopicPrefix = '__LIST_TOPIC__:';
    if (displayQuery.startsWith(listTopicPrefix)) {
      const topicName = displayQuery.slice(listTopicPrefix.length).trim();
      displayQuery = 'Liệt kê chi tiết về ' + topicName;
    }

    const userMsg: ChatMessage = {
      id: 'user_' + Date.now(),
      sender: 'user',
      text: displayQuery,
      timestamp: getCurrentTime(),
    };

    const botMsgId = 'bot_' + Date.now();
    const botMsgPlaceholder: ChatMessage = {
      id: botMsgId,
      sender: 'bot',
      text: '',
      timestamp: getCurrentTime(),
      isStreaming: true,
      sources: [],
      followUps: [],
    };

    setMessages((prev) => [...prev, userMsg, botMsgPlaceholder]);
    setIsStreaming(true);

    if (trimmed.startsWith('__LIST_TOPIC__:')) {
      setStatusText('Đang tìm tài liệu, có thể tốn một chút thời gian, vui lòng chờ...');
    } else {
      setStatusText('Đang trả lời...');
    }
    setStatusType('loading');

    const abortController = new AbortController();
    abortControllerRef.current = abortController;

    let accumulatedText = '';
    let fetchedSources: BookSource[] = [];
    let fetchedTotal = 0;
    let fetchedFollowUps: FollowUpSuggestion[] = [];

    try {
      await fetchChatStream(
        trimmed,
        sessionId,
        abortController.signal,
        {
          onChunk: (chunk) => {
            accumulatedText += chunk;
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === botMsgId
                  ? { ...msg, text: accumulatedText, isStreaming: true }
                  : msg
              )
            );
          },
          onSources: (sources) => {
            fetchedSources = sources;
          },
          onTotalFound: (total) => {
            fetchedTotal = total;
          },
          onFollowUps: (followUps) => {
            fetchedFollowUps = followUps;
          },
          onDone: () => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === botMsgId
                  ? {
                      ...msg,
                      text: accumulatedText,
                      isStreaming: false,
                      sources: fetchedSources,
                      totalFound: fetchedTotal,
                      followUps: fetchedFollowUps,
                    }
                  : msg
              )
            );
          },
          onError: (errMsg) => {
            throw new Error(errMsg);
          },
        },
        activeDoc?.doc_id
      );

      setStatusText('Sẵn sàng');
      setStatusType('ok');
    } catch (err: any) {
      if (err.name === 'AbortError' || err.message === 'user_stop') {
        setStatusText('Đã dừng');
        setStatusType('ok');
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === botMsgId
              ? { ...msg, isStreaming: false }
              : msg
          )
        );
      } else {
        const errorDetails = err.message || 'Lỗi không xác định khi kết nối với máy chủ.';
        setStatusText('Lỗi');
        setStatusType('error');
        setMessages((prev) =>
          prev.map((msg) =>
            msg.id === botMsgId
              ? {
                  ...msg,
                  text: accumulatedText || `⚠️ Đã xảy ra lỗi: ${errorDetails}`,
                  isStreaming: false,
                  isError: true,
                }
              : msg
          )
        );
      }
    } finally {
      setIsStreaming(false);
      abortControllerRef.current = null;
    }
  }, [isStreaming, sessionId, activeDoc]);

  const stopStreaming = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort('user_stop');
      abortControllerRef.current = null;
    }
  }, []);

  const clearChat = useCallback(() => {
    stopStreaming();
    setMessages([]);
    if (activeDoc) {
      removeSessionDocument(sessionId).catch(() => {});
      setActiveDoc(null);
    }
    setStatusText('Sẵn sàng');
    setStatusType('ok');
  }, [stopStreaming, activeDoc, sessionId]);

  return {
    messages,
    isStreaming,
    statusText,
    statusType,
    sessionId,
    activeDoc,
    isUploadingDoc,
    uploadDoc,
    removeDoc,
    sendMessage,
    stopStreaming,
    clearChat,
  };
}
