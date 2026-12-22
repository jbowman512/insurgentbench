import { selectKpi } from "../lib/runState";
import type { RunViewState } from "../lib/types";

function formatNumber(
  value: number | null | undefined,
  options: Intl.NumberFormatOptions = {},
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return new Intl.NumberFormat("en-US", options).format(value);
}

function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return `${formatNumber(value, { maximumFractionDigits: 1 })}%`;
}

function formatBudget(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return `$${formatNumber(value, { maximumFractionDigits: 0 })}`;
}

function formatCost(value: number | null, known: boolean): string {
  if (!known || value === null || !Number.isFinite(value)) {
    return "unknown";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    minimumFractionDigits: 2,
    maximumFractionDigits: 6,
  }).format(value);
}

export function KpiStrip({ state }: { state: RunViewState }) {
  const kpi = selectKpi(state);
  const companies =
    kpi.companiesReady !== null && kpi.companiesTotal !== null
      ? `${kpi.companiesReady} / ${kpi.companiesTotal}`
      : "unknown";
  const casualties = `CIV ${formatNumber(kpi.civilianDeaths)} / FR ${formatNumber(
    kpi.friendlyDeaths,
  )}`;
  const tokens =
    kpi.tokens === null
      ? "unknown tokens"
      : `${formatNumber(kpi.tokens, { maximumFractionDigits: 0 })} tokens`;

  const cells = [
    {
      label: "INSURGENTS REMAINING",
      value: formatNumber(kpi.insurgentsRemaining),
    },
    {
      label: "% ELIMINATED",
      value: formatPercent(kpi.percentEliminated),
    },
    {
      label: "COMPANIES READY",
      value: companies,
    },
    {
      label: "BUDGET",
      value: formatBudget(kpi.budget),
    },
    {
      label: "POL. CAPITAL",
      value: formatNumber(kpi.politicalCapital),
    },
    {
      label: "STANDING",
      value: formatNumber(kpi.standing),
    },
    {
      label: "CASUALTIES",
      value: casualties,
    },
    {
      label: "RUN COST",
      value: formatCost(kpi.costUsd, kpi.costKnown),
      sub: tokens,
    },
  ];

  return (
    <section
      aria-label="Campaign KPIs"
      className="grid shrink-0 grid-cols-2 border-b border-ops-line bg-[#121710] sm:grid-cols-4 lg:grid-cols-8"
    >
      {cells.map((cell, index) => (
        <div
          key={cell.label}
          className={`min-w-0 px-2.5 py-1.5 ${
            index < cells.length - 1 ? "border-r border-ops-line-2" : ""
          }`}
        >
          <span className="block truncate text-[8px] tracking-[0.12em] text-ops-dim">
            {cell.label}
          </span>
          <b className="block whitespace-nowrap text-[12px] text-[#edf0e6]">
            {cell.value}
          </b>
          {cell.sub && (
            <span className="block truncate text-[9px] text-ops-dim">
              {cell.sub}
            </span>
          )}
        </div>
      ))}
    </section>
  );
}
