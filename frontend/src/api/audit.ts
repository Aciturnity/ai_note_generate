import JSZip from 'jszip'
import { listFissionNotesByTask } from '@/api/fission'
import type { FissionNoteItem } from '@/api/fission'

function sanitizeName(name: string) {
  const n = (name || '').replace(/[\\/:*?"<>|]/g, ' ').trim()
  return n.length > 80 ? n.slice(0, 80) : n
}

function guessExt(url: string) {
  const m = url.match(/\.(jpg|jpeg|png|webp|gif)(\?|$)/i)
  return m ? m[1].toLowerCase() : 'webp'
}

async function fetchArrayBuffer(url: string) {
  try {
    console.info('fetchArrayBuffer', url)
    const resp = await fetch(url, { mode: 'cors', credentials: 'omit', cache: 'no-cache', referrerPolicy: 'no-referrer' as any })
    if (!resp.ok) throw new Error(String(resp.status))
    const buf = await resp.arrayBuffer()
    return buf
  } catch (e) {
    return null
  }
}

export async function downloadNotesZip(items: FissionNoteItem[], zipName?: string) {
  const zip = new JSZip()
  for (let idx = 0; idx < items.length; idx++) {
    const it = items[idx]
    const title = sanitizeName(it.title || `note_${it.id || idx + 1}`)
    const dirName = `${String(idx + 1).padStart(2, '0')}-${title}`
    const noteDir = zip.folder(dirName)!
    const imagesDir = noteDir.folder('images')!

    const content = (it.content || '').trim()
    const txt = `${title}\n\n${content}`
    noteDir.file('note.txt', txt)

    const imgs: any[] = Array.isArray(it.images) ? it.images : []
    const urls: string[] = imgs
      .map((e: any) => {
        if (!e) return ''
        if (typeof e === 'string') return e
        if (typeof e.url === 'string') return e.url
        if (typeof e.note_generate_37oss_img_url === 'string') return e.note_generate_37oss_img_url
        if (typeof e.src === 'string') return e.src
        return ''
      })
      .filter((u: string) => !!u)

    for (let i = 0; i < urls.length; i++) {
      const u = urls[i]
      const buf = await fetchArrayBuffer(u)
      const ext = guessExt(u)
      const fname = `${String(i + 1).padStart(2, '0')}.${ext}`
      if (buf) {
        imagesDir.file(fname, buf)
      } else {
        noteDir.file('failed_images.txt', `${u}\n`, { createFolders: false })
      }
    }
  }

  const blob = await zip.generateAsync({ type: 'blob', compression: 'DEFLATE', compressionOptions: { level: 6 } })
  const a = document.createElement('a')
  const url = URL.createObjectURL(blob)
  a.href = url
  a.download = zipName || 'notes.zip'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(url)
}

export async function downloadTaskNotesZip(taskId: string) {
  const resp = await listFissionNotesByTask(taskId)
  const items: FissionNoteItem[] = (resp.data.items || [])
  return downloadNotesZip(items, `task_${taskId}_notes.zip`)
}
