import { useTranslation } from "react-i18next";

import type { Gateway, PaymentGatewayType } from "@entities/gateways/api";
import { currencySymbol } from "@shared/lib/format";
import { Collapse } from "@shared/ui/Collapse";
import { Field } from "@shared/ui/glass/Field";
import { Input } from "@shared/ui/glass/Input";
import { Switch } from "@shared/ui/glass/Switch";

// above 0 with at most two decimals, a comma as good as a dot
const AMOUNT_PATTERN = /^\d{1,8}([.,]\d{1,2})?$/;

/** The amount an input holds, or null when it can't be saved. */
export function parseMinAmount(value: string): number | null {
  const trimmed = value.trim();
  if (!AMOUNT_PATTERN.test(trimmed)) return null;
  const amount = Number(trimmed.replace(",", "."));
  return amount > 0 ? amount : null;
}

interface MinAmountFieldsProps {
  gatewayType: PaymentGatewayType;
  currency: Gateway["currency"];
  value: string;
  onChange: (value: string) => void;
  on: boolean;
  onToggle: (on: boolean) => void;
  disabled: boolean;
}

export function MinAmountFields({ gatewayType, currency, value, onChange, on, onToggle, disabled }: MinAmountFieldsProps) {
  const { t } = useTranslation();
  const id = `gateway-${gatewayType}-min-amount`;
  // an empty field blocks Save without a warning: nothing typed yet
  const invalid = value.trim() !== "" && parseMinAmount(value) === null;
  return (
    <div className="flex flex-col gap-3 border-t border-white/[0.08] pt-3">
      <div className="flex items-center gap-3 pr-0.5">
        <div className="min-w-0 flex-1">
          <p className="text-sm font-medium text-foreground">{t("settings.gateways.minAmount.title")}</p>
          <p className="text-xs text-muted-foreground">{t("settings.gateways.minAmount.hint")}</p>
        </div>
        <Switch checked={on} onChange={onToggle} disabled={disabled} />
      </div>
      <Collapse open={on} className="flex flex-col gap-3">
        <Field
          label={t("settings.gateways.minAmount.label")}
          htmlFor={id}
          error={invalid ? t("settings.gateways.minAmount.invalid") : undefined}
        >
          <Input
            id={id}
            inputMode="decimal"
            autoComplete="off"
            placeholder="0"
            value={value}
            onChange={(event) => onChange(event.target.value)}
            aria-invalid={invalid}
            suffix={currencySymbol(currency)}
            disabled={disabled}
          />
        </Field>
      </Collapse>
    </div>
  );
}
