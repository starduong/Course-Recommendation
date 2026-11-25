import { useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/endpoints'
import { toApiError } from '@/api/client'
import { useToast } from './useToast'
import type { CourseStatus, InteractionStatus } from '@/types'

/** Các hành động tương tác với khóa học – gọi API thật và làm mới mọi dữ liệu liên quan. */
export function useCourseActions() {
  const qc = useQueryClient()
  const toast = useToast()
  const refresh = () => {
    for (const k of ['courses', 'course', 'saved', 'dashboard', 'recs', 'insights', 'myCourses', 'activity', 'search', 'representation', 'profile'])
      qc.invalidateQueries({ queryKey: [k] })
  }
  const onError = (e: unknown) => toast.error(toApiError(e).message)

  const toggleSave = useMutation({
    mutationFn: ({ id, saved }: { id: number; saved: boolean }) => (saved ? api.unsave(id) : api.save(id)),
    onSuccess: (_, v) => { toast.success(v.saved ? 'Đã bỏ lưu khóa học' : 'Đã lưu khóa học'); refresh() },
    onError,
  })
  const enroll = useMutation({
    mutationFn: ({ id, status, rating }: { id: number; status: CourseStatus; rating?: number | null }) => api.enroll(id, status, rating),
    onSuccess: (_, v) => { toast.success(v.status === 'completed' ? 'Đã đánh dấu hoàn thành – gợi ý sẽ được cập nhật' : 'Đã thêm vào khóa học đang học'); refresh() },
    onError,
  })
  const update = useMutation({
    mutationFn: ({ id, status, rating }: { id: number; status?: InteractionStatus; rating?: number }) => api.updateEnroll(id, { status, rating }),
    onSuccess: (_, v) => { toast.success(v.status === 'not_learned' ? 'Đã chuyển sang Not Learned – khóa học được loại khỏi lịch sử gợi ý' : 'Đã cập nhật'); refresh() },
    onError,
  })
  const remove = useMutation({
    mutationFn: (id: number) => api.unenroll(id),
    onSuccess: () => { toast.success('Đã xóa khỏi lịch sử học'); refresh() },
    onError,
  })
  return { toggleSave, enroll, update, remove }
}
