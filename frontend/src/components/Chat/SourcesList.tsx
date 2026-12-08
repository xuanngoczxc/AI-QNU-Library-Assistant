import React, { useState, useMemo } from 'react';
import type { BookSource } from '../../types';
import { BookCard } from './BookCard';
import { normalizeDocType } from '../../utils/docType';
import {
  BookOpen,
  Book,
  FileCheck,
  GraduationCap,
  Library,
  FileText,
  FlaskConical,
  Newspaper,
  Folder,
  ChevronRight,
  ChevronLeft,
} from 'lucide-react';

interface SourcesListProps {
  sources: BookSource[];
  totalFound?: number;
}

const PAGE_SIZE = 15;

function getDocTypeIcon(dt: string) {
  const low = dt.toLowerCase();
  if (low.includes('sách') || low.includes('book')) return <BookOpen size={16} />;
  if (low.includes('giáo trình')) return <Book size={16} />;
  if (low.includes('kiểm định')) return <FileCheck size={16} />;
  if (low.includes('luận văn')) return <GraduationCap size={16} />;
  if (low.includes('tham khảo') || low.includes('chính')) return <Library size={16} />;
  if (low.includes('pdf') || low.includes('tài liệu')) return <FileText size={16} />;
  if (low.includes('đề tài') || low.includes('nghiên cứu')) return <FlaskConical size={16} />;
  if (low.includes('báo') || low.includes('tạp chí')) return <Newspaper size={16} />;
  return <Folder size={16} />;
}

function getVisiblePages(currentPage: number, totalPages: number): (number | string)[] {
  if (totalPages <= 7) {
    return Array.from({ length: totalPages }, (_, i) => i + 1);
  }
  if (currentPage <= 4) {
    return [1, 2, 3, 4, 5, '...', totalPages];
  }
  if (currentPage >= totalPages - 3) {
    return [1, '...', totalPages - 4, totalPages - 3, totalPages - 2, totalPages - 1, totalPages];
  }
  return [1, '...', currentPage - 1, currentPage, currentPage + 1, '...', totalPages];
}

export const SourcesList: React.FC<SourcesListProps> = ({ sources, totalFound }) => {
  // 1. Nhóm các quyển sách theo loại tài liệu (doc_type) với suy luận thông minh
  const groupedSources = useMemo(() => {
    if (!sources || sources.length === 0) return [];
    const map: Record<string, BookSource[]> = {};
    for (const book of sources) {
      const dt = normalizeDocType(book.doc_type || book.loai_tai_lieu, book);
      if (!map[dt]) map[dt] = [];
      map[dt].push(book);
    }
    // Sắp xếp các nhóm theo số lượng giảm dần
    return Object.entries(map).sort((a, b) => b[1].length - a[1].length);
  }, [sources]);

  // 2. Tab loại tài liệu đang chọn ('ALL' hoặc tên loại tài liệu)
  const [activeTab, setActiveTab] = useState<string>('ALL');

  // 3. State trang hiện tại của từng tab
  const [groupPages, setGroupPages] = useState<Record<string, number>>({});

  if (!sources || sources.length === 0) return null;

  const effectiveTab =
    activeTab === 'ALL' || groupedSources.some(([dtName]) => dtName === activeTab)
      ? activeTab
      : 'ALL';

  const activeItems =
    effectiveTab === 'ALL'
      ? sources
      : (groupedSources.find(([dtName]) => dtName === effectiveTab)?.[1] ?? sources);

  const currentPage = groupPages[effectiveTab] || 1;
  const totalPages = Math.ceil(activeItems.length / PAGE_SIZE);
  const startIdx = (currentPage - 1) * PAGE_SIZE;
  const endIdx = Math.min(startIdx + PAGE_SIZE, activeItems.length);
  const currentItems = activeItems.slice(startIdx, endIdx);

  const setPage = (tabName: string, newPage: number) => {
    setGroupPages((prev) => ({
      ...prev,
      [tabName]: newPage,
    }));
  };

  return (
    <div className="sources-container">
      <div className="sources-header">
        <BookOpen size={16} />
        <span>
          {totalFound && totalFound > sources.length
            ? `Danh sách tài liệu liên quan (hiển thị ${sources.length} / ${totalFound} kết quả):`
            : `Danh sách tài liệu liên quan (${sources.length} kết quả):`}
        </span>
      </div>

      {groupedSources.length > 1 && (
        <div className="doc-type-tabs" role="tablist" aria-label="Lọc theo loại tài liệu">
          <button
            type="button"
            role="tab"
            aria-selected={effectiveTab === 'ALL'}
            className={`doc-type-tab ${effectiveTab === 'ALL' ? 'active' : ''}`}
            onClick={() => setActiveTab('ALL')}
          >
            <Folder size={14} />
            <span>Tất cả</span>
            <span className="doc-type-tab-badge">{sources.length}</span>
          </button>

          {groupedSources.map(([dtName, items]) => {
            const isActive = effectiveTab === dtName;
            return (
              <button
                type="button"
                role="tab"
                aria-selected={isActive}
                key={dtName}
                className={`doc-type-tab ${isActive ? 'active' : ''}`}
                onClick={() => setActiveTab(dtName)}
              >
                <span className="doc-type-tab-icon">{getDocTypeIcon(dtName)}</span>
                <span>{dtName}</span>
                <span className="doc-type-tab-badge">{items.length}</span>
              </button>
            );
          })}
        </div>
      )}

      <div className="doc-group-list">
        {currentItems.map((book, idx) => (
          <BookCard key={`${effectiveTab}-${startIdx + idx}`} book={book} />
        ))}

        {totalPages > 1 && (
          <div className="sources-pagination">
            <button
              type="button"
              className="sources-page-btn nav-btn"
              onClick={() => setPage(effectiveTab, currentPage - 1)}
              disabled={currentPage <= 1}
            >
              <ChevronLeft size={13} />
              <span>Trước</span>
            </button>

            <div className="sources-page-numbers">
              {getVisiblePages(currentPage, totalPages).map((p, idx) => {
                if (p === '...') {
                  return (
                    <span key={`dots-${idx}`} className="sources-page-dots">
                      ...
                    </span>
                  );
                }
                const pageNum = p as number;
                return (
                  <button
                    type="button"
                    key={pageNum}
                    className={`sources-page-btn num-btn ${pageNum === currentPage ? 'active' : ''}`}
                    onClick={() => setPage(effectiveTab, pageNum)}
                  >
                    {pageNum}
                  </button>
                );
              })}
            </div>

            <button
              type="button"
              className="sources-page-btn nav-btn"
              onClick={() => setPage(effectiveTab, currentPage + 1)}
              disabled={currentPage >= totalPages}
            >
              <span>Sau</span>
              <ChevronRight size={13} />
            </button>
          </div>
        )}
      </div>
    </div>
  );
};
