import { useState, useRef, useCallback, useEffect } from 'react';
import type { ChatMessage, BookSource, FollowUpSuggestion, ActiveDocumentInfo } from '../types';
import { fetchChatStream, uploadDocument, removeSessionDocument, fetchAvailableModels, type ModelOption } from '../services/api';

const DEFAULT_MODELS: ModelOption[] = [
  { id: 'qnu/qwen3.8-27b-q4', label: 'Qwen 3.8 27B (QNU)', provider: 'QNU Local' },
  { id: 'gemini/gemini-3.5-flash-lite', label: 'Gemini 3.5 Flash Lite', provider: 'Google' },
  { id: 'gemini/gemini-3.1-flash-lite-preview', label: 'Gemini 3.1 Flash Lite', provider: 'Google' },
  { id: 'kr/claude-sonnet-4.5', label: 'Claude Sonnet 4.5', provider: 'Anthropic' },
];

function getCurrentTime(): string {
  return new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
}

export function useChatStream() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [isStreaming, setIsStreaming] = useState<boolean>(false);
  const [statusText, setStatusText] = useState<string>('Sẵn sàng');
  const [statusType, setStatusType] = useState<'ok' | 'loading' | 'error'>('ok');
  const [sessionId] = useState<string>(() => 'session_' + Date.now() + '_' + Math.random().toString(36).substring(2, 7));
  const [activeDocs, setActiveDocs] = useState<ActiveDocumentInfo[]>([]);
  const [isUploadingDoc, setIsUploadingDoc] = useState<boolean>(false);
  const [availableModels, setAvailableModels] = useState<ModelOption[]>(DEFAULT_MODELS);
  const [selectedModel, setSelectedModel] = useState<string>(
    () => localStorage.getItem('qnu_selected_model') || 'qnu/qwen3.8-27b-q4'
  );

  useEffect(() => {
    fetchAvailableModels()
      .then((res) => {
        if (res.models?.length) {
          setAvailableModels(res.models);
          setSelectedModel((prev) =>
            res.models.some((m) => m.id === prev) ? prev : res.default_model || res.models[0].id
          );
        }
      })
      .catch(() => {});
  }, []);

  const changeModel = useCallback((modelId: string) => {
    setSelectedModel(modelId);
    localStorage.setItem('qnu_selected_model', modelId);
  }, []);

  const abortControllerRef = useRef<AbortController | null>(null);

  const uploadDoc = useCallback(async (files: File | File[]) => {
    const fileList = Array.isArray(files) ? files : [files];
    if (!fileList.length) return [];
    setIsUploadingDoc(true);
    try {
      let latestDocs: ActiveDocumentInfo[] = [];
      for (const file of fileList) {
        const res = await uploadDocument(file, sessionId);
        if (res.docs && res.docs.length > 0) {
          latestDocs = res.docs;
          setActiveDocs(res.docs);
        } else if (res.meta) {
          setActiveDocs((prev) => {
            const next = [...prev.filter((d) => d.doc_id !== res.meta.doc_id), res.meta];
            latestDocs = next;
            return next;
          });
        }
      }
      return latestDocs;
    } finally {
      setIsUploadingDoc(false);
    }
  }, [sessionId]);

  const removeDoc = useCallback(async (docId?: string) => {
    try {
      await removeSessionDocument(sessionId, docId);
    } catch {
      // Ignore
    }
    if (docId) {
      setActiveDocs((prev) => prev.filter((d) => d.doc_id !== docId));
    } else {
      setActiveDocs([]);
    }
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
      ...(activeDocs.length > 0
        ? {
            attachedDocs: activeDocs.map((d) => ({
              doc_id: d.doc_id,
              filename: d.original_filename || d.title || 'Tài liệu',
            })),
          }
        : {}),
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
        activeDocs.length ? activeDocs[activeDocs.length - 1].doc_id : undefined,
        selectedModel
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
  }, [isStreaming, sessionId, activeDocs, selectedModel]);

  const stopStreaming = useCallback(() => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort('user_stop');
      abortControllerRef.current = null;
    }
  }, []);

  const clearChat = useCallback(() => {
    stopStreaming();
    setMessages([]);
    if (activeDocs.length > 0) {
      removeSessionDocument(sessionId).catch(() => {});
      setActiveDocs([]);
    }
    setStatusText('Sẵn sàng');
    setStatusType('ok');
  }, [stopStreaming, activeDocs.length, sessionId]);

  return {
    messages,
    isStreaming,
    statusText,
    statusType,
    sessionId,
    activeDoc: activeDocs.length ? activeDocs[activeDocs.length - 1] : null,
    activeDocs,
    isUploadingDoc,
    availableModels,
    selectedModel,
    changeModel,
    uploadDoc,
    removeDoc,
    sendMessage,
    stopStreaming,
    clearChat,
  };
}
