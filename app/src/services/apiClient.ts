/** There is no server: device/api.ts answers. */
export async function apiFetch(path: string, init?: RequestInit): Promise<Response> {
  return (await import('../device/api')).answer(path, init)
}
