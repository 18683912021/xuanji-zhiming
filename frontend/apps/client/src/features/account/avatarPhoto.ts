export interface AvatarPhoto {
  src: string
  width: number
  height: number
  bytes: () => Promise<ArrayBuffer>
  release: () => void
}

function checkSize(bytes: number) {
  if (!bytes || bytes > 5 * 1024 * 1024) throw new Error('单张图片最多 5 MiB，请重新选择。')
}
function checkDimensions(width: number, height: number) {
  if (!width || !height || width * height > 12000000) throw new Error('请选择不超过 1200 万像素的图片。')
}

// #ifdef H5
async function selectBrowser(): Promise<AvatarPhoto | undefined> {
    const file = await new Promise<File | undefined>(resolve => {
      const input = document.createElement('input')
      input.type = 'file'
      input.accept = 'image/jpeg,image/png,image/webp'
      input.onchange = () => resolve(input.files?.[0])
      input.oncancel = () => resolve(undefined)
      input.click()
    })
    if (!file) return
    checkSize(file.size)
    const src = URL.createObjectURL(file)
    try {
      const image = new Image()
      image.src = src
      await image.decode()
      checkDimensions(image.naturalWidth, image.naturalHeight)
      return { src, width: image.naturalWidth, height: image.naturalHeight,
        bytes: () => file.arrayBuffer(), release: () => URL.revokeObjectURL(src) }
    } catch (cause) {
      URL.revokeObjectURL(src)
      if (cause instanceof DOMException) throw new Error('图片无法解码，请选择 JPEG、PNG 或 WebP。')
      throw cause
    }
}
// #endif

// #ifdef MP-WEIXIN
async function selectMini(): Promise<AvatarPhoto | undefined> {
  const photo = await new Promise<{ path: string; size: number } | undefined>((resolve, reject) => {
    uni.chooseMedia({ count: 1, sourceType: ['album'], mediaType: ['image'], sizeType: ['original'],
      success: res => { const f = res.tempFiles[0]; resolve(f && { path: f.tempFilePath, size: f.size }) },
      fail: err => /cancel/i.test(err.errMsg) ? resolve(undefined) : reject(new Error('未能读取相册。可以选择系统头像，或在微信设置中允许访问相册。')),
    })
  })
  if (!photo) return
  checkSize(photo.size)
  const info = await new Promise<UniApp.GetImageInfoSuccessData>((resolve, reject) =>
    uni.getImageInfo({ src: photo.path, success: resolve, fail: () => reject(new Error('图片无法解码，请重新选择。')) }))
  checkDimensions(info.width, info.height)
  const swap = /^(left|right)/.test(info.orientation || '')
  return { src: photo.path, width: swap ? info.height : info.width, height: swap ? info.width : info.height,
    bytes: () => new Promise((resolve, reject) => uni.getFileSystemManager().readFile({
      filePath: photo.path, success: result => resolve(result.data as ArrayBuffer), fail: reject,
    })), release: () => undefined }
}
// #endif

export function selectAvatarPhoto(): Promise<AvatarPhoto | undefined> {
  // #ifdef H5
  return selectBrowser()
  // #endif
  // #ifdef MP-WEIXIN
  return selectMini()
  // #endif
}
