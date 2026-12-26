/**
 * Joins eighth and shorter notes with beams, beat by beat, where nobody has, as the reader does
 * (reader/app/services/autobeamer.py). The screen doesn't need it, but exported files do.
 */

const LEVELS = ['eighth', '16th', '32nd', '64th', '128th']
/** The parts of a note that come after its beams. */
const AFTER_BEAMS = 'notations, lyric, play, listen'

type Note = { element: Element; onset: number; level: number; beamed: boolean }

const child = (parent: Element, name: string) => [...parent.children].find((one) => one.tagName === name)
const text = (parent: Element, name: string) => child(parent, name)?.textContent?.trim() || undefined
const whole = (value: string | null | undefined) => (/^\s*\d+\s*$/.test(value ?? '') ? Number(value) : 0)

export function addBeams(score: Document): void {
  for (const part of score.querySelectorAll('part')) {
    let divisions = 1
    let beats = 4
    let beatType = 4
    for (const measure of part.querySelectorAll(':scope > measure')) {
      const read = (path: string) => whole(measure.querySelector(`attributes > ${path}`)?.textContent)
      divisions = read('divisions') || divisions
      if (read('time > beats') && read('time > beat-type')) [beats, beatType] = [read('time > beats'), read('time > beat-type')]
      // In 6/8 and similar, a beat is three eighths
      const beat = beatType === 8 && beats % 3 === 0 ? (divisions * 3) / 2 : (divisions * 4) / beatType
      for (const voice of voices(measure)) beamVoice(voice, beat)
    }
  }
}

/** The notes of each voice and when they start. Of a chord only the first note counts, which carries the beam. */
function voices(measure: Element): Iterable<Note[]> {
  const found = new Map<string, Note[]>()
  let clock = 0
  for (const element of measure.children) {
    const duration = whole(text(element, 'duration'))
    if (element.tagName === 'backup') clock = Math.max(0, clock - duration)
    if (element.tagName === 'forward') clock += duration
    if (element.tagName !== 'note' || child(element, 'chord')) continue
    const grace = !!child(element, 'grace')
    const level = grace || child(element, 'rest') ? 0 : LEVELS.indexOf(text(element, 'type')?.toLowerCase() ?? '') + 1
    const key = `${text(element, 'staff') ?? 1}/${text(element, 'voice') ?? 1}`
    found.set(key, [...(found.get(key) ?? []), { element, onset: clock, level, beamed: !!child(element, 'beam') }])
    if (!grace) clock += duration
  }
  return found.values()
}

function beamVoice(notes: Note[], beat: number): void {
  for (let i = 0; i < notes.length; ) {
    if (notes[i].level === 0 || notes[i].beamed) {
      i++
      continue
    }
    const end = (Math.floor(notes[i].onset / beat) + 1) * beat
    let next = i
    while (next < notes.length && notes[next].onset < end && notes[next].level > 0 && !notes[next].beamed) next++
    // A beat that has beams already is as somebody wants it
    const taken = next < notes.length && notes[next].onset < end && notes[next].beamed
    if (!taken && next - i >= 2) beamGroup(notes.slice(i, next))
    i = next
  }
}

function beamGroup(notes: Note[]): void {
  const has = (i: number, level: number) => i >= 0 && i < notes.length && notes[i].level >= level
  notes.forEach(({ element, level }, i) => {
    for (let number = 1; number <= level; number++) {
      const before = has(i - 1, number)
      const after = has(i + 1, number)
      const beam = element.ownerDocument.createElement('beam')
      beam.setAttribute('number', String(number))
      beam.textContent = before && after ? 'continue' : before ? 'end' : after ? 'begin' : i > 0 ? 'backward hook' : 'forward hook'
      element.insertBefore(beam, [...element.children].find((one) => one.matches(AFTER_BEAMS)) ?? null)
    }
  })
}
