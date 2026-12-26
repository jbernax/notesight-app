import './style.css'
import { Cancelled, Engine, Interrupted, missingBytes, type Outcome, type Progress } from './engine/engine'
import { isolate } from './isolation'

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T
const megabytes = (bytes: number) => Math.round(bytes / 1e6)

// Set while a score is being read. If it is still there on the next visit, the browser closed
// the page, which on phones means it ran out of memory. It says nothing about the score.
const RUNNING = 'notesight-running'

const engine = new Engine()
let current: { name: string; outcome: Outcome } | null = null
let pageUrls: string[] = []

type View = 'choose' | 'working' | 'result'
function show(view: View): void {
  for (const id of ['choose', 'working', 'result'] as const) $(id).hidden = id !== view
}

function complain(message: string): void {
  $('problem').textContent = message
  $('problem').hidden = !message
}

const inPage = { page: 0, pages: 1 }
function describe({ stage, done, total }: Progress): { text: string; fraction: number | null } {
  const where = inPage.pages > 1 ? ` on page ${inPage.page + 1} of ${inPage.pages}` : ''
  switch (stage) {
    case 'downloading':
      return { text: `Downloading the reader: ${megabytes(done)} of ${megabytes(total)} MB. Only needed once.`, fraction: done / total }
    case 'starting':
      return { text: 'Starting the reader', fraction: null }
    case 'opening':
      return { text: 'Opening your score', fraction: null }
    case 'page':
      Object.assign(inPage, { page: Math.min(done, total - 1), pages: total })
      return done === total ? { text: 'Putting the score together', fraction: null } : { text: `Looking for music${where}`, fraction: null }
    case 'staves':
      return { text: `Finding the staves${where}`, fraction: null }
    case 'reading':
      return { text: `Reading staff ${done + 1} of ${total}${where}`, fraction: done / total }
    case 'text':
      return { text: `Reading titles and lyrics${where}`, fraction: null }
  }
}

function report(progress: Progress): void {
  const { text, fraction } = describe(progress)
  $('stage').textContent = text
  const bar = $<HTMLProgressElement>('bar')
  if (fraction === null) bar.removeAttribute('value')
  else bar.value = fraction
}

/** Photos are redrawn the right way up; that also drops the location and camera details in them. */
async function prepare(file: File): Promise<{ name: string; bytes: ArrayBuffer }> {
  const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
  if (file.type === 'application/pdf' || extension === 'pdf') return { name: 'score.pdf', bytes: await file.arrayBuffer() }
  if (['png', 'bmp', 'tiff'].includes(extension)) return { name: `score.${extension}`, bytes: await file.arrayBuffer() }
  if (extension === 'tif') return { name: 'score.tiff', bytes: await file.arrayBuffer() }
  const picture = await createImageBitmap(file).catch(() => {
    throw new Error('This file could not be opened. Choose a PDF or a picture such as JPG or PNG.')
  })
  const canvas = new OffscreenCanvas(picture.width, picture.height)
  canvas.getContext('2d')!.drawImage(picture, 0, 0)
  picture.close()
  return { name: 'score.png', bytes: await (await canvas.convertToBlob({ type: 'image/png' })).arrayBuffer() }
}

async function transcribe(file: File): Promise<void> {
  complain('')
  show('working')
  report({ stage: 'opening', done: 0, total: 0 })
  Object.assign(inPage, { page: 0, pages: 1 })
  const started = Date.now()
  const showElapsed = () => {
    const seconds = Math.floor((Date.now() - started) / 1000)
    $('elapsed').textContent = `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
  }
  showElapsed()
  const clock = setInterval(showElapsed, 1000)
  const awake = await navigator.wakeLock?.request('screen').catch(() => null)
  sessionStorage.setItem(RUNNING, '1')
  try {
    const { name, bytes } = await prepare(file)
    const outcome = await engine.transcribe(name, bytes, report)
    current = { name: file.name.replace(/\.[^.]+$/, ''), outcome }
    show('result')
    await present(outcome)
  } catch (error) {
    show('choose')
    if (!(error instanceof Cancelled)) complain(explain(error))
  } finally {
    sessionStorage.removeItem(RUNNING)
    clearInterval(clock)
    await awake?.release()
  }
}

function explain(error: unknown): string {
  if (error instanceof Interrupted) return 'The download was interrupted. Check your connection and try again: it picks up where it stopped.'
  const message = error instanceof Error ? error.message : String(error)
  if (/No sheet music staves/.test(message)) return 'No music staves were found in this file. Try a sharper or straighter picture.'
  if (/password-protected/.test(message)) return 'This PDF could not be opened. It may be damaged or protected with a password.'
  // Python errors end with the useful line
  const lastLine = message.trim().split('\n').pop() ?? message
  if (/memory|allocation/i.test(lastLine)) return 'This device ran out of memory. Try one page at a time, or use a computer.'
  return `The score could not be read: ${lastLine}`
}

async function present(outcome: Outcome): Promise<void> {
  pageUrls.forEach((url) => URL.revokeObjectURL(url))
  pageUrls = outcome.pages.map((page) => URL.createObjectURL(page))
  $('original').replaceChildren(
    ...pageUrls.map((url, i) => Object.assign(new Image(), { src: url, alt: `Original page ${i + 1}` })),
  )
  const skipped = outcome.skippedPages
  $('skipped').hidden = skipped.length === 0
  $('skipped').textContent = `No music found on ${skipped.length === 1 ? 'page' : 'pages'} ${skipped.join(', ')}, so ${skipped.length === 1 ? 'it was' : 'they were'} left out.`
  showDetails(outcome)

  const { OpenSheetMusicDisplay } = await import('opensheetmusicdisplay')
  $('score').replaceChildren()
  const display = new OpenSheetMusicDisplay($('score'), { backend: 'svg', autoResize: true })
  display.zoom = window.innerWidth < 700 ? 0.45 : 0.8
  try {
    await display.load(outcome.musicxml)
    display.render()
  } catch {
    $('score').textContent = 'The score was read, but it can’t be shown here. You can still download it.'
  }
}

function showDetails(outcome: Outcome): void {
  const rows: Record<string, string> = {
    'Time to start the reader': `${outcome.seconds.start.toFixed(1)} s`,
    'Time to read the score': `${outcome.seconds.transcribe.toFixed(1)} s for ${outcome.musicPages} page${outcome.musicPages === 1 ? '' : 's'}`,
    'Processor threads used': `${outcome.threads} of ${navigator.hardwareConcurrency}`,
    'Python memory': `${megabytes(outcome.pythonMemory)} MB`,
    Browser: navigator.userAgent,
  }
  $('details').replaceChildren(
    ...Object.entries(rows).flatMap(([term, value]) => [
      Object.assign(document.createElement('dt'), { textContent: term }),
      Object.assign(document.createElement('dd'), { textContent: value }),
    ]),
  )
}

function save(): void {
  if (!current) return
  const url = URL.createObjectURL(new Blob([current.outcome.musicxml], { type: 'application/vnd.recordare.musicxml+xml' }))
  Object.assign(document.createElement('a'), { href: url, download: `${current.name}.musicxml` }).click()
  setTimeout(() => URL.revokeObjectURL(url), 10_000)
}

function reset(): void {
  current = null
  pageUrls.forEach((url) => URL.revokeObjectURL(url))
  pageUrls = []
  $('original').replaceChildren()
  $('score').replaceChildren()
  show('choose')
}

async function main(): Promise<void> {
  if (!(await isolate())) {
    $('checking').hidden = true
    return complain(
      'This browser can’t run the reader here. Use an up-to-date Chrome, Edge, Firefox or Safari in a normal (not private) window, on an https address.',
    )
  }
  const input = $<HTMLInputElement>('file')
  const drop = $('drop')
  input.addEventListener('change', () => {
    const file = input.files?.[0]
    input.value = ''
    if (file) void transcribe(file)
  })
  for (const type of ['dragover', 'dragleave', 'drop'] as const) {
    drop.addEventListener(type, (event) => {
      event.preventDefault()
      drop.classList.toggle('over', type === 'dragover')
      const file = type === 'drop' ? event.dataTransfer?.files[0] : undefined
      if (file) void transcribe(file)
    })
  }
  $('sample').addEventListener('click', async () => {
    const picture = await fetch('samples/ode_to_joy.png')
    void transcribe(new File([await picture.blob()], 'ode_to_joy.png', { type: 'image/png' }))
  })
  $('cancel').addEventListener('click', () => engine.cancel())
  $('save').addEventListener('click', save)
  $('again').addEventListener('click', reset)
  $('copy').addEventListener('click', async () => {
    const lines = [...$('details').querySelectorAll('dt')].map((dt) => `${dt.textContent}: ${dt.nextElementSibling?.textContent}`)
    await navigator.clipboard.writeText(lines.join('\n'))
    $('copy').textContent = 'Copied'
  })

  if (sessionStorage.getItem(RUNNING)) {
    sessionStorage.removeItem(RUNNING)
    complain('The browser closed the page while it was reading a score. This device may not have enough memory: try one page at a time, or use a computer.')
  }
  const missing = await missingBytes()
  $('size').hidden = missing === 0
  $('size').textContent = `The first score also downloads the reader (${megabytes(missing)}\u00a0MB). It stays in this browser, so later scores start right away.`
  $('checking').hidden = true
  $('choose').hidden = false
}

main().catch((error) => {
  $('checking').hidden = true
  complain(error instanceof Error ? error.message : String(error))
})
