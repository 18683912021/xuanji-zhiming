import qrcode from 'qrcode-generator'

export const posterWidth = 720
export const posterHeight = 900

type PosterContext = CanvasRenderingContext2D | UniNamespace.CanvasContext
type PosterImage = HTMLImageElement | string

function fill(context: PosterContext, color: string) {
  if ('setFillStyle' in context) context.setFillStyle(color)
  else context.fillStyle = color
}

function font(context: PosterContext, size: number, title = false) {
  if ('setFontSize' in context) context.setFontSize(size)
  else context.font = title ? `600 ${size}px "Songti SC", STSong, "Noto Serif CJK SC", serif` : `${size}px system-ui, sans-serif`
}

function picture(context: PosterContext, image: PosterImage, x: number, y: number, width: number, height: number) {
  if ('setFillStyle' in context && typeof image === 'string') context.drawImage(image, x, y, width, height)
  else if (!('setFillStyle' in context) && typeof image !== 'string') context.drawImage(image, x, y, width, height)
}

function rounded(context: PosterContext, color: string, x: number, y: number, width: number, height: number, r: number) {
  context.beginPath()
  context.moveTo(x + r, y)
  context.lineTo(x + width - r, y)
  context.quadraticCurveTo(x + width, y, x + width, y + r)
  context.lineTo(x + width, y + height - r)
  context.quadraticCurveTo(x + width, y + height, x + width - r, y + height)
  context.lineTo(x + r, y + height)
  context.quadraticCurveTo(x, y + height, x, y + height - r)
  context.lineTo(x, y + r)
  context.quadraticCurveTo(x, y, x + r, y)
  context.closePath()
  fill(context, color)
  context.fill()
}

function textLines(context: PosterContext, value: string, width: number, limit: number) {
  const lines: string[] = []
  let line = ''
  for (const character of value.trim().replace(/\s+/g, ' ')) {
    if (context.measureText(line + character).width > width && line) {
      lines.push(line)
      line = ''
      if (lines.length === limit) {
        const last = Array.from(lines[limit - 1]!)
        while (last.length && context.measureText(last.join('') + '…').width > width) last.pop()
        lines[limit - 1] = last.join('').trimEnd() + '…'
        return lines
      }
    }
    if (line || character !== ' ') line += character
  }
  if (line) lines.push(line)
  return lines
}

export function drawSharePoster(context: PosterContext, avatar: PosterImage, cover: PosterImage | undefined,
  title: string, summary: string, url: string) {
  fill(context, '#211529')
  context.fillRect(0, 0, posterWidth, posterHeight)
  if (cover) picture(context, cover, 0, 0, posterWidth, posterHeight)

  const veil = context.createLinearGradient(36, 0, 585, 0)
  veil.addColorStop(0, 'rgba(16,9,23,.67)')
  veil.addColorStop(.58, 'rgba(16,9,23,.41)')
  veil.addColorStop(1, 'rgba(16,9,23,0)')
  if ('setFillStyle' in context) context.setFillStyle(veil)
  else context.fillStyle = veil
  context.fillRect(0, 0, posterWidth, posterHeight)

  fill(context, 'rgba(214,170,112,.72)')
  context.fillRect(24, 24, 70, 2)
  context.fillRect(24, 24, 2, 64)
  context.fillRect(posterWidth - 94, posterHeight - 26, 70, 2)
  context.fillRect(posterWidth - 26, posterHeight - 88, 2, 64)

  fill(context, '#e9c58d')
  font(context, 27, true)
  context.fillText('命盘说 · 万象有解', 58, 104)
  fill(context, 'rgba(193,141,87,.60)')
  context.fillRect(60, 132, 96, 2)
  fill(context, '#fff1d8')
  font(context, 56, true)
  const titleLines = textLines(context, title, 418, 2)
  titleLines.forEach((line, index) => context.fillText(line, 56, 212 + index * 65))
  fill(context, '#ede0df')
  font(context, 26)
  textLines(context, summary, 390, 3).forEach((line, index) => {
    context.fillText(line, 59, 263 + Math.max(0, titleLines.length - 1) * 65 + index * 37)
  })

  const code = qrcode(0, 'H')
  code.addData(url, 'Byte')
  code.make()
  const count = code.getModuleCount()
  const quiet = 5
  const cell = Math.floor(360 / (count + quiet * 2))
  const size = (count + quiet * 2) * cell
  const left = Math.floor((posterWidth - size) / 2)
  const top = Math.floor(620 - size / 2)
  const wide = size + 28
  rounded(context, 'rgba(18,12,23,.85)', left - 22, top - 19, wide + 16, size + 98, 25)
  rounded(context, 'rgba(184,137,83,.63)', left - 14, top - 14, wide, size + 84, 20)
  rounded(context, '#221528', left - 12, top - 12, wide - 4, size + 80, 18)
  fill(context, '#fffdfa')
  context.fillRect(left, top, size, size)
  fill(context, '#170f1e')
  for (let row = 0; row < count; row++) {
    for (let column = 0; column < count; column++) {
      if (code.isDark(row, column)) context.fillRect(left + (column + quiet) * cell, top + (row + quiet) * cell, cell, cell)
    }
  }
  // Center the logo on whole modules. The border separates it from adjacent data modules.
  const iconModules = Math.max(3, 2 * Math.floor(count * .18 / 2) + 1)
  const iconSize = iconModules * cell
  const iconLeft = left + (size - iconSize) / 2
  const iconTop = top + (size - iconSize) / 2
  const iconBorder = Math.max(2, Math.floor(cell / 3))
  fill(context, '#fffdfa')
  context.fillRect(iconLeft - iconBorder, iconTop - iconBorder, iconSize + iconBorder * 2, iconSize + iconBorder * 2)
  picture(context, avatar, iconLeft, iconTop, iconSize, iconSize)

  fill(context, '#ebca97')
  font(context, 25)
  const caption = '扫码查看分享'
  context.fillText(caption, (posterWidth - context.measureText(caption).width) / 2, top + size + 42)
}
