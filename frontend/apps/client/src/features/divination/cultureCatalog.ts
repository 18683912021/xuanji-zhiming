import catalog from '../../../../../../backend/app/readings/culture_atlas_v1.json'

export const cultureAtlas = catalog
export type AtlasKind = keyof typeof cultureAtlas
