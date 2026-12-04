import { assessPhoto, checkFileSize, checkPhotoSize, photoHeader, sampleSize, type PhotoQuality, type PhotoSize } from './photoQuality'

export interface LocalPhoto extends PhotoSize {
  src: string
  quality: PhotoQuality
  release: () => void
}

const headerBytes = 512 * 1024

// #ifdef H5
export async function browserPhoto(file: Blob): Promise<LocalPhoto> {
  checkFileSize(file.size)
  photoHeader(await file.slice(0, headerBytes).arrayBuffer())
  const src = URL.createObjectURL(file)
  const preview = new Image()
  try {
    preview.src = src
    await preview.decode()
    const size = checkPhotoSize(preview.naturalWidth, preview.naturalHeight)
    const sample = sampleSize(size.width, size.height)
    const canvas = document.createElement('canvas')
    canvas.width = sample.width
    canvas.height = sample.height
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    if (!ctx) throw new Error('当前浏览器无法检查画面，请试着更新浏览器。')
    ctx.drawImage(preview, 0, 0, sample.width, sample.height)
    const quality = assessPhoto(ctx.getImageData(0, 0, sample.width, sample.height).data, sample.width, sample.height)
    return { src, ...size, quality, release: () => URL.revokeObjectURL(src) }
  } catch (cause) {
    URL.revokeObjectURL(src)
    if (cause instanceof DOMException) throw new Error('图片无法解码，请重新导出后再试。')
    throw cause
  } finally {
    preview.removeAttribute('src')
  }
}

export function selectBrowserPhoto(receive: (file?: File) => void) {
  const input = document.createElement('input')
  input.hidden = true
  input.type = 'file'
  input.accept = 'image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp'
  document.body.append(input)
  const finish = (file?: File) => {
    input.remove()
    receive(file)
  }
  input.onchange = () => finish(input.files?.[0])
  input.addEventListener('cancel', () => finish(), { once: true })
  input.click()
  return () => {
    input.onchange = null
    input.remove()
  }
}

export async function takeBrowserPhoto(video: HTMLVideoElement): Promise<Blob> {
  if (!video.videoWidth || !video.videoHeight) throw new Error('摄像头画面还没有准备好。')
  const scale = Math.min(1, 1600 / Math.max(video.videoWidth, video.videoHeight))
  const canvas = document.createElement('canvas')
  canvas.width = Math.round(video.videoWidth * scale)
  canvas.height = Math.round(video.videoHeight * scale)
  const ctx = canvas.getContext('2d')
  if (!ctx) throw new Error('当前浏览器无法截取摄像头画面。')
  ctx.drawImage(video, 0, 0, canvas.width, canvas.height)
  return new Promise((resolve, reject) => canvas.toBlob(
    (file) => file ? resolve(file) : reject(new Error('没有取得照片，请重新拍摄。')), 'image/jpeg', .88,
  ))
}
// #endif

// #ifdef MP-WEIXIN
interface MiniCanvas {
  width: number
  height: number
  createImage: () => HTMLImageElement
  getContext: (mode: '2d') => CanvasRenderingContext2D
}
declare const wx: { getFileSystemManager(): {
  readFile(options: { filePath: string; position: number; length: number
    success: (res: { data: ArrayBuffer }) => void; fail: () => void }): void
  unlink(options: { filePath: string; fail: () => void }): void
} }

export function releaseMiniPhoto(path: string) {
  if (/^(?:wxfile:\/\/tmp[_/]|https?:\/\/tmp\/)/.test(path))
    wx.getFileSystemManager().unlink({ filePath: path, fail: () => undefined })
}

export async function miniPhoto(path: string, bytes: number, node: MiniCanvas): Promise<LocalPhoto> {
  checkFileSize(bytes)
  const header = await new Promise<ArrayBuffer>((resolve, reject) => wx.getFileSystemManager().readFile({
    filePath: path, position: 0, length: Math.min(headerBytes, bytes),
    success: ({ data }) => resolve(data), fail: () => reject(new Error('无法读取临时照片，请重新选择。')),
  }))
  const size = photoHeader(header)
  const info = typeof uni.getImageInfo === 'function' ? await new Promise<UniApp.GetImageInfoSuccessData>((resolve, reject) => uni.getImageInfo({
    src: path, success: resolve, fail: () => reject(new Error('图片无法解码，请重新导出后再试。')),
  })) : undefined
  const image = node.createImage()
  await new Promise<void>((resolve, reject) => {
    image.onload = () => resolve()
    image.onerror = () => reject(new Error('图片无法解码，请重新导出后再试。'))
    image.src = path
  })
  const sample = sampleSize(image.width || size.width, image.height || size.height)
  node.width = sample.width
  node.height = sample.height
  try {
    const ctx = node.getContext('2d')
    ctx.drawImage(image, 0, 0, sample.width, sample.height)
    const quality = assessPhoto(ctx.getImageData(0, 0, sample.width, sample.height).data, sample.width, sample.height)
    const swap = info?.orientation?.startsWith('left') || info?.orientation?.startsWith('right')
    const display = info ? size : { width: image.width || size.width, height: image.height || size.height }
    return { src: path, width: swap ? size.height : display.width, height: swap ? size.width : display.height, quality, release: () => releaseMiniPhoto(path) }
  } finally {
    node.width = node.height = 1
  }
}
// #endif
