import L from 'leaflet'
import { request } from '../api/client'
import type { GoniometryDto, GoniometryLayerDto } from '../api/dto'

/*
 * One layer of a flight's goniometric tensor G laid over the map as a single image. The PNG comes from the
 * API (bearer token), so it is fetched through the client and shown from an object URL, revoked on removal.
 * Cells are drawn crisp (no smoothing): each pixel is one grid cell, and blurring them would hide that.
 */

export function goniometryOverlay(info: Pick<GoniometryDto, 'bounds'>, layer: GoniometryLayerDto, opacity = 0.85): L.ImageOverlay {
  const b = info.bounds
  const bounds = L.latLngBounds([b.south, b.west], [b.north, b.east])
  const EMPTY = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
  const overlay = L.imageOverlay(EMPTY, bounds, { opacity, className: 'gonio-layer', zIndex: 6, interactive: false })
  const ctrl = new AbortController()
  let url: string | null = null
  request<Response>('GET', layer.imageUrl, { raw: true, signal: ctrl.signal })
    .then(async (res) => {
      url = URL.createObjectURL(await res.blob())
      overlay.setUrl(url)
    })
    .catch(() => { /* aborted, or the layer is gone: the map simply shows nothing */ })
  overlay.on('remove', () => { ctrl.abort(); if (url) URL.revokeObjectURL(url) })
  return overlay
}

/** CSS gradient matching the server's colour ramps, for the legend. */
export const rampCss = (diverging: boolean) => diverging
  ? 'linear-gradient(90deg, rgb(33,102,172), rgb(146,197,222), rgb(247,247,247), rgb(244,165,130), rgb(178,24,43))'
  : 'linear-gradient(90deg, rgb(68,1,84), rgb(59,82,139), rgb(33,145,140), rgb(94,201,98), rgb(253,231,37))'
