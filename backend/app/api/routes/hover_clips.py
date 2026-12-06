"""Hover clips and their vibrometric tensor V (Beyond Flat Orthomosaic, Module 3)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Query, Response
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser, DbDep
from app.core.errors import NotFound
from app.schemas.common import Message
from app.schemas.surveys import HoverClipOut, VibrometryOut
from app.services import surveys

router = APIRouter(prefix="/hover-clips", tags=["flights"])


@router.get("/{clip_id}", response_model=HoverClipOut)
def get_clip(clip_id: str, user: CurrentUser, db: DbDep) -> HoverClipOut:
    return surveys.clip_out(surveys.get_clip(db, user, clip_id))


@router.post("/{clip_id}/retry", response_model=HoverClipOut, summary="Process the clip again")
def retry_clip(clip_id: str, user: CurrentUser, db: DbDep) -> HoverClipOut:
    c = surveys.retry_clip(db, user, surveys.get_clip(db, user, clip_id))
    db.commit()
    return surveys.clip_out(c)


@router.delete("/{clip_id}", response_model=Message, summary="Delete the clip, its video and its V")
def delete_clip(clip_id: str, user: CurrentUser, db: DbDep) -> Message:
    surveys.delete_clip(db, user, surveys.get_clip(db, user, clip_id))
    db.commit()
    return Message(message=f"Hover clip {clip_id} deleted")


@router.get("/{clip_id}/vibrometry", response_model=VibrometryOut,
            summary="Where the clip's V lies and the layers a web map can show")
def vibrometry_info(clip_id: str, user: CurrentUser, db: DbDep) -> VibrometryOut:
    return surveys.vibrometry_out(surveys.get_clip(db, user, clip_id))


@router.get("/{clip_id}/vibrometry/download", summary="The raw tensor as a NumPy .npz")
def vibrometry_download(clip_id: str, user: CurrentUser, db: DbDep) -> FileResponse:
    c = surveys.get_clip(db, user, clip_id)
    return FileResponse(surveys.vibrometry_path(c), filename=f"{c.survey_id}_{c.id}_vibrometry.npz",
                        media_type="application/octet-stream")


@router.get("/{clip_id}/vibrometry/{layer}.png", summary="One layer of V as an image covering the bounds",
            responses={200: {"content": {"image/png": {}}}}, response_class=Response)
def vibrometry_layer(
    clip_id: str, layer: str, user: CurrentUser, db: DbDep,
    lo: Annotated[float | None, Query()] = None, hi: Annotated[float | None, Query()] = None,
) -> Response:
    from app.analysis.vibrometry import CHANNELS
    from app.pipeline import hover

    if layer not in CHANNELS:
        raise NotFound(f"No layer {layer!r}; one of {', '.join(CHANNELS)}")
    path = surveys.vibrometry_path(surveys.get_clip(db, user, clip_id))
    db.close()
    return Response(content=hover.render_png(hover.load(path), layer, lo, hi), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=604800"})
