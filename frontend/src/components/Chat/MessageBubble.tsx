import React, { useState } from 'react';
import type { ChatMessage, BookSource } from '../../types';
import { renderMarkdown } from '../../services/markdown';
import { getDigitalDocViewUrl } from '../../services/api';
import { TypingIndicator } from './TypingIndicator';
import { SourcesList } from './SourcesList';
import { FollowUpChips } from './FollowUpChips';
import { Copy, Check, FileText, Eye, X, Lock } from 'lucide-react';

interface MessageBubbleProps {
  message: ChatMessage;
  onSelectSuggestion: (query: string) => void;
  onShowToast: (msg: string, type?: 'error' | 'success') => void;
}

export const MessageBubble: React.FC<MessageBubbleProps> = ({
  message,
  onSelectSuggestion,
  onShowToast,
}) => {
  const [copied, setCopied] = useState(false);
  const [viewerDoc, setViewerDoc] = useState<BookSource | null>(null);

  const isUser = message.sender === 'user';
  const showTyping = !isUser && message.isStreaming && !message.text;
  const showCursor = !isUser && message.isStreaming && Boolean(message.text);

  const noInfoFound = Boolean(
    message.text &&
      /(tài liệu không cung cấp thông tin|chưa tìm thấy|không tìm thấy|không có thông tin|không lưu trữ|chưa có tài liệu)/i.test(
        message.text
      )
  );

  const allSources = message.sources || [];
  const digitalSources = allSources.filter((s) => s.is_digital_library && s.doc_id);
  const catalogSources = allSources.filter((s) => !s.is_digital_library);

  const handleOpenViewer = (doc: BookSource) => {
    setViewerDoc(doc);
  };

  const handleCopy = () => {
    if (!message.text) return;
    navigator.clipboard.writeText(message.text);
    setCopied(true);
    onShowToast('Đã sao chép câu trả lời!', 'success');
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className={`msg ${isUser ? 'user' : 'bot'} ${message.isError ? 'error' : ''}`}>
      {!isUser && (
        <div className="avatar">
          <img src="/SHL-logo.png" alt="SHL" />
        </div>
      )}

      <div className="msg-body">
        <div className="bubble">
          {isUser && message.attachedDocs && message.attachedDocs.length > 0 && (
            <div className="user-attached-docs">
              {message.attachedDocs.map((doc, i) => (
                <span key={doc.doc_id || i} className="user-attached-pill" title={doc.filename}>
                  <FileText size={12} />
                  <span>{doc.filename}</span>
                </span>
              ))}
            </div>
          )}
          {showTyping ? (
            <TypingIndicator />
          ) : (
            <>
              <div
                dangerouslySetInnerHTML={{
                  __html: renderMarkdown(message.text),
                }}
              />
              {showCursor && <span className="cursor" />}
            </>
          )}

          {/* Tài liệu PDF/Số chỉ hiển thị tệp để bấm vào đọc (chế độ chỉ xem, không tải về, không hiện BookCard) */}
          {!noInfoFound && digitalSources.length > 0 && (
            <div className="digital-ref-strip">
              <div className="digital-ref-label">
                <FileText size={13} />
                <span>Tài liệu nguồn (Chỉ xem):</span>
              </div>
              <div className="digital-ref-list">
                {digitalSources.map((doc, idx) => (
                  <button
                    key={doc.doc_id || idx}
                    type="button"
                    className="digital-ref-btn"
                    onClick={() => handleOpenViewer(doc)}
                    title="Bấm để xem trực tiếp tài liệu (chế độ chỉ đọc)"
                  >
                    <Eye size={14} />
                    <span className="digital-ref-title">{doc.title}</span>
                    <span className="digital-ref-fmt">
                      {(doc.format || 'PDF').toUpperCase()}
                      {doc.page ? ` · Tr.${doc.page}` : ''}
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Render Book Sources list for Excel catalog (suppressed if no info found) */}
          {!noInfoFound && catalogSources.length > 0 && (
            <SourcesList
              sources={catalogSources}
              totalFound={
                digitalSources.length > 0 ? catalogSources.length : message.totalFound
              }
            />
          )}

          {/* Render Follow-up suggestions (không hiển thị khi chỉ trả lời từ PDF/Tài liệu số) */}
          {!(digitalSources.length > 0 && catalogSources.length === 0) &&
            message.followUps &&
            message.followUps.length > 0 && (
              <FollowUpChips
                followUps={message.followUps}
                onSelectSuggestion={onSelectSuggestion}
              />
            )}
        </div>

        {/* Copy button & timestamp */}
        <div className="msg-actions">
          {!isUser && !message.isStreaming && message.text && (
            <button type="button" className="copy-btn" onClick={handleCopy}>
              {copied ? (
                <>
                  <Check size={12} color="var(--success)" />
                  <span style={{ color: 'var(--success)' }}>Đã copy</span>
                </>
              ) : (
                <>
                  <Copy size={12} />
                  <span>Copy</span>
                </>
              )}
            </button>
          )}
          <div className="msg-time">{message.timestamp}</div>
        </div>
      </div>

      {/* Modal Đọc Tài liệu Số (Chỉ xem - Không cho tải về) */}
      {viewerDoc && (
        <div
          className="digital-viewer-overlay"
          onClick={() => setViewerDoc(null)}
          onContextMenu={(e) => e.preventDefault()}
        >
          <div
            className="digital-viewer-modal"
            onClick={(e) => e.stopPropagation()}
            onContextMenu={(e) => e.preventDefault()}
          >
            <div className="digital-viewer-header">
              <div className="digital-viewer-title-wrap">
                <FileText size={18} color="var(--primary)" />
                <span className="digital-viewer-title">{viewerDoc.title}</span>
                <span className="digital-viewer-readonly-badge">
                  <Lock size={11} />
                  <span>Chỉ xem</span>
                </span>
              </div>
              <button
                type="button"
                className="digital-viewer-close"
                onClick={() => setViewerDoc(null)}
                aria-label="Đóng trình xem tài liệu"
              >
                <X size={18} />
              </button>
            </div>

            <div className="digital-viewer-body">
              {viewerDoc.doc_id && (
                <iframe
                  src={getDigitalDocViewUrl(viewerDoc.doc_id, viewerDoc.page)}
                  className="digital-viewer-iframe"
                  title={viewerDoc.title}
                />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
