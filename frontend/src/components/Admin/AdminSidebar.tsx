import React, { useRef } from 'react';
import { BarChart3, MessageSquare, Upload, LogOut, BookOpen, CheckSquare } from 'lucide-react';

interface AdminSidebarProps {
  currentView: 'overview' | 'digital-docs' | 'batch-test';
  onSelectView: (view: 'overview' | 'digital-docs' | 'batch-test') => void;
  onUploadExcel: (file: File) => void;
  onLogout: () => void;
  onGoToChat: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export const AdminSidebar: React.FC<AdminSidebarProps> = ({
  currentView,
  onSelectView,
  onUploadExcel,
  onLogout,
  onGoToChat,
  mobileOpen,
  onCloseMobile,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      onUploadExcel(file);
      e.target.value = '';
    }
  };

  return (
    <>
      <div
        className={`sidebar-backdrop ${mobileOpen ? 'show' : ''}`}
        onClick={onCloseMobile}
      />
      <aside className={`admin-sidebar ${mobileOpen ? 'open' : ''}`}>
        <div className="admin-sidebar-header">
          <div className="admin-brand">
            <img src="/SHL-logo.png" alt="SHL Logo" className="admin-brand-logo" />
            <div>
              <div className="admin-brand-title">Trung tâm Số và Học liệu</div>
              <div className="admin-brand-sub">Thư viện QNU</div>
            </div>
          </div>
          <span className="admin-badge">Quản trị hệ thống</span>
        </div>

        <nav className="admin-nav">
          <button
            type="button"
            className={`admin-nav-item ${currentView === 'overview' ? 'active' : ''}`}
            onClick={() => {
              onSelectView('overview');
              onCloseMobile();
            }}
          >
            <BarChart3 size={17} />
            <span>Tổng quan Tra cứu</span>
          </button>

          <button
            type="button"
            className={`admin-nav-item ${currentView === 'digital-docs' ? 'active' : ''}`}
            onClick={() => {
              onSelectView('digital-docs');
              onCloseMobile();
            }}
          >
            <BookOpen size={17} />
            <span>Tài liệu Số Toàn văn</span>
          </button>

          <button
            type="button"
            className={`admin-nav-item ${currentView === 'batch-test' ? 'active' : ''}`}
            onClick={() => {
              onSelectView('batch-test');
              onCloseMobile();
            }}
          >
            <CheckSquare size={17} />
            <span>Kiểm thử Tự động</span>
          </button>

          <button
            type="button"
            className="admin-nav-item"
            onClick={() => fileInputRef.current?.click()}
            title="Tải lên tệp Excel 37.559 tài liệu sách in Thư viện QNU"
          >
            <Upload size={17} />
            <span>Cập nhật File Excel</span>
          </button>

          <button type="button" className="admin-nav-item" onClick={onGoToChat}>
            <MessageSquare size={17} />
            <span>Giao diện Chat Sinh viên</span>
          </button>

          <button
            type="button"
            className="admin-nav-item logout"
            onClick={onLogout}
            style={{ marginTop: 'auto' }}
          >
            <LogOut size={17} />
            <span>Đăng xuất</span>
          </button>
        </nav>

        <input
          ref={fileInputRef}
          type="file"
          accept=".xlsx,.xls"
          style={{ display: 'none' }}
          onChange={handleFileChange}
        />
      </aside>
    </>
  );
};
