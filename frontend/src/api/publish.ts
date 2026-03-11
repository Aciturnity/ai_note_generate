import request from '@/utils/request'

export interface PublishRecordItem {
  id: number
  fission_id: number
  temporary_id: string
  publish_note_id?: string
  status: number
  created_at: string
  title?: string
  images?: string
  content?: string
  advertiser_id?: string
}

export interface PublishRecordListResponse {
  total: number
  items: PublishRecordItem[]
  page: number
  size: number
}

export function listPublishRecords(page: number, size: number) {
  return request.get<PublishRecordListResponse>('/publish-note/list', {
    params: { page, size }
  })
}

export function createPublishRecord(data: { fission_id: number, advertiser_id?: string }) {
  return request.post<{id: number, status: string}>('/publish-note/create', data)
}

export function updatePublishRecord(data: {
  fission_id: number, 
  temporary_id?: string, 
  advertiser_id?: string, 
  publish_note_id?: string,
  status?: number 
}) {
  return request.put<{id: number, status: string}>('/publish-note/update', data)
}
