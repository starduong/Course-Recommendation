import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { Bookmark, PlayCircle } from 'lucide-react'
import { api } from '@/api/endpoints'
import { CourseCard } from '@/components/CourseCard'
import { Button, Card, CardSkeletonGrid, EmptyState, ErrorState, PageHeader, fmt } from '@/components/ui'
import { useCourseActions } from '@/hooks/useCourseActions'

export default function Saved() {
  const q = useQuery({ queryKey: ['saved'], queryFn: api.saved })
  const { enroll } = useCourseActions()
  return (
    <div>
      <PageHeader title="Saved" icon={<Bookmark />} description={q.data?.length ? `${q.data.length} courses` : undefined} />
      {q.isLoading ? <CardSkeletonGrid n={3} /> : q.isError ? <ErrorState error={q.error} onRetry={() => q.refetch()} /> : q.data!.length === 0 ? (
        <Card><EmptyState icon={<Bookmark />} title="No saved courses" description="Use the bookmark icon on any course to save it here."
          action={<Link to="/recommendations"><Button variant="outline" size="sm">Browse recommendations</Button></Link>} /></Card>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-3">
          {q.data!.map(({ course, saved_at }) => (
            <CourseCard key={course.id} course={course} compact footer={
              <div className="flex items-center justify-between gap-2 text-xs text-slate-400">
                <span className="tnum">Saved {fmt.date(saved_at)}</span>
                {!course.status && <Button size="sm" variant="outline" onClick={(e) => { e.preventDefault(); enroll.mutate({ id: course.id, status: 'in_progress' }) }}><PlayCircle className="h-3.5 w-3.5" />Start</Button>}
              </div>
            } />
          ))}
        </div>
      )}
    </div>
  )
}
