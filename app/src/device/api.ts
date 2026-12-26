/**
 * The screens ask for scores with web requests, as if there were a server. This answers them. The
 * scores are in the app's private folder, and the app reads them itself (android/core/…/Library.java).
 */

import { call } from './native'
import { prepare } from './prepare'
import { t } from '../i18n'
import { addBeams } from './beams'
import { updateMusicXmlTitle } from '../utils/musicxmlTitleUpdater'

type Answer = (parts: string[], init: RequestInit) => Promise<Response>

const body = (init: RequestInit) => JSON.parse(String(init.body)) as Record<string, any>
const withoutExtension = (name: string) => name.replace(/\.[^.]+$/, '')
const extension = (name: string) => name.slice(withoutExtension(name).length)
const bytes = (text: string) => new TextEncoder().encode(text)
const problem = (status: number, detail: string) => Response.json({ detail }, { status })

/** Why a score could not be read, from the names in Library.java and the messages of the reader. */
const REASONS: [RegExp, string][] = [
  [/^interrupted$/, 'interrupted'],
  [/^cancelled$/, 'cancelled'],
  [/^sourceGone$/, 'sourceGone'],
  [/^timeLimit$/, 'timeLimit'],
  [/^outOfMemory$|out of memory|not enough memory|MemoryError|allocation failed/i, 'outOfMemory'],
  [/no (music )?sta(ff|ves)|no music/i, 'noStaves'],
  [/could not be opened|damaged|password|not a valid|cannot identify|unsupported/i, 'badFile'],
]

function explain(reason: string): string {
  const known = REASONS.find(([pattern]) => pattern.test(reason))
  return known ? t(`device.${known[1]}`) : t('device.notRead', { reason })
}

type Score = { status: string; original_filename: string; error_message: string | null; pictures: number }

const describe = (score: Score) => ({ ...score, error_message: score.error_message && explain(score.error_message) })
const score = async (id: string) => (await (await call('score', { id })).json()) as Score

const music = async (id: string) => (await call('music', { id })).text()

async function read(file: File): Promise<Response> {
  const { name, bytes } = await prepare(file)
  return call('read', { fileName: file.name, sourceName: name }, bytes)
}

/** The music as it is stored: checked, and with beams. */
function toStore(text: string): Uint8Array<ArrayBuffer> {
  const score = new DOMParser().parseFromString(text, 'application/xml')
  if (!/^score-(partwise|timewise)$/.test(score.documentElement.nodeName)) throw new Error('This file could not be opened')
  addBeams(score)
  const start = text.trimStart().startsWith('<?xml') ? '' : '<?xml version="1.0" encoding="UTF-8"?>\n'
  return bytes(start + new XMLSerializer().serializeToString(score))
}

async function changeNotes(id: string, change: (notes: any[]) => any[]): Promise<void> {
  const { notes } = (await (await call('notes', { id })).json()) as { notes: any[] }
  await call('set-notes', { id }, bytes(JSON.stringify(change(notes))))
}

const ANSWERS: [method: string, path: RegExp, answer: Answer][] = [
  ['GET', /^\/api\/jobs$/, async () => Response.json(((await (await call('scores')).json()) as { scores: Score[] }).scores.map(describe))],
  ['GET', /^\/api\/jobs\/([^/]+)$/, async ([id]) => Response.json(describe(await score(id)))],
  ['GET', /^\/api\/jobs\/([^/]+)\/download$/, ([id]) => call('music', { id })],
  ['POST', /^\/api\/upload$/, (_, { body }) => read((body as FormData).get('file') as File)],
  ['POST', /^\/api\/jobs\/([^/]+)\/retry$/, ([id]) => call('retry', { id })],
  ['DELETE', /^\/api\/jobs\/([^/]+)$/, ([id]) => call('delete', { id })],
  [
    'POST',
    /^\/api\/jobs\/create$/,
    (_, init) => {
      const { title, musicxml } = body(init)
      return call('add', { fileName: `${title}.musicxml` }, toStore(musicxml))
    },
  ],
  ['PUT', /^\/api\/jobs\/([^/]+)$/, ([id], init) => call('set-music', { id }, toStore(body(init).musicxml))],
  [
    'PATCH',
    /^\/api\/jobs\/([^/]+)\/rename$/,
    async ([id], init) => {
      const title = String(body(init).title).trim()
      const { status, original_filename } = await score(id)
      if (status === 'completed') await call('set-music', { id }, bytes(updateMusicXmlTitle(await music(id), title)))
      return call('rename', { id, fileName: title + (extension(original_filename) || '.musicxml') })
    },
  ],
  ['GET', /^\/api\/jobs\/([^/]+)\/annotations$/, async ([id]) => Response.json(((await (await call('notes', { id })).json()) as { notes: object[] }).notes)],
  [
    'POST',
    /^\/api\/jobs\/([^/]+)\/annotations$/,
    async ([id], init) => {
      const now = new Date().toISOString()
      const note = { ...body(init), id: crypto.randomUUID(), job_id: id, author_name: '', is_resolved: false, created_at: now, updated_at: now }
      await changeNotes(id, (notes) => [...notes, note])
      return Response.json(note)
    },
  ],
  [
    'PATCH',
    /^\/api\/jobs\/([^/]+)\/annotations\/([^/]+)$/,
    async ([id, noteId], init) => {
      let changed: object | undefined
      await changeNotes(id, (notes) =>
        notes.map((note) => (note.id === noteId ? (changed = { ...note, ...body(init), updated_at: new Date().toISOString() }) : note)),
      )
      return changed ? Response.json(changed) : problem(404, 'This note is no longer there.')
    },
  ],
  [
    'DELETE',
    /^\/api\/jobs\/([^/]+)\/annotations\/([^/]+)$/,
    async ([id, noteId]) => {
      await changeNotes(id, (notes) => notes.filter((note) => note.id !== noteId))
      return Response.json({})
    },
  ],
]

export async function answer(path: string, init: RequestInit = {}): Promise<Response> {
  const { pathname } = new URL(path, location.origin)
  for (const [method, pattern, reply] of ANSWERS) {
    const found = method === (init.method ?? 'GET') && pattern.exec(pathname)
    if (!found) continue
    try {
      return await reply(found.slice(1), init)
    } catch (error) {
      const message = error instanceof Error ? error.message : String(error)
      return /^Not part of this app/.test(message) ? problem(404, message) : problem(400, explain(message))
    }
  }
  return problem(501, 'This app can’t do that.')
}

/** The pictures of a score's original pages. */
export async function originalPages(id: string): Promise<Blob[]> {
  const { pictures } = await score(id)
  return Promise.all(Array.from({ length: pictures }, async (_, i) => new Blob([await (await call('picture', { id, number: i + 1 })).blob()], { type: 'image/png' })))
}
