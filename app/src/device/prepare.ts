/**
 * Makes a file ready for the reader. Photos are redrawn the right way up, which also drops the
 * location and camera details in them.
 */
export async function prepare(file: File): Promise<{ name: string; bytes: Uint8Array }> {
  const extension = file.name.split('.').pop()?.toLowerCase() ?? ''
  const kind = file.type === 'application/pdf' ? 'pdf' : extension === 'tif' ? 'tiff' : extension
  if (['pdf', 'png', 'bmp', 'tiff'].includes(kind)) return { name: `score.${kind}`, bytes: new Uint8Array(await file.arrayBuffer()) }
  const picture = await createImageBitmap(file).catch(() => {
    throw new Error('This file could not be opened')
  })
  const canvas = new OffscreenCanvas(picture.width, picture.height)
  canvas.getContext('2d')!.drawImage(picture, 0, 0)
  picture.close()
  return { name: 'score.png', bytes: new Uint8Array(await (await canvas.convertToBlob({ type: 'image/png' })).arrayBuffer()) }
}
