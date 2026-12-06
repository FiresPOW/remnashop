import { CircleCheck, RefreshCw, Search, Server, Store } from "lucide-react";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import {
  SUBSCRIPTION_STATUS_BADGE_TONE,
  getUserPanelCandidates,
  linkPanelUser,
  lookupPanelUser,
  pullSubscriptionFromPanel,
  pushSubscriptionToPanel,
  type PanelCandidate,
  type UserPanelCandidates,
} from "@entities/subscriptions/api";
import { useAccountPermissions } from "@entities/user/use-current-user";
import { PanelDiffTable } from "@features/subscription-edit/PanelSyncDialog";
import { getErrorMessage } from "@shared/api/http";
import { useOpenEntity } from "@shared/lib/entity-dialogs";
import { formatDate } from "@shared/lib/relative-time";
import { toast } from "@shared/lib/toast";
import { Badge } from "@shared/ui/Badge";
import { Button } from "@shared/ui/Button";
import { GLASS_DIALOG_BODY_CLASS, GLASS_DIALOG_FOOTER_CLASS } from "@shared/ui/classes";
import { DialogCard } from "@shared/ui/glass/DialogCard";
import { DialogHeader } from "@shared/ui/glass/DialogHeader";
import { EmptyState, ErrorState } from "@shared/ui/glass/EmptyState";
import { Input } from "@shared/ui/glass/Input";
import { Row } from "@shared/ui/glass/Row";
import { Switch } from "@shared/ui/glass/Switch";
import { Modal } from "@shared/ui/Modal";
import { SegmentedPills } from "@shared/ui/SegmentedPills";
import { Spinner } from "@shared/ui/Spinner";

type Choice = "keep" | "pull" | "push";
type Outcome = { kind: "pending" } | { kind: "done" } | { kind: "error"; message: string };
type LoadState = { kind: "loading" } | { kind: "error" } | { kind: "ready"; data: UserPanelCandidates };

interface UserPanelSyncDialogProps {
  userId: number;
  onApplied: () => void;
  onClose: () => void;
}

export function UserPanelSyncDialog({ userId, onApplied, onClose }: UserPanelSyncDialogProps) {
  return (
    <Modal onClose={onClose} size="lg">
      <UserPanelSyncBody userId={userId} onApplied={onApplied} />
    </Modal>
  );
}

function UserPanelSyncBody({ userId, onApplied }: Omit<UserPanelSyncDialogProps, "onClose">) {
  const { t, i18n } = useTranslation();
  const permissions = useAccountPermissions(userId);
  const { openSubscription } = useOpenEntity();
  const canPull = permissions.includes("SUBSCRIPTIONS_PULL_FROM_PANEL");
  const canPush = permissions.includes("SUBSCRIPTIONS_PUSH_TO_PANEL");
  const canLink = permissions.includes("SUBSCRIPTIONS_LINK_PANEL_USER");
  const canLookup = permissions.includes("SUBSCRIPTIONS_PANEL_USER_LOOKUP");

  const [state, setState] = useState<LoadState>({ kind: "loading" });
  const [found, setFound] = useState<PanelCandidate[]>([]);
  const [choices, setChoices] = useState<Record<number, Choice>>({});
  const [links, setLinks] = useState<Set<number>>(new Set());
  const [respectLimit, setRespectLimit] = useState(true);
  // keyed by the panel user's id: a linked candidate reappears as a subscription
  const [outcomes, setOutcomes] = useState<Record<number, Outcome>>({});
  const [expanded, setExpanded] = useState<number | null>(null);
  const [query, setQuery] = useState("");
  const [isLookingUp, setIsLookingUp] = useState(false);
  const [isApplying, setIsApplying] = useState(false);

  const load = useCallback(
    (signal?: AbortSignal) =>
      getUserPanelCandidates(userId, signal).then(
        (data) => setState({ kind: "ready", data }),
        () => {
          if (!signal?.aborted) setState({ kind: "error" });
        },
      ),
    [userId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void load(controller.signal);
    return () => controller.abort();
  }, [load]);

  const data = state.kind === "ready" ? state.data : null;
  const ownPanelIds = new Set(data?.subscriptions.map((row) => row.subscription.remnawave_user_id) ?? []);
  const candidates = [
    ...(data?.candidates ?? []),
    ...found.filter(
      (extra) => !ownPanelIds.has(extra.remnawave_user_id) && !data?.candidates.some((c) => c.remnawave_user_id === extra.remnawave_user_id),
    ),
  ];
  const selected = Object.values(choices).filter((choice) => choice !== "keep").length + links.size;

  const lookup = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const value = query.trim();
    if (!value) return;
    setIsLookingUp(true);
    try {
      const candidate = await lookupPanelUser(userId, value);
      if (candidate.state === "LINKED_HERE" || candidates.some((c) => c.remnawave_user_id === candidate.remnawave_user_id)) {
        toast.info(t("userPanelSync.lookup.alreadyListed"));
      } else {
        setFound((items) => [...items, candidate]);
        setQuery("");
      }
    } catch (err) {
      toast.error(getErrorMessage(err, t("userPanelSync.lookup.error")));
    } finally {
      setIsLookingUp(false);
    }
  };

  const apply = async () => {
    if (!data) return;
    setIsApplying(true);
    const steps: [number, () => Promise<unknown>][] = [
      ...[...links].map((panelId): [number, () => Promise<unknown>] => [
        panelId,
        () => linkPanelUser(userId, { remnawave_user_id: panelId, respect_subscription_limit: respectLimit }),
      ]),
      ...data.subscriptions.flatMap(({ subscription }): [number, () => Promise<unknown>][] => {
        const choice = choices[subscription.id];
        if (choice === "pull") return [[subscription.remnawave_user_id, () => pullSubscriptionFromPanel(subscription.id)]];
        if (choice === "push") return [[subscription.remnawave_user_id, () => pushSubscriptionToPanel(subscription.id)]];
        return [];
      }),
    ];
    let failed = 0;
    for (const [panelId, step] of steps) {
      setOutcomes((current) => ({ ...current, [panelId]: { kind: "pending" } }));
      try {
        await step();
        setOutcomes((current) => ({ ...current, [panelId]: { kind: "done" } }));
      } catch (err) {
        failed += 1;
        setOutcomes((current) => ({
          ...current,
          [panelId]: { kind: "error", message: getErrorMessage(err, t("userPanelSync.error")) },
        }));
      }
    }
    setChoices({});
    setLinks(new Set());
    await load();
    setIsApplying(false);
    onApplied();
    if (failed === 0) toast.success(t("userPanelSync.applied"));
    else toast.error(t("userPanelSync.appliedWithErrors", { count: failed }));
  };

  const outcomeBadge = (panelId: number) => {
    const outcome = outcomes[panelId];
    if (!outcome) return null;
    if (outcome.kind === "pending") return <Badge tone="neutral">{t("userPanelSync.outcome.pending")}</Badge>;
    if (outcome.kind === "done") return <Badge tone="success">{t("userPanelSync.outcome.done")}</Badge>;
    return <span className="text-error">{outcome.message}</span>;
  };

  const candidateDescription = (candidate: PanelCandidate) => (
    <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
      <span>
        {candidate.matched_by.map((match) => t(`userPanelSync.match.${match}`)).join(", ")}
        {" · "}
        {t("userPanelSync.until", { date: formatDate(candidate.expire_at, i18n.language) })}
        {" · "}
        {candidate.traffic_limit === 0 ? t("subscriptions.unlimited") : t("subscriptions.panelSync.gb", { value: candidate.traffic_limit })}
        {" · "}
        {t("userPanelSync.plan", { name: candidate.plan_name })}
      </span>
      {candidate.state === "RECENT" && <span>{t("userPanelSync.state.RECENT")}</span>}
      {candidate.state === "LINKED_ELSEWHERE" && (
        <span>{t("userPanelSync.state.LINKED_ELSEWHERE", { id: candidate.linked_user_id })}</span>
      )}
      {outcomeBadge(candidate.remnawave_user_id)}
    </span>
  );

  return (
    <>
      <DialogHeader icon={RefreshCw} title={t("userPanelSync.title")} />

      <div className={`${GLASS_DIALOG_BODY_CLASS} flex flex-col gap-3`}>
        {state.kind === "loading" && <Spinner size="card" />}
        {state.kind === "error" && <ErrorState text={t("common.loadError")} />}
        {data && (
          <>
            <DialogCard title={t("userPanelSync.subscriptions")} icon={Store}>
              {data.subscriptions.length === 0 && <EmptyState text={t("userPanelSync.noSubscriptions")} />}
              {data.subscriptions.map(({ subscription, diff }) => {
                const inSync = !diff.missing_in_panel && diff.fields.length === 0;
                const squadsGone = diff.missing_squads.length > 0;
                const options = [
                  { value: "keep" as const, label: t("userPanelSync.choice.keep") },
                  ...(canPull && !diff.missing_in_panel ? [{ value: "pull" as const, label: t("userPanelSync.choice.pull") }] : []),
                  ...(canPush && !squadsGone
                    ? [{ value: "push" as const, label: t(diff.missing_in_panel ? "userPanelSync.choice.recreate" : "userPanelSync.choice.push") }]
                    : []),
                ];
                const choice = choices[subscription.id] ?? "keep";
                return (
                  <Row
                    key={subscription.id}
                    label={`#${subscription.id} · ${subscription.plan_snapshot.name}`}
                    description={
                      <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
                        <Badge tone={SUBSCRIPTION_STATUS_BADGE_TONE[subscription.status]}>
                          {t(`subscriptions.status.${subscription.status}`)}
                        </Badge>
                        <span>
                          {inSync
                            ? t("userPanelSync.inSync")
                            : diff.missing_in_panel
                              ? t("userPanelSync.missingInPanel")
                              : t("subscriptions.panelSync.differs", { count: diff.fields.length })}
                        </span>
                        {choice !== "keep" && <span className="text-foreground">{t(`userPanelSync.chosen.${choice}`)}</span>}
                        {outcomeBadge(subscription.remnawave_user_id)}
                      </span>
                    }
                    onClick={inSync ? undefined : () => setExpanded(expanded === subscription.id ? null : subscription.id)}
                    expanded={expanded === subscription.id}
                    chevron={!inSync}
                    panel={
                      inSync ? undefined : (
                        <div className="flex flex-col gap-3 px-3.5 pb-3.5 text-foreground">
                          {diff.fields.length > 0 && <PanelDiffTable diff={diff} replacements={null} />}
                          {squadsGone && (
                            <div className="flex flex-wrap items-center gap-2 text-sm text-foreground/80">
                              <span>{t("userPanelSync.squadsGone")}</span>
                              <Button variant="secondary" size="sm" onClick={() => openSubscription(subscription.id)}>
                                {t("userPanelSync.openSubscription")}
                              </Button>
                            </div>
                          )}
                          {options.length > 1 && (
                            <SegmentedPills
                              value={choice}
                              onChange={(value) => setChoices((current) => ({ ...current, [subscription.id]: value }))}
                              options={options}
                              disabled={isApplying}
                            />
                          )}
                        </div>
                      )
                    }
                  />
                );
              })}
            </DialogCard>

            <DialogCard title={t("userPanelSync.candidates")} icon={Server}>
              {candidates.length === 0 && <EmptyState text={t("userPanelSync.noCandidates")} icon={CircleCheck} />}
              {candidates.map((candidate) => (
                <Row key={candidate.remnawave_user_id} label={candidate.username} description={candidateDescription(candidate)}>
                  {candidate.state === "FREE" && canLink && (
                    <Switch
                      checked={links.has(candidate.remnawave_user_id)}
                      disabled={isApplying}
                      onChange={(checked) =>
                        setLinks((current) => {
                          const next = new Set(current);
                          if (checked) next.add(candidate.remnawave_user_id);
                          else next.delete(candidate.remnawave_user_id);
                          return next;
                        })
                      }
                    />
                  )}
                </Row>
              ))}
              {canLink && (
                <Row label={t("userPanelSync.respectLimit")} description={t("userPanelSync.respectLimitHint")}>
                  <Switch checked={respectLimit} onChange={setRespectLimit} disabled={isApplying} />
                </Row>
              )}
            </DialogCard>

            {canLookup && (
              <DialogCard variant="form" title={t("userPanelSync.lookup.title")} icon={Search}>
                <form className="flex gap-2" onSubmit={(event) => void lookup(event)}>
                  <Input
                    className="flex-1"
                    value={query}
                    onChange={(event) => setQuery(event.target.value)}
                    placeholder={t("userPanelSync.lookup.placeholder")}
                  />
                  <Button variant="secondary" size="field" type="submit" isLoading={isLookingUp} disabled={!query.trim()}>
                    {t("userPanelSync.lookup.submit")}
                  </Button>
                </form>
              </DialogCard>
            )}
          </>
        )}
      </div>

      <div className={GLASS_DIALOG_FOOTER_CLASS}>
        <Button variant="glassAccent" className="flex-1" disabled={selected === 0 || isApplying} isLoading={isApplying} onClick={() => void apply()}>
          {t("userPanelSync.apply")}
        </Button>
      </div>
    </>
  );
}
