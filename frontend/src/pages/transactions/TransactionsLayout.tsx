import { Suspense, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { matchPath, Outlet, useLocation, useOutletContext } from "react-router-dom";

import { PAGE_BAR_CLASS, PAGE_CLASS } from "@shared/ui/classes";
import { TransactionsTabs } from "@pages/transactions/TransactionsTabs";

/** Orders and auto-renewals under one bar: switching between them keeps the tabs in place. */
export function TransactionsLayout() {
  const { pathname } = useLocation();
  const [filtersSlot, setFiltersSlot] = useState<HTMLDivElement | null>(null);
  const isRecurring = matchPath("/dashboard/transactions/recurring", pathname) !== null;

  return (
    <div data-fills-main className={PAGE_CLASS}>
      <div className={`${PAGE_BAR_CLASS} flex flex-wrap items-center gap-5 md:flex-nowrap`}>
        <TransactionsTabs active={isRecurring ? "recurring" : "orders"} />
        <div ref={setFiltersSlot} className="flex min-w-0 flex-1" />
      </div>
      <Suspense fallback={null}>
        <Outlet context={filtersSlot} />
      </Suspense>
    </div>
  );
}

/** The page's filters, placed in the bar beside the tabs. */
export function TransactionsFilters({ children }: { children: ReactNode }) {
  const slot = useOutletContext<HTMLDivElement | null>();
  return slot ? createPortal(children, slot) : null;
}
