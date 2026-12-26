/**
 * Give an array's memory back right away. Reading one staff goes through several gigabytes of
 * short-lived arrays, far more than the garbage collector keeps up with on a phone.
 */
export function discard(array: ArrayBufferView): void {
  const { buffer } = array as { buffer: ArrayBuffer & { transfer?(size: number): ArrayBuffer } }
  buffer.transfer?.(0)
}
