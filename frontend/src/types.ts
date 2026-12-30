/** Mirrors backend/models.py 1:1. */

export type ObservableKind = "entry" | "invalidation" | "confirmation";
export type RuleType = "price_rule" | "qualitative";
export type PriceOperator = "lt" | "gt" | "pct_below_high";
export type ObservableStatus = "holding" | "weakening" | "broken" | "triggered";
export type Direction = "long" | "short";
export type SourceType = "podcast" | "letter" | "post" | "research";
export type SourceStance = "supports" | "refines" | "challenges";
export type ThesisStatus =
  | "candidate"
  | "watching"
  | "active"
  | "validated"
  | "invalidated"
  | "closed";
export type ThesisStance = "bull" | "bear" | "relative_value";
export type ChangelogActor = "cio" | "analyst" | "red_team" | "risk_pm" | "watchtower" | "research" | "chat";
export type ThesisVisibility = "private" | "public";
export type ChatRole = "user" | "assistant";
export type MergeRelationship = "reinforces" | "refines" | "challenges" | "new";
export type TriageStatus = "pending" | "approved" | "discarded";
export type MarketSource = "yfinance" | "offline_fallback";
export type CloseStatus = "validated" | "invalidated" | "closed";
export type QualitativeStatus = "holding" | "weakening" | "broken";
export type ExecutionMode = "live" | "demo";
export type LLMProvider = "openrouter" | "openai" | "anthropic" | "gemini" | "ollama";
export type SearchProvider = "duckduckgo" | "tavily" | "brave";
export type ExpressionStructure = "directional" | "long_short_pair" | "basket";
export type LegType = "primary" | "hedge";
export type AssetCategory = "stock" | "metals" | "bonds" | "misc";
export type PortfolioRowStatus = "intact" | "weakening" | "broken";
export type PriceSource = "yfinance" | "offline_fallback" | "cache";
export type RoutineInterval = "15m" | "1h" | "6h" | "daily";
export type RoutineKind = "price_watchtower" | "full_watchtower";
export type RoutineRunStatus = "ok" | "error";
export type Conviction = "low" | "medium" | "high";
export type SizingMode = "inverse_vol" | "scale_current";

export interface Observable {
  id: string;
  kind: ObservableKind;
  description: string;
  rule_type: RuleType;
  ticker: string | null;
  operator: PriceOperator | null;
  threshold: number | null;
  days: number;
  status: ObservableStatus;
  evidence: string;
  last_checked: string | null;
  data_source: string;
}

export interface Position {
  ticker: string;
  direction: Direction;
  size_pct: number;
  role: string;
  entry_price: number | null;
  invalidation_price: number | null;
  leg_type: LegType;
  rationale: string;
  category: AssetCategory;
}

export interface KeyFact {
  claim: string;
  source_title: string;
  url: string;
}

export interface Catalyst {
  date_or_window: string;
  event: string;
  expected_impact: string;
}

export interface ExpressionStrategy {
  structure: ExpressionStructure;
  rationale: string;
  hedge_rationale: string;
}

export interface ThesisChartSpec {
  title: string;
  formula: string;
  rebase: boolean | null;
  note: string;
}

export interface SourceRef {
  id: string;
  title: string;
  author: string;
  source_type: SourceType;
  date: string;
  stance: SourceStance;
  summary: string;
  url: string;
}

export interface Thesis {
  slug: string;
  title: string;
  market: string;
  theme_tags: string[];
  status: ThesisStatus;
  stance: ThesisStance;
  timeframe: string;
  core_thesis: string;
  contrarian_view: string;
  red_team_summary: string | null;
  risk_pm_notes: string | null;
  positions: Position[];
  observables: Observable[];
  sources: SourceRef[];
  created_at: string;
  updated_at: string;
  close_note: string | null;
  ic_case_built: boolean;
  key_facts: KeyFact[];
  expression_strategy: ExpressionStrategy | null;
  thesis_chart: ThesisChartSpec | null;
  catalysts: Catalyst[];
  conviction: Conviction;
  visibility: ThesisVisibility;
  forked_from: string | null;
  locked: boolean;
}

export interface ChangelogEntry {
  ts: string;
  actor: ChangelogActor;
  action: string;
  summary: string;
}

export interface SuggestedObservable {
  kind: "entry" | "invalidation";
  description: string;
}

export interface ClaimTicker {
  ticker: string;
  direction: Direction;
}

export interface InboxClaim {
  id: string;
  source_title: string;
  author: string;
  source_type: SourceType;
  date: string;
  url: string;
  market: string;
  title: string;
  core_thesis: string;
  contrarian_view: string;
  tickers: ClaimTicker[];
  timeframe: string;
  suggested_observables: SuggestedObservable[];
  theme_tags: string[];
  relationship: MergeRelationship;
  target_thesis_slug: string | null;
  merge_rationale: string;
  proposed_diff_summary: string;
  triage_status: TriageStatus;
}

export interface AggregatedClaim extends InboxClaim {
  source_claim_ids: string[];
}

export interface AggregationOverview {
  summary: string;
  clusters: string[];
  source_count: number;
  generated_at: string;
}

export interface AggregationBook {
  overview: AggregationOverview | null;
  claims: AggregatedClaim[];
  execution: ExecutionMeta | null;
}

export interface AggregationEnvelope {
  overview: AggregationOverview;
  claims: AggregatedClaim[];
}

export interface PortfolioAllocation {
  thesis_slug: string;
  size_pct: number;
}

export interface Portfolio {
  cash_pct: number;
  allocations: PortfolioAllocation[];
  nav: number;
  updated_at: string;
}

export interface PortfolioUpdate {
  nav: number;
}

export interface PriceBar {
  date: string;
  close: number;
}

export interface MarketHistory {
  ticker: string;
  bars: PriceBar[];
  last_close: number | null;
  as_of: string | null;
  source: MarketSource;
  error: string | null;
}

export interface SourceMeta {
  title: string;
  author: string;
  source_type: SourceType;
  date: string;
  url: string;
}

export interface IngestRequest {
  text: string;
  meta: SourceMeta;
}

export interface ClaimsEnvelope {
  claims: InboxClaim[];
}

export interface QualitativeCheck {
  status: QualitativeStatus;
  evidence: string;
}

export interface ExecutionMeta {
  model: string;
  latency_ms: number;
  mode: ExecutionMode;
}

export interface RedTeamReport {
  thesis_slug: string;
  crowding_risks: string;
  positioning_risks: string;
  bear_case: string;
  priced_in: string;
  red_team_summary: string;
  contrarian_view: string;
  proposed_observables: Observable[];
  execution: ExecutionMeta | null;
}

export interface RiskPMReport {
  thesis_slug: string;
  overlap_flags: string[];
  cash_pct: number;
  recommended_size_pct_low: number;
  recommended_size_pct_high: number;
  trim_guidance: string;
  risk_pm_notes: string;
  execution: ExecutionMeta | null;
}

export interface WatchtowerReport {
  thesis_slug: string;
  observables: Observable[];
  alert: boolean;
  alert_summary: string;
  execution: ExecutionMeta | null;
}

export interface CioAlert {
  thesis_slug: string;
  thesis_title: string;
  observable_id: string;
  description: string;
  evidence: string;
  status: ObservableStatus;
}

export interface SizeRequest {
  positions: Position[];
}

export interface ThesisPatch {
  title: string | null;
  core_thesis: string | null;
  contrarian_view: string | null;
  theme_tags: string[] | null;
  observables: Observable[] | null;
  positions: Position[] | null;
  conviction: Conviction | null;
  visibility: ThesisVisibility | null;
  status: "candidate" | "watching" | "active" | null;
}

export interface ThesisDraftRequest {
  title: string;
  market: string;
  core_thesis: string;
  contrarian_view: string;
  tickers: string[];
  timeframe: string;
  theme_tags: string[];
  stance: ThesisStance;
}

export interface CloseRequest {
  close_note: string;
  status: CloseStatus;
}

export interface ResearchRequest {
  query: string;
}

export interface ResearchMemo {
  title: string;
  market: string;
  core_thesis: string;
  contrarian_view: string;
  tickers: string[];
  timeframe: string;
  theme_tags: string[];
  suggested_observables: string[];
  execution: ExecutionMeta | null;
}

export interface IngestResult {
  claims: InboxClaim[];
  execution: ExecutionMeta;
}

export interface AggregationResult {
  book: AggregationBook;
  execution: ExecutionMeta;
}

export interface MergeAppendRequest {
  target_thesis_slug: string;
  tickers: ClaimTicker[];
  observables: SuggestedObservable[];
  append_source: boolean;
  append_core_thesis: boolean;
  append_contrarian_view: boolean;
}

export interface McpServerConfig {
  name: string;
  url_or_command: string;
  enabled: boolean;
}

export interface SearchResult {
  title: string;
  url: string;
  snippet: string;
}

export interface TickerSnapshot {
  ticker: string;
  price: number | null;
  return_6m_pct: number | null;
  high_52w: number | null;
  low_52w: number | null;
  market_cap: number | null;
  forward_pe: number | null;
  debt_to_equity: number | null;
  next_earnings_date: string | null;
}

export interface TickerFinancials {
  ticker: string;
  market_cap: number | null;
  total_debt: number | null;
  total_cash: number | null;
  net_debt: number | null;
  ebitda: number | null;
  debt_to_equity: number | null;
  net_debt_to_ebitda: number | null;
  revenue_growth_pct: number | null;
  operating_margin_pct: number | null;
  free_cash_flow: number | null;
  error: string | null;
}

export interface PairStats {
  ticker: string;
  benchmark: string;
  correlation_6m: number | null;
  beta_6m: number | null;
  rel_return_6m_pct: number | null;
}

export interface DriverFormulaResult {
  formula: string;
  kind: string;
  tokens: string[];
  last: number | null;
  return_6m_pct: number | null;
  last_values: Record<string, number>;
  error: string | null;
}

export interface IcExpressionDraft {
  core_thesis: string;
  key_facts: KeyFact[];
  expression_strategy: ExpressionStrategy;
  positions: Position[];
  catalysts: Catalyst[];
  stance: ThesisStance;
  thesis_chart: ThesisChartSpec | null;
}

export interface IcRiskDraft {
  contrarian_view: string;
  observables: Observable[];
}

export interface ChartPoint {
  date: string;
  value: number;
}

export interface ChartSeries {
  ticker: string;
  label: string;
  points: ChartPoint[];
  last: number | null;
}

export interface MacroContextChart {
  kind: "macro" | "relative_strength" | "thesis";
  title: string;
  series: ChartSeries[];
  threshold: number | null;
  threshold_label: string;
  note: string;
}

export interface RangeGauge {
  ticker: string;
  low_52w: number | null;
  high_52w: number | null;
  price: number | null;
}

export interface ThesisCharts {
  legs: ChartSeries[];
  context: MacroContextChart | null;
  ranges: RangeGauge[];
}

export interface AppSettings {
  provider: LLMProvider;
  api_key: string;
  model: string;
  base_url: string;
  search_provider: SearchProvider;
  search_api_key: string;
  mcp_servers: McpServerConfig[];
}

export interface SettingsPublic {
  provider: LLMProvider;
  api_key_masked: string;
  api_key_set: boolean;
  model: string;
  base_url: string;
  mode: ExecutionMode;
  live_label: string;
  search_provider: SearchProvider;
  search_api_key_masked: string;
  search_api_key_set: boolean;
  mcp_servers: McpServerConfig[];
}

export interface SettingsUpdate {
  provider: LLMProvider;
  api_key: string | null;
  model: string;
  base_url: string;
  search_provider: SearchProvider | null;
  search_api_key: string | null;
  mcp_servers: McpServerConfig[] | null;
}

export interface SettingsTestResult {
  ok: boolean;
  latency_ms: number;
  model: string;
  error: string | null;
}

export interface PortfolioTickerRow {
  ticker: string;
  thesis_slug: string;
  thesis_title: string;
  side: Direction;
  size_pct: number;
  entry_price: number | null;
  live_price: number | null;
  pnl_pct: number | null;
  invalidation_price: number | null;
  distance_pct: number | null;
  status: PortfolioRowStatus;
  price_source: PriceSource;
  as_of: string | null;
}

export interface TagExposure {
  tag: string;
  allocation_pct: number;
  long_pct: number;
  short_pct: number;
  delta_pct: number;
}

export interface CategoryExposure {
  category: AssetCategory;
  allocation_pct: number;
  long_pct: number;
  short_pct: number;
  delta_pct: number;
}

export interface PortfolioLive {
  cash_pct: number;
  allocated_pct: number;
  active_theses: number;
  overlap_warnings: string[];
  tag_exposures: TagExposure[];
  category_exposures: CategoryExposure[];
  rows: PortfolioTickerRow[];
  refreshed_at: string;
}

export interface Routine {
  id: string;
  name: string;
  kind: RoutineKind;
  enabled: boolean;
  interval: RoutineInterval;
  last_run_at: string | null;
  last_status: RoutineRunStatus | null;
}

export interface RoutineUpdate {
  enabled: boolean | null;
  interval: RoutineInterval | null;
}

export interface ObservableChange {
  thesis_slug: string;
  observable_id: string;
  description: string;
  previous_status: string;
  new_status: string;
}

export interface RoutineRun {
  id: string;
  routine_id: string;
  routine_name: string;
  started_at: string;
  finished_at: string;
  status: RoutineRunStatus;
  theses_checked: string[];
  changes: ObservableChange[];
  error: string | null;
  summary: string;
}

export interface RoutinesFile {
  routines: Routine[];
  history: RoutineRun[];
}

export interface RiskPositionRow {
  ticker: string;
  thesis_slug: string;
  thesis_title: string;
  conviction: Conviction;
  side: Direction;
  current_size_pct: number;
  signed_weight: number;
  ann_vol_pct: number;
  risk_share_pct: number;
  recommended_size_pct: number;
  delta_pct: number;
  live_price: number | null;
  pnl_pct: number | null;
  status: PortfolioRowStatus;
  recommended_risk_share_pct: number;
}

export interface ThesisRiskRow {
  thesis_slug: string;
  thesis_title: string;
  conviction: Conviction;
  capital_weight_pct: number;
  risk_share_pct: number;
  thesis_vol_pct: number;
  status: PortfolioRowStatus;
  last_checked: string | null;
  observables_total: number;
  observables_broken: number;
  pnl_pct: number | null;
  recommended_capital_weight_pct: number;
  recommended_risk_share_pct: number;
}

export interface CorrelationMatrix {
  tickers: string[];
  values: number[][];
}

export interface HighCorrPair {
  ticker_a: string;
  ticker_b: string;
  correlation: number;
}

export interface ThesisCorrelationMatrix {
  slugs: string[];
  titles: string[];
  values: number[][];
}

export interface ThesisCorrPair {
  slug_a: string;
  slug_b: string;
  title_a: string;
  title_b: string;
  correlation: number;
}

export interface StressTestResult {
  name: string;
  shock: string;
  benchmark: string;
  beta: number | null;
  estimated_pnl_pct: number | null;
}

export interface ApplySizingRequest {
  target_vol_pct: number;
  mode: SizingMode;
  max_gross_pct: number;
  max_single_pos_pct: number;
}

export interface PortfolioRiskReport {
  portfolio_vol_pct: number;
  target_vol_pct: number;
  achievable_vol_pct: number;
  capped: boolean;
  gross_exposure_pct: number;
  net_exposure_pct: number;
  cash_pct: number;
  projected_vol_pct: number;
  new_cash_pct: number;
  mode: SizingMode;
  max_gross_pct: number;
  max_single_pos_pct: number;
  positions: RiskPositionRow[];
  theses: ThesisRiskRow[];
  correlation_matrix: CorrelationMatrix;
  high_corr_pairs: HighCorrPair[];
  thesis_correlation_matrix: ThesisCorrelationMatrix;
  thesis_corr_pairs: ThesisCorrPair[];
  stress_tests: StressTestResult[];
  warnings: string[];
}

export interface PublicThesisDossier {
  thesis: Thesis;
  charts: ThesisCharts;
  changelog: ChangelogEntry[];
  thesis_vol_pct: number | null;
  last_checked: string | null;
}

export interface ChatMessage {
  role: ChatRole;
  content: string;
}

export interface ChatRequest {
  message: string;
  history: ChatMessage[];
}

export interface ChatToolCall {
  tool: string;
  query_or_args: string;
  summary: string;
}

export interface ChatResponse {
  reply: string;
  tool_calls: ChatToolCall[];
  mode: ExecutionMode;
  model: string;
}

export interface ChatInsightRequest {
  summary: string;
}

export type CopilotContextType = "global" | "thesis" | "portfolio";
export type CopilotProposalKind = "create_thesis" | "update_thesis" | "save_research_note";

export interface CopilotChatRequest {
  message: string;
  history: ChatMessage[];
  context_type: CopilotContextType;
  context_id: string | null;
}

export interface CopilotToolTrace {
  step: number;
  tool: string;
  args_summary: string;
  result_summary: string;
}

export interface CopilotCreateThesisDraft {
  title: string;
  market: string;
  category: string;
  core_thesis: string;
  contrarian_view: string;
  stance: ThesisStance;
  timeframe: string;
  theme_tags: string[];
  positions: Position[];
  thesis_chart: ThesisChartSpec | null;
  observables: Observable[];
  expression_strategy: ExpressionStrategy | null;
}

export interface CopilotUpdateThesisDraft {
  slug: string;
  title: string | null;
  core_thesis: string | null;
  contrarian_view: string | null;
  positions: Position[] | null;
  add_positions: Position[];
  thesis_chart: ThesisChartSpec | null;
  add_observables: Observable[];
  observables: Observable[] | null;
  theme_tags: string[] | null;
}

export interface CopilotResearchNoteDraft {
  slug: string;
  title: string;
  summary: string;
  tickers: string[];
  url: string;
}

export interface CopilotProposal {
  id: string;
  kind: CopilotProposalKind;
  title: string;
  summary: string;
  create_thesis: CopilotCreateThesisDraft | null;
  update_thesis: CopilotUpdateThesisDraft | null;
  save_research_note: CopilotResearchNoteDraft | null;
}

export interface CopilotChatResponse {
  reply: string;
  tool_trace: CopilotToolTrace[];
  proposals: CopilotProposal[];
  mode: ExecutionMode;
  model: string;
}

export interface CopilotApplyRequest {
  proposal: CopilotProposal;
}

export interface CopilotApplyResponse {
  thesis: Thesis;
  proposal_id: string;
  kind: CopilotProposalKind;
}

export interface Profile {
  user_id: string;
  handle: string;
  display_name: string;
  portfolio_public: boolean;
  free_runs_used: number;
  free_runs_limit: number;
  settings: Record<string, unknown>;
  created_at: string;
}

export interface ProfileUpdate {
  handle: string | null;
  display_name: string | null;
  portfolio_public: boolean | null;
}

export interface MeResponse {
  hosted_mode: boolean;
  user: Profile | null;
  email: string;
  free_runs_used: number;
  free_runs_limit: number;
}

export interface PublicPortfolioPage {
  handle: string;
  display_name: string;
  portfolio: Portfolio;
  theses: Thesis[];
  risk: PortfolioRiskReport | null;
  changelog: ChangelogEntry[];
}

export interface PublicThesisCard {
  slug: string;
  title: string;
  market: string;
  stance: ThesisStance;
  status: ThesisStatus;
  theme_tags: string[];
  core_thesis: string;
  updated_at: string;
  handle: string;
  display_name: string;
}

export interface Workspace {
  slug: string;
  title: string;
  created_at: string;
  updated_at: string;
  is_default: boolean;
}

export interface WorkspaceCreate {
  title: string;
}

export interface WorkspaceDetail {
  workspace: Workspace;
  messages: ChatMessage[];
}

export interface WorkspaceChatRequest {
  message: string;
}

export interface WorkspaceChatResponse {
  messages: ChatMessage[];
  reply: string;
  mode: ExecutionMode;
  model: string;
}

export interface ThesisDeleteResponse {
  slug: string;
  deleted: boolean;
}

export interface AgentTool {
  name: string;
  description: string;
  source: "builtin" | "python" | "mcp";
}

export interface AgentCard {
  id: string;
  name: string;
  role: string;
  prompt: string;
  tools: AgentTool[];
}
