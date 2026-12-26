import { useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  Briefcase,
  ChevronDown,
  GraduationCap,
  Heart,
  History,
  Layers,
  ListChecks,
  TrendingUp,
  Trophy,
} from "lucide-react";
import type {
  ComponentKey,
  DisplayValue,
  MethodGroup,
  RecItem,
  RecMode,
  WhyKind,
  WhyLine,
} from "@/types";
import { Badge, clsx } from "./ui";
import { CourseMeta, StatusBadge } from "./CourseCard";
import { CourseThumb, PartnerMark } from "./visual";

/**
 * Màu định danh cho các thành phần – luôn đi kèm nhãn chữ. Markov / BGE-M3 / BM25 là 3 thành phần của công thức λ;
 * NCF là chế độ CF riêng.
 */
export const COMP_COLOR: Record<ComponentKey, string> = {
  markov: "#7c4dbd",
  ncf: "#eda100",
  lexical: "#2a78d6",
  semantic: "#eb6834",
};
export const COMP_SHORT: Record<ComponentKey, string> = {
  markov: "Markov",
  ncf: "NCF",
  lexical: "Lexical (BM25)",
  semantic: "Semantic (BGE-M3)",
};
export const GROUP_COLOR: Record<MethodGroup, string> = {
  sequence: "#7c4dbd",
  cf: "#eda100",
  lexical: "#2a78d6",
  semantic: "#eb6834",
};
export const GROUP_LABEL: Record<MethodGroup, string> = {
  sequence: "Sequence (Markov)",
  cf: "Collaborative",
  lexical: "Lexical",
  semantic: "Semantic",
};
export const MODE_LABEL: Record<RecMode, string> = {
  hybrid: "Hybrid",
  markov: "Markov",
  lexical: "Lexical",
  semantic: "Semantic",
};

export function CompDot({
  c,
  className,
}: {
  c: ComponentKey;
  className?: string;
}) {
  return (
    <span
      className={clsx("inline-block h-2 w-2 shrink-0 rounded-full", className)}
      style={{ background: COMP_COLOR[c] ?? "#94a3b8" }}
    />
  );
}

/**
 * Thẻ gợi ý: badge trên thẻ; mục "Why this course" chỉ gồm "System evidence" – các câu giải thích engine sinh theo
 * tình huống người học (hồ sơ, khóa đã học, kỹ năng tiên quyết, chuỗi, độ phổ biến).
 */
export function RecommendationCard({ item }: { item: RecItem; showTech?: boolean }) {
  const [open, setOpen] = useState(false);
  const c = item.course;
  return (
    <article className="animate-fade-in overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card transition-shadow hover:shadow-pop">
      <div className="flex gap-4 p-4 sm:gap-5">
        <Link
          to={`/courses/${c.id}`}
          className="hidden shrink-0 sm:block"
          tabIndex={-1}
          aria-hidden
        >
          <CourseThumb
            domain={c.domain}
            title={c.title}
            seed={c.id}
            className="h-[104px] w-36 rounded-lg"
          ></CourseThumb>
        </Link>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="mb-1 flex min-w-0 items-center gap-2 text-xs font-medium text-slate-600">
                <PartnerMark name={c.partner} className="h-5 w-5 text-[9px]" />
                <span className="truncate">
                  {c.partner}
                  {c.series && (
                    <span className="text-slate-400">
                      {" "}
                      · {c.series} {c.series_order}
                    </span>
                  )}
                </span>
              </p>
              <Link
                to={`/courses/${c.id}`}
                className="text-base font-bold leading-snug text-ink hover:text-brand-700 hover:underline"
              >
                {c.title}
              </Link>
              {/* tài khoản trống: số lượt học đã hiện dưới #N → không lặp lại trên dòng meta */}
              <CourseMeta course={c} className="mt-1.5" learners={item.display_value?.kind !== "learners"} />
            </div>
            <div className="flex shrink-0 flex-col items-center gap-1">
              <span
                className="flex h-12 w-12 items-center justify-center rounded-full border-[3px] border-emerald-500 bg-white text-[15px] font-extrabold tnum text-emerald-700"
                title={`Rank #${item.rank}`}
                aria-label={`Rank ${item.rank}`}
              >
                #{item.rank}
              </span>
              {item.display_value?.kind === "learners" && <RankValue v={item.display_value} />}
            </div>
          </div>

          <div className="mt-4 flex flex-wrap items-center gap-1.5">
            <StatusBadge status={c.status} />
            {item.missing_prerequisite_skills.length > 0 && (
              <span title={item.missing_prerequisite_skills.join(", ")}>
                <Badge color="amber">
                  <AlertCircle />
                  {item.missing_prerequisite_skills.length} prerequisite skill
                  {item.missing_prerequisite_skills.length > 1 && "s"}
                </Badge>
              </span>
            )}
            {item.interests_matched.slice(0, 3).map((s) => (
              <Badge key={s}>{s}</Badge>
            ))}
            {item.interests_matched.length > 3 && (
              <span className="text-xs text-slate-400">
                +{item.interests_matched.length - 3}
              </span>
            )}
            <button
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              className="ml-auto inline-flex items-center gap-1 rounded-md px-2 py-1 text-[13px] font-semibold text-brand-600 transition-colors hover:bg-brand-50 hover:text-brand-800"
            >
              Why this course
              <ChevronDown
                className={clsx(
                  "h-4 w-4 transition-transform",
                  open && "rotate-180",
                )}
              />
            </button>
          </div>
        </div>
      </div>

      {open && (
        <div className="animate-fade-in border-t border-slate-100 bg-brand-50/40 px-5 py-5 sm:pl-[180px]">
          <p className="mb-3 text-xs font-medium text-slate-500">System evidence</p>
          <WhyList lines={item.why ?? []} />
        </div>
      )}
    </article>
  );
}

/** Số lượt học dưới #N – chỉ khi tài khoản trống (xếp theo độ phổ biến); điểm của mô hình không hiển thị trên thẻ. */
function RankValue({ v }: { v: DisplayValue }) {
  return (
    <span
      className="whitespace-nowrap text-center text-[11px] leading-tight text-slate-500"
      title="Thứ tự theo số lượt học (tài khoản chưa có hồ sơ / lịch sử)"
    >
      <b className="font-semibold tnum text-slate-800">{v.value.toLocaleString("en-US")}</b>
      <br />
      learners
    </span>
  );
}

const WHY_ICON: Record<WhyKind, typeof GraduationCap> = {
  score: Trophy,
  popularity: TrendingUp,
  field: GraduationCap,
  career: Briefcase,
  interests: Heart,
  history: History,
  prereq: ListChecks,
  series: Layers,
};

/** Câu giải thích của engine: mỗi dòng = nhãn + 1 câu; dòng tiên quyết / chuỗi có trạng thái đã / chưa đáp ứng. */
export function WhyList({ lines }: { lines: WhyLine[] }) {
  if (!lines.length) return <p className="text-[13px] text-slate-400">Không có giải thích cho khóa này.</p>;
  return (
    <ul className="space-y-2.5">
      {lines.map((l, i) => {
        const Icon = WHY_ICON[l.kind] ?? Layers;
        const warn = l.ok === false;
        return (
          <li key={i} className="flex items-start gap-3 text-[13px] leading-relaxed">
            <span
              className={clsx(
                "mt-0.5 inline-flex h-6 w-6 shrink-0 items-center justify-center rounded-md",
                warn ? "bg-amber-100 text-amber-700" : l.ok ? "bg-emerald-100 text-emerald-700" : "bg-white text-brand-600 ring-1 ring-slate-200",
              )}
            >
              <Icon className="h-3.5 w-3.5" />
            </span>
            <div className="min-w-0">
              <p className="text-slate-600">
                <span className={clsx("mr-1.5 font-semibold", warn ? "text-amber-800" : "text-slate-800")}>{l.label}:</span>
                {l.text}
              </p>
              {typeof l.evidence?.beat_percent === "number" && <MetricBar ev={l.evidence} />}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/**
 * Con số của câu hồ sơ (ngành / nghề / sở thích) – câu chỉ nêu mức bằng chữ, số nằm ở thanh này:
 *   BGE-M3 (Hybrid, Semantic): thanh = cosine trên thang 0–1, kèm "cosine BGE-M3 0.54";
 *   BM25 (Lexical): điểm BM25 không có trần → thanh = điểm / điểm của khóa khớp nhất, kèm "điểm BM25 53.09".
 */
function MetricBar({ ev }: { ev: Record<string, unknown> }) {
  const cos = typeof ev.cosine === "number" ? ev.cosine : null;
  const bm = typeof ev.bm25 === "number" ? ev.bm25 : null;
  const bmMax = typeof ev.bm25_max === "number" ? ev.bm25_max : null;
  const m =
    cos !== null
      ? { frac: cos, label: "cosine BGE-M3", value: cos, tip: "Cosine BGE-M3 giữa hồ sơ của bạn và nội dung khóa (thang 0–1)" }
      : bm !== null && bmMax
        ? { frac: bm / bmMax, label: "điểm BM25", value: bm, tip: "Thanh = điểm BM25 của khóa này so với khóa khớp từ khóa nhất" }
        : null;
  if (!m) return null;
  const pct = Math.max(0, Math.min(1, m.frac)) * 100;
  return (
    <div className="mt-1.5 flex items-center gap-2 text-[11px] text-slate-500" title={m.tip}>
      <div className="relative h-1.5 w-36 overflow-hidden rounded-full bg-slate-200">
        <div className="absolute inset-y-0 left-0 rounded-full bg-brand-500" style={{ width: `${pct}%` }} />
      </div>
      <span>
        {m.label} <b className="font-semibold tnum text-slate-700">{m.value.toFixed(2)}</b>
      </span>
    </div>
  );
}
