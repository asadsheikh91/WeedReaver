import { api, request } from '../api/client'
import type { OrthomosaicDto } from '../api/dto'
import type { FieldParcel, Survey } from '../data/types'
import { orthoVersionOf, registerOrtho } from './aerial'

/*
 * Each field is shown with the orthomosaic of its newest stitched flight, in place of the drawn imagery.
 * The whole mosaic comes down as one image (the API cuts it to its lat/lon bounds) and is cached by version,
 * so a re-processed flight replaces it and an unchanged one is fetched once.
 */

const inFlight = new Set<string>()

export async function syncOrthoImagery(fields: FieldParcel[], surveys: Survey[]) {
  for (const f of fields) {
    const newest = surveys.filter((s) => s.fieldId === f.id && s.hasOrthomosaic).sort((a, b) => b.flownAt - a.flownAt)[0]
    if (!newest) continue
    const key = `${f.id}:${newest.id}:${newest.processedAt ?? ''}`
    if (inFlight.has(key)) continue
    inFlight.add(key)
    try {
      const info = await api.get<OrthomosaicDto>(`/surveys/${newest.id}/orthomosaic/info`)
      if (orthoVersionOf(f.id) === info.version) continue
      const res = await request<Response>('GET', `/surveys/${newest.id}/orthomosaic/preview.webp?size=4096&v=${info.version}`, { raw: true })
      const bitmap = await createImageBitmap(await res.blob())
      registerOrtho(f.id, { version: info.version, bitmap, bounds: info.bounds })
    } catch (e) {
      console.debug('[ortho] preview unavailable for', f.id, e) // keep the drawn imagery; nothing to tell the user
    } finally {
      inFlight.delete(key)
    }
  }
}
