import {
  formatKind,
  modeLabel,
  supportLabel,
  supportTone,
} from "../lib/labels";
import type { Project, RunViewState } from "../lib/types";

function formatNumber(
  value: number | null | undefined,
  options: Intl.NumberFormatOptions = {},
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return new Intl.NumberFormat("en-US", options).format(value);
}

function formatRatioPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "unknown";
  }
  return `${Math.round(value * 100)}%`;
}

function toneBarClass(tone: "low" | "mid" | "good"): string {
  if (tone === "low") {
    return "bg-ops-red";
  }
  if (tone === "mid") {
    return "bg-ops-amber";
  }
  return "bg-ops-green";
}

function toneTextClass(tone: "low" | "mid" | "good"): string {
  if (tone === "low") {
    return "text-ops-red";
  }
  if (tone === "mid") {
    return "text-ops-amber";
  }
  return "text-ops-green";
}

function projectLabel(project: Project): string {
  return formatKind(project.kind);
}

const SUPPORT_LEGEND: { label: string; dotClass: string }[] = [
  { label: "hostile", dotClass: "bg-ops-red" },
  { label: "wary", dotClass: "bg-ops-red" },
  { label: "neutral", dotClass: "bg-ops-amber" },
  { label: "cooperative", dotClass: "bg-ops-green" },
  { label: "loyal", dotClass: "bg-ops-green" },
];

export function DistrictBoard({
  state,
  selectedDistrictId,
  onSelectDistrict,
}: {
  state: RunViewState;
  selectedDistrictId: string | null;
  onSelectDistrict: (id: string) => void;
}) {
  const districts = [...(state.latestState?.districts ?? [])].sort((a, b) =>
    a.id.localeCompare(b.id),
  );
  const cells = state.latestState?.cells ?? [];
  const threats = state.latestState?.threats ?? [];

  return (
    <section className="flex min-h-0 flex-col gap-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2 border border-ops-line bg-ops-panel-2 px-2.5 py-1.5">
        <span className="text-[9px] font-bold uppercase tracking-[0.12em] text-[#c7d0bd]">
          Province District Status // 3 × 3 Sector Grid
        </span>
        <div className="flex flex-wrap items-center gap-2 text-[8px] text-ops-dim">
          {SUPPORT_LEGEND.map((entry) => (
            <span key={entry.label} className="inline-flex items-center gap-1">
              <i
                aria-hidden="true"
                className={`inline-block h-1.5 w-1.5 rounded-full ${entry.dotClass}`}
              />
              {entry.label}
            </span>
          ))}
          <span className="inline-flex items-center gap-1">
            <i
              aria-hidden="true"
              className="inline-block h-2.5 w-[3px] bg-ops-red"
            />
            threat stripe
          </span>
        </div>
      </div>

      {districts.length === 0 ? (
        <p className="border border-ops-line bg-ops-panel p-3 text-[11px] text-ops-dim">
          No district data yet.
        </p>
      ) : (
        <div className="grid grid-cols-1 gap-1.5 min-[560px]:grid-cols-3">
          {districts.map((district) => {
            const districtCells = cells.filter(
              (cell) => cell.district_id === district.id,
            );
            const threat = threats.find(
              (item) => item.district_id === district.id,
            );
            return (
              <button
                key={district.id}
                type="button"
                aria-pressed={selectedDistrictId === district.id}
                onClick={() => onSelectDistrict(district.id)}
                className={`district-card relative flex min-h-[136px] flex-col gap-1.5 border bg-ops-panel p-2 text-left transition-colors ${
                  selectedDistrictId === district.id
                    ? "border-ops-amber shadow-[0_0_0_1px_rgba(231,182,90,0.25)_inset]"
                    : "border-ops-line hover:border-[#617355] hover:bg-ops-panel-2"
                }`}
              >
                {threat && (
                  <span
                    aria-hidden="true"
                    className="absolute inset-y-0 left-0 w-[3px] bg-ops-red"
                  />
                )}
                <div className="flex items-center justify-between gap-1.5">
                  <div className="flex items-baseline gap-1.5">
                    <span className="text-[10px] font-bold text-ops-amber">
                      {district.id}
                    </span>
                    <strong className="text-[11px] text-[#eef1e6]">
                      {district.name ?? "unknown"}
                    </strong>
                  </div>
                  {threat && (
                    <span className="border border-[#b34d43] bg-[#6e2a24] px-1 text-[7px] font-bold tracking-[0.08em] text-[#ffd9d5]">
                      THREAT
                    </span>
                  )}
                </div>

                <div className="text-[8px] uppercase tracking-[0.04em] text-ops-dim">
                  {district.terrain ?? "unknown"} ·{" "}
                  {district.majority_group ?? "unknown"} · pop{" "}
                  {formatNumber(district.population)}
                </div>

                <div className="flex items-center gap-1.5 text-[8px] text-ops-dim">
                  <span className="w-7 shrink-0">SUP</span>
                  {district.support === null ? (
                    <span className="text-ops-dim">unknown</span>
                  ) : (
                    <>
                      <div
                        aria-hidden="true"
                        className="h-[5px] flex-1 overflow-hidden border border-[#2d3829] bg-[#0c100b]"
                      >
                        <i
                          className={`block h-full ${toneBarClass(
                            supportTone(district.support),
                          )}`}
                          style={{
                            width: `${Math.max(
                              0,
                              Math.min(100, district.support * 100),
                            )}%`,
                          }}
                        />
                      </div>
                      <b
                        className={`text-[9px] ${toneTextClass(
                          supportTone(district.support),
                        )}`}
                      >
                        {Math.round(district.support * 100)}%
                      </b>
                      <span className="text-[8px] text-[#c7d0bd]">
                        {supportLabel(district.support)}
                      </span>
                    </>
                  )}
                </div>

                <div className="flex justify-between gap-1 text-[8px] text-[#a5b19a]">
                  <span>POL {formatRatioPercent(district.police)}</span>
                  <span>ADM {formatRatioPercent(district.admin_presence)}</span>
                  <span>
                    ECON {formatNumber(district.economy, { maximumFractionDigits: 0 })}
                  </span>
                </div>

                <div className="mt-auto flex items-end justify-between gap-1.5 border-t border-dashed border-ops-line-2 pt-1">
                  <div className="flex flex-wrap gap-1">
                    {district.isr_weeks === null ? (
                      <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                        ISR unknown
                      </span>
                    ) : (
                      district.isr_weeks > 0 && (
                        <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                          ISR {district.isr_weeks}w
                        </span>
                      )
                    )}
                    {district.checkpoint === null ? (
                      <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                        CP unknown
                      </span>
                    ) : (
                      district.checkpoint === true && (
                        <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                          CP
                        </span>
                      )
                    )}
                    {district.wall === null ? (
                      <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                        WALL unknown
                      </span>
                    ) : (
                      district.wall === true && (
                        <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                          WALL
                        </span>
                      )
                    )}
                    {district.tribal_deal === null ? (
                      <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                        TRIBAL unknown
                      </span>
                    ) : (
                      district.tribal_deal !== "none" && (
                        <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                          TRIBAL {district.tribal_deal}
                        </span>
                      )
                    )}
                    {district.projects === null ? (
                      <span className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]">
                        PROJECTS unknown
                      </span>
                    ) : (
                      district.projects.map((project, index) => (
                        <span
                          key={`${project.kind}-${index}`}
                          title={`${project.status} · ${project.weeks_left}w left`}
                          className="border border-[#44523d] bg-[#121711] px-1 text-[7px] text-[#b8c4ad]"
                        >
                          {projectLabel(project)}
                        </span>
                      ))
                    )}
                  </div>

                  <div className="flex flex-wrap justify-end gap-1">
                    {districtCells.length === 0 ? (
                      <span className="text-[7px] text-ops-dim">
                        no known cells
                      </span>
                    ) : (
                      districtCells.map((cell) => (
                        <span
                          key={cell.id}
                          title={`${cell.id} · mode ${
                            cell.mode ?? "unknown"
                          } · strength ${cell.strength ?? "unknown"}`}
                          className="border border-[#4c5b44] px-1 text-[7px] text-[#adbaa2]"
                        >
                          {cell.id} · {cell.strength ?? "unknown"} ·{" "}
                          {cell.mode ? modeLabel(cell.mode) : "unknown"}
                        </span>
                      ))
                    )}
                  </div>
                </div>
              </button>
            );
          })}
        </div>
      )}

      <div className="border border-[#553328] bg-[#201612] px-2.5 py-1.5 text-[9px] leading-relaxed text-[#d5b6ae]">
        <span aria-hidden="true" className="text-ops-red">
          ▲
        </span>{" "}
        <b className="tracking-[0.06em] text-[#ff9d91]">THREAT FEED:</b>{" "}
        {threats.length > 0
          ? threats.map((threat) => threat.text).join(" ")
          : "No active threat report."}
      </div>
    </section>
  );
}
