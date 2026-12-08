import React, { useState, useRef } from 'react';
import type { DigitalBook } from '../../types';
import { getAdminDigitalDocRawUrl } from '../../services/api';
import {
  BookOpen,
  FileText,
  Layers,
  CheckCircle2,
  Upload,
  RefreshCw,
  Search,
  Trash2,
  Eye,
  X,
  FileCode,
  Tag,
  ExternalLink,
  Download
} from 'lucide-react';

interface DigitalLibraryViewProps {
  token?: string;
  books: DigitalBook[];
  loading: boolean;
  onUploadBook: (file: File) => Promise<void>;
  onSyncBooks: () => Promise<void>;
  onDeleteBook: (docId: string, title: string) => Promise<void>;
  onFetchDetail: (docId: string) => Promise<DigitalBook | null>;
  onShowToast: (msg: string, type?: 'error' | 'success') => void;
}

export const DigitalLibraryView: React.FC<DigitalLibraryViewProps> = ({
  token,
  books,
  loading,
  onUploadBook,
  onSyncBooks,
  onDeleteBook,
  onFetchDetail,
  onShowToast,
}) => {
  const [searchKw, setSearchKw] = useState('');
  const [selectedBook, setSelectedBook] = useState<DigitalBook | null>(null);
  const [detailModalOpen, setDetailModalOpen] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [modalTab, setModalTab] = useState<'raw' | 'toc'>('raw');
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement>(null);

  // Thống kê tổng hợp
  const totalBooks = books.length;
  const totalPages = books.reduce((acc, b) => acc + (b.total_pages || 0), 0);
  const totalChunks = books.reduce((acc, b) => acc + (b.total_chunks || 0), 0);

  // Lọc theo từ khóa
  const filteredBooks = books.filter((b) => {
    if (!searchKw.trim()) return true;
    const kw = searchKw.toLowerCase();
    return (
      b.title.toLowerCase().includes(kw) ||
      (b.author || '').toLowerCase().includes(kw) ||
      b.filename.toLowerCase().includes(kw) ||
      (b.concepts || []).some((c) => c.toLowerCase().includes(kw))
    );
  });

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const ext = file.name.split('.').pop()?.toLowerCase();
    if (!['pdf', 'epub', 'docx'].includes(ext || '')) {
      onShowToast('Chỉ chấp nhận tệp định dạng .pdf, .epub hoặc .docx!', 'error');
      e.target.value = '';
      return;
    }

    setUploading(true);
    onShowToast(`Đang tải lên và bóc tách Markdown: ${file.name}...`, 'success');
    try {
      await onUploadBook(file);
      onShowToast(`Đã nạp và lập chỉ mục thành công: ${file.name}`, 'success');
    } catch (err: any) {
      onShowToast(err.message || 'Lỗi khi nạp tài liệu!', 'error');
    } finally {
      setUploading(false);
      e.target.value = '';
    }
  };

  const handleOpenDetail = async (book: DigitalBook) => {
    setSelectedBook(book);
    setModalTab('raw'); // Mặc định mở ngay file gốc
    setDetailModalOpen(true);
    setDetailLoading(true);
    try {
      const detailed = await onFetchDetail(book.doc_id);
      if (detailed) {
        setSelectedBook(detailed);
      }
    } catch {
      // Giữ nguyên thông tin cơ bản
    } finally {
      setDetailLoading(false);
    }
  };

  const activeToken = token || localStorage.getItem('qnu_admin_token') || '';
  const rawFileUrl = selectedBook ? getAdminDigitalDocRawUrl(activeToken, selectedBook.doc_id) : '';
  const downloadUrl = selectedBook ? getAdminDigitalDocRawUrl(activeToken, selectedBook.doc_id, true) : '';

  const formatBytes = (bytes: number) => {
    if (!bytes) return '0 B';
    const mb = bytes / (1024 * 1024);
    if (mb >= 1) return `${mb.toFixed(1)} MB`;
    return `${(bytes / 1024).toFixed(0)} KB`;
  };

  const formatDate = (timestamp?: number) => {
    if (!timestamp) return '--';
    const d = new Date(timestamp * 1000);
    return d.toLocaleDateString('vi-VN', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  };

  return (
    <div className="digital-lib-view">
      {/* 1. Header & KPI Stats */}
      <div className="digital-kpi-grid">
        <div className="digital-kpi-card">
          <div className="digital-kpi-icon-wrap" style={{ background: 'rgba(26, 107, 138, 0.12)' }}>
            <BookOpen size={22} color="var(--primary)" />
          </div>
          <div className="digital-kpi-content">
            <span className="digital-kpi-label">Đầu sách số toàn văn</span>
            <span className="digital-kpi-val">{totalBooks}</span>
          </div>
        </div>

        <div className="digital-kpi-card">
          <div className="digital-kpi-icon-wrap" style={{ background: 'rgba(11, 142, 103, 0.12)' }}>
            <FileText size={22} color="var(--success)" />
          </div>
          <div className="digital-kpi-content">
            <span className="digital-kpi-label">Tổng số trang tài liệu</span>
            <span className="digital-kpi-val">{totalPages.toLocaleString('vi-VN')}</span>
          </div>
        </div>

        <div className="digital-kpi-card">
          <div className="digital-kpi-icon-wrap" style={{ background: 'rgba(224, 122, 95, 0.12)' }}>
            <Layers size={22} color="#E07A5F" />
          </div>
          <div className="digital-kpi-content">
            <span className="digital-kpi-label">Đoạn trích Vector (Chunks)</span>
            <span className="digital-kpi-val">{totalChunks.toLocaleString('vi-VN')}</span>
          </div>
        </div>

        <div className="digital-kpi-card">
          <div className="digital-kpi-icon-wrap" style={{ background: 'rgba(74, 93, 110, 0.12)' }}>
            <CheckCircle2 size={22} color="var(--primary)" />
          </div>
          <div className="digital-kpi-content">
            <span className="digital-kpi-label">Trạng thái RAG</span>
            <span className="digital-kpi-val" style={{ fontSize: '15px', color: 'var(--success)' }}>
              Qdrant Embedded Sẵn sàng
            </span>
          </div>
        </div>
      </div>

      {/* 2. Action Toolbar */}
      <div className="digital-action-toolbar">
        <div className="digital-search-wrap">
          <Search size={16} className="digital-search-icon" />
          <input
            type="text"
            className="digital-search-input"
            placeholder="Tìm theo tên sách, tác giả hoặc từ khóa nghiên cứu..."
            value={searchKw}
            onChange={(e) => setSearchKw(e.target.value)}
          />
          {searchKw && (
            <button
              type="button"
              className="digital-search-clear"
              onClick={() => setSearchKw('')}
            >
              <X size={14} />
            </button>
          )}
        </div>

        <div className="digital-btn-group">
          <button
            type="button"
            className="digital-btn-primary"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading || loading}
          >
            {uploading ? (
              <RefreshCw size={15} className="spin" />
            ) : (
              <Upload size={15} />
            )}
            <span>{uploading ? 'Đang nạp...' : 'Nạp tài liệu mới'}</span>
          </button>

          <button
            type="button"
            className="digital-btn-secondary"
            onClick={onSyncBooks}
            disabled={loading}
            title="Quét lại thư mục Data/digital_library/ và lập chỉ mục tài liệu mới"
          >
            <RefreshCw size={14} className={loading ? 'spin' : ''} />
            <span>Đồng bộ thư mục</span>
          </button>
        </div>

        <input
          ref={fileInputRef}
          type="file"
          accept=".pdf,.epub,.docx"
          style={{ display: 'none' }}
          onChange={handleFileChange}
        />
      </div>

      {/* 3. Books Table */}
      <div className="digital-table-wrap">
        <table className="digital-table">
          <thead>
            <tr>
              <th style={{ width: '38%' }}>Tài liệu số</th>
              <th style={{ width: '20%' }}>Tác giả</th>
              <th style={{ width: '12%' }}>Quy mô</th>
              <th style={{ width: '18%' }}>Chủ đề cốt lõi</th>
              <th style={{ width: '12%', textAlign: 'center' }}>Thao tác</th>
            </tr>
          </thead>
          <tbody>
            {filteredBooks.length === 0 ? (
              <tr>
                <td colSpan={5} className="digital-table-empty">
                  {loading ? (
                    <span>Đang đồng bộ dữ liệu tài liệu số...</span>
                  ) : searchKw ? (
                    <span>Không tìm thấy tài liệu nào khớp với từ khóa "{searchKw}"</span>
                  ) : (
                    <span>Chưa có tài liệu số nào trong kho Data/digital_library/. Hãy bấm "Nạp tài liệu mới" để bắt đầu!</span>
                  )}
                </td>
              </tr>
            ) : (
              filteredBooks.map((book) => (
                <tr key={book.doc_id}>
                  <td>
                    <div className="digital-book-title-cell">
                      <div className="digital-book-icon-badge">
                        <FileCode size={18} />
                      </div>
                      <div className="digital-book-info-col">
                        <span className="digital-book-title-text" title={book.title}>
                          {book.title}
                        </span>
                        <span className="digital-book-filename-text" title={book.filename}>
                          {book.filename} · {formatBytes(book.size_bytes)} · Cập nhật: {formatDate(book.indexed_at)}
                        </span>
                      </div>
                    </div>
                  </td>

                  <td>
                    <span className="digital-book-author-text">
                      {book.author || 'Tác giả Thư viện'}
                    </span>
                  </td>

                  <td>
                    <div className="digital-scale-col">
                      <span className="digital-scale-pages">
                        <strong>{book.total_pages || 1}</strong> trang
                      </span>
                      <span className="digital-scale-chunks">
                        {book.total_chunks || 0} đoạn trích
                      </span>
                    </div>
                  </td>

                  <td>
                    <div className="digital-concepts-wrap">
                      {(book.concepts || []).slice(0, 3).map((concept, idx) => (
                        <span key={idx} className="digital-concept-pill">
                          {concept}
                        </span>
                      ))}
                      {(book.concepts || []).length > 3 && (
                        <span className="digital-concept-more">
                          +{book.concepts!.length - 3}
                        </span>
                      )}
                    </div>
                  </td>

                  <td>
                    <div className="digital-actions-cell">
                      <button
                        type="button"
                        className="digital-action-btn view"
                        title="Xem mục lục và chi tiết đoạn trích"
                        onClick={() => handleOpenDetail(book)}
                      >
                        <Eye size={15} />
                      </button>

                      <button
                        type="button"
                        className="digital-action-btn delete"
                        title="Xóa khỏi kho tài liệu số"
                        onClick={() => onDeleteBook(book.doc_id, book.title)}
                      >
                        <Trash2 size={15} />
                      </button>
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* 4. Document Viewer / TOC Modal */}
      {detailModalOpen && selectedBook && (
        <div className="digital-modal-backdrop" onClick={() => setDetailModalOpen(false)}>
          <div className="digital-modal-box wide" onClick={(e) => e.stopPropagation()}>
            <div className="digital-modal-header">
              <div className="digital-modal-title-row">
                <BookOpen size={20} color="var(--primary)" />
                <div className="digital-modal-title-wrap">
                  <h3 className="digital-modal-title" title={selectedBook.title}>
                    {selectedBook.title}
                  </h3>
                  <div className="digital-modal-subtitle">
                    <span>{selectedBook.author || 'Tác giả Thư viện'}</span>
                    <span className="dot">•</span>
                    <span>{selectedBook.total_pages} trang</span>
                    <span className="dot">•</span>
                    <span className="digital-modal-format-badge">{selectedBook.format || 'PDF'}</span>
                  </div>
                </div>
              </div>

              <div className="digital-modal-actions-right">
                <a
                  href={rawFileUrl}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="digital-modal-ext-btn"
                  title="Mở toàn màn hình trong tab mới"
                >
                  <ExternalLink size={15} />
                  <span>Tab mới</span>
                </a>

                <a
                  href={downloadUrl}
                  download
                  className="digital-modal-ext-btn download"
                  title="Tải tệp gốc về máy"
                >
                  <Download size={15} />
                  <span>Tải về</span>
                </a>

                <button
                  type="button"
                  className="digital-modal-close"
                  onClick={() => setDetailModalOpen(false)}
                  title="Đóng (Esc)"
                >
                  <X size={18} />
                </button>
              </div>
            </div>

            {/* Modal Navigation Tabs */}
            <div className="digital-modal-tabs">
              <button
                type="button"
                className={`digital-modal-tab-btn ${modalTab === 'raw' ? 'active' : ''}`}
                onClick={() => setModalTab('raw')}
              >
                <FileText size={16} />
                <span>Xem Tệp Gốc ({selectedBook.format || 'PDF'})</span>
              </button>

              <button
                type="button"
                className={`digital-modal-tab-btn ${modalTab === 'toc' ? 'active' : ''}`}
                onClick={() => setModalTab('toc')}
              >
                <Layers size={16} />
                <span>Cấu trúc Mục lục & Chunks (TOC)</span>
              </button>
            </div>

            {/* Modal Body */}
            {modalTab === 'raw' ? (
              <div className="digital-pdf-viewer-wrap">
                <iframe
                  src={rawFileUrl}
                  className="digital-pdf-iframe"
                  title={selectedBook.title}
                />
              </div>
            ) : (
              <div className="digital-modal-body">
                {detailLoading ? (
                  <div style={{ padding: '30px', textAlign: 'center' }}>
                    <RefreshCw size={24} className="spin" style={{ margin: '0 auto 10px' }} />
                    <p>Đang tải chi tiết cấu trúc tài liệu...</p>
                  </div>
                ) : (
                  <>
                    <div className="digital-modal-meta-grid">
                      <div>
                        <span className="meta-lbl">Tác giả:</span>
                        <span className="meta-val">{selectedBook.author || 'Chưa xác định'}</span>
                      </div>
                      <div>
                        <span className="meta-lbl">Quy mô:</span>
                        <span className="meta-val">
                          {selectedBook.total_pages} trang ({selectedBook.total_chunks} đoạn trích)
                        </span>
                      </div>
                      <div>
                        <span className="meta-lbl">Dung lượng:</span>
                        <span className="meta-val">{formatBytes(selectedBook.size_bytes)}</span>
                      </div>
                      <div>
                        <span className="meta-lbl">Tên tệp gốc:</span>
                        <span className="meta-val">{selectedBook.filename}</span>
                      </div>
                    </div>

                    {/* Mục lục (TOC) */}
                    <div className="digital-modal-section">
                      <h4 className="digital-modal-section-title">
                        <Tag size={15} />
                        <span>Cấu trúc Mục lục bóc tách (TOC)</span>
                      </h4>
                      {selectedBook.toc && selectedBook.toc.length > 0 ? (
                        <div className="digital-toc-list">
                          {selectedBook.toc.map((item, idx) => (
                            <div
                              key={idx}
                              className="digital-toc-item"
                              style={{ paddingLeft: `${(item.level - 1) * 16 + 8}px` }}
                            >
                              <span className="digital-toc-title">{item.title}</span>
                              <span className="digital-toc-page">Trang {item.page}</span>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="digital-empty-hint">
                          Tài liệu không nhúng sẵn cây mục lục chuẩn. Hệ thống tự động phân đoạn dựa trên tiêu đề Markdown.
                        </p>
                      )}
                    </div>

                    {/* Đoạn trích mẫu */}
                    <div className="digital-modal-section">
                      <h4 className="digital-modal-section-title">
                        <Layers size={15} />
                        <span>Đoạn trích mẫu đã lập chỉ mục (Sample Chunks)</span>
                      </h4>
                      {selectedBook.sample_chunks && selectedBook.sample_chunks.length > 0 ? (
                        <div className="digital-sample-chunks">
                          {selectedBook.sample_chunks.map((chunk, idx) => (
                            <div key={idx} className="digital-sample-chunk-item">
                              <div className="digital-chunk-header">
                                <span className="digital-chunk-badge">
                                  Trang {chunk.page}
                                </span>
                                <span className="digital-chunk-chapter">
                                  {chunk.chapter} {chunk.section ? `· ${chunk.section}` : ''}
                                </span>
                              </div>
                              <pre className="digital-chunk-content">
                                {chunk.content.slice(0, 300)}...
                              </pre>
                            </div>
                          ))}
                        </div>
                      ) : (
                        <p className="digital-empty-hint">Không có đoạn trích mẫu hiển thị.</p>
                      )}
                    </div>
                  </>
                )}
              </div>
            )}

            <div className="digital-modal-footer">
              <span className="digital-modal-tip">
                💡 Sử dụng thanh công cụ bên trong PDF để phóng to, thu nhỏ, điều hướng trang hoặc tìm kiếm từ khóa.
              </span>
              <button
                type="button"
                className="digital-btn-secondary"
                onClick={() => setDetailModalOpen(false)}
              >
                Đóng
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
