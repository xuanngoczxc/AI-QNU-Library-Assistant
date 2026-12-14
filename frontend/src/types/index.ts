export interface LocationRoom {
  room: string;
  accession_numbers: string[];
  count: number;
}

export interface BookSource {
  doc_id?: string;
  title: string;
  subtitle?: string;
  bilingual_title?: string;
  part_number?: string;
  part_name?: string;
  author?: string;
  author_100?: string;
  responsibility?: string;
  co_authors?: string[];
  role?: string;
  year?: string;
  publisher?: string;
  place?: string;
  edition?: string;
  major?: string;
  doc_type?: string;
  loai_tai_lieu?: string;
  format?: string;
  subject?: string;
  keywords?: string[];
  ddc?: string;
  ddc_cutter?: string;
  udc?: string;
  other_class?: string;
  isbn?: string;
  price?: string;
  language?: string;
  physical?: string;
  illustration?: string;
  size?: string;
  series?: string;
  notes?: string;
  abstract?: string;
  copyright?: string;
  location?: string;
  locations?: LocationRoom[];
  link?: string;
  source?: string;
  course?: string;
  description?: string;
  is_pdf?: boolean;
  is_digital_library?: boolean;
  page?: number;
  pdf_id?: string;
  file_name?: string;
  display_name?: string;
  score?: number;
  copies?: number;
  is_uploaded?: boolean;
}

export interface ActiveDocumentInfo {
  doc_id: string;
  original_filename: string;
  title?: string;
  format?: string;
  total_pages?: number;
  total_chunks?: number;
  size_bytes?: number;
  created_at?: number;
}

export interface DigitalBook {
  doc_id: string;
  filename: string;
  title: string;
  author: string;
  total_pages: number;
  total_chunks: number;
  size_bytes: number;
  format: string;
  concepts?: string[];
  indexed_at: number;
  status: string;
  toc?: Array<{ level: number; title: string; page: number }>;
  sample_chunks?: Array<{ page: number; chapter: string; section: string; content: string }>;
}

export interface DigitalLibraryResponse {
  status: string;
  total_books: number;
  total_pages: number;
  total_chunks: number;
  books: DigitalBook[];
}

export interface CrossRecommendResult {
  status: string;
  doc_id: string;
  concepts: string[];
  recommendations: {
    textbooks: BookSource[];
    theses: BookSource[];
    references: BookSource[];
  };
  total_recommendations: number;
}

export interface FollowUpSuggestion {
  label: string;
  query: string;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'bot';
  text: string;
  timestamp: string;
  isStreaming?: boolean;
  sources?: BookSource[];
  totalFound?: number;
  followUps?: FollowUpSuggestion[];
  isError?: boolean;
  attachedDocs?: { doc_id: string; filename: string }[];
}

export interface MajorItem {
  nganh: string;
  count: number;
}

export interface FacultyItem {
  khoa: string;
  total: number;
  nganh: MajorItem[];
}

export interface FacultiesResponse {
  faculties: FacultyItem[];
  total_faculties: number;
  total_majors?: number;
}

export interface BrowseDocumentResponse {
  results: BookSource[];
  total: number;
  page: number;
  limit: number;
  error?: string;
}

export interface AdminFileItem {
  name: string;
  size: number;
  mtime: string;
}

export interface AdminDashboardData {
  documents?: {
    total?: number;
  };
  updated?: {
    last_data_update?: string;
  };
  files?: AdminFileItem[];
}

export interface DailyQueryItem {
  date: string;
  queries: number;
  no_result?: number;
}

export interface IntentDistItem {
  intent: string;
  count: number;
  pct: number;
}

export interface TopQueryItem {
  query: string;
  count: number;
}

export interface AnalyticsResponse {
  total: number;
  unique_days?: number;
  daily_queries?: DailyQueryItem[];
  daily_no_result?: { date: string; count: number }[];
  intent_distribution?: IntentDistItem[];
  top_queries?: TopQueryItem[];
}

export interface RecentActivityEntry {
  query: string;
  result_count?: number;
  latency_ms?: number;
  ts: string;
  error?: boolean;
}

export interface RecentActivityResponse {
  entries: RecentActivityEntry[];
}

export interface BatchTestCase {
  stt: number;
  test_id: string;
  category: string;
  query: string;
  intent?: string;
  difficulty?: string;
  criteria?: string;
}

export interface BatchTestResult extends BatchTestCase {
  actual_answer?: string;
  total_found?: number;
  sources?: BookSource[];
  latency_ms: number;
  status: 'PASS' | 'PARTIAL' | 'FAIL';
  eval_reason?: string;
  tested_at?: string;
}

export interface BatchTestParseResponse {
  status: string;
  filename: string;
  total_cases: number;
  categories: string[];
  cases: BatchTestCase[];
}

export interface BatchTestExecuteResponse {
  status: string;
  result: BatchTestResult;
}


