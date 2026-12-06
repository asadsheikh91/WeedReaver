from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Path, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, DbDep
from app.core.errors import Conflict, NotFound
from app.domain.enums import SurveyRole
from app.pipeline import orthotiles
from app.schemas.common import ApiModel, Message
from app.schemas.surveys import (
    AtmosphereIn,
    FlightImagesOut, GoniometryOut, HoverClipOut, JobOut, OrthomosaicOut, PlaceFromPhotosIn, ProcessIn, SurveyCreate, SurveyOut, SurveyPatch, UploadResult,
)
from app.services import surveys

router = APIRouter(prefix="/surveys", tags=["flights"])


class UploadOpen(ApiModel):
    field_id: str
    role: SurveyRole
    flown_at: datetime | None = None


@router.get("", response_model=list[SurveyOut], summary="Flights across fields, oldest first")
def list_surveys(
    user: CurrentUser, db: DbDep,
    field_id: Annotated[str | None, Query(alias="fieldId")] = None,
    status_: Annotated[Literal["SCHEDULED", "QUEUED", "PROCESSING", "READY", "FAILED"] | None, Query(alias="status")] = None,
    role: Literal["PRE", "PLUS_14D", "PLUS_28D"] | None = None,
) -> list[SurveyOut]:
    return [surveys.survey_out(db, s) for s in surveys.list_surveys(db, user, field_id=field_id, status=status_, role=role)]


@router.post("", response_model=SurveyOut, status_code=status.HTTP_201_CREATED, summary="Schedule a flight")
def schedule(body: SurveyCreate, user: CurrentUser, db: DbDep) -> SurveyOut:
    s = surveys.schedule_survey(db, user, body)
    db.commit()
    return surveys.survey_out(db, s)


@router.post("/uploads", response_model=SurveyOut, status_code=status.HTTP_201_CREATED,
             summary="Step 1 of an upload: open (or reuse) the flight for a field and role")
def open_upload(body: UploadOpen, user: CurrentUser, db: DbDep) -> SurveyOut:
    s = surveys.open_upload(db, user, body.field_id, body.role, body.flown_at)
    db.commit()
    return surveys.survey_out(db, s)


@router.get("/{survey_id}", response_model=SurveyOut)
def get_survey(survey_id: str, user: CurrentUser, db: DbDep) -> SurveyOut:
    return surveys.survey_out(db, surveys.get_survey(db, user, survey_id))


@router.patch("/{survey_id}", response_model=SurveyOut, summary="Reschedule or correct a scheduled flight")
def patch_survey(survey_id: str, body: SurveyPatch, user: CurrentUser, db: DbDep) -> SurveyOut:
    s = surveys.patch_survey(db, user, surveys.get_survey(db, user, survey_id), body)
    db.commit()
    return surveys.survey_out(db, s)


@router.delete("/{survey_id}", response_model=Message, summary="Cancel a scheduled or failed flight")
def cancel(survey_id: str, user: CurrentUser, db: DbDep) -> Message:
    surveys.cancel_survey(db, user, surveys.get_survey(db, user, survey_id))
    db.commit()
    return Message(message=f"Flight {survey_id} cancelled")


@router.post("/{survey_id}/images", response_model=UploadResult,
             summary="Step 2: add images (send in batches; a .zip of images is accepted)")
def add_images(survey_id: str, user: CurrentUser, db: DbDep, files: Annotated[list[UploadFile], File()]) -> UploadResult:
    out = surveys.add_images(db, user, surveys.get_survey(db, user, survey_id), files)
    db.commit()
    return out


@router.get("/{survey_id}/images", response_model=FlightImagesOut,
            summary="Images uploaded so far: names and sizes (to resume an upload), GPS coverage and distance from the field")
def list_images(survey_id: str, user: CurrentUser, db: DbDep) -> FlightImagesOut:
    return surveys.flight_images(db, surveys.get_survey(db, user, survey_id))


@router.delete("/{survey_id}/images", response_model=Message, summary="Remove every uploaded image, to start the upload again")
def clear_images(survey_id: str, user: CurrentUser, db: DbDep) -> Message:
    surveys.clear_images(db, user, surveys.get_survey(db, user, survey_id))
    db.commit()
    return Message(message=f"Images of flight {survey_id} removed")


@router.post("/{survey_id}/place-from-photos", response_model=SurveyOut,
             summary="Create a field where the uploaded photos were taken and move this flight onto it")
def place_from_photos(survey_id: str, user: CurrentUser, db: DbDep, body: PlaceFromPhotosIn | None = None) -> SurveyOut:
    s = surveys.place_from_photos(db, user, surveys.get_survey(db, user, survey_id), body.name if body else None)
    db.commit()
    return surveys.survey_out(db, s)


@router.post("/{survey_id}/process", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED,
             summary="Step 3: queue photogrammetry, segmentation and zoning. Poll the flight for progress")
def process(survey_id: str, user: CurrentUser, db: DbDep, body: ProcessIn | None = None) -> JobOut:
    job = surveys.start_processing(db, user, surveys.get_survey(db, user, survey_id), body or ProcessIn())
    db.commit()
    return JobOut.model_validate(job)


@router.post("/{survey_id}/retry", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def retry(survey_id: str, user: CurrentUser, db: DbDep) -> JobOut:
    job = surveys.retry(db, user, surveys.get_survey(db, user, survey_id))
    db.commit()
    return JobOut.model_validate(job)


@router.post("/{survey_id}/resegment", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED,
             summary="Run segmentation and zoning again on the stored orthomosaic and G (no re-stitching)")
def resegment(survey_id: str, user: CurrentUser, db: DbDep) -> JobOut:
    job = surveys.resegment(db, user, surveys.get_survey(db, user, survey_id))
    db.commit()
    return JobOut.model_validate(job)


@router.put("/{survey_id}/atmosphere", response_model=SurveyOut, summary="Record the flight's diffuse-light fraction and wind")
def atmosphere(survey_id: str, body: AtmosphereIn, user: CurrentUser, db: DbDep) -> SurveyOut:
    s = surveys.set_atmosphere(db, user, surveys.get_survey(db, user, survey_id), body.kd, body.wind_ms)
    db.commit()
    return surveys.survey_out(db, s)


@router.get("/{survey_id}/orthomosaic", summary="Download the stitched orthomosaic, when one was produced")
def orthomosaic(survey_id: str, user: CurrentUser, db: DbDep) -> FileResponse:
    s = surveys.get_survey(db, user, survey_id)
    path = surveys.orthomosaic_path(s)
    return FileResponse(path, filename=f"{s.id}_orthomosaic{path.suffix}")


@router.get("/{survey_id}/orthomosaic/info", response_model=OrthomosaicOut,
            summary="Where the orthomosaic lies and how to show it on a web map (XYZ tiles)")
def orthomosaic_info(survey_id: str, user: CurrentUser, db: DbDep) -> OrthomosaicOut:
    return surveys.orthomosaic_out(surveys.get_survey(db, user, survey_id))


#: Tiles are addressed by the flight's processing version (?v=), so a browser may keep them.
_TILE_CACHE = "private, max-age=604800"


@router.get("/{survey_id}/orthomosaic/preview.webp", summary="The whole orthomosaic as one image, covering the bounds in /orthomosaic/info",
            responses={200: {"content": {"image/webp": {}}}}, response_class=Response)
def orthomosaic_preview(survey_id: str, user: CurrentUser, db: DbDep, size: Annotated[int, Query(ge=256, le=4096)] = 2048) -> Response:
    s = surveys.get_survey(db, user, survey_id)
    path = surveys.orthomosaic_path(s)
    db.close()
    try:
        data = orthotiles.render_preview(path, size)
    except orthotiles.OrthomosaicUnreadable as exc:
        raise Conflict(str(exc)) from exc
    if data is None:
        raise NotFound("This orthomosaic has no pixels")
    return Response(content=data, media_type="image/webp", headers={"Cache-Control": _TILE_CACHE})


@router.get("/{survey_id}/orthomosaic/tiles/{z}/{x}/{y}.{fmt}", summary="One 256 px Web Mercator tile of the orthomosaic",
            responses={200: {"content": {"image/webp": {}, "image/png": {}}}, 204: {"description": "No imagery in this tile"}},
            response_class=Response)
def orthomosaic_tile(
    survey_id: str, user: CurrentUser, db: DbDep,
    z: Annotated[int, Path(ge=0, le=orthotiles.MAX_REQUEST_ZOOM)], x: Annotated[int, Path(ge=0)], y: Annotated[int, Path(ge=0)],
    fmt: Literal["webp", "png"],
) -> Response:
    if not orthotiles.tile_in_range(z, x, y):
        raise NotFound("No such tile")
    s = surveys.get_survey(db, user, survey_id)
    path = surveys.orthomosaic_path(s)
    db.close()  # release the connection before the (comparatively slow) raster read
    try:
        data = orthotiles.render_tile(path, z, x, y, fmt)
    except orthotiles.OrthomosaicUnreadable as exc:
        raise Conflict(str(exc)) from exc
    if data is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT, headers={"Cache-Control": _TILE_CACHE})
    return Response(content=data, media_type=f"image/{fmt}", headers={"Cache-Control": _TILE_CACHE})


# ----------------------------------------------------------------------------- goniometry (G)

@router.get("/{survey_id}/goniometry", response_model=GoniometryOut,
            summary="The flight's multi-view goniometric tensor G: where it lies and the layers a map can show")
def goniometry_info(survey_id: str, user: CurrentUser, db: DbDep) -> GoniometryOut:
    return surveys.goniometry_out(db, surveys.get_survey(db, user, survey_id))


@router.get("/{survey_id}/goniometry/download", summary="The raw tensor as a NumPy .npz (tensor, views, channels, grid)")
def goniometry_download(survey_id: str, user: CurrentUser, db: DbDep) -> FileResponse:
    s = surveys.get_survey(db, user, survey_id)
    return FileResponse(surveys.goniometry_path(s), filename=f"{s.id}_goniometry.npz", media_type="application/octet-stream")


@router.get("/{survey_id}/goniometry/{layer}.png", summary="One layer of G as an image covering the bounds in /goniometry",
            responses={200: {"content": {"image/png": {}}}}, response_class=Response)
def goniometry_layer(
    survey_id: str, layer: str, user: CurrentUser, db: DbDep,
    lo: Annotated[float | None, Query(description="Bottom of the colour scale; default the 2nd percentile")] = None,
    hi: Annotated[float | None, Query(description="Top of the colour scale; default the 98th percentile")] = None,
) -> Response:
    from app.analysis import goniometry_render as gr

    if layer not in gr.layer_names():
        raise NotFound(f"No layer {layer!r}; one of {', '.join(gr.layer_names())}")
    s = surveys.get_survey(db, user, survey_id)
    path = surveys.goniometry_path(s)
    db.close()
    data = gr.png(gr.render_rgba(gr.load(path), layer, lo, hi))
    return Response(content=data, media_type="image/png", headers={"Cache-Control": _TILE_CACHE})


# ----------------------------------------------------------------------------- hover clips (V)

@router.get("/{survey_id}/hover-clips", response_model=list[HoverClipOut], summary="Hover clips recorded over this flight's field")
def list_hover_clips(survey_id: str, user: CurrentUser, db: DbDep) -> list[HoverClipOut]:
    return surveys.list_clips(db, surveys.get_survey(db, user, survey_id))


@router.post("/{survey_id}/hover-clips", response_model=HoverClipOut, status_code=status.HTTP_202_ACCEPTED,
             summary="Upload a 4-5 s nadir hover video; it is queued and turned into the vibrometric tensor V")
def upload_hover_clip(
    survey_id: str, user: CurrentUser, db: DbDep,
    file: Annotated[UploadFile, File(description="MP4/MOV straight from the drone, camera pointing straight down")],
    lat: Annotated[float, Form(description="Hover position, WGS84")],
    lon: Annotated[float, Form()],
    altitude_m: Annotated[float, Form(alias="altitudeM", description="Height above ground, m")],
    heading_deg: Annotated[float, Form(alias="headingDeg", description="Where the top of the frame points, deg from north")] = 0.0,
    hfov_deg: Annotated[float | None, Form(alias="hfovDeg", description="Camera horizontal field of view, deg")] = None,
    wind: Annotated[str | None, Form(description="CALM (< 1 m/s), LIGHT (1.5-3) or BREEZY (3-5.5)")] = None,
    note: Annotated[str | None, Form()] = None,
) -> HoverClipOut:
    s = surveys.get_survey(db, user, survey_id)
    c = surveys.add_clip(db, user, s, file, lat=lat, lon=lon, altitude_m=altitude_m, heading_deg=heading_deg,
                         hfov_deg=hfov_deg, wind=wind, note=note)
    db.commit()
    return surveys.clip_out(c)
