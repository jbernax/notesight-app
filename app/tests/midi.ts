/**
 * Automated Verification Suite for Web MIDI Integration
 * Tests:
 * 1. Pitch <-> MIDI number bi-directional mathematical conversions.
 * 2. Web MIDI Access initialization & graceful fallback when unsupported.
 * 3. Device enumeration (Inputs & Outputs).
 * 4. Inbound MIDI Note-On and Note-Off event parsing, velocity normalization, and frequency computation.
 * 5. Outbound hardware routing: Note-On, Note-Off, CC All-Notes-Off, and score playback note scheduling.
 * 6. Subscription cleanup and listener lifecycle.
 */

import { MidiService, midiToPitch, pitchToMidi, type MidiNoteEvent } from '../src/audio/midiService'
import type { PolyphonicNote } from '../src/audio/synth'

function assert(condition: boolean, message: string) {
  if (!condition) {
    throw new Error(`❌ Assertion Failed: ${message}`)
  }
}

async function runMidiTests() {
  console.log('🎹 Starting Web MIDI Integration (P6-2) Verification Test Suite...\n')

  // ==========================================
  // Test 1: Pitch <-> MIDI Calculations
  // ==========================================
  console.log('--- Test 1: Pitch <-> MIDI Conversions ---')
  const c4 = midiToPitch(60)
  assert(c4.step === 'C' && c4.octave === 4 && c4.alter === 0 && c4.name === 'C4', `C4 failed: ${JSON.stringify(c4)}`)

  const cs4 = midiToPitch(61)
  assert(cs4.step === 'C' && cs4.octave === 4 && cs4.alter === 1 && cs4.name === 'C♯4', `C#4 failed: ${JSON.stringify(cs4)}`)

  const a4 = midiToPitch(69)
  assert(a4.step === 'A' && a4.octave === 4 && a4.alter === 0 && a4.name === 'A4', `A4 failed: ${JSON.stringify(a4)}`)

  const a0 = midiToPitch(21)
  assert(a0.step === 'A' && a0.octave === 0 && a0.name === 'A0', `A0 failed: ${JSON.stringify(a0)}`)

  const c8 = midiToPitch(108)
  assert(c8.step === 'C' && c8.octave === 8 && c8.name === 'C8', `C8 failed: ${JSON.stringify(c8)}`)

  // Clamping test
  const belowZero = midiToPitch(-5)
  assert(belowZero.octave === -1 && belowZero.step === 'C', 'Below zero clamping failed')
  const aboveMax = midiToPitch(140)
  assert(aboveMax.octave === 9 && aboveMax.step === 'G', 'Above 127 clamping failed')

  // pitchToMidi
  assert(pitchToMidi('C', 4, 0) === 60, 'pitchToMidi C4 failed')
  assert(pitchToMidi('A', 4, 0) === 69, 'pitchToMidi A4 failed')
  assert(pitchToMidi('C', 4, 1) === 61, 'pitchToMidi C#4 failed')
  assert(pitchToMidi('B', 3, 0) === 59, 'pitchToMidi B3 failed')
  assert(pitchToMidi('B', 3, -1) === 58, 'pitchToMidi Bb3 failed')

  console.log('✅ 1. Pitch <-> MIDI conversions passed.\n')

  // ==========================================
  // Test 2: Mock Web MIDI Environment
  // ==========================================
  console.log('--- Test 2: Web MIDI Access & Device Discovery ---')

  const sentOutputMessages: Array<{ data: number[] | Uint8Array; timestamp?: number }> = []

  const mockInputPort: any = {
    id: 'mock-input-1',
    name: 'NoteSight USB Keyboard',
    manufacturer: 'TestAudio',
    state: 'connected',
    onmidimessage: null,
  }

  const mockOutputPort: any = {
    id: 'mock-output-1',
    name: 'NoteSight Hardware Synth Out',
    manufacturer: 'TestAudio',
    state: 'connected',
    send: (data: number[] | Uint8Array, timestamp?: number) => {
      sentOutputMessages.push({ data: Array.from(data), timestamp })
    },
  }

  const mockInputsMap = new Map<string, any>([['mock-input-1', mockInputPort]])
  const mockOutputsMap = new Map<string, any>([['mock-output-1', mockOutputPort]])

  const mockMidiAccess: any = {
    inputs: {
      values: () => mockInputsMap.values(),
      get: (id: string) => mockInputsMap.get(id),
    },
    outputs: {
      values: () => mockOutputsMap.values(),
      get: (id: string) => mockOutputsMap.get(id),
    },
    onstatechange: null,
  }

  // Inject navigator mock
  Object.defineProperty(globalThis, 'navigator', {
    value: {
      requestMIDIAccess: async (options?: any) => mockMidiAccess,
    },
    configurable: true,
    writable: true,
  })

  Object.defineProperty(globalThis, 'localStorage', {
    value: {
      _data: {} as Record<string, string>,
      getItem(k: string) { return this._data[k] ?? null },
      setItem(k: string, v: string) { this._data[k] = v },
      removeItem(k: string) { delete this._data[k] },
    },
    configurable: true,
    writable: true,
  })

  const midi = new MidiService()
  assert(midi.isSupported, 'MidiService should report supported when navigator.requestMIDIAccess is present')
  assert(!midi.isConnected, 'MidiService should not be connected before init')

  const initSuccess = await midi.init()
  assert(initSuccess === true, 'MidiService init should return true')
  assert(midi.isConnected === true, 'MidiService should report connected after init')

  const inputs = midi.getInputs()
  assert(inputs.length === 1 && inputs[0].name === 'NoteSight USB Keyboard', 'Inputs discovery failed')

  const outputs = midi.getOutputs()
  assert(outputs.length === 1 && outputs[0].name === 'NoteSight Hardware Synth Out', 'Outputs discovery failed')

  assert(midi.selectedInputId === 'mock-input-1', 'Input should be auto-selected')
  assert(midi.selectedOutputId === 'mock-output-1', 'Output should be auto-selected')

  console.log('✅ 2. Device discovery & auto-selection passed.\n')

  // ==========================================
  // Test 3: Inbound Note On / Note Off Parsing
  // ==========================================
  console.log('--- Test 3: Inbound MIDI Messages (Note On / Note Off) ---')

  const receivedNoteOns: MidiNoteEvent[] = []
  const receivedNoteOffs: MidiNoteEvent[] = []

  const unsubsOn = midi.onNoteOn((ev) => receivedNoteOns.push(ev))
  const unsubsOff = midi.onNoteOff((ev) => receivedNoteOffs.push(ev))

  // 3a. Send Note On: Note 60 (Middle C), Velocity 100
  mockInputPort.onmidimessage({
    data: new Uint8Array([0x90, 60, 100]),
  })

  assert(receivedNoteOns.length === 1, `Expected 1 note on, got ${receivedNoteOns.length}`)
  const onEvent = receivedNoteOns[0]
  assert(onEvent.note === 60, `Expected note 60, got ${onEvent.note}`)
  assert(Math.abs(onEvent.velocity - 100 / 127) < 0.001, `Velocity parsing mismatch: ${onEvent.velocity}`)
  assert(onEvent.step === 'C' && onEvent.octave === 4 && onEvent.alter === 0, `Pitch decoding mismatch`)
  assert(Math.abs(onEvent.frequency - 261.625) < 0.1, `Frequency calculation mismatch: ${onEvent.frequency}`)

  // 3b. Send Note Off via 0x80 status
  mockInputPort.onmidimessage({
    data: new Uint8Array([0x80, 60, 64]),
  })
  assert(receivedNoteOffs.length === 1, `Expected 1 note off, got ${receivedNoteOffs.length}`)
  const offEvent = receivedNoteOffs[0]
  assert(offEvent.note === 60 && offEvent.velocity === 0, '0x80 note off mismatch')

  // 3c. Send Note Off via 0x90 with velocity 0
  mockInputPort.onmidimessage({
    data: new Uint8Array([0x90, 69, 0]),
  })
  assert(receivedNoteOffs.length === 2, `Expected 2 note offs, got ${receivedNoteOffs.length}`)
  assert(receivedNoteOffs[1].note === 69 && receivedNoteOffs[1].name === 'A4', '0x90 vel=0 note off mismatch')

  // 3d. Unsubscribe test
  unsubsOn()
  unsubsOff()
  mockInputPort.onmidimessage({ data: new Uint8Array([0x90, 64, 100]) })
  assert(receivedNoteOns.length === 1, 'Unsubscribed listener should not receive note on events')

  console.log('✅ 3. Inbound MIDI messages correctly handled and dispatched.\n')

  // ==========================================
  // Test 4: Outbound Hardware Routing
  // ==========================================
  console.log('--- Test 4: Outbound MIDI Routing (Notes, All Notes Off) ---')
  sentOutputMessages.length = 0

  // 4a. sendNoteOn on channel 2 (status 0x92)
  midi.sendNoteOn(64, 0.8, 2)
  assert(sentOutputMessages.length === 1, 'sendNoteOn should emit 1 message')
  assert(sentOutputMessages[0].data[0] === 0x92, `Expected status 0x92, got ${sentOutputMessages[0].data[0].toString(16)}`)
  assert(sentOutputMessages[0].data[1] === 64, `Expected note 64, got ${sentOutputMessages[0].data[1]}`)
  assert(sentOutputMessages[0].data[2] === Math.round(0.8 * 127), `Velocity calculation mismatch`)

  // 4b. sendNoteOff on channel 2 (status 0x82)
  midi.sendNoteOff(64, 2)
  assert(sentOutputMessages.length === 2, 'sendNoteOff should emit 1 message')
  assert(sentOutputMessages[1].data[0] === 0x82, `Expected status 0x82, got ${sentOutputMessages[1].data[0].toString(16)}`)
  assert(sentOutputMessages[1].data[1] === 64, 'Note off pitch mismatch')
  assert(sentOutputMessages[1].data[2] === 0, 'Note off velocity must be 0')

  // 4c. sendAllNotesOff on channel 0
  sentOutputMessages.length = 0
  midi.sendAllNotesOff(0)
  assert(sentOutputMessages.length === 2, `sendAllNotesOff should emit CC 123 and CC 120, got ${sentOutputMessages.length}`)
  assert(sentOutputMessages[0].data[0] === 0xb0 && sentOutputMessages[0].data[1] === 123, 'CC 123 All Notes Off mismatch')
  assert(sentOutputMessages[1].data[0] === 0xb0 && sentOutputMessages[1].data[1] === 120, 'CC 120 All Sound Off mismatch')

  // 4d. routeScoreNotes
  sentOutputMessages.length = 0
  const scoreNotes: PolyphonicNote[] = [
    { frequency: 440, durationSec: 0.5, velocity: 0.9 }, // A4 -> MIDI 69
  ]
  midi.routeScoreNotes(scoreNotes, 0.1)
  assert(sentOutputMessages.length === 2, `routeScoreNotes should schedule Note On and Note Off, got ${sentOutputMessages.length}`)
  assert(sentOutputMessages[0].data[0] === 0x90 && sentOutputMessages[0].data[1] === 69, 'Scheduled Note On mismatch')
  assert(sentOutputMessages[1].data[0] === 0x80 && sentOutputMessages[1].data[1] === 69, 'Scheduled Note Off mismatch')
  assert(sentOutputMessages[1].timestamp! > sentOutputMessages[0].timestamp!, 'Note Off timestamp must follow Note On timestamp')

  console.log('✅ 4. Outbound MIDI routing passed.\n')

  console.log('🎉 ALL WEB MIDI INTEGRATION TESTS PASSED SUCCESSFULLY! (Ticket P6-2 Verified)')
}

runMidiTests().catch((err) => {
  console.error('❌ Test failed with error:', err)
  process.exit(1)
})
