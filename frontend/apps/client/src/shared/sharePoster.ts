import qrcode from 'qrcode-generator'

export const posterWidth = 600
export const posterHeight = 760

type PosterContext = CanvasRenderingContext2D | UniNamespace.CanvasContext

function fill(context: PosterContext, color: string) {
  if ('setFillStyle' in context) context.setFillStyle(color)
  else context.fillStyle = color
}

function font(context: PosterContext, size: number) {
  if ('setFontSize' in context) context.setFontSize(size)
  else context.font = `${size}px system-ui, sans-serif`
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

export function drawSharePoster(context: PosterContext, avatar: HTMLImageElement | string, title: string, summary: string, url: string) {
  fill(context, '#211428')
  context.fillRect(0, 0, posterWidth, posterHeight)
  fill(context, '#3a2440')
  context.fillRect(14, 14, posterWidth - 28, posterHeight - 28)
  fill(context, '#281930')
  context.fillRect(20, 20, posterWidth - 40, posterHeight - 40)
  fill(context, '#dcb675')
  context.fillRect(48, 91, 72, 2)
  font(context, 22)
  context.fillText('命盘说-万象有解', 48, 72)

  fill(context, '#fff0d5')
  font(context, 41)
  const titleLines = textLines(context, title, 504, 2)
  titleLines.forEach((line, index) => context.fillText(line, 48, 148 + index * 50))
  fill(context, '#dec9dd')
  font(context, 24)
  textLines(context, summary, 504, 3).forEach((line, index) => {
    context.fillText(line, 48, 190 + (titleLines.length - 1) * 50 + index * 34)
  })

  const code = qrcode(0, 'H')
  code.addData(url, 'Byte')
  code.make()
  const count = code.getModuleCount()
  const quiet = 5
  const cell = Math.floor(344 / (count + quiet * 2))
  const size = (count + quiet * 2) * cell
  const left = Math.floor((posterWidth - size) / 2)
  const top = Math.floor(497 - size / 2)
  fill(context, '#ffffff')
  context.fillRect(left, top, size, size)
  fill(context, '#170f1e')
  for (let row = 0; row < count; row++) {
    for (let column = 0; column < count; column++) {
      if (code.isDark(row, column)) context.fillRect(left + (column + quiet) * cell, top + (row + quiet) * cell, cell, cell)
    }
  }
  const iconSize = Math.floor(count * cell * .12)
  const iconLeft = left + Math.floor((size - iconSize) / 2)
  const iconTop = top + Math.floor((size - iconSize) / 2)
  fill(context, '#ffffff')
  context.fillRect(iconLeft - 2, iconTop - 2, iconSize + 4, iconSize + 4)
  if ('setFillStyle' in context && typeof avatar === 'string') context.drawImage(avatar, iconLeft, iconTop, iconSize, iconSize)
  else if (!('setFillStyle' in context) && typeof avatar !== 'string') context.drawImage(avatar, iconLeft, iconTop, iconSize, iconSize)

  fill(context, '#e9cca6')
  font(context, 22)
  const caption = '扫码查看分享'
  context.fillText(caption, (posterWidth - context.measureText(caption).width) / 2, top + size + 44)
}
