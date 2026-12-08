import React, { useState, useEffect, useCallback } from 'react';
import type {
  AdminDashboardData,
  AnalyticsResponse,
  RecentActivityEntry,
  DigitalBook,
} from '../types';
import {
  fetchAdminDashboard,
  uploadAdminData,
  deleteAdminFile,
  fetchUsageAnalytics,
  fetchRecentActivity,
  fetchAdminDigitalDocs,
  uploadAdminDigitalDoc,
  syncAdminDigitalDocs,
  deleteAdminDigitalDoc,
  fetchAdminDigitalDocDetail,
} from '../services/api';
import { AdminSidebar } from '../components/Admin/AdminSidebar';
import { KpiGrid } from '../components/Admin/KpiGrid';
import { DataInfoBar } from '../components/Admin/DataInfoBar';
import { DailyQueryChart } from '../components/Admin/DailyQueryChart';
import { IntentChart } from '../components/Admin/IntentChart';
import { TopQueriesTable } from '../components/Admin/TopQueriesTable';
import { RecentActivityList } from '../components/Admin/RecentActivityList';
import { CustomDateRangePicker } from '../components/Admin/CustomDateRangePicker';
import { DigitalLibraryView } from '../components/Admin/DigitalLibraryView';
import { BatchTestView } from '../components/Admin/BatchTestView';
import { Toast } from '../components/Modals/Toast';
import { useTheme } from '../hooks/useTheme';
import { BarChart3, RefreshCw, Menu, Sun, Moon, BookOpen, CheckSquare } from 'lucide-react';

import '../styles/admin.css';

interface AdminDashboardProps {
  onGoToChat: () => void;
}

function getDefaultDateRange() {
  const today = new Date();
  const sevenDaysAgo = new Date(today);
  sevenDaysAgo.setDate(sevenDaysAgo.getDate() - 7);
  const fmt = (d: Date) => d.toISOString().slice(0, 10);
  return { from: fmt(sevenDaysAgo), to: fmt(today) };
}

export const AdminDashboard: React.FC<AdminDashboardProps> = ({ onGoToChat }) => {
  const { theme, toggleTheme } = useTheme();
  const [token, setToken] = useState<string>(() => localStorage.getItem('qnu_admin_token') || '');
  const [currentView, setCurrentView] = useState<'overview' | 'digital-docs' | 'batch-test'>('overview');

  const [adminData, setAdminData] = useState<AdminDashboardData | null>(null);
  const [analyticsData, setAnalyticsData] = useState<AnalyticsResponse | null>(null);
  const [recentEntries, setRecentEntries] = useState<RecentActivityEntry[]>([]);
  const [digitalBooks, setDigitalBooks] = useState<DigitalBook[]>([]);

  const [loading, setLoading] = useState(true);
  const [digitalLoading, setDigitalLoading] = useState(false);
  const [recentLoading, setRecentLoading] = useState(false);
  const [lastUpdatedText, setLastUpdatedText] = useState<string>('Đang tải...');
  const [mobileOpen, setMobileOpen] = useState(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

  const handleToggleSidebar = () => {
    if (window.innerWidth <= 960) {
      setMobileOpen((prev) => !prev);
    } else {
      setSidebarCollapsed((prev) => !prev);
    }
  };

  // Date range state
  const defaultDates = getDefaultDateRange();
  const [dateFrom, setDateFrom] = useState<string>(defaultDates.from);
  const [dateTo, setDateTo] = useState<string>(defaultDates.to);

  // Toast state
  const [toast, setToast] = useState<{ message: string; type: 'error' | 'success'; visible: boolean }>({
    message: '',
    type: 'success',
    visible: false,
  });

  const showToast = useCallback((msg: string, type: 'error' | 'success' = 'success') => {
    setToast({ message: msg, type, visible: true });
    setTimeout(() => {
      setToast((prev) => ({ ...prev, visible: false }));
    }, 3000);
  }, []);

  // Kiểm tra token khi vào trang
  useEffect(() => {
    if (!token) {
      onGoToChat();
    }
  }, [token, onGoToChat]);

  // Load Admin Document metadata
  const loadAdminMetadata = useCallback(async () => {
    if (!token) return;
    try {
      const data = await fetchAdminDashboard(token);
      setAdminData(data);
    } catch {
      // Bỏ qua lỗi nhẹ
    }
  }, [token]);

  // Load Analytics & Recent queries
  const loadAnalytics = useCallback(async () => {
    setLoading(true);
    try {
      if (dateFrom && dateTo && dateFrom > dateTo) {
        showToast('Ngày bắt đầu phải trước ngày kết thúc!', 'error');
        setLoading(false);
        return;
      }

      const data = await fetchUsageAnalytics(dateFrom, dateTo);
      setAnalyticsData(data);

      let rangeStr = '';
      if (dateFrom && dateTo) rangeStr = ` · ${dateFrom} → ${dateTo}`;
      else if (dateFrom) rangeStr = ` · Từ ${dateFrom}`;
      else if (dateTo) rangeStr = ` · Đến ${dateTo}`;

      setLastUpdatedText(
        `Cập nhật lúc ${new Date().toLocaleTimeString('vi-VN')}${rangeStr} · ${data.total || 0} truy vấn`
      );
    } catch {
      setLastUpdatedText('Lỗi kết nối');
    } finally {
      setLoading(false);
    }
  }, [dateFrom, dateTo, showToast]);

  const loadRecent = useCallback(async () => {
    setRecentLoading(true);
    try {
      const data = await fetchRecentActivity(10);
      setRecentEntries(data.entries || []);
    } catch {
      // ignore
    } finally {
      setRecentLoading(false);
    }
  }, []);

  // Load Kho Tài liệu Số Toàn văn
  const loadDigitalBooks = useCallback(async () => {
    if (!token) return;
    setDigitalLoading(true);
    try {
      const res = await fetchAdminDigitalDocs(token);
      setDigitalBooks(res.books || []);
    } catch (err: any) {
      const msg = err.message || 'Không thể tải danh mục tài liệu số';
      if (msg.includes('Token không hợp lệ') || msg.includes('401')) {
        localStorage.removeItem('qnu_admin_token');
        setToken('');
        showToast('Phiên đăng nhập Admin đã hết hạn, vui lòng đăng nhập lại!', 'error');
        return;
      }
      showToast(msg, 'error');
    } finally {
      setDigitalLoading(false);
    }
  }, [token, showToast]);

  const refreshAll = useCallback(() => {
    loadAdminMetadata();
    loadAnalytics();
    loadRecent();
    loadDigitalBooks();
  }, [loadAdminMetadata, loadAnalytics, loadRecent, loadDigitalBooks]);

  // Khởi chạy ban đầu và đặt interval 30s
  useEffect(() => {
    refreshAll();
    const interval = setInterval(refreshAll, 30000);
    return () => clearInterval(interval);
  }, [refreshAll]);

  // Xử lý upload file Excel
  const handleUploadExcel = async (file: File) => {
    const ext = file.name.toLowerCase();
    if (!ext.endsWith('.xlsx') && !ext.endsWith('.xls')) {
      showToast('Chỉ chấp nhận file Excel (.xlsx, .xls)!', 'error');
      return;
    }

    showToast('Đang tải lên và xử lý dữ liệu...', 'success');
    try {
      const data = await uploadAdminData(token, file);
      if (data.status === 'skipped') {
        showToast('Dữ liệu đã được cập nhật trước đó, bỏ qua.', 'success');
      } else if (data.reindexed !== undefined) {
        showToast(`Hoàn tất! ${data.total || 0} tài liệu, ${data.reindexed || 0} chỉ mục.`, 'success');
      } else {
        showToast('Cập nhật dữ liệu thành công!', 'success');
      }
      refreshAll();
    } catch (err: any) {
      showToast(err.message || 'Tải file thất bại!', 'error');
    }
  };

  // Xử lý xóa file dữ liệu Excel
  const handleDeleteFile = async (fileName: string) => {
    if (!window.confirm(`Xác nhận xóa file "${fileName}" và reload lại toàn bộ dữ liệu?`)) {
      return;
    }

    try {
      await deleteAdminFile(token, fileName);
      showToast('Đã xóa file và reload thành công!', 'success');
      refreshAll();
    } catch (err: any) {
      showToast(err.message || 'Xóa file thất bại!', 'error');
    }
  };

  // Xử lý upload Sách số
  const handleUploadDigitalBook = async (file: File) => {
    const res = await uploadAdminDigitalDoc(token, file);
    if (res.book) {
      setDigitalBooks((prev) => [res.book, ...prev.filter((b) => b.doc_id !== res.book.doc_id)]);
    }
  };

  // Xử lý đồng bộ thư mục Data/digital_library/
  const handleSyncDigitalBooks = async () => {
    setDigitalLoading(true);
    showToast('Đang quét và đồng bộ thư mục tài liệu số...', 'success');
    try {
      const res = await syncAdminDigitalDocs(token);
      setDigitalBooks(res.books || []);
      showToast(`Đồng bộ thành công! Hiện có ${res.total_books} đầu sách số.`, 'success');
    } catch (err: any) {
      showToast(err.message || 'Lỗi khi đồng bộ tài liệu số!', 'error');
    } finally {
      setDigitalLoading(false);
    }
  };

  // Xử lý xóa sách số
  const handleDeleteDigitalBook = async (docId: string, title: string) => {
    if (!window.confirm(`Bạn có chắc chắn muốn xóa cuốn sách "${title}" khỏi kho tài liệu số? Toàn bộ chỉ mục vector của cuốn sách này sẽ bị gỡ bỏ.`)) {
      return;
    }

    try {
      await deleteAdminDigitalDoc(token, docId);
      setDigitalBooks((prev) => prev.filter((b) => b.doc_id !== docId));
      showToast(`Đã xóa thành công: ${title}`, 'success');
    } catch (err: any) {
      const msg = err.message || 'Xóa tài liệu số thất bại!';
      if (msg.includes('Token không hợp lệ') || msg.includes('401')) {
        localStorage.removeItem('qnu_admin_token');
        setToken('');
        showToast('Phiên đăng nhập Admin đã hết hạn, vui lòng đăng nhập lại!', 'error');
        return;
      }
      showToast(msg, 'error');
    }
  };

  // Xử lý xem chi tiết sách số
  const handleFetchDigitalDetail = async (docId: string): Promise<DigitalBook | null> => {
    try {
      const res = await fetchAdminDigitalDocDetail(token, docId);
      return res.book;
    } catch {
      return null;
    }
  };

  // Đăng xuất
  const handleLogout = () => {
    localStorage.removeItem('qnu_admin_token');
    setToken('');
    onGoToChat();
  };

  return (
    <div className={`admin-app ${sidebarCollapsed ? 'sidebar-collapsed' : ''}`}>
      <AdminSidebar
        currentView={currentView}
        onSelectView={(v) => setCurrentView(v)}
        onUploadExcel={handleUploadExcel}
        onLogout={handleLogout}
        onGoToChat={onGoToChat}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <main className="admin-main">
        <div className="admin-main-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
            <button
              type="button"
              className="hamburger"
              onClick={handleToggleSidebar}
              title="Đóng / Mở Menu"
              aria-label="Toggle Menu"
            >
              <Menu size={20} />
            </button>
            <div>
              <div className="admin-header-title">
                {currentView === 'overview' ? (
                  <>
                    <BarChart3 size={22} color="var(--primary)" />
                    <span>Tổng quan Tra cứu & Thống kê</span>
                  </>
                ) : currentView === 'digital-docs' ? (
                  <>
                    <BookOpen size={22} color="var(--primary)" />
                    <span>Kho Tài liệu Số Toàn văn (Digital Library)</span>
                  </>
                ) : (
                  <>
                    <CheckSquare size={22} color="var(--primary)" />
                    <span>Kiểm thử Tự động Hàng loạt (Batch Test Runner)</span>
                  </>
                )}
              </div>
              <div className="admin-last-updated">
                {currentView === 'overview'
                  ? lastUpdatedText
                  : currentView === 'digital-docs'
                  ? `Hệ thống RAG Toàn văn · ${digitalBooks.length} đầu sách đang hoạt động`
                  : 'Kiểm thử câu hỏi tự động · Đo độ trễ & Đánh giá Pass/Fail'}
              </div>
            </div>
          </div>

          <div className="admin-toolbar">
            {currentView === 'overview' && (
              <>
                <CustomDateRangePicker
                  startDate={dateFrom}
                  endDate={dateTo}
                  onChange={(start, end) => {
                    setDateFrom(start);
                    setDateTo(end);
                  }}
                />

                <button
                  type="button"
                  className="admin-btn-apply"
                  onClick={loadAnalytics}
                  disabled={loading}
                >
                  <RefreshCw size={14} className={loading ? 'spin' : ''} />
                  <span>Áp dụng</span>
                </button>
              </>
            )}

            <button
              type="button"
              className="admin-theme-btn"
              onClick={toggleTheme}
              title={theme === 'dark' ? 'Chuyển sang Giao diện Sáng' : 'Chuyển sang Giao diện Tối'}
              aria-label="Toggle Theme"
            >
              {theme === 'dark' ? (
                <Sun size={15} color="#FFD271" />
              ) : (
                <Moon size={15} />
              )}
            </button>
          </div>
        </div>

        {currentView === 'overview' ? (
          <>
            <KpiGrid data={analyticsData} loading={loading} />

            <DataInfoBar data={adminData} onDeleteFile={handleDeleteFile} />

            <div className="admin-chart-grid">
              <DailyQueryChart dailyQueries={analyticsData?.daily_queries} />

              <IntentChart intentDistribution={analyticsData?.intent_distribution} />

              <TopQueriesTable topQueries={analyticsData?.top_queries} />

              <RecentActivityList entries={recentEntries} loading={recentLoading} />
            </div>
          </>
        ) : currentView === 'digital-docs' ? (
          <DigitalLibraryView
            token={token}
            books={digitalBooks}
            loading={digitalLoading}
            onUploadBook={handleUploadDigitalBook}
            onSyncBooks={handleSyncDigitalBooks}
            onDeleteBook={handleDeleteDigitalBook}
            onFetchDetail={handleFetchDigitalDetail}
            onShowToast={showToast}
          />
        ) : (
          <BatchTestView token={token} onShowToast={showToast} />
        )}
      </main>

      <Toast message={toast.message} type={toast.type} visible={toast.visible} />
    </div>
  );
};
