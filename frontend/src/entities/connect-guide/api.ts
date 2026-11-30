import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from "@shared/api/http";
import type { ApiSchema } from "@shared/api/schemas";

export const PLATFORM_IDS = ["ios", "android", "windows", "macos", "linux", "androidtv", "appletv"] as const;
export type PlatformId = (typeof PLATFORM_IDS)[number];

export const STEP_ICONS = ["download", "plus", "power", "settings", "check", "link", "qr", "info", "shield", "globe"] as const;
export type StepIcon = (typeof STEP_ICONS)[number];

export const SUBSCRIPTION_LINK_TOKEN = "{{SUBSCRIPTION_LINK}}";

/** locale → text */
export type LocalizedText = Record<string, string>;

export type ConnectButton =
  | { kind: "external"; label: LocalizedText; url: string }
  | { kind: "deep_link"; label: LocalizedText; template: string; encode?: "raw" | "component"}
  | { kind: "copy_link"; label: LocalizedText };

export interface ConnectStep {
  title: LocalizedText;
  body: LocalizedText | null;
  icon: StepIcon;
  buttons: ConnectButton[];
}

export interface ConnectApp {
  id: string;
  name: string;
  featured: boolean;
  steps: ConnectStep[];
}

export interface ConnectPlatform {
  id: PlatformId;
  apps: ConnectApp[];
}

export interface ConnectCatalog {
  platforms: ConnectPlatform[];
}

// the backend's guide name rules: a panel config's name
const GUIDE_NAME_PATTERN = /^[A-Za-z0-9_\s-]+$/;
const GUIDE_NAME_MIN_LENGTH = 2;
export const GUIDE_NAME_MAX_LENGTH = 30;

export function isGuideNameValid(name: string): boolean {
  const trimmed = name.trim();
  return trimmed.length >= GUIDE_NAME_MIN_LENGTH && trimmed.length <= GUIDE_NAME_MAX_LENGTH && GUIDE_NAME_PATTERN.test(trimmed);
}

export type ConnectGuideSummary = ApiSchema<"ConnectGuideSummaryResponse">;
export type ConnectGuideList = ApiSchema<"ConnectGuideListResponse">;
export type PanelState = ApiSchema<"PanelState">;
// the editor's narrower catalog types over the generated ones
export type ConnectGuideDetail = Omit<ApiSchema<"ConnectGuideDetailResponse">, "catalog"> & { catalog: ConnectCatalog };
export type LinkedConnectGuide = Omit<ApiSchema<"LinkedConnectGuideResponse">, "guide"> & { guide: ConnectGuideDetail };

export function listConnectGuides(signal?: AbortSignal): Promise<ConnectGuideList> {
  return apiGet<ApiSchema<"ConnectGuideListResponse">>("/connect-guides", signal);
}

export function saveConnectGuideSettings(
  payload: ApiSchema<"ConnectGuideSettingsRequest">,
): Promise<ApiSchema<"ConnectGuideSettingsResponse">> {
  return apiPatch<ApiSchema<"ConnectGuideSettingsResponse">, ApiSchema<"ConnectGuideSettingsRequest">>(
    "/connect-guides/settings",
    payload,
  );
}

export function listPanelConfigs(signal?: AbortSignal): Promise<ApiSchema<"PanelConfigListResponse">> {
  return apiGet<ApiSchema<"PanelConfigListResponse">>("/connect-guides/panel-configs", signal);
}

export function getConnectGuide(id: number, signal?: AbortSignal): Promise<ConnectGuideDetail> {
  return apiGet<ApiSchema<"ConnectGuideDetailResponse">>(`/connect-guides/${id}`, signal);
}

export function createConnectGuide(payload: ApiSchema<"CreateConnectGuideRequest">): Promise<ConnectGuideDetail> {
  return apiPost<ApiSchema<"ConnectGuideDetailResponse">, ApiSchema<"CreateConnectGuideRequest">>(
    "/connect-guides",
    payload,
  );
}

export function linkConnectGuide(payload: ApiSchema<"LinkConnectGuideRequest">): Promise<LinkedConnectGuide> {
  return apiPost<ApiSchema<"LinkedConnectGuideResponse">, ApiSchema<"LinkConnectGuideRequest">>(
    "/connect-guides/actions/link",
    payload,
  );
}

export function saveConnectGuide(
  id: number,
  payload: { name: string; catalog: ConnectCatalog },
): Promise<ConnectGuideDetail> {
  return apiPut<ApiSchema<"ConnectGuideDetailResponse">, ApiSchema<"UpdateConnectGuideRequest">>(
    `/connect-guides/${id}`,
    payload,
  );
}

export function pushConnectGuide(id: number): Promise<ConnectGuideDetail> {
  return apiPost<ApiSchema<"ConnectGuideDetailResponse">, Record<string, never>>(
    `/connect-guides/${id}/actions/push`,
    {},
  );
}

export function resetConnectGuide(id: number): Promise<ConnectGuideDetail> {
  return apiPost<ApiSchema<"ConnectGuideDetailResponse">, Record<string, never>>(
    `/connect-guides/${id}/actions/reset`,
    {},
  );
}

export function deleteConnectGuide(id: number): Promise<void> {
  return apiDelete<void>(`/connect-guides/${id}`);
}
