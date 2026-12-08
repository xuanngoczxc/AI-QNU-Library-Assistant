import React, { useState, useRef, useEffect, useMemo } from 'react';
import type { BatchTestCase, BatchTestResult } from '../../types';
import {
  parseBatchTestFile,
  loadBatchTestPreset,
  executeSingleBatchTest,
  exportBatchTestExcel,
} from '../../services/api';
import {
  Play,
  Pause,
  Square,
  Upload,
  Download,
  RotateCcw,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Clock,
  Sparkles,
  ChevronDown,
  ChevronUp,
  Search,
  FileSpreadsheet,
  Layers,
  Filter,
  CheckSquare,
  HelpCircle,
  BookOpen
} from 'lucide-react';

interface BatchTestViewProps {
  token: string;
  onShowToast: (msg: string, type?: 'error' | 'success') => void;
}

export const BatchTestView: React.FC<BatchTestViewProps> = ({ token, onShowToast }) => {
  // Dữ liệu câu hỏi & kết quả
  const [testCases, setTestCases] = useState<BatchTestCase[]>([]);
  const [results, setResults] = useState<BatchTestResult[]>([]);
  const [filename, setFilename] = useState<string>('');
  const [categories, setCategories] = useState<string[]>([]);

  // Bộ lọc & cấu hình
  const [selectedCategory, setSelectedCategory] = useState<string>('all');
  const [limitCount, setLimitCount] = useState<number>(0); // 0 = tất cả
  const [delayMs, setDelayMs] = useState<number>(300);
  const [autoScroll, setAutoScroll] = useState<boolean>(true);
  const [statusFilter, setStatusFilter] = useState<'all' | 'PASS' | 'PARTIAL' | 'FAIL'>('all');
  const [searchKw, setSearchKw] = useState<string>('');
  const [expandedStt, setExpandedStt] = useState<number | null>(null);

  // Trạng thái vận hành
  const [runState, setRunState] = useState<'idle' | 'running' | 'paused' | 'stopped' | 'completed'>('idle');
  const [currentIdx, setCurrentIdx] = useState<number>(-1);
  const [uploading, setUploading] = useState<boolean>(false);
  const [exporting, setExporting] = useState<boolean>(false);
  const [isDragging, setIsDragging] = useState<boolean>(false);

  // Refs điều khiển vòng lặp bất đồng bộ
  const abortRef = useRef<boolean>(false);
  const pauseRef = useRef<boolean>(false);
  const fileInputRef = useRef<HTMLInputElement>(null);
  const tableBottomRef = useRef<HTMLDivElement>(null);
  const activeToken = token || localStorage.getItem('qnu_admin_token') || 'libadmin2026';

  // Lọc danh sách câu hỏi cần chạy theo phân hệ và số lượng giới hạn
  const targetCases = useMemo(() => {
    let list = testCases;
    if (selectedCategory !== 'all') {
      list = list.filter((c) => c.category === selectedCategory);
    }
    if (limitCount > 0) {
      list = list.slice(0, limitCount);
    }
    return list;
  }, [testCases, selectedCategory, limitCount]);

  // Kết quả sau khi lọc hiển thị trên bảng
  const filteredResults = useMemo(() => {
    return results.filter((r) => {
      if (statusFilter !== 'all' && r.status !== statusFilter) {
        return false;
      }
      if (searchKw.trim()) {
        const kw = searchKw.toLowerCase();
        const matchQuery = r.query.toLowerCase().includes(kw);
        const matchAnswer = (r.actual_answer || '').toLowerCase().includes(kw);
        const matchCategory = r.category.toLowerCase().includes(kw);
        const matchId = (r.test_id || '').toLowerCase().includes(kw);
        if (!matchQuery && !matchAnswer && !matchCategory && !matchId) return false;
      }
      return true;
    });
  }, [results, statusFilter, searchKw]);

  // Các chỉ số thống kê KPI
  const stats = useMemo(() => {
    const total = targetCases.length;
    const completed = results.length;
    const pass = results.filter((r) => r.status === 'PASS').length;
    const partial = results.filter((r) => r.status === 'PARTIAL').length;
    const fail = results.filter((r) => r.status === 'FAIL').length;
    const passPct = completed > 0 ? Math.round((pass / completed) * 100) : 0;
    const progressPct = total > 0 ? Math.round((completed / total) * 100) : 0;
    const avgLatency =
      completed > 0
        ? Math.round(results.reduce((acc, r) => acc + (r.latency_ms || 0), 0) / completed)
        : 0;

    return { total, completed, pass, partial, fail, passPct, progressPct, avgLatency };
  }, [targetCases.length, results]);

  // Tự động cuộn theo dòng kiểm thử mới nhất
  useEffect(() => {
    if (autoScroll && runState === 'running' && tableBottomRef.current) {
      tableBottomRef.current.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    }
  }, [results.length, autoScroll, runState]);

  // Nạp bộ câu hỏi có sẵn từ máy chủ
  const handleLoadPreset = async () => {
    setUploading(true);
    onShowToast('Đang nạp bộ 500 câu hỏi kiểm thử chuẩn QNU...', 'success');
    try {
      const res = await loadBatchTestPreset(activeToken);
      setTestCases(res.cases);
      setCategories(res.categories);
      setFilename(res.filename);
      setResults([]);
      setCurrentIdx(-1);
      setRunState('idle');
      onShowToast(`Đã nạp thành công ${res.total_cases} câu hỏi kiểm thử!`, 'success');
    } catch (err: any) {
      onShowToast(err.message || 'Lỗi khi nạp bộ câu hỏi!', 'error');
    } finally {
      setUploading(false);
    }
  };

  // Xử lý upload file Excel/JSON từ máy tính
  const handleFileProcess = async (file: File) => {
    const ext = file.name.split('.').pop()?.toLowerCase();
    if (!['xlsx', 'xls', 'json', 'txt', 'csv'].includes(ext || '')) {
      onShowToast('Chỉ chấp nhận file Excel (.xlsx), JSON (.json) hoặc file văn bản!', 'error');
      return;
    }

    setUploading(true);
    onShowToast(`Đang phân tích dữ liệu tệp: ${file.name}...`, 'success');
    try {
      const res = await parseBatchTestFile(activeToken, file);
      setTestCases(res.cases);
      setCategories(res.categories);
      setFilename(res.filename);
      setResults([]);
      setCurrentIdx(-1);
      setRunState('idle');
      onShowToast(`Nhận diện thành công ${res.total_cases} câu hỏi kiểm thử!`, 'success');
    } catch (err: any) {
      onShowToast(err.message || 'Lỗi khi đọc file kiểm thử!', 'error');
    } finally {
      setUploading(false);
    }
  };

  // Drag & drop handlers
  const handleDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => {
    setIsDragging(false);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      handleFileProcess(file);
    }
  };

  // Bắt đầu chạy kiểm thử hàng loạt
  const handleStart = async () => {
    if (targetCases.length === 0) {
      onShowToast('Vui lòng tải lên file hoặc nạp bộ câu hỏi trước!', 'error');
      return;
    }

    abortRef.current = false;
    pauseRef.current = false;
    setRunState('running');

    // Xác định điểm bắt đầu (nếu đã chạy dở thì tiếp tục từ vị trí kế tiếp)
    const startIdx = results.length < targetCases.length ? results.length : 0;
    if (startIdx === 0) {
      setResults([]);
    }

    const sessionId = `batch_ui_${Date.now()}`;

    for (let i = startIdx; i < targetCases.length; i++) {
      if (abortRef.current) {
        setRunState('stopped');
        break;
      }

      // Kiểm tra trạng thái tạm dừng
      while (pauseRef.current) {
        if (abortRef.current) break;
        await new Promise((r) => setTimeout(r, 200));
      }

      if (abortRef.current) {
        setRunState('stopped');
        break;
      }

      setCurrentIdx(i);
      const testCase = targetCases[i];

      try {
        const resp = await executeSingleBatchTest(activeToken, testCase, sessionId);
        setResults((prev) => [...prev, resp.result]);
      } catch (err: any) {
        // Trường hợp lỗi mạng ngoài dự kiến
        const failResult: BatchTestResult = {
          ...testCase,
          actual_answer: `Lỗi kết nối: ${err.message}`,
          total_found: 0,
          latency_ms: 0,
          status: 'FAIL',
          eval_reason: `Mất kết nối tới server: ${err.message}`,
          tested_at: new Date().toLocaleTimeString('vi-VN'),
        };
        setResults((prev) => [...prev, failResult]);
      }

      // Nghỉ một khoảng delay định trước để tránh nghẽn
      if (delayMs > 0 && i < targetCases.length - 1) {
        await new Promise((r) => setTimeout(r, delayMs));
      }
    }

    if (!abortRef.current) {
      setRunState('completed');
      setCurrentIdx(-1);
      onShowToast('Hoàn tất toàn bộ quy trình kiểm thử tự động!', 'success');
    }
  };

  // Tạm dừng
  const handlePause = () => {
    pauseRef.current = true;
    setRunState('paused');
    onShowToast('Đã tạm dừng quá trình kiểm thử', 'success');
  };

  // Tiếp tục
  const handleResume = () => {
    pauseRef.current = false;
    setRunState('running');
    onShowToast('Tiếp tục chạy kiểm thử...', 'success');
  };

  // Dừng hẳn
  const handleStop = () => {
    abortRef.current = true;
    pauseRef.current = false;
    setRunState('stopped');
    setCurrentIdx(-1);
    onShowToast('Đã dừng tiến trình kiểm thử', 'success');
  };

  // Đặt lại dữ liệu
  const handleReset = () => {
    if (runState === 'running') {
      abortRef.current = true;
    }
    setResults([]);
    setCurrentIdx(-1);
    setRunState('idle');
    setExpandedStt(null);
    onShowToast('Đã đặt lại kết quả kiểm thử', 'success');
  };

  // Xuất file Excel báo cáo
  const handleExportExcel = async () => {
    if (results.length === 0) {
      onShowToast('Chưa có kết quả kiểm thử nào để xuất!', 'error');
      return;
    }

    setExporting(true);
    onShowToast('Đang tạo báo cáo Excel chi tiết...', 'success');
    try {
      const blob = await exportBatchTestExcel(activeToken, results);
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `ket_qua_kiem_thu_chatbot_QNU_${new Date().toISOString().slice(0, 10)}.xlsx`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      window.URL.revokeObjectURL(url);
      onShowToast('Đã tải xuống file Excel thành công!', 'success');
    } catch (err: any) {
      onShowToast(err.message || 'Lỗi khi xuất file Excel!', 'error');
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="batch-test-container">
      {/* ── Top Header Card ── */}
      <div className="batch-test-header-card">
        <div className="batch-header-main">
          <div className="batch-header-icon-wrap">
            <CheckSquare size={26} color="var(--primary)" />
          </div>
          <div>
            <div className="batch-header-title">
              Kiểm thử Tự động Hàng loạt (Automated Batch Test Runner)
            </div>
            <div className="batch-header-subtitle">
              Tải lên file câu hỏi kiểm thử (.xlsx, .json), hệ thống sẽ tự động gửi câu hỏi đến Chatbot,
              đo độ trễ, đối chiếu Ground Truth và đánh giá tỷ lệ Pass/Fail theo thời gian thực.
            </div>
          </div>
        </div>

        <div className="batch-header-actions">
          <button
            type="button"
            className="batch-btn-preset"
            onClick={handleLoadPreset}
            disabled={uploading || runState === 'running'}
            title="Nạp ngay bộ 500 câu hỏi kiểm thử đã soạn sẵn cho Thư viện QNU"
          >
            <Sparkles size={16} />
            <span>⚡ Nạp 500 câu hỏi mẫu QNU</span>
          </button>

          <button
            type="button"
            className="batch-btn-upload-file"
            onClick={() => fileInputRef.current?.click()}
            disabled={uploading || runState === 'running'}
          >
            <Upload size={16} />
            <span>Tải file Excel / JSON</span>
          </button>
          <input
            type="file"
            ref={fileInputRef}
            style={{ display: 'none' }}
            accept=".xlsx,.xls,.json,.txt,.csv"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) {
                handleFileProcess(file);
                e.target.value = '';
              }
            }}
          />
        </div>
      </div>

      {/* ── File Dropzone & Status Bar ── */}
      {testCases.length === 0 ? (
        <div
          className={`batch-dropzone ${isDragging ? 'dragging' : ''}`}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onDrop={handleDrop}
          onClick={() => fileInputRef.current?.click()}
        >
          <div className="batch-dropzone-content">
            <FileSpreadsheet size={48} className="batch-dropzone-icon" />
            <div className="batch-dropzone-title">Kéo & thả file Excel (.xlsx) hoặc JSON tại đây</div>
            <div className="batch-dropzone-sub">
              Hệ thống tự động nhận diện các cột: <strong>STT, Câu hỏi kiểm thử, Phân hệ, Tiêu chí đạt</strong>
            </div>
            <div className="batch-dropzone-or">hoặc bấm vào nút <strong>⚡ Nạp 500 câu hỏi mẫu QNU</strong> ở góc phải phía trên</div>
          </div>
        </div>
      ) : (
        <div className="batch-file-info-bar">
          <div className="batch-file-info-left">
            <FileSpreadsheet size={18} color="var(--primary)" />
            <span className="batch-file-name">{filename || 'Tệp dữ liệu kiểm thử'}</span>
            <span className="batch-file-count-badge">{testCases.length} câu hỏi</span>
            <span className="batch-file-cat-badge">{categories.length} phân hệ</span>
          </div>

          <div className="batch-file-info-right">
            <button
              type="button"
              className="batch-change-file-btn"
              onClick={() => fileInputRef.current?.click()}
              disabled={runState === 'running'}
            >
              <Upload size={14} />
              <span>Đổi file khác</span>
            </button>
          </div>
        </div>
      )}

      {/* ── Controls & Configuration Bar ── */}
      {testCases.length > 0 && (
        <div className="batch-controls-card">
          <div className="batch-controls-left">
            {runState === 'idle' || runState === 'completed' || runState === 'stopped' ? (
              <button
                type="button"
                className="batch-btn-start"
                onClick={handleStart}
                disabled={uploading || targetCases.length === 0}
              >
                <Play size={16} fill="currentColor" />
                <span>
                  {results.length > 0 && results.length < targetCases.length
                    ? `Tiếp tục chạy (${results.length}/${targetCases.length})`
                    : 'Bắt đầu kiểm thử'}
                </span>
              </button>
            ) : runState === 'running' ? (
              <button type="button" className="batch-btn-pause" onClick={handlePause}>
                <Pause size={16} fill="currentColor" />
                <span>Tạm dừng</span>
              </button>
            ) : (
              <button type="button" className="batch-btn-resume" onClick={handleResume}>
                <Play size={16} fill="currentColor" />
                <span>Tiếp tục</span>
              </button>
            )}

            {(runState === 'running' || runState === 'paused') && (
              <button type="button" className="batch-btn-stop" onClick={handleStop}>
                <Square size={16} fill="currentColor" />
                <span>Dừng hẳn</span>
              </button>
            )}

            <button
              type="button"
              className="batch-btn-export"
              onClick={handleExportExcel}
              disabled={results.length === 0 || exporting}
              title="Xuất file Excel có đầy đủ câu trả lời thực tế, độ trễ và nhãn Pass/Fail"
            >
              <Download size={16} />
              <span>{exporting ? 'Đang xuất...' : 'Xuất file Excel kết quả'}</span>
            </button>

            <button
              type="button"
              className="batch-btn-reset"
              onClick={handleReset}
              disabled={runState === 'running' || results.length === 0}
              title="Xóa kết quả chạy hiện tại để chuẩn bị lần chạy mới"
            >
              <RotateCcw size={15} />
              <span>Đặt lại</span>
            </button>
          </div>

          <div className="batch-controls-right">
            {/* Lọc theo phân hệ */}
            <div className="batch-control-group">
              <label htmlFor="batch-category-select">
                <Filter size={13} />
                <span>Phân hệ:</span>
              </label>
              <select
                id="batch-category-select"
                value={selectedCategory}
                onChange={(e) => {
                  setSelectedCategory(e.target.value);
                  setResults([]);
                  setCurrentIdx(-1);
                }}
                disabled={runState === 'running'}
              >
                <option value="all">Tất cả ({testCases.length})</option>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {c} ({testCases.filter((tc) => tc.category === c).length})
                  </option>
                ))}
              </select>
            </div>

            {/* Giới hạn số lượng câu */}
            <div className="batch-control-group">
              <label htmlFor="batch-limit-select">
                <Layers size={13} />
                <span>Số câu:</span>
              </label>
              <select
                id="batch-limit-select"
                value={limitCount}
                onChange={(e) => {
                  setLimitCount(Number(e.target.value));
                  setResults([]);
                  setCurrentIdx(-1);
                }}
                disabled={runState === 'running'}
              >
                <option value={0}>Toàn bộ</option>
                <option value={10}>10 câu đầu</option>
                <option value={25}>25 câu</option>
                <option value={50}>50 câu</option>
                <option value={100}>100 câu</option>
              </select>
            </div>

            {/* Độ trễ giữa các câu */}
            <div className="batch-control-group">
              <label htmlFor="batch-delay-select">
                <Clock size={13} />
                <span>Nghỉ:</span>
              </label>
              <select
                id="batch-delay-select"
                value={delayMs}
                onChange={(e) => setDelayMs(Number(e.target.value))}
              >
                <option value={0}>0s (Nhanh nhất)</option>
                <option value={200}>0.2s</option>
                <option value={500}>0.5s</option>
                <option value={1000}>1.0s</option>
                <option value={2000}>2.0s</option>
              </select>
            </div>
          </div>
        </div>
      )}

      {/* ── KPI Grid ── */}
      {testCases.length > 0 && (
        <div className="batch-kpi-grid">
          <div className="batch-kpi-card">
            <div className="batch-kpi-label">Tổng ca kiểm thử</div>
            <div className="batch-kpi-val">{stats.total}</div>
            <div className="batch-kpi-sub">
              {stats.completed} đã chạy ({stats.progressPct}%)
            </div>
          </div>

          <div className="batch-kpi-card pass">
            <div className="batch-kpi-label">ĐẠT (PASS)</div>
            <div className="batch-kpi-val text-pass">{stats.pass}</div>
            <div className="batch-kpi-sub">
              {stats.completed > 0 ? `${stats.passPct}% tổng số ca` : '0%'}
            </div>
          </div>

          <div className="batch-kpi-card partial">
            <div className="batch-kpi-label">CHẤP NHẬN (PARTIAL)</div>
            <div className="batch-kpi-val text-partial">{stats.partial}</div>
            <div className="batch-kpi-sub">Cần rà soát thêm</div>
          </div>

          <div className="batch-kpi-card fail">
            <div className="batch-kpi-label">KHÔNG ĐẠT (FAIL)</div>
            <div className="batch-kpi-val text-fail">{stats.fail}</div>
            <div className="batch-kpi-sub">Cần hiệu chỉnh bot</div>
          </div>

          <div className="batch-kpi-card">
            <div className="batch-kpi-label">Độ trễ trung bình</div>
            <div className="batch-kpi-val">
              {stats.avgLatency} <span className="batch-kpi-unit">ms</span>
            </div>
            <div className="batch-kpi-sub">SLA mục tiêu &lt; 2.000ms</div>
          </div>
        </div>
      )}

      {/* ── Progress Bar ── */}
      {testCases.length > 0 && (
        <div className="batch-progress-wrapper">
          <div className="batch-progress-info">
            <div className="batch-progress-text">
              {runState === 'running' && currentIdx >= 0 ? (
                <span className="batch-live-indicator">
                  <span className="batch-pulsing-dot" />
                  Đang kiểm thử câu <strong>#{currentIdx + 1}</strong>: "
                  {targetCases[currentIdx]?.query}"...
                </span>
              ) : runState === 'paused' ? (
                <span className="batch-paused-indicator">
                  ⏸️ Đang tạm dừng tại câu #{currentIdx + 1} / {stats.total}
                </span>
              ) : runState === 'completed' ? (
                <span className="batch-completed-indicator">
                  🎉 Hoàn tất 100% kiểm thử: {stats.pass}/{stats.total} ĐẠT ({stats.passPct}%)
                </span>
              ) : (
                <span>Sẵn sàng kiểm thử {stats.total} câu hỏi</span>
              )}
            </div>
            <div className="batch-progress-percent">{stats.progressPct}%</div>
          </div>

          <div className="batch-progress-track">
            <div
              className={`batch-progress-bar ${runState === 'running' ? 'animated' : ''}`}
              style={{ width: `${stats.progressPct}%` }}
            />
          </div>
        </div>
      )}

      {/* ── Results Table Area ── */}
      {results.length > 0 && (
        <div className="batch-results-section">
          <div className="batch-table-toolbar">
            <div className="batch-filter-tabs">
              <button
                type="button"
                className={`batch-tab-btn ${statusFilter === 'all' ? 'active' : ''}`}
                onClick={() => setStatusFilter('all')}
              >
                Tất cả ({results.length})
              </button>
              <button
                type="button"
                className={`batch-tab-btn pass ${statusFilter === 'PASS' ? 'active' : ''}`}
                onClick={() => setStatusFilter('PASS')}
              >
                ĐẠT ({stats.pass})
              </button>
              <button
                type="button"
                className={`batch-tab-btn partial ${statusFilter === 'PARTIAL' ? 'active' : ''}`}
                onClick={() => setStatusFilter('PARTIAL')}
              >
                Chấp nhận ({stats.partial})
              </button>
              <button
                type="button"
                className={`batch-tab-btn fail ${statusFilter === 'FAIL' ? 'active' : ''}`}
                onClick={() => setStatusFilter('FAIL')}
              >
                Không đạt ({stats.fail})
              </button>
            </div>

            <div className="batch-table-search-wrap">
              <Search size={15} className="batch-search-icon" />
              <input
                type="text"
                placeholder="Tìm kiếm câu hỏi hoặc câu trả lời..."
                value={searchKw}
                onChange={(e) => setSearchKw(e.target.value)}
                className="batch-table-search-input"
              />
              {searchKw && (
                <button
                  type="button"
                  className="batch-search-clear"
                  onClick={() => setSearchKw('')}
                >
                  ✕
                </button>
              )}
            </div>

            <label className="batch-autoscroll-toggle">
              <input
                type="checkbox"
                checked={autoScroll}
                onChange={(e) => setAutoScroll(e.target.checked)}
              />
              <span>Tự cuộn theo tiến độ</span>
            </label>
          </div>

          {/* Bảng kết quả chi tiết */}
          <div className="batch-table-container">
            <table className="batch-table">
              <thead>
                <tr>
                  <th style={{ width: '65px', textAlign: 'center' }}>STT</th>
                  <th style={{ width: '130px' }}>Mã Ca Test</th>
                  <th style={{ width: '180px' }}>Phân Hệ</th>
                  <th>Câu Hỏi Kiểm Thử (Query)</th>
                  <th style={{ width: '120px', textAlign: 'center' }}>Đánh Giá</th>
                  <th style={{ width: '100px', textAlign: 'right' }}>Độ Trễ</th>
                  <th style={{ width: '90px', textAlign: 'center' }}>Nguồn</th>
                  <th style={{ width: '90px', textAlign: 'center' }}>Thao Tác</th>
                </tr>
              </thead>
              <tbody>
                {filteredResults.map((r, idx) => {
                  const isExpanded = expandedStt === r.stt;
                  return (
                    <React.Fragment key={r.test_id || idx}>
                      <tr
                        className={`batch-row ${r.status.toLowerCase()} ${isExpanded ? 'expanded' : ''}`}
                        onClick={() => setExpandedStt(isExpanded ? null : r.stt)}
                      >
                        <td style={{ textAlign: 'center', fontWeight: 600 }}>{r.stt}</td>
                        <td className="batch-cell-code">
                          <code>{r.test_id}</code>
                        </td>
                        <td className="batch-cell-cat">
                          <span className="batch-cat-pill">{r.category}</span>
                        </td>
                        <td className="batch-cell-query">
                          <div className="batch-query-text">{r.query}</div>
                          {r.eval_reason && (
                            <div className="batch-eval-hint">
                              <small>{r.eval_reason}</small>
                            </div>
                          )}
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span className={`batch-status-badge ${r.status.toLowerCase()}`}>
                            {r.status === 'PASS' && <CheckCircle2 size={13} />}
                            {r.status === 'PARTIAL' && <AlertTriangle size={13} />}
                            {r.status === 'FAIL' && <XCircle size={13} />}
                            <span>{r.status}</span>
                          </span>
                        </td>
                        <td style={{ textAlign: 'right', fontVariantNumeric: 'tabular-nums' }}>
                          <span
                            className={`batch-latency-badge ${
                              r.latency_ms < 1500
                                ? 'fast'
                                : r.latency_ms < 3000
                                ? 'medium'
                                : 'slow'
                            }`}
                          >
                            {Math.round(r.latency_ms)} ms
                          </span>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <span className="batch-source-count">
                            {r.total_found !== undefined ? r.total_found : r.sources?.length || 0}
                          </span>
                        </td>
                        <td style={{ textAlign: 'center' }}>
                          <button
                            type="button"
                            className="batch-btn-expand"
                            onClick={(e) => {
                              e.stopPropagation();
                              setExpandedStt(isExpanded ? null : r.stt);
                            }}
                            title="Xem câu trả lời thực tế và các nguồn trích xuất"
                          >
                            {isExpanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                            <span>{isExpanded ? 'Đóng' : 'Chi tiết'}</span>
                          </button>
                        </td>
                      </tr>

                      {/* Dòng mở rộng chi tiết câu trả lời */}
                      {isExpanded && (
                        <tr className="batch-detail-row">
                          <td colSpan={8}>
                            <div className="batch-detail-panel">
                              <div className="batch-detail-grid">
                                <div className="batch-detail-col">
                                  <div className="batch-detail-section-title">
                                    <HelpCircle size={14} />
                                    <span>Mục tiêu & Tiêu chí Ground Truth</span>
                                  </div>
                                  <div className="batch-detail-criteria">
                                    {r.criteria || 'Không có tiêu chí cụ thể'}
                                  </div>

                                  <div className="batch-detail-section-title" style={{ marginTop: '12px' }}>
                                    <CheckCircle2 size={14} />
                                    <span>Lý do chấm điểm tự động</span>
                                  </div>
                                  <div className="batch-detail-reason">{r.eval_reason}</div>

                                  {r.sources && r.sources.length > 0 && (
                                    <>
                                      <div
                                        className="batch-detail-section-title"
                                        style={{ marginTop: '12px' }}
                                      >
                                        <BookOpen size={14} />
                                        <span>Nguồn tài liệu trích xuất ({r.sources.length})</span>
                                      </div>
                                      <div className="batch-sources-mini-list">
                                        {r.sources.slice(0, 5).map((s, sIdx) => (
                                          <div key={sIdx} className="batch-source-mini-item">
                                            <strong>{s.title}</strong>
                                            {s.author && <span> · {s.author}</span>}
                                            {s.year && <span> ({s.year})</span>}
                                            {s.location && (
                                              <span className="batch-loc-tag"> · {s.location}</span>
                                            )}
                                          </div>
                                        ))}
                                      </div>
                                    </>
                                  )}
                                </div>

                                <div className="batch-detail-col">
                                  <div className="batch-detail-section-title">
                                    <Sparkles size={14} />
                                    <span>Câu trả lời thực tế từ Chatbot</span>
                                  </div>
                                  <div className="batch-actual-answer-box">
                                    {r.actual_answer || 'Không có phản hồi từ máy chủ'}
                                  </div>
                                </div>
                              </div>
                            </div>
                          </td>
                        </tr>
                      )}
                    </React.Fragment>
                  );
                })}
              </tbody>
            </table>
            <div ref={tableBottomRef} />
          </div>
        </div>
      )}
    </div>
  );
};
