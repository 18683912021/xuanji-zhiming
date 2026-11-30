export const maxPhotoBytes = 15 * 1024 * 1024
const maxPixels = 24_000_000

export interface PhotoSize { width: number; height: number }

export function checkPhotoSize(width: number, height: number): PhotoSize {
  if (!width || !height) throw new Error('图片尺寸无效，请换一张。')
  if (width * height > maxPixels) throw new Error('图片超过 2400 万像素，请选择尺寸较小的副本。')
  return { width, height }
}

export function checkFileSize(size: number) {
  if (!size) throw new Error('这个文件没有内容，请重新选择。')
  if (size > maxPhotoBytes) throw new Error('请选用 15 MB 以内的照片。')
}

export function photoHeader(data: ArrayBuffer): PhotoSize {
  const bytes = new Uint8Array(data)
  const view = new DataView(data)
  const word = (start: number, count: number) => String.fromCharCode(...bytes.subarray(start, start + count))
  if (bytes.length >= 24 && view.getUint32(0) === 0x89504e47 && view.getUint32(4) === 0x0d0a1a0a && word(12, 4) === 'IHDR')
    return checkPhotoSize(view.getUint32(16), view.getUint32(20))
  if (bytes.length >= 30 && word(0, 4) === 'RIFF' && word(8, 4) === 'WEBP') {
    const tag = word(12, 4)
    if (tag === 'VP8X') {
      const uint24 = (i: number) => bytes[i]! | bytes[i + 1]! << 8 | bytes[i + 2]! << 16
      return checkPhotoSize(uint24(24) + 1, uint24(27) + 1)
    }
    if (tag === 'VP8L' && bytes[20] === 0x2f)
      return checkPhotoSize((view.getUint16(21, true) & 0x3fff) + 1, ((view.getUint32(21, true) >>> 14) & 0x3fff) + 1)
    if (tag === 'VP8 ' && bytes[23] === 0x9d && bytes[24] === 1 && bytes[25] === 0x2a)
      return checkPhotoSize(view.getUint16(26, true) & 0x3fff, view.getUint16(28, true) & 0x3fff)
  }
  if (bytes[0] === 0xff && bytes[1] === 0xd8) {
    const frames = new Set([0xc0, 0xc1, 0xc2, 0xc3, 0xc5, 0xc6, 0xc7, 0xc9, 0xca, 0xcb, 0xcd, 0xce, 0xcf])
    for (let i = 2; i + 4 < bytes.length && bytes[i] === 0xff;) {
      while (bytes[i] === 0xff) i++
      const marker = bytes[i++]!
      if (i + 2 > bytes.length || marker === 0xda || marker === 0xd9) break
      const length = view.getUint16(i)
      if (length < 2 || i + length > bytes.length) break
      if (frames.has(marker) && length >= 7)
        return checkPhotoSize(view.getUint16(i + 5), view.getUint16(i + 3))
      i += length
    }
  }
  throw new Error('无法识别图片，请选择有效的 JPEG、PNG 或 WebP。')
}

export function sampleSize(width: number, height: number) {
  const ratio = Math.min(1, 256 / Math.max(width, height))
  return { width: Math.max(1, Math.round(width * ratio)), height: Math.max(1, Math.round(height * ratio)) }
}

export function assessPhoto(source: Uint8ClampedArray, width: number, height: number) {
  const luma = new Float32Array(width * height)
  let count = 0, brightness = 0, shadows = 0, highlights = 0
  for (let pixel = 0; pixel < luma.length; pixel++) {
    const pos = pixel * 4
    if (source[pos + 3]! < 220) { luma[pixel] = -1; continue }
    const value = source[pos]! * .2126 + source[pos + 1]! * .7152 + source[pos + 2]! * .0722
    luma[pixel] = value
    brightness += value
    count++
    if (value < 30) shadows++
    if (value > 245) highlights++
  }
  let detail = 0, measured = 0, nearEdge = 0, edges = 0
  for (let y = 1; y < height - 1; y++) {
    for (let x = 1; x < width - 1; x++) {
      const i = y * width + x
      const value = luma[i]!
      const delta = Math.abs(value * 4 - luma[i - 1]! - luma[i + 1]! - luma[i - width]! - luma[i + width]!)
      if (value < 0 || Math.min(luma[i - 1]!, luma[i + 1]!, luma[i - width]!, luma[i + width]!) < 0) continue
      measured++
      detail += Math.min(delta, 80) ** 2
      if (delta > 20) {
        edges++
        if (Math.min(x, width - 1 - x) < width * .1 || Math.min(y, height - 1 - y) < height * .1) nearEdge++
      }
    }
  }
  const avg = count ? brightness / count : 0
  const clarity = measured > 0 ? Math.sqrt(detail / measured) : 0
  const light = count < luma.length / 2 ? '透明区域较多，光照参考有限'
    : avg < 52 || shadows / count > .65 ? '整体偏暗，试着增加正面照明'
      : avg > 208 || highlights / count > .55 ? '高亮区域较多，试着避开直射光'
        : '整体明暗适中'
  return {
    light,
    clarity: clarity < 5 ? '细节对比较低，可试着对焦或靠近些' : '画面中有可见边缘细节',
    framing: edges > 20 && nearEdge / edges > .5 ? '较多边缘贴近画框，建议用构图线检查留白' : '可用构图线检查是否完整入镜',
  }
}
export type PhotoQuality = ReturnType<typeof assessPhoto>
