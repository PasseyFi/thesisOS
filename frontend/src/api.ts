import { getAccessToken } from "./auth";
import { promptQuotaSettings } from "./session";
import type {
  ChangelogEntry,
  CioAlert,
  CloseRequest,
  AggregatedClaim,
  AggregationBook,
  AggregationResult,
  InboxClaim,
  IngestRequest,
  IngestResult,
  MarketHistory,
  MergeAppendRequest,
  ApplySizingRequest,
  Portfolio,
  PortfolioLive,
  PortfolioUpdate,
  PortfolioRiskReport,
  RedTeamReport,
  ResearchMemo,
  ResearchRequest,
  RiskPMReport,
  Routine,
  RoutineRun,
  RoutineUpdate,
  SettingsPublic,
  SettingsTestResult,
  SettingsUpdate,
  SizeRequest,
  Thesis,
  ThesisCharts,
  ThesisDeleteResponse,
  ThesisDraftRequest,
  ThesisPatch,
  WatchtowerReport,
  PublicThesisDossier,
  PublicThesisCard,
  ChatRequest,
  ChatResponse,
  AgentCard,
  ChatInsightRequest,
  CopilotApplyRequest,
  CopilotApplyResponse,
  CopilotChatRequest,
  CopilotChatResponse,
  MeResponse,
  Profile,
  ProfileUpdate,
  PublicPortfolioPage,
  Workspace,
  WorkspaceChatRequest,
  WorkspaceChatResponse,
  WorkspaceCreate,
  WorkspaceDetail,
} from "./types";

const API_BASE =
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_API_BASE ||
  (import.meta.env.DEV ? "http://localhost:8000" : "");

export class ApiError extends Error {
  status: number;
  code: string;

  constructor(message: string, status: number, code = "") {
    super(message);
    this.status = status;
    this.code = code;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const token = await getAccessToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...((init?.headers as Record<string, string> | undefined) ?? {}),
  };
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
  });
  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    let code = "";
    try {
      const payload = (await response.json()) as { detail?: string; error?: string; message?: string };
      if (payload.message) {
        detail = payload.message;
      } else if (payload.detail) {
        detail = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail);
      }
      if (payload.error) code = payload.error;
    } catch {
      // Keep the HTTP status text when the body is not JSON.
    }
    if (response.status === 402 || code === "free_quota_exhausted") {
      promptQuotaSettings();
    }
    throw new ApiError(detail, response.status, code);
  }
  return (await response.json()) as T;
}

export function apiBase(): string {
  return API_BASE;
}

export function getTheses(): Promise<Thesis[]> {
  return request<Thesis[]>("/api/theses");
}

export function createThesisDraft(payload: ThesisDraftRequest): Promise<Thesis> {
  return request<Thesis>("/api/theses/draft", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getThesis(slug: string): Promise<Thesis> {
  return request<Thesis>(`/api/theses/${slug}`);
}

export function getChangelog(slug: string): Promise<ChangelogEntry[]> {
  return request<ChangelogEntry[]>(`/api/theses/${slug}/changelog`);
}

export function getPortfolio(): Promise<Portfolio> {
  return request<Portfolio>("/api/portfolio");
}

export function patchPortfolio(payload: PortfolioUpdate): Promise<Portfolio> {
  return request<Portfolio>("/api/portfolio", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getPortfolioLive(refresh = false): Promise<PortfolioLive> {
  const query = refresh ? "?refresh=true" : "";
  return request<PortfolioLive>(`/api/portfolio/live${query}`);
}

export function getPortfolioRisk(params: {
  targetVol: number;
  mode: "inverse_vol" | "scale_current";
  maxGross: number;
}): Promise<PortfolioRiskReport> {
  const query = new URLSearchParams({
    target_vol: String(params.targetVol),
    mode: params.mode,
    max_gross: String(params.maxGross),
  });
  return request<PortfolioRiskReport>(`/api/portfolio/risk?${query.toString()}`);
}

export function applyPortfolioSizing(payload: ApplySizingRequest): Promise<PortfolioRiskReport> {
  return request<PortfolioRiskReport>("/api/portfolio/apply-sizing", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getAlerts(): Promise<CioAlert[]> {
  return request<CioAlert[]>("/api/alerts");
}

export function getMarket(ticker: string): Promise<MarketHistory> {
  return request<MarketHistory>(`/api/market/${ticker}`);
}

export function getInbox(): Promise<InboxClaim[]> {
  return request<InboxClaim[]>("/api/inbox");
}

export function ingestSource(payload: IngestRequest): Promise<IngestResult> {
  return request<IngestResult>("/api/ingest", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function applyClaim(claimId: string): Promise<Thesis> {
  return request<Thesis>(`/api/inbox/${claimId}/apply`, { method: "POST" });
}

export function createThesisFromClaim(claimId: string): Promise<Thesis> {
  return request<Thesis>(`/api/inbox/${claimId}/create`, { method: "POST" });
}

export function mergeClaim(claimId: string, payload: MergeAppendRequest): Promise<Thesis> {
  return request<Thesis>(`/api/inbox/${claimId}/merge`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function discardClaim(claimId: string): Promise<InboxClaim> {
  return request<InboxClaim>(`/api/inbox/${claimId}/discard`, { method: "POST" });
}

export function getAggregation(): Promise<AggregationBook> {
  return request<AggregationBook>("/api/aggregation");
}

export function runAggregation(): Promise<AggregationResult> {
  return request<AggregationResult>("/api/aggregation/run", { method: "POST" });
}

export function createThesisFromAggregatedClaim(claimId: string): Promise<Thesis> {
  return request<Thesis>(`/api/aggregation/${claimId}/create`, { method: "POST" });
}

export function mergeAggregatedClaim(claimId: string, payload: MergeAppendRequest): Promise<Thesis> {
  return request<Thesis>(`/api/aggregation/${claimId}/merge`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function discardAggregatedClaim(claimId: string): Promise<AggregatedClaim> {
  return request<AggregatedClaim>(`/api/aggregation/${claimId}/discard`, { method: "POST" });
}

export function runRedTeam(slug: string): Promise<RedTeamReport> {
  return request<RedTeamReport>(`/api/theses/${slug}/red-team`, { method: "POST" });
}

export function runRiskCheck(slug: string): Promise<RiskPMReport> {
  return request<RiskPMReport>(`/api/theses/${slug}/risk-check`, { method: "POST" });
}

export function runWatchtower(slug: string): Promise<WatchtowerReport> {
  return request<WatchtowerReport>(`/api/theses/${slug}/watchtower`, { method: "POST" });
}

export function buildIcCase(slug: string): Promise<Thesis> {
  return request<Thesis>(`/api/theses/${slug}/build-ic-case`, { method: "POST" });
}

export function exportDossierUrl(slug: string): string {
  return `${API_BASE}/api/theses/${slug}/export-html`;
}

export function getThesisCharts(slug: string): Promise<ThesisCharts> {
  return request<ThesisCharts>(`/api/theses/${slug}/charts`);
}

export function patchThesis(slug: string, payload: Partial<ThesisPatch>): Promise<Thesis> {
  return request<Thesis>(`/api/theses/${slug}`, {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function sizeThesis(slug: string, payload: SizeRequest): Promise<Thesis> {
  return request<Thesis>(`/api/theses/${slug}/size`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function closeThesis(slug: string, payload: CloseRequest): Promise<Thesis> {
  return request<Thesis>(`/api/theses/${slug}/close`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteThesis(slug: string): Promise<ThesisDeleteResponse> {
  return request<ThesisDeleteResponse>(`/api/theses/${slug}`, {
    method: "DELETE",
  });
}

export function getAgents(): Promise<AgentCard[]> {
  return request<AgentCard[]>("/api/agents");
}

export function researchTopic(payload: ResearchRequest): Promise<ResearchMemo> {
  return request<ResearchMemo>("/api/research", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSettings(): Promise<SettingsPublic> {
  return request<SettingsPublic>("/api/settings");
}

export function saveSettings(payload: SettingsUpdate): Promise<SettingsPublic> {
  return request<SettingsPublic>("/api/settings", {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function testSettings(): Promise<SettingsTestResult> {
  return request<SettingsTestResult>("/api/settings/test", { method: "POST" });
}

export function getRoutines(): Promise<Routine[]> {
  return request<Routine[]>("/api/routines");
}

export function updateRoutine(routineId: string, payload: RoutineUpdate): Promise<Routine> {
  return request<Routine>(`/api/routines/${routineId}`, {
    method: "PUT",
    body: JSON.stringify(payload),
  });
}

export function runRoutine(routineId: string): Promise<RoutineRun> {
  return request<RoutineRun>(`/api/routines/${routineId}/run`, { method: "POST" });
}

export function getRoutineHistory(): Promise<RoutineRun[]> {
  return request<RoutineRun[]>("/api/routines/history");
}

export function getPublicDossier(slug: string): Promise<PublicThesisDossier> {
  return request<PublicThesisDossier>(`/api/theses/${slug}/dossier`);
}

export function forkThesis(slug: string): Promise<Thesis> {
  return request<Thesis>(`/api/theses/${slug}/fork`, { method: "POST" });
}

export function chatThesis(slug: string, payload: ChatRequest): Promise<ChatResponse> {
  return request<ChatResponse>(`/api/theses/${slug}/chat`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function saveChatInsight(slug: string, payload: ChatInsightRequest): Promise<Thesis> {
  return request<Thesis>(`/api/theses/${slug}/chat-insight`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function chatCopilot(payload: CopilotChatRequest): Promise<CopilotChatResponse> {
  return request<CopilotChatResponse>("/api/copilot/chat", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function applyCopilotProposal(payload: CopilotApplyRequest): Promise<CopilotApplyResponse> {
  return request<CopilotApplyResponse>("/api/copilot/apply", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getMe(): Promise<MeResponse> {
  return request<MeResponse>("/api/me");
}

export function patchMe(payload: Partial<ProfileUpdate>): Promise<Profile> {
  return request<Profile>("/api/me", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export function getPublicPortfolio(handle: string): Promise<PublicPortfolioPage> {
  return request<PublicPortfolioPage>(`/api/public/portfolio/${handle}`);
}

export function getPublicTheses(limit = 12): Promise<PublicThesisCard[]> {
  return request<PublicThesisCard[]>(`/api/public/theses?limit=${limit}`);
}

export function getWorkspaces(): Promise<Workspace[]> {
  return request<Workspace[]>("/api/workspaces");
}

export function createWorkspace(payload: WorkspaceCreate): Promise<Workspace> {
  return request<Workspace>("/api/workspaces", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getWorkspace(slug: string): Promise<WorkspaceDetail> {
  return request<WorkspaceDetail>(`/api/workspaces/${slug}`);
}

export function chatWorkspace(slug: string, payload: WorkspaceChatRequest): Promise<WorkspaceChatResponse> {
  return request<WorkspaceChatResponse>(`/api/workspaces/${slug}/chat`, {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
