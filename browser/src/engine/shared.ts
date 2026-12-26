/** On the website: calls the models worker and sleeps on shared memory until it answers. */

import { type ModelCall, type ModelsLink, type Request, State } from './protocol'

export class SharedModels implements ModelsLink {
  private control = new SharedArrayBuffer(8)
  private shared = new SharedArrayBuffer(1 << 20)

  constructor(private port: MessagePort) {}

  async prepare(): Promise<void> {}

  details = () => ({})

  /** The port only works from a sleeping thread once both ends are connected. */
  async connect(): Promise<void> {
    const signal = new Int32Array(this.control)
    Atomics.store(signal, 0, State.waiting)
    this.port.postMessage({ call: { op: 'hello' }, control: this.control, data: this.shared } satisfies Request)
    while (Atomics.load(signal, 0) === State.waiting) await new Promise((r) => setTimeout(r, 5))
  }

  ask(call: ModelCall, transfer: Transferable[] = []): unknown {
    const signal = new Int32Array(this.control)
    const send = (request: Request['call'], owned: Transferable[]) => {
      Atomics.store(signal, 0, State.waiting)
      this.port.postMessage({ call: request, control: this.control, data: this.shared } satisfies Request, owned)
      Atomics.wait(signal, 0, State.waiting)
    }
    send(call, transfer)
    if (signal[0] === State.tooSmall) {
      this.shared = new SharedArrayBuffer(signal[1])
      send({ op: 'resend' }, [])
    }
    const bytes = new Uint8Array(this.shared, 0, signal[1]).slice()
    if (signal[0] === State.bytes) return bytes
    const value: unknown = JSON.parse(new TextDecoder().decode(bytes))
    if (signal[0] === State.failed) throw new Error(String(value))
    return value
  }
}
