import { AlertTriangle, Ban, Check, Clock, RefreshCw, type LucideIcon } from "lucide-react";

import type { RecurringState } from "@entities/transactions/recurring-api";
import type { BadgeTone } from "@shared/ui/Badge";

export const RECURRING_STATE_TONE: Record<RecurringState, BadgeTone> = {
  enabled: "success",
  disabled: "neutral",
  pending: "warning",
  retrying: "accent",
  attention: "error",
};

export const RECURRING_STATE_ICON: Record<RecurringState, LucideIcon> = {
  attention: AlertTriangle,
  pending: Clock,
  retrying: RefreshCw,
  enabled: Check,
  disabled: Ban,
};
