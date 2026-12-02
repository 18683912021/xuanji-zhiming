/** Keep UTF-8 and SSE boundaries independent. A WeChat chunk may end inside an emoji or a CRLF. */
export function utf8Lines(consume: (text: string) => void) {
  let bytes: number[] = []
  function flush() {
    if (bytes.length) consume(decodeURIComponent(bytes.map(n => '%' + n.toString(16).padStart(2, '0')).join('')))
    bytes = []
  }
  return {
    write(chunk: ArrayBuffer) {
      for (const n of new Uint8Array(chunk)) {
        bytes.push(n)
        if (n === 10) flush()
      }
    },
    flush,
  }
}
export function sseFrames(emit: (event: string, data: unknown) => void) {
  let buffer = ''
  return (chunk: string) => {
    buffer += chunk
    for (let boundary = /\r?\n\r?\n/.exec(buffer); boundary; boundary = /\r?\n\r?\n/.exec(buffer)) {
      const lines = buffer.slice(0, boundary.index).split(/\r?\n/)
      buffer = buffer.slice(boundary.index + boundary[0].length)
      const event = lines.find(line => line.startsWith('event:'))?.slice(6).trim() || 'message'
      const data = lines.filter(line => line.startsWith('data:')).map(line => line.slice(5).replace(/^ /, ''))
      if (data.length) emit(event, JSON.parse(data.join('\n')))
    }
  }
}
