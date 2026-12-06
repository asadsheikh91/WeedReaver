import type L from 'leaflet'
import { AlertTriangle, Download, RefreshCw, Upload, Video } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, errorMessage } from '../api/client'
import type { HoverClipDto, VibrometryDto } from '../api/dto'
import { fmt } from '../data/format'
import { useStore } from '../data/store'
import type { FieldParcel, Survey } from '../data/types'
import { goniometryOverlay, rampCss } from '../map/goniometryLayer'
import { Button, Field, Modal, Pill, SelectInput, TextInput } from '../ui/kit'

/*
 * Hover clips over a flight's field (Beyond Flat Orthomosaic, Module 3): upload a 4-5 s nadir video with where
 * the drone hovered, watch it become the vibrometric tensor V, and lay any channel of V over the map.
 */

const STATUS_TONE = { QUEUED: 'slate', RUNNING: 'slate', SUCCEEDED: 'forest', FAILED: 'clay' } as const
const STATUS_LABEL = { QUEUED: 'Queued', RUNNING: 'Processing', SUCCEEDED: 'V ready', FAILED: 'Failed' } as const

export function HoverClipsPanel({ survey, field, decider, getMap }: {
  survey: Survey; field: FieldParcel; decider: boolean; getMap: () => L.Map | null
}) {
  const [clips, setClips] = useState<HoverClipDto[] | null>(null)
  const [picked, setPicked] = useState<string | null>(null)
  const [layer, setLayer] = useState('coherence')
  const [v, setV] = useState<VibrometryDto | null>(null)
  const [uploading, setUploading] = useState(false)
  const [tick, setTick] = useState(0)

  // The list, polled while anything is still being processed.
  useEffect(() => {
    let alive = true
    api.get<HoverClipDto[]>(`/surveys/${survey.id}/hover-clips`).then((c) => { if (alive) setClips(c) }).catch(() => { if (alive) setClips([]) })
    return () => { alive = false }
  }, [survey.id, tick])
  const busy = clips?.some((c) => c.status === 'QUEUED' || c.status === 'RUNNING')
  useEffect(() => {
    if (!busy) return
    const t = window.setTimeout(() => setTick((n) => n + 1), 3000)
    return () => window.clearTimeout(t)
  }, [busy, clips])

  const clip = clips?.find((c) => c.id === picked && c.vibrometryUrl)
  useEffect(() => {
    setV(null)
    if (!clip?.vibrometryUrl) return
    let alive = true
    api.get<VibrometryDto>(clip.vibrometryUrl).then((d) => { if (alive) setV(d) }).catch(() => {})
    return () => { alive = false }
  }, [clip?.id, clip?.processedAt])

  const lay = v?.layers.find((l) => l.name === layer)
  useEffect(() => {
    const m = getMap()
    if (!m || !v || !lay) return
    const o = goniometryOverlay(v, lay, 0.9).addTo(m)
    m.flyToBounds([[v.bounds.south, v.bounds.west], [v.bounds.north, v.bounds.east]], { maxZoom: 21, duration: 0.6 })
    return () => { o.remove() }
  }, [v, lay?.name])

  return (
    <div className="fm__sec">
      <div className="row between">
        <h3 className="fm__h">Hover clips (V)</h3>
        {decider && <Button size="sm" icon={Upload} onClick={() => setUploading(true)}>Upload clip</Button>}
      </div>
      {clips === null ? <p className="caption"><span className="spin" /> Loading…</p>
        : clips.length === 0 ? <p className="caption">No hover clips yet. Hover 4–5 s at 10–15 m with the camera straight down over an area to check.</p>
        : (
          <ul className="fm__flights">
            {clips.map((c) => (
              <li key={c.id}>
                <button className={`fm__flight${c.id === picked ? ' is-on' : ''}`} disabled={!c.vibrometryUrl}
                  onClick={() => setPicked(c.id === picked ? null : c.id)} aria-pressed={c.id === picked}>
                  <span className="fm__radio" />
                  <span className="grow">
                    <span className="fm__name">{c.filename}</span>
                    <span className="fm__meta">
                      {c.altitudeM} m · {c.wind ?? 'wind not logged'}
                      {c.result?.canopyF0Hz != null ? ` · canopy ${c.result.canopyF0Hz.toFixed(2)} Hz` : ''}
                    </span>
                    {c.status === 'FAILED' && <span className="fm__meta"><AlertTriangle size={12} /> {c.error}</span>}
                  </span>
                  <Pill tone={STATUS_TONE[c.status]} dot={c.status === 'QUEUED' || c.status === 'RUNNING'}>{STATUS_LABEL[c.status]}</Pill>
                </button>
              </li>
            ))}
          </ul>
        )}
      {v && (
        <>
          <SelectInput sm value={layer} onChange={(e) => setLayer(e.target.value)} aria-label="Vibrometry layer" style={{ width: '100%', marginTop: 8 }}>
            {v.layers.map((l) => <option key={l.name} value={l.name}>{l.label}</option>)}
          </SelectInput>
          {lay && (
            <div className="fm__ramp">
              <span className="mono">{lay.lo?.toFixed(2) ?? '—'}</span><i style={{ background: rampCss(false) }} /><span className="mono">{lay.hi?.toFixed(2) ?? '—'}</span>
            </div>
          )}
          <dl className="fm__facts">
            <div><dt>Grid</dt><dd>{fmt.int(v.width)} × {fmt.int(v.height)} at {(v.resM * 100).toFixed(1)} cm</dd></div>
            {v.summary?.seconds != null && <div><dt>Clip</dt><dd>{v.summary.seconds} s at {v.summary.fps} fps</dd></div>}
          </dl>
          <Button size="sm" variant="ghost" icon={Download}
            onClick={() => void api.download(v.downloadUrl, `${v.surveyId}_${v.clipId}_vibrometry.npz`).catch((e) => useStore.getState().toast(`Download failed: ${errorMessage(e)}`, { tone: 'warn' }))}>
            Download .npz</Button>
        </>
      )}
      <SegmentationControls survey={survey} decider={decider}
        newV={(clips ?? []).filter((c) => c.status === 'SUCCEEDED' && c.processedAt && (!survey.processedAt || Date.parse(c.processedAt) > survey.processedAt)).length} />
      <UploadClipModal open={uploading} onClose={() => setUploading(false)} survey={survey} field={field}
        onDone={(c) => { setUploading(false); setClips((l) => [...(l ?? []), c]) }} />
    </div>
  )
}

/** The flight's atmosphere (read by GonioVibroNet) and re-running segmentation on the stored flight, e.g. once
 * hover clips have become V. Nothing is stitched again. */
function SegmentationControls({ survey, decider, newV }: { survey: Survey; decider: boolean; newV: number }) {
  const [kd, setKd] = useState(survey.kd != null ? String(survey.kd) : '')
  const [wind, setWind] = useState(survey.windMs != null ? String(survey.windMs) : '')
  const [saving, setSaving] = useState(false)
  const [running, setRunning] = useState(false)
  useEffect(() => { setKd(survey.kd != null ? String(survey.kd) : ''); setWind(survey.windMs != null ? String(survey.windMs) : '') }, [survey.id, survey.kd, survey.windMs])
  const toast = useStore.getState().toast
  const num = (s: string) => (s.trim() === '' ? null : Number(s))
  const bad = [num(kd), num(wind)].some((x) => x !== null && !Number.isFinite(x)) || (num(kd) ?? 0) < 0 || (num(kd) ?? 0) > 1
  const dirty = (num(kd) ?? undefined) !== survey.kd || (num(wind) ?? undefined) !== survey.windMs

  const save = async () => {
    setSaving(true)
    try { await api.put(`/surveys/${survey.id}/atmosphere`, { kd: num(kd), windMs: num(wind) }); await useStore.getState().reload(); toast('Atmosphere saved') }
    catch (e) { toast(`Could not save: ${errorMessage(e)}`, { tone: 'warn' }) }
    setSaving(false)
  }
  const rerun = async () => {
    setRunning(true)
    try { await api.post(`/surveys/${survey.id}/resegment`, {}); await useStore.getState().reload(); toast(`Segmentation queued for ${survey.id}`) }
    catch (e) { toast(`Could not re-run: ${errorMessage(e)}`, { tone: 'warn' }) }
    setRunning(false)
  }
  return (
    <div style={{ marginTop: 12 }}>
      <h3 className="fm__h">Segmentation</h3>
      <dl className="fm__facts">
        <div><dt>Model</dt><dd className="mono">{survey.modelVersion ?? '—'}</dd></div>
      </dl>
      <div className="row gap-8">
        <Field label="Diffuse light k_d" optional hint="0–1, from the atmosphere log">
          <TextInput value={kd} onChange={(e) => setKd(e.target.value)} inputMode="decimal" disabled={!decider} aria-label="Diffuse light fraction" /></Field>
        <Field label="Wind (m/s)" optional>
          <TextInput value={wind} onChange={(e) => setWind(e.target.value)} inputMode="decimal" disabled={!decider} aria-label="Wind speed" /></Field>
      </div>
      {decider && (
        <div className="row gap-8" style={{ flexWrap: 'wrap' }}>
          <Button size="sm" disabled={!dirty || bad} loading={saving} onClick={() => void save()}>Save atmosphere</Button>
          <Button size="sm" variant={newV ? 'primary' : 'ghost'} icon={RefreshCw} disabled={survey.status !== 'READY'} loading={running}
            onClick={() => void rerun()}>Re-run segmentation</Button>
        </div>
      )}
      {newV > 0 && <p className="caption">{newV} clip{newV > 1 ? 's' : ''} became V after this flight was segmented. Re-run to use {newV > 1 ? 'them' : 'it'}.</p>}
    </div>
  )
}

function UploadClipModal({ open, onClose, survey, field, onDone }: {
  open: boolean; onClose: () => void; survey: Survey; field: FieldParcel; onDone: (c: HoverClipDto) => void
}) {
  const [file, setFile] = useState<File | null>(null)
  const [lat, setLat] = useState(String(field.lat))
  const [lon, setLon] = useState(String(field.lon))
  const [alt, setAlt] = useState('12')
  const [heading, setHeading] = useState('0')
  const [hfov, setHfov] = useState('')
  const [wind, setWind] = useState('')
  const [progress, setProgress] = useState<number | null>(null)
  const [error, setError] = useState<string | null>(null)

  const send = async () => {
    if (!file) return
    const form = new FormData()
    form.append('file', file)
    form.append('lat', lat); form.append('lon', lon); form.append('altitudeM', alt); form.append('headingDeg', heading || '0')
    if (hfov) form.append('hfovDeg', hfov)
    if (wind) form.append('wind', wind)
    setError(null); setProgress(0)
    try { onDone(await api.upload<HoverClipDto>(`/surveys/${survey.id}/hover-clips`, form, setProgress)) } catch (e) { setError(errorMessage(e)) }
    setProgress(null)
  }
  return (
    <Modal open={open} onClose={onClose} title="Upload a hover clip" sub="A 4–5 s video, camera pointing straight down, drone holding still."
      footer={<Button variant="primary" icon={Video} disabled={!file} loading={progress !== null} onClick={() => void send()}>
        {progress !== null ? `Uploading ${Math.round(progress * 100)}%` : 'Upload and process'}</Button>}>
      <Field label="Video"><input type="file" accept="video/*,.mp4,.mov" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></Field>
      <div className="row gap-8">
        <Field label="Hover latitude"><TextInput value={lat} onChange={(e) => setLat(e.target.value)} inputMode="decimal" /></Field>
        <Field label="Hover longitude"><TextInput value={lon} onChange={(e) => setLon(e.target.value)} inputMode="decimal" /></Field>
      </div>
      <div className="row gap-8">
        <Field label="Height above ground (m)"><TextInput value={alt} onChange={(e) => setAlt(e.target.value)} inputMode="decimal" /></Field>
        <Field label="Heading (°)" hint="Where the top of the frame points"><TextInput value={heading} onChange={(e) => setHeading(e.target.value)} inputMode="decimal" /></Field>
      </div>
      <div className="row gap-8">
        <Field label="Camera horizontal FOV (°)" optional hint="Default 70°"><TextInput value={hfov} onChange={(e) => setHfov(e.target.value)} inputMode="decimal" /></Field>
        <Field label="Wind" optional>
          <SelectInput value={wind} onChange={(e) => setWind(e.target.value)}>
            <option value="">Not logged</option><option value="CALM">Calm (&lt; 1 m/s)</option>
            <option value="LIGHT">Light (1.5–3 m/s)</option><option value="BREEZY">Breezy (3–5.5 m/s)</option>
          </SelectInput>
        </Field>
      </div>
      {error && <p className="caption" style={{ color: 'var(--clay)' }}>{error}</p>}
    </Modal>
  )
}
