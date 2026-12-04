import { CreditCard } from "lucide-react";
import { useTranslation } from "react-i18next";

import {
  getGatewayCatalog,
  listGatewayMarkups,
  listGateways,
  type Gateway,
  type GatewayCatalogEntry,
  type GatewayMarkup,
} from "@entities/gateways/api";
import { usePermissions } from "@entities/user/use-current-user";
import { useAsyncResource } from "@shared/lib/use-async-resource";
import { ErrorState } from "@shared/ui/glass/EmptyState";
import { Section, SectionRows } from "@shared/ui/glass/Section";
import { Spinner } from "@shared/ui/Spinner";

import { GatewaySettingsCard } from "./GatewaySettingsCard";
import { PaymentEmailField } from "./PaymentEmailField";

interface GatewaysData {
  gateways: Gateway[];
  catalog: GatewayCatalogEntry[];
  // null: not the admin's to see
  markups: GatewayMarkup[] | null;
}

async function loadGatewaysData(canViewMarkups: boolean, signal?: AbortSignal): Promise<GatewaysData> {
  const [gateways, catalog, markups] = await Promise.all([
    listGateways(signal),
    getGatewayCatalog(signal),
    canViewMarkups ? listGatewayMarkups(signal) : null,
  ]);
  return { gateways, catalog, markups };
}

export function GatewaysSettingsList() {
  const { t } = useTranslation();
  const permissions = usePermissions();
  const canViewMarkups = permissions.includes("GATEWAYS_MARKUPS_VIEW");
  const [state, , setData] = useAsyncResource((signal) => loadGatewaysData(canViewMarkups, signal));
  const canViewShop = permissions.includes("SHOP_SETTINGS_VIEW");

  return (
    <Section icon={CreditCard} title={t("settings.gateways.title")} description={t("settings.gateways.description")}>
      {canViewShop && <PaymentEmailField />}
      {state.kind === "loading" && <Spinner size="card" />}
      {state.kind === "error" && (
        <ErrorState text={t("common.loadError")} />
      )}
      {state.kind === "ready" && (
        <SectionRows>
          {state.data.gateways.map((gateway) => {
            const entry = state.data.catalog.find((candidate) => candidate.type === gateway.type);
            return (
              <GatewaySettingsCard
                key={gateway.type}
                gateway={gateway}
                fields={entry?.fields ?? []}
                webhookUrl={entry?.webhook_url ?? null}
                recommendedElsewhere={
                  state.data.gateways.find((other) => other.is_recommended && other.type !== gateway.type)?.type ?? null
                }
                onListChanged={(gateways) => setData((prev) => ({ ...prev, gateways }))}
                markups={state.data.markups}
                onMarkupsChanged={(markups) => setData((prev) => ({ ...prev, markups }))}
                // from the latest list: one Save can replace the whole list first
                onChanged={(updated) =>
                  setData((prev) => ({
                    ...prev,
                    gateways: prev.gateways.map((existing) => (existing.type === updated.type ? updated : existing)),
                  }))
                }
              />
            );
          })}
        </SectionRows>
      )}
    </Section>
  );
}
