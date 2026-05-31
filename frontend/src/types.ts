export type DocumentCategory =
  | "sop"
  | "manual"
  | "policy"
  | "report"
  | "maintenance"
  | "training"
  | "other";

export type LanguagePreference = "auto" | "english" | "hinglish";

export interface DocumentInfo {
  id: string;
  filename: string;
  title: string;
  category: DocumentCategory;
  department: string | null;
  tags: string[];
  page_count: number | null;
  chunk_count: number;
  file_size_bytes: number;
  uploaded_at: string;
  status: string;
}

export interface Citation {
  document_id: string;
  document_title: string;
  filename: string;
  page: number | null;
  chunk_index: number;
  excerpt: string;
  relevance_score: number;
}

export interface ChatResponse {
  answer: string;
  citations: Citation[];
  conversation_id: string;
  grounded: boolean;
  model_used: string;
  original_query: string;
  detected_language: string;
  response_language: string;
  search_query: string;
  answer_english?: string | null;
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  citations?: Citation[];
  grounded?: boolean;
  detected_language?: string;
  response_language?: string;
  streaming?: boolean;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  documents_indexed: number;
  chunks_indexed: number;
  llm_available: boolean;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  role: string;
  display_name: string;
}

export interface DocumentInsights {
  document_id: string;
  title: string;
  suggested_questions: string[];
  key_topics: string[];
  key_takeaways: string[];
}

export interface AnalyticsDashboard {
  total_text_queries: number;
  total_voice_queries: number;
  english_queries: number;
  hinglish_queries: number;
  total_queries: number;
  most_asked_questions: { question: string; count: number }[];
  most_accessed_documents: { document_id: string; count: number }[];
  recent_questions: { question: string; language: string; mode: string; at: string }[];
}

export interface ConversationSummary {
  id: string;
  title: string;
  updated_at: string | null;
  message_count: number;
}
