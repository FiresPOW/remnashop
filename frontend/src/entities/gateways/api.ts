import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from "@shared/api/http";
import type { ApiSchema } from "@shared/api/schemas";

export type Gateway = ApiSchema<"GatewayResponse">;

export type GatewayChannels = Partial<Pick<Gateway, "telegram_enabled" | "cabinet_enabled">>;

export type GatewayFieldSpec = ApiSchema<"GatewayFieldSpecResponse">;

export type GatewayCatalogEntry = ApiSchema<"GatewayCatalogEntryResponse">;

export function listGateways(signal?: AbortSignal): Promise<Gateway[]> {
  return apiGet<ApiSchema<"GatewayListResponse">>("/gateways", signal).then((response) => response.items);
}

export function getGatewayCatalog(signal?: AbortSignal): Promise<GatewayCatalogEntry[]> {
  return apiGet<ApiSchema<"GatewayCatalogResponse">>("/gateways/catalog", signal).then(
    (response) => response.items,
  );
}

export function updateGatewaySettings(
  type: string,
  values: Record<string, string>,
): Promise<Gateway> {
  return apiPut<Gateway, ApiSchema<"UpdateGatewaySettingsRequest">>(`/gateways/${type}/settings`, {
    values,
  });
}

export function updateGatewayChannels(type: PaymentGatewayType, channels: GatewayChannels): Promise<Gateway> {
  return apiPatch<Gateway, ApiSchema<"UpdateGatewayRequest">>(`/gateways/${type}`, channels);
}

export function setGatewayActive(type: PaymentGatewayType, active: boolean): Promise<Gateway> {
  const action = active ? "enable" : "disable";
  return apiPost<Gateway, Record<string, never>>(`/gateways/${type}/actions/${action}`, {});
}

export function setRecommendedGateway(
  type: PaymentGatewayType,
  method: PaymentMethodKind | null,
): Promise<Gateway[]> {
  return apiPut<ApiSchema<"GatewayListResponse">, ApiSchema<"SetRecommendedGatewayRequest">>(
    "/gateways/recommended",
    { gateway_type: type, method },
  ).then((response) => response.items);
}

export function clearRecommendedGateway(): Promise<Gateway[]> {
  return apiDelete<ApiSchema<"GatewayListResponse">>("/gateways/recommended").then((response) => response.items);
}

export function setGatewayMinAmount(type: PaymentGatewayType, minAmount: string): Promise<Gateway> {
  return apiPut<Gateway, ApiSchema<"SetGatewayMinAmountRequest">>(`/gateways/${type}/min-amount`, {
    min_amount: minAmount,
  });
}

export function clearGatewayMinAmount(type: PaymentGatewayType): Promise<Gateway> {
  return apiDelete<Gateway>(`/gateways/${type}/min-amount`);
}

export type GatewayMarkup = ApiSchema<"GatewayMarkupResponse">;

export function listGatewayMarkups(signal?: AbortSignal): Promise<GatewayMarkup[]> {
  return apiGet<ApiSchema<"GatewayMarkupListResponse">>("/gateways/markups", signal).then(
    (response) => response.items,
  );
}

// every markup of the gateway; one left out is taken off
export function setGatewayMarkups(
  type: PaymentGatewayType,
  payload: ApiSchema<"SetGatewayMarkupsRequest">,
): Promise<GatewayMarkup[]> {
  return apiPut<ApiSchema<"GatewayMarkupListResponse">, ApiSchema<"SetGatewayMarkupsRequest">>(
    `/gateways/markups/${type}`,
    payload,
  ).then((response) => response.items);
}

export type TestPayment = ApiSchema<"TestPaymentResponse">;

export type TestPaymentStatus = ApiSchema<"TransactionStatus">;

export type PaymentGatewayType = ApiSchema<"PaymentGatewayType">;

export type TestPaymentChannel = ApiSchema<"PurchaseChannel">;
export type PaymentMethodKind = ApiSchema<"PaymentMethodKind">;

export function createTestPayment(
  type: PaymentGatewayType,
  channel: TestPaymentChannel,
  paymentMethod: PaymentMethodKind | null = null,
): Promise<TestPayment> {
  return apiPost<TestPayment, ApiSchema<"CreateTestPaymentRequest">>(
    "/transactions/test-payments",
    { gateway_type: type, channel, payment_method: paymentMethod },
  );
}

export function getTestPaymentStatus(orderId: number): Promise<ApiSchema<"TestPaymentStatusResponse">> {
  return apiGet<ApiSchema<"TestPaymentStatusResponse">>(`/transactions/test-payments/${orderId}`);
}

export function reorderGateways(types: PaymentGatewayType[]): Promise<Gateway[]> {
  return apiPost<ApiSchema<"GatewayListResponse">, ApiSchema<"ReorderGatewaysRequest">>("/gateways/actions/reorder", { types }).then(
    (response) => response.items,
  );
}
