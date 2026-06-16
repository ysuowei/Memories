// 后端接口类型定义（与 Pydantic schemas 对应）

// 认证相关
export interface LoginRequest {
  username: string;
  password: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  user_id: string;
  username: string;
  is_admin: boolean;
}

// 会话相关
export interface Session {
  session_id: string;
  user_id: string;
  title?: string | null;
  created_at: string;
  updated_at: string;
  metadata?: Record<string, any>;
}

export interface CreateSessionRequest {
  metadata?: Record<string, any>;
}

// 对话相关（对齐后端 chat/schemas.py）
export interface ChatRequest {
  session_id?: string;  // 后端 UUID | None，前端传 string 或不传
  message: string;      // 对齐后端必填字段（原 user_query）
  stream?: boolean;
  model?: string;       // 旧兼容：纯 model_name 字符串
  model_config_id?: string;  // 优先：精确路由到指定配置
}

export interface ChatResponse {
  session_id: string;
  turn_id: number;
  reply: string;                    // 对齐后端字段名（原 ai_response）
  memory_id: string;
  retrieved_memory_ids: string[];   // 后端只返回 UUID 数组（原 retrieved_memories）
}

// SSE 流式消息类型（对齐后端 chat/router.py SSE 帧格式）
export interface SSEDeltaMessage {
  event: 'delta';
  data: {
    text: string;
  };
}

export interface SSEMetaMessage {
  event: 'meta';
  data: {
    session_id: string;
    memory_id: string;
    turn_id: number;
    retrieved_memory_ids: string[];
  };
}

export interface SSEDoneMessage {
  event: 'done';
  data: Record<string, never>;  // 空对象
}

export interface SSEErrorMessage {
  event: 'error';
  data: {
    message: string;
  };
}

export type SSEMessage = SSEDeltaMessage | SSEMetaMessage | SSEDoneMessage | SSEErrorMessage;

// 记忆相关
export interface Memory {
  memory_id: string;
  user_id: string;
  session_id: string;
  turn_id: number;
  user_query: string;
  ai_response: string;
  summary?: string;
  entities: string[];
  topics: string[];
  importance_score: number;
  created_at: string;
  is_archived?: boolean;
  is_pinned?: boolean;
}

export interface MemoryListResponse {
  total: number;
  items: Memory[];
}

export interface MemoryFilters {
  session_id?: string;
  start_date?: string;
  end_date?: string;
  min_importance?: number;
  keyword?: string;
  is_archived?: boolean;
  limit?: number;
  offset?: number;
}

export interface SemanticSearchRequest {
  query: string;
  top_k?: number;
  session_id?: string;
}

export interface SemanticSearchItem {
  memory: Memory;
  relevance_score: number;
}

export interface SemanticSearchResponse {
  items: SemanticSearchItem[];
}

export interface BatchOperationRequest {
  memory_ids: string[];
}

export interface BatchOperationResponse {
  success_count: number;
  failed_ids: string[];
}

export interface MemoryMergeRequest {
  memory_ids: string[];
  archive_originals?: boolean;
}

export interface MemoryMergeResponse {
  merged_memory: Memory;
  archived_ids: string[];
}

export interface CleanupConfig {
  auto_archive_enabled: boolean;
  importance_threshold: number;
  age_days: number;
}

export interface GraphNode {
  id: string;
  type: 'entity' | 'topic';
  label: string;
  weight: number;
  entity_type?: string;   // person/place/org/product/term/topic/unknown
  aliases?: string[];
}

export interface GraphEdge {
  source: string;
  target: string;
  weight: number;
}

export interface KnowledgeGraphResponse {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

// 规范实体（消歧归一）
export interface EntityItem {
  id: string;
  canonical_name: string;
  entity_type: string;
  aliases: string[];
  mention_count: number;
}

export interface EntityListResponse {
  total: number;
  items: EntityItem[];
}

export interface NormalizeResponse {
  scanned: number;
  canonical_count: number;
  suggestions: number;
}

export interface MergeSuggestionItem {
  id: string;
  left: EntityItem;
  right: EntityItem;
  reason: string;
  score: number;
}

export interface MergeSuggestionListResponse {
  items: MergeSuggestionItem[];
}

export interface EntityMergeRequest {
  keep_id: string;
  merge_ids: string[];
}

// Markdown 导入
export interface MarkdownImportRequest {
  content: string;
  source_name: string;
  auto_split?: boolean;
}

export interface MarkdownImportResponse {
  imported_count: number;
  memories: Memory[];
}

// 导出（与后端 app/modules/export/schemas.py 对应）
export type ExportFormat = 'markdown' | 'json' | 'custom';

export interface ExportFiltersPayload {
  session_id?: string;
  start_date?: string;
  end_date?: string;
  min_importance?: number;
  keyword?: string;
  is_archived?: boolean;
}

export interface ExportQueryPayload {
  text: string;
  top_k?: number;
}

export interface ExportSource {
  ids?: string[];
  filters?: ExportFiltersPayload;
  query?: ExportQueryPayload;
}

// Markdown 文本格式的精简/排版选项（与后端 MarkdownOptions 对应）
export interface MarkdownOptions {
  include_doc_header?: boolean;
  use_yaml_frontmatter?: boolean;
  show_created_at?: boolean;
  show_importance?: boolean;
  show_entities?: boolean;
  show_topics?: boolean;
  show_summary?: boolean;
  quote_qa?: boolean;
  heading_level?: number;
}

// 自定义文本格式（占位符模板，与后端 CustomTemplate 对应）
export interface CustomTemplate {
  item: string;
  header?: string;
  footer?: string;
  separator?: string;
  list_separator?: string;
  date_format?: string;
  file_extension?: string;
}

export interface ExportRequest {
  source: ExportSource;
  format?: ExportFormat;
  include_graph?: boolean;
  max_records?: number;
  markdown_options?: MarkdownOptions;
  custom_template?: CustomTemplate;
}

// 消息类型（UI 用）
export interface Message {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  timestamp: string;
  isStreaming?: boolean;
}

// ── 模型配置（与后端 app/modules/model_config/schemas.py 对应） ──
export type ProviderType = 'llm' | 'embedding' | 'reranker';
export type ApiType = 'openai' | 'anthropic';

export interface ModelConfig {
  id: string;
  provider_type: ProviderType;
  api_type: ApiType;
  name: string;
  base_url: string;
  api_key_masked: string;
  model_name: string;
  is_active: boolean;
  enabled: boolean;
  remark?: string | null;
  created_at: string;
  updated_at: string;
}

export interface ModelConfigListResponse {
  items: ModelConfig[];
  counts: Record<string, number>;
}

export interface ModelConfigCreate {
  provider_type: ProviderType;
  api_type?: ApiType;
  name: string;
  base_url: string;
  api_key: string;
  model_name: string;
  is_active?: boolean;
  enabled?: boolean;
  remark?: string;
}

export interface ModelConfigUpdate {
  name?: string;
  api_type?: ApiType;
  base_url?: string;
  api_key?: string;
  model_name?: string;
  enabled?: boolean;
  remark?: string;
}

export interface TestConnectionRequest {
  config_id?: string;
  provider_type?: ProviderType;
  api_type?: ApiType;
  base_url?: string;
  api_key?: string;
  model_name?: string;
}

export interface TestConnectionResponse {
  ok: boolean;
  latency_ms?: number;
  message?: string;
}
