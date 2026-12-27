/**
 * Goes through the app on a computer: npm test
 * Needs `npm run build` here and `npm run build:app` in ../browser. Chromium takes the place of
 * Android's web view, and DevServer.java that of the app (../android/core).
 * SCREENSHOTS=folder keeps pictures of the screens and the exported files.
 */

import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { copyFile, readFile } from 'node:fs/promises'
import { basename } from 'node:path'
import { createInterface } from 'node:readline'
import { fileURLToPath } from 'node:url'
import { chromium, type Page } from 'playwright'

const path = (relative: string) => fileURLToPath(new URL(relative, import.meta.url))
const sample = path('../../browser/public/samples/ode_to_joy.png')
const folder = process.env.SCREENSHOTS

const server = spawn('./gradlew', ['--quiet', '--console=plain', ':core:devServer'], {
  cwd: path('../../android'),
  stdio: ['ignore', 'pipe', 'inherit'],
  detached: true,
})
const lines: string[] = []
const url = await new Promise<string>((resolve, reject) => {
  createInterface(server.stdout).on('line', (line) => {
    if (line.startsWith('http:')) resolve(line)
    else if (line) lines.push(line)
  })
  server.on('exit', (code) => reject(new Error(`The stand-in for the app stopped (${code})`)))
})

/** The file the page hands to Android after this action, and what Android should do with it. */
async function handedOver(action: () => Promise<void>, verb: string, name: string): Promise<Buffer> {
  const before = lines.length
  await action()
  for (let i = 0; lines.length === before; i++) {
    assert.ok(i < 300, `nothing to ${verb} came for ${name}`)
    await new Promise((resolve) => setTimeout(resolve, 100))
  }
  const line = lines[lines.length - 1]
  const file = line.slice(line.indexOf('/', verb === 'share' ? line.lastIndexOf(' /') : 0))
  assert.ok(line.startsWith(`${verb} `) && basename(file) === name, line)
  if (folder) await copyFile(file, `${folder}/${verb}-${name}`)
  return readFile(file)
}

const browser = await chromium.launch(process.env.CHROMIUM ? { executablePath: process.env.CHROMIUM } : {})
try {
  const context = await browser.newContext({ viewport: { width: 412, height: 860 }, isMobile: true, hasTouch: true })
  const problems: string[] = []
  context.on('request', (request) => {
    // Nothing may be requested from elsewhere
    if (!/^(blob|data):/.test(request.url()) && !request.url().startsWith(url)) problems.push(`asked for ${request.url()}`)
  })
  context.on('response', (response) => {
    if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`)
  })
  const open = async (address: string): Promise<Page> => {
    const page = await context.newPage()
    page.on('pageerror', (error) => problems.push(error.message))
    page.on('console', (message) => message.type() === 'error' && problems.push(message.text()))
    await page.goto(url + address)
    return page
  }
  /** The app opens this page out of sight for each score that waits. */
  const read = async () => {
    const reader = await open('reader.html')
    for (let i = 0; (await scores()).some((score: { status: string }) => score.status === 'processing'); i++) {
      assert.ok(i < 200, 'the score was not read')
      await page.waitForTimeout(500)
    }
    await reader.close()
  }
  const page = await open('')
  const back = () => page.evaluate(() => window.notesightBack!())
  const picture = async (name: string) => folder && page.screenshot({ path: `${folder}/${name}.png` })
  const scores = () => page.evaluate(async () => (await (await fetch('/native/scores')).json()).scores)
  const music = (id: string) =>
    page.evaluate(async (id) => (await fetch('/native/music', { headers: { 'X-Call': JSON.stringify({ id }) } })).text(), id)
  const more = async (item: string) => {
    await page.locator('.mobile-more-btn').click()
    await page.locator('.mobile-dropdown-item', { hasText: item }).click()
  }

  // What version 0.2 left behind goes away when the app opens
  const kept = () => page.evaluate(async () => (await indexedDB.databases()).map((database) => database.name))
  await page.evaluate(() => new Promise<void>((resolve, reject) => {
    const old = indexedDB.open('notesight_offline_db')
    old.onupgradeneeded = () => old.result.createObjectStore('scores').put('<score-partwise/>', 'deleted score')
    old.onsuccess = () => (old.result.close(), resolve())
    old.onerror = () => reject(old.error)
  }))
  assert.deepEqual(await kept(), ['notesight_offline_db'])
  await page.reload()
  for (let i = 0; (await kept()).length > 0; i++) {
    assert.ok(i < 50, 'the old copies must be deleted')
    await page.waitForTimeout(100)
  }

  // Read a picture
  await page.locator('nav button').nth(1).click()
  await picture('new-score')
  await page.locator('.mobile-create-card input[type=file]').setInputFiles(sample)
  await page.locator('.device-progress').waitFor()
  // The page people see can go away meanwhile
  await page.reload()
  await page.locator('.device-progress').waitFor()
  await read()
  await page.locator('.mobile-play-btn').waitFor()
  const [{ id, status, page_count }] = await scores()
  assert.deepEqual([status, page_count], ['completed', 1])
  assert.match(await music(id), /<work-title>Ode to Joy</)

  // Play it
  await page.locator('.mobile-play-btn').click()
  await page.locator('text=M.2/8').waitFor({ timeout: 8000 })
  await picture('playing')
  await page.locator('.mobile-play-btn').click()

  // Files
  const pdf = await handedOver(() => more('Export PDF'), 'save', 'ode_to_joy.pdf')
  assert.equal(pdf.subarray(0, 5).toString(), '%PDF-')
  const midi = await handedOver(() => more('Export MIDI'), 'save', 'ode_to_joy.mid')
  assert.equal(midi.subarray(0, 4).toString(), 'MThd')
  assert.match((await handedOver(() => more('Export MusicXML'), 'save', 'ode_to_joy.musicxml')).toString(), /<score-partwise/)
  await handedOver(() => more('Print'), 'print', 'ode_to_joy.pdf')
  await more('Share')
  await picture('share')
  await handedOver(() => page.locator('.share-card .kind').first().click(), 'share', 'ode_to_joy.pdf')
  await page.locator('.mobile-expand-btn').click()
  await picture('practice')
  const audio = await handedOver(() => page.locator('.export-action-btn').click(), 'save', 'ode_to_joy_audio_mix.wav')
  assert.equal(audio.subarray(0, 4).toString(), 'RIFF')
  await page.locator('.rehearsal-action-btn').click()
  await picture('rehearsal')
  await page.keyboard.press('Escape')
  await page.locator('.mobile-expand-btn').click()

  // Edit it
  await page.locator('.studio-mode-btn').click()
  await page.locator('.primary-save-btn').waitFor()
  await page.locator('.stepper-action-btn', { hasText: '+1' }).click()
  await picture('editor')
  assert.equal(await back(), true)
  await page.locator('.unsaved-modal-backdrop').waitFor()
  assert.equal(await back(), true)
  await page.locator('.unsaved-modal-backdrop').waitFor({ state: 'detached' })
  const before = await music(id)
  await page.locator('.primary-save-btn').click()
  await page.waitForTimeout(500)
  assert.notEqual(await music(id), before)
  await page.locator('.header-action-btn', { hasText: 'Original' }).or(page.locator('[aria-label="Review Original"], [title="Review Original"]')).first().click()
  await page.locator('.original-pictures img').waitFor()
  await picture('original')
  assert.equal(await back(), true)
  assert.equal(await back(), true)
  await page.locator('.mobile-play-btn').waitFor()
  assert.equal(await back(), true)

  // Settings, in another language
  await page.locator('nav button').nth(2).click()
  await page.locator('.setting-select').first().selectOption('es')
  await page.locator('.about').scrollIntoViewIfNeeded()
  await page.locator('.about', { hasText: 'Sobre esta aplicación' }).waitFor()
  await picture('settings')
  await page.locator('.setting-select').first().selectOption('en')
  assert.equal(await back(), true)

  // Two scores wait for their turn; the first can't be read
  const choose = async (file: string | { name: string; mimeType: string; buffer: Buffer }) => {
    await page.locator('nav button').nth(1).click()
    await page.locator('.mobile-create-card input[type=file]').setInputFiles(file)
    await page.locator('.device-progress').waitFor()
  }
  // Saving takes a while on some phones, and the second one is chosen meanwhile
  await page.route('**/native/read', async (route) => {
    await new Promise((resolve) => setTimeout(resolve, 1500))
    await route.continue()
  })
  await choose({ name: 'broken.pdf', mimeType: 'application/pdf', buffer: Buffer.from('not a PDF') })
  await choose(sample)
  for (let i = 0; (await scores()).length < 3; i++) {
    assert.ok(i < 100, 'both scores must be kept')
    await page.waitForTimeout(100)
  }
  await page.locator('.status-card', { hasText: 'Queued' }).waitFor()
  await picture('queue')
  await read()
  await page.locator('.job-error, .library-card, body', { hasText: 'could not be opened' }).first().waitFor()
  await picture('failed')
  await read()
  await page.locator('.mobile-play-btn').waitFor()
  assert.deepEqual((await scores()).map((score: { status: string }) => score.status), ['completed', 'failed', 'completed'])
  assert.equal(await back(), true)

  // A score from a MusicXML file
  await page.locator('nav button').nth(1).click()
  await page.locator('.mobile-create-card input[type=file]').setInputFiles(path('../public/samples/twinkle.musicxml'))
  await page.locator('.mobile-play-btn').waitFor()
  assert.equal(await back(), true)

  // A score from scratch opens in the editor
  await page.locator('nav button').nth(1).click()
  await page.getByText('Create Score', { exact: true }).first().click()
  await page.locator('.modal-card input.form-input').first().fill('Waltz & more')
  await page.locator('.modal-card .time-card', { hasText: '3/4' }).click()
  await page.locator('.modal-card .create-btn').click()
  await page.locator('.primary-save-btn').waitFor()
  await page.locator('.score-loading').waitFor({ state: 'detached' })
  await picture('created')
  const [created] = await scores()
  assert.match(await music(created.id), /<work-title>Waltz &amp; more<[\s\S]*<beats>3</)
  assert.equal(await back(), true)
  await page.locator('.mobile-play-btn').waitFor()
  assert.equal(await back(), true)

  // Rename and delete
  await page.locator('nav button').nth(0).click()
  await page.locator('.rename-chip').first().click()
  await page.locator('.rename-modal-input').fill('Étoile «1/2»')
  await page.locator('.confirm-save-btn').click()
  await page.locator('text=Étoile «1/2»').first().waitFor()
  await picture('library')
  while ((await scores()).length > 0) {
    const count = (await scores()).length
    await page.locator('.delete-chip').first().click()
    await page.locator('.confirm-modal-footer .confirm-btn:not(.cancel-btn)').click()
    for (let i = 0; (await scores()).length === count; i++) {
      assert.ok(i < 50, 'the score was not deleted')
      await page.waitForTimeout(100)
    }
  }
  assert.equal(await back(), false)

  assert.deepEqual(problems, [])
  console.log('app on the phone: ok')
} finally {
  await browser.close()
  process.kill(-server.pid!)
}
