import { Link } from 'react-router-dom'
import { CheckCircle2, Star, Users } from 'lucide-react'
import type { ReactNode } from 'react'
import type { CourseCard as Course } from '@/types'
import { Badge, LevelBadge, clsx, fmt } from './ui'
import { CourseThumb, PartnerMark } from './visual'
import { TaxonomyLines } from './CourseTaxonomy'

export function StatusBadge({ status }: { status: Course['status'] }) {
  if (status === 'completed') return <Badge color="green"><CheckCircle2 />Completed</Badge>
  return null
}

/** Dòng meta chuẩn: cấp độ · rating · thời lượng · số người học hiện có (learners_count, đếm lượt Completed). */
export function CourseMeta({ course, className, learners = true }: { course: Course; className?: string; learners?: boolean }) {
  return (
    <div className={clsx('flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-slate-500', className)}>
      <LevelBadge level={course.level} />
      {course.rating != null && <span className="inline-flex items-center gap-1 font-semibold tnum text-ink"><Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" />{course.rating.toFixed(1)}</span>}
      {course.duration_hours != null && <span className="tnum">{fmt.hours(course.duration_hours)}</span>}
      {learners && course.learners_count != null && (
        <span className="inline-flex items-center gap-1 tnum" title={`${fmt.num(course.learners_count)} learners completed this course`}>
          <Users className="h-3.5 w-3.5 text-slate-400" />{fmt.compact(course.learners_count)} learners
        </span>
      )}
    </div>
  )
}

/** Thẻ khóa học: ảnh bìa → phân loại (lĩnh vực › lĩnh vực con · chuyên ngành) → đơn vị → tên → kỹ năng → rating · cấp độ. */
export function CourseCard({ course, top, footer, compact }: { course: Course; top?: ReactNode; footer?: ReactNode; compact?: boolean }) {
  return (
    <Link to={`/courses/${course.id}`}
      className="group flex flex-col overflow-hidden rounded-xl border border-slate-200 bg-white shadow-card transition-all duration-200 hover:-translate-y-0.5 hover:shadow-lift">
      <CourseThumb domain={course.domain} title={course.title} seed={course.id} className="h-32 shrink-0">
        <div className="absolute left-3 top-3 flex items-center gap-1.5">{top}<StatusBadge status={course.status} /></div>
      </CourseThumb>
      <div className="flex flex-1 flex-col p-4">
        <div className="mb-3 border-b border-slate-100 pb-3">
          <TaxonomyLines domain={course.domain} subdomain={course.subdomain} specialization={course.specialization} />
        </div>
        <p className="flex min-w-0 items-center gap-2 text-xs font-medium text-slate-600">
          <PartnerMark name={course.partner} className="h-5 w-5 text-[9px]" />
          <span className="truncate">{course.partner ?? '—'}</span>
        </p>
        <h3 className="mt-2 line-clamp-2 text-[15px] font-bold leading-snug text-ink group-hover:text-brand-700 group-hover:underline">{course.title}</h3>
        {!compact && course.skills.length > 0 && (
          <p className="mt-1.5 line-clamp-2 text-xs leading-relaxed text-slate-500"><b className="font-semibold text-slate-700">Skills you’ll gain:</b> {course.skills.slice(0, 4).join(', ')}</p>
        )}
        <div className="mt-auto pt-4">
          <CourseMeta course={course} className="flex-nowrap overflow-hidden" />
        </div>
        {footer && <div className="mt-4 border-t border-slate-100 pt-4">{footer}</div>}
      </div>
    </Link>
  )
}
