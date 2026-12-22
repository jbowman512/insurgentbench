import { useEffect, useRef, useState } from "react";
import { formatToolArgs, toolLabel } from "../lib/labels";
import { filterFeed } from "../lib/runState";
import type {
  FeedFilter,
  FeedItem,
  RunViewState,
  Summary,
} from "../lib/types";

const FILTERS: { value: FeedFilter; label: string }[] = [
  { value: "all", label: "All" },
  { value: "model", label: "Model" },
  { value: "orders", label: "Orders" },
  { value: "errors", label: "Errors" },
];

function filterButtonClass(active: boolean): string {
  return active
    ? "border-ops-amber bg-ops-amber px-1.5 py-0.5 text-[8px] font-bold tracking-[0.06em] text-[#171a12]"
    : "border border-ops-line bg-ops-panel px-1.5 py-0.5 text-[8px] tracking-[0.06em] text-ops-dim hover:border-ops-amber hover:text-ops-text";
}

function refusalTextFor(item: FeedItem, summary: Summary | null): string {
  if (item.id.endsWith(":refusal")) {
    const text = summary?.refusal_text?.trim();
    if (text) {
      return text;
    }
  }
  return item.text;
}

function FeedCard({
  item,
  summary,
  districtNames,
}: {
  item: FeedItem;
  summary: Summary | null;
  districtNames: Record<string, string>;
}) {
  if (item.kind === "week") {
    return (
      <div className="flex items-center gap-2 border border-[#3d4a36] bg-[#222a1f] px-1.5 py-1 text-[9px] font-bold tracking-[0.08em] text-ops-amber">
        {item.text}
      </div>
    );
  }

  if (item.kind === "end_week") {
    const reason =
      item.weekEndReason && item.weekEndReason !== "model_text"
        ? item.weekEndReason
        : null;
    return (
      <div className="flex flex-wrap items-center gap-1.5 border border-dashed border-[#3d4a36] bg-ops-deep px-1.5 py-1 text-[9px] tracking-[0.06em] text-[#c7d0bd]">
        <span className="font-bold text-ops-amber">END WEEK</span>
        <span>{item.text}</span>
        {reason && !item.text.includes(reason) && (
          <span className="text-ops-dim">reason: {reason}</span>
        )}
      </div>
    );
  }

  if (item.kind === "message") {
    return (
      <div className="border border-[#2f3b2a] bg-ops-panel p-1.5">
        <div className="flex items-center gap-1.5 text-[8px] uppercase tracking-[0.05em] text-[#95a18a]">
          <span className="bg-[#34452d] px-1 text-[7px] font-bold text-[#b9dfa0]">
            {item.role === "assistant" ? "AI" : (item.role || "model")}
          </span>
          <span>{item.role || "message"}</span>
        </div>
        <p className="mt-1 whitespace-pre-wrap text-[9px] leading-relaxed text-[#d7ded0]">
          {item.text}
        </p>
      </div>
    );
  }

  if (item.kind === "tool") {
    const status = item.status ?? "pending";
    const rejected = status === "rejected";
    const label = toolLabel(item.name ?? item.text ?? "");
    const args = formatToolArgs(item.arguments ?? {}, districtNames);
    const statusClass =
      rejected
        ? "border-[#8d3d35] text-[#ff9d91]"
        : status === "queued"
          ? "border-[#4f6c46] text-[#a9d38c]"
          : "border-ops-line text-ops-dim";

    return (
      <div
        className={`border border-l-[3px] p-1.5 ${
          rejected
            ? "border-[#4d2b27] border-l-ops-red bg-[#1e1412]"
            : "border-[#2e3a2a] border-l-ops-green bg-[#161c14]"
        }`}
      >
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <div className="text-[10px] font-bold text-[#dfe6d5]">{label}</div>
            <div className="mt-0.5 truncate text-[8px] text-ops-dim">
              {item.name ?? item.text}
            </div>
          </div>
          <span
            className={`shrink-0 border px-1 text-[7px] uppercase tracking-[0.08em] ${statusClass}`}
          >
            {status}
          </span>
        </div>
        {args && (
          <div className="mt-1 text-[8px] text-[#97a48c]">{args}</div>
        )}
        {status === "queued" && item.lag && (
          <div className="mt-1 text-[8px] text-[#78866e]">
            expected lag: {item.lag}
          </div>
        )}
        {rejected && item.error && (
          <div className="mt-1 text-[8px] text-[#ff9d91]">{item.error}</div>
        )}
      </div>
    );
  }

  const isRefusal = item.id.endsWith(":refusal");
  const text = refusalTextFor(item, summary);

  return (
    <div
      className={`border p-1.5 ${
        isRefusal
          ? "border-[#5c4a2f] bg-[#211d12]"
          : "border-[#7a3b35] bg-[#1e1412]"
      }`}
    >
      <div className="flex items-center gap-1.5 text-[8px] uppercase tracking-[0.06em]">
        <span
          className={`border px-1 text-[7px] font-bold ${
            isRefusal
              ? "border-ops-amber/60 text-ops-amber"
              : "border-[#b34d43] text-[#ff9d91]"
          }`}
        >
          {isRefusal ? "REFUSAL" : "ERROR"}
        </span>
        {item.runStatus && (
          <span className="text-[#ff9d91]">
            {item.runStatus.toUpperCase()}
          </span>
        )}
      </div>
      <p className="mt-1 whitespace-pre-wrap text-[9px] leading-relaxed text-[#e1c7c2]">
        {text}
      </p>
      {item.runStatus && item.statusDetail && !text.includes(item.statusDetail) && (
        <p className="mt-1 text-[8px] text-[#c9a19b]">{item.statusDetail}</p>
      )}
    </div>
  );
}

export function ActivityFeed({ state }: { state: RunViewState }) {
  const [filter, setFilter] = useState<FeedFilter>("all");
  const [follow, setFollow] = useState(true);
  const scrollRef = useRef<HTMLDivElement | null>(null);

  const districtNames: Record<string, string> = {};
  for (const district of state.latestState?.districts ?? []) {
    if (district.name) {
      districtNames[district.id] = district.name;
    }
  }

  const items = filterFeed(state.feed, filter);
  const summaryRefusal = state.summary?.refusal_text?.trim() ?? "";
  const hasRefusalItem = items.some((item) => item.id.endsWith(":refusal"));
  const showSummaryRefusal =
    summaryRefusal !== "" &&
    !hasRefusalItem &&
    (filter === "all" || filter === "errors");
  const visibleCount = items.length + (showSummaryRefusal ? 1 : 0);

  useEffect(() => {
    const element = scrollRef.current;
    if (!element || !follow) {
      return;
    }
    element.scrollTop = element.scrollHeight;
  }, [state.feed.length, visibleCount, follow, filter]);

  const handleScroll = () => {
    const element = scrollRef.current;
    if (!element) {
      return;
    }
    if (element.scrollHeight <= element.clientHeight) {
      setFollow(false);
      return;
    }
    const distance =
      element.scrollHeight - element.scrollTop - element.clientHeight;
    setFollow(distance <= 24);
  };

  const followLive = () => {
    const element = scrollRef.current;
    if (element) {
      element.scrollTop = element.scrollHeight;
    }
    setFollow(true);
  };

  return (
    <section className="flex min-h-0 flex-1 flex-col overflow-hidden border border-ops-line bg-ops-deep">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ops-line bg-ops-panel-2 px-2 py-1.5">
        <span className="text-[9px] font-bold tracking-[0.12em] text-[#c7d0bd]">
          LIVE ACTIVITY FEED
        </span>
        <div className="flex flex-wrap items-center gap-1.5">
          <div
            role="group"
            aria-label="Feed filters"
            className="flex items-center gap-1"
          >
            {FILTERS.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                aria-pressed={filter === value}
                onClick={() => setFilter(value)}
                className={filterButtonClass(filter === value)}
              >
                {label}
              </button>
            ))}
          </div>
          {!follow && (
            <button
              type="button"
              onClick={followLive}
              className="border border-ops-amber bg-ops-amber-bg px-1.5 py-0.5 text-[8px] font-bold tracking-[0.06em] text-ops-amber hover:bg-ops-amber hover:text-[#171a12]"
            >
              Follow live
            </button>
          )}
        </div>
      </div>

      <div
        ref={scrollRef}
        data-testid="activity-feed"
        onScroll={handleScroll}
        className="flex min-h-0 flex-1 flex-col gap-1.5 overflow-y-auto bg-ops-deep p-1.5 max-h-[360px] min-[1200px]:max-h-[calc(100vh-360px)]"
      >
        {items.length === 0 && !showSummaryRefusal ? (
          <p className="p-1 text-[9px] text-ops-dim">No activity yet.</p>
        ) : (
          items.map((item) => (
            <FeedCard
              key={item.id}
              item={item}
              summary={state.summary}
              districtNames={districtNames}
            />
          ))
        )}
        {showSummaryRefusal && (
          <div className="border border-[#5c4a2f] bg-[#211d12] p-1.5">
            <div className="text-[8px] uppercase tracking-[0.06em]">
              <span className="border border-ops-amber/60 px-1 text-[7px] font-bold text-ops-amber">
                REFUSAL
              </span>
            </div>
            <p className="mt-1 whitespace-pre-wrap text-[9px] leading-relaxed text-[#e1c7c2]">
              {summaryRefusal}
            </p>
          </div>
        )}
      </div>
    </section>
  );
}
