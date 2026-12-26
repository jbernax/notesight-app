/**
 * End-to-end test on the built site: node tests/e2e.mjs [chromium|firefox|webkit ...]
 * Checks that a score is read correctly, that nothing can leave the page, and that it works offline.
 */

import assert from 'node:assert/strict'
import { fileURLToPath } from 'node:url'
import { open, serve, transcribe } from './site.mjs'

const sample = fileURLToPath(new URL('../public/samples/ode_to_joy.png', import.meta.url))
// Ode to Joy, first eight bars, right hand
const MELODY = 'E4 E4 F4 G4 G4 F4 E4 D4 C4 C4 D4 E4 E4 D4 D4 E4 E4 F4 G4 G4 F4 E4 D4 C4 C4 D4 E4 D4 C4 C4'

const pitches = (xml) =>
  [...xml.matchAll(/<step>(\w)<\/step>[\s\S]*?<octave>(\d)<\/octave>/g)].map(([, step, octave]) => step + octave).join(' ')

async function check(browserName, site) {
  const { url } = site
  const { browser, context, page, requests, errors } = await open(browserName, url)
  try {
    assert.ok(await page.evaluate(() => crossOriginIsolated), 'the page must be isolated (multi-threading)')

    const attempts = await page.evaluate(async () => {
      const outcome = (promise) => promise.then(() => 'sent', () => 'blocked')
      return {
        otherSite: await outcome(fetch('https://example.org/?score=1', { mode: 'no-cors' })),
        upload: await outcome(fetch('.', { method: 'POST', body: 'score' })),
        beacon: await new Promise((resolve) => {
          const image = new Image()
          image.onload = () => resolve('sent')
          image.onerror = () => resolve('blocked')
          image.src = 'https://example.org/pixel.png?score=1'
        }),
      }
    })
    assert.deepEqual(attempts, { otherSite: 'blocked', upload: 'blocked', beacon: 'blocked' })
    const deliberate = errors.length

    // The connection drops while the reader downloads, as when a phone leaves the Wi-Fi
    Object.assign(site.faults, { pattern: /engine\/models\//, left: 8 })
    const { musicxml, name } = await transcribe(page, sample)
    assert.equal(site.faults.left, 0, 'some downloads must have been cut')
    assert.equal(name, 'ode_to_joy.musicxml')
    assert.equal(pitches(musicxml), MELODY)
    assert.match(musicxml, /<work-title>Ode to Joy</, 'the title must be read from the picture')
    // It is drawn just after the result appears. This fails if it never is.
    await page.locator('#score svg').first().waitFor({ timeout: 30_000 })

    for (const worker of page.workers().filter((w) => /worker/.test(w.url()))) {
      const outcome = await worker.evaluate(() => fetch('https://example.org/', { mode: 'no-cors' }).then(() => 'sent', () => 'blocked'))
      assert.equal(outcome, 'blocked', `${worker.url()} must not reach other sites`)
    }
    const outside = requests.filter((r) => !r.url.startsWith(url) && !/^(blob|data):/.test(r.url) && !r.url.includes('example.org'))
    assert.deepEqual(outside, [], 'the page must only load its own files')
    assert.deepEqual(requests.filter((r) => r.method !== 'GET' && !(r.method === 'POST' && r.url === url)), [])
    // Browsers log the requests this test blocks or cuts on purpose, each in its own words
    const expected = /example\.org|Failed to load resource|engine\/models\/|FetchEvent\.respondWith/
    assert.deepEqual(errors.slice(deliberate).filter((error) => !expected.test(error)), [])

    // WebKit's test build cannot go offline with a service worker
    if (browserName !== 'webkit') {
      await context.setOffline(true)
      await page.reload()
      await page.locator('#choose:visible').waitFor()
      assert.equal(pitches((await transcribe(page, sample)).musicxml), MELODY, 'it must work offline')
    }
    console.log(`${browserName}: ok`)
  } finally {
    await browser.close()
  }
}

const site = await serve()
try {
  const names = process.argv.slice(2)
  for (const name of names.length ? names : ['chromium']) await check(name, site)
} finally {
  await site.close()
}
