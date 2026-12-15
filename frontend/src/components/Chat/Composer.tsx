import React, { useState, useRef, useEffect } from 'react';
import { useVoiceInput } from '../../hooks/useVoiceInput';
import { Mic, Send, Square, Paperclip, FileText, X, Loader2, ChevronUp, Check } from 'lucide-react';
import type { ActiveDocumentInfo } from '../../types';
import type { ModelOption } from '../../services/api';

interface ComposerProps {
  isStreaming: boolean;
  onSendMessage: (text: string) => void;
  onStopStreaming: () => void;
  onShowToast: (msg: string, type?: 'error' | 'success') => void;
  selectedMajor: string | null;
  activeDocs?: ActiveDocumentInfo[];
  isUploadingDoc?: boolean;
  availableModels?: ModelOption[];
  selectedModel?: string;
  onChangeModel?: (modelId: string) => void;
  onUploadDoc?: (files: File | File[]) => Promise<any> | void;
  onRemoveDoc?: (docId?: string) => void;
}

export const Composer: React.FC<ComposerProps> = ({
  isStreaming,
  onSendMessage,
  onStopStreaming,
  onShowToast,
  selectedMajor,
  activeDocs = [],
  isUploadingDoc,
  availableModels = [],
  selectedModel,
  onChangeModel,
  onUploadDoc,
  onRemoveDoc,
}) => {
  const [inputText, setInputText] = useState('');
  const [modelMenuOpen, setModelMenuOpen] = useState(false);
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const modelPickerRef = useRef<HTMLDivElement>(null);
  const isComposingRef = useRef(false);

  useEffect(() => {
    if (!modelMenuOpen) return;
    const handleOutside = (ev: MouseEvent) => {
      if (modelPickerRef.current && !modelPickerRef.current.contains(ev.target as Node)) {
        setModelMenuOpen(false);
      }
    };
    const handleEsc = (ev: KeyboardEvent) => {
      if (ev.key === 'Escape') setModelMenuOpen(false);
    };
    document.addEventListener('mousedown', handleOutside);
    document.addEventListener('keydown', handleEsc);
    return () => {
      document.removeEventListener('mousedown', handleOutside);
      document.removeEventListener('keydown', handleEsc);
    };
  }, [modelMenuOpen]);

  const currentModelObj =
    availableModels.find((m) => m.id === selectedModel) || availableModels[0];

  const { isRecording, toggleRecording } = useVoiceInput(
    (transcribedText) => {
      setInputText(transcribedText);
      onShowToast('Đã nhận diện giọng nói thành công!', 'success');
      setTimeout(() => {
        onSendMessage(transcribedText);
        setInputText('');
      }, 500);
    },
    (errMsg) => {
      onShowToast(errMsg, 'error');
    }
  );

  // Auto-resize textarea height
  useEffect(() => {
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      if (inputText) {
        const scrollH = textareaRef.current.scrollHeight;
        textareaRef.current.style.height = `${Math.min(Math.max(scrollH, 22), 140)}px`;
      }
    }
  }, [inputText]);

  const handleSubmit = (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    if (!inputText.trim() || isStreaming) return;
    onSendMessage(inputText);
    setInputText('');
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto';
      textareaRef.current.focus();
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    // Không submit khi đang gõ IME (Telex/VNI)
    if (isComposingRef.current || e.nativeEvent.isComposing || e.keyCode === 229) {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
      }
      return;
    }

    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      handleSubmit();
    }
  };

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const selectedFiles = Array.from(e.target.files || []);
    e.target.value = '';
    if (!selectedFiles.length || !onUploadDoc) return;

    const validFiles: File[] = [];
    for (const file of selectedFiles) {
      const ext = file.name.split('.').pop()?.toLowerCase() || '';
      if (!['pdf', 'docx'].includes(ext)) {
        onShowToast(`Bỏ qua "${file.name}": chỉ hỗ trợ .pdf hoặc .docx`, 'error');
        continue;
      }
      if (file.size > 15 * 1024 * 1024) {
        onShowToast(`Bỏ qua "${file.name}": vượt quá 15 MB`, 'error');
        continue;
      }
      validFiles.push(file);
    }
    if (!validFiles.length) return;

    try {
      await onUploadDoc(validFiles);
      onShowToast(
        validFiles.length === 1
          ? `Đã đính kèm: ${validFiles[0].name}`
          : `Đã đính kèm ${validFiles.length} tài liệu`,
        'success'
      );
    } catch (err: any) {
      onShowToast(err?.message || 'Không thể xử lý tài liệu đính kèm', 'error');
    }
  };

  return (
    <div className="composer-wrap">
      {activeDocs.length > 0 && (
        <div className="active-docs-bar" role="status">
          {activeDocs.map((doc) => (
            <div key={doc.doc_id} className="active-doc-chip">
              <FileText size={13} className="active-doc-icon" />
              <span className="active-doc-label" title={doc.original_filename || doc.title}>
                <strong>{doc.original_filename || doc.title}</strong>
                {doc.total_pages ? ` (${doc.total_pages} tr.)` : ''}
              </span>
              {onRemoveDoc && (
                <button
                  type="button"
                  className="active-doc-close"
                  onClick={() => onRemoveDoc(doc.doc_id)}
                  title="Gỡ tài liệu này"
                  aria-label={`Gỡ ${doc.original_filename || doc.title}`}
                >
                  <X size={13} />
                </button>
              )}
            </div>
          ))}
        </div>
      )}

      <form className="composer-form" onSubmit={handleSubmit}>
        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.docx"
          multiple
          style={{ display: 'none' }}
          onChange={handleFileChange}
        />
        <textarea
          ref={textareaRef}
          className="composer-textarea"
          rows={1}
          placeholder={
            activeDocs.length > 0
              ? 'Hỏi nội dung tài liệu đang gắn hoặc tìm sách liên quan (bấm × để gỡ)...'
              : selectedMajor
                ? `Hỏi tài liệu ngành ${selectedMajor}...`
                : 'Nhập câu hỏi tra cứu sách, giáo trình, vị trí, nội dung...'
          }
          value={inputText}
          onChange={(e) => setInputText(e.target.value)}
          onKeyDown={handleKeyDown}
          onCompositionStart={() => {
            isComposingRef.current = true;
          }}
          onCompositionEnd={() => {
            isComposingRef.current = false;
          }}
        />

        <div className="composer-actions">
          {availableModels.length > 0 && onChangeModel && currentModelObj && (
            <div className="model-picker" ref={modelPickerRef}>
              {modelMenuOpen && (
                <div className="model-menu" role="listbox" aria-label="Danh sách mô hình AI">
                  <div className="model-menu-header">Chọn mô hình AI</div>
                  {availableModels.map((m) => {
                    const active = m.id === currentModelObj.id;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        role="option"
                        aria-selected={active}
                        className={`model-option ${active ? 'active' : ''}`}
                        onClick={() => {
                          onChangeModel(m.id);
                          setModelMenuOpen(false);
                        }}
                      >
                        <div className="model-option-info">
                          <span className="model-option-name">{m.label}</span>
                          {m.provider && <span className="model-option-provider">{m.provider}</span>}
                        </div>
                        {active && <Check size={14} className="model-option-check" />}
                      </button>
                    );
                  })}
                </div>
              )}
              <button
                type="button"
                className={`model-picker-btn ${modelMenuOpen ? 'open' : ''}`}
                onClick={() => setModelMenuOpen((prev) => !prev)}
                disabled={isStreaming}
                title="Chọn mô hình AI trả lời"
                aria-expanded={modelMenuOpen}
                aria-haspopup="listbox"
              >
                <span className="model-picker-label">{currentModelObj.label}</span>
                <ChevronUp size={13} className="model-picker-chevron" />
              </button>
            </div>
          )}
          {onUploadDoc && (
            <button
              type="button"
              className="attach-btn"
              onClick={() => fileInputRef.current?.click()}
              disabled={isUploadingDoc || isStreaming}
              title="Đính kèm bài báo (.pdf, .docx, tối đa 15MB)"
              aria-label="Đính kèm bài báo"
            >
              {isUploadingDoc ? <Loader2 size={17} className="spin" /> : <Paperclip size={17} />}
            </button>
          )}

          <button
            type="button"
            className={`voice-btn ${isRecording ? 'recording' : ''}`}
            onClick={toggleRecording}
            title={isRecording ? 'Dừng ghi âm' : 'Nhập bằng giọng nói (Voice)'}
            aria-label="Voice input"
          >
            <Mic size={18} />
          </button>

          {isStreaming ? (
            <button
              type="button"
              className="stop-btn"
              onClick={onStopStreaming}
              title="Dừng phản hồi"
              aria-label="Stop response"
            >
              <Square size={16} fill="currentColor" />
            </button>
          ) : (
            <button
              type="submit"
              className="send-btn"
              disabled={!inputText.trim()}
              title="Gửi câu hỏi (Enter)"
              aria-label="Send message"
            >
              <Send size={16} />
            </button>
          )}
        </div>
      </form>
      <div className="composer-hint">
        Nhấn <strong>Enter</strong> để gửi, <strong>Shift + Enter</strong> để xuống dòng
      </div>
    </div>
  );
};
