export type AtlasKind = 'palm' | 'face'

const palmSource = { title: 'Chiromantia 手纹版画 · 美国国会图书馆', url: 'https://www.loc.gov/resource/gdcwdl.wdl_18196/?sp=2&st=gallery' }
const palmBook = { title: '《手与掌纹》（1902） · 美国国会图书馆', url: 'https://www.loc.gov/item/02017047/' }
const faceSource = { title: '《神相全编》馆藏影像 · 日本国立公文书馆', url: 'https://www.digital.archives.go.jp/file/1076359' }
const faceText = { title: '《神相全编·玄解》十三部位图 · 识典古籍', url: 'https://www.shidianguji.com/zh/book/HY1392/chapter/1mi8iycb84gen' }

export const cultureAtlas = {
  palm: {
    title: '手相文化图鉴', subject: '手掌',
    description: '从掌纹的位置读懂旧图中的称呼。',
    framing: '让掌心朝向镜头，舒展手指，把指尖和腕横纹留在画面内。',
    entries: [
      { id: 'upper', name: '掌上横纹', term: '感情线', place: '指根下方，靠近小指侧的上方横纹', detail: '旧式手纹图常用同一名称标出掌上部的主要横纹。读图时先找到小指侧，再辨认向掌心延伸的走向。', x: 65, y: 52, source: palmBook },
      { id: 'middle', name: '掌中横纹', term: '智慧线', place: '掌心中部，从虎口一侧向外展开', detail: '在不同版画中，这道横纹画得有长有短。对照线条从哪一侧进入掌心，便于辨别不同画法。', x: 57, y: 56, source: palmBook },
      { id: 'arc', name: '拇指侧弧纹', term: '生命线', place: '在拇指根部与掌心之间绕成弧线', detail: '名称沿用旧手纹图的用语。弧形轮廓可作为拇指侧的定位参照。', x: 50, y: 65, source: palmBook },
      { id: 'thumb-base', name: '拇指根部', term: '大鱼际区域', place: '拇指下方，掌根朝拇指侧的区域', detail: '示意图用现代位置名称标出拇指根部。欧洲旧版画常以掌缘和拇指侧弧线组织图注。', x: 40, y: 69, source: palmSource },
    ],
  },
  face: {
    title: '面相文化图鉴', subject: '面部',
    description: '沿着额、眉、鼻和唇，认识古籍的部位词。',
    framing: '面向镜头，把发际、下巴和脸部两侧留在画面内，尽量使用正面的柔和光线。',
    entries: [
      { id: 'forehead', name: '额部', term: '上停中的额部', place: '眉上方与发际之间', detail: '古籍的脸部图会把额部列为上方的观察区域，并进一步分成不同位置。这里用额部来定位图的上方。', x: 50, y: 29, source: faceSource },
      { id: 'brows', name: '眉间', term: '印堂', place: '两侧眉头之间', detail: '在《神相全编》的部位词中，印堂位于眉头之间。对照时可先在图中找出两边眉头。', x: 50, y: 39, source: faceText },
      { id: 'nose-root', name: '鼻根', term: '山根', place: '鼻梁的上端，靠近两眼内侧之间', detail: '旧图中的山根与眉间相邻，位置沿着鼻梁下移一些。不同版本的分界画法略有差异。', x: 50, y: 46, source: faceText },
      { id: 'lip', name: '鼻下与上唇之间', term: '人中', place: '鼻底到上唇之间的中央浅沟', detail: '人中位于面部中轴上，是旧图定位鼻与口之间区域的一个称呼。', x: 50, y: 67, source: faceText },
    ],
  },
} as const
