"""Flights, their images, the segmentation surface they produce, and processing jobs."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, Timestamped, UTCDateTime


class Survey(Timestamped, Base):
    __tablename__ = "surveys"

    id: Mapped[str] = mapped_column(String(32), primary_key=True)  # S-01
    field_season_id: Mapped[str] = mapped_column(ForeignKey("field_seasons.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(16), index=True)
    flown_at: Mapped[datetime] = mapped_column(UTCDateTime)
    altitude_m: Mapped[int] = mapped_column(Integer, default=15)
    sensor: Mapped[str] = mapped_column(String(80), default="DJI Mavic 3M · 20 MP RGB")
    gsd_cm: Mapped[float] = mapped_column(Float, default=0.0)
    images: Mapped[int] = mapped_column(Integer, default=0)
    image_bytes: Mapped[int] = mapped_column(BigInteger, default=0)
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    stage: Mapped[str | None] = mapped_column(String(32))
    source: Mapped[str | None] = mapped_column(String(255))  # what was uploaded, for provenance
    error: Mapped[str | None] = mapped_column(Text)
    orthomosaic_key: Mapped[str | None] = mapped_column(String(255))
    pipeline: Mapped[str | None] = mapped_column(String(120))  # e.g. "OpenDroneMap · NodeODM"
    model_version: Mapped[str | None] = mapped_column(String(80))
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    # Atmosphere logged for the flight (GonioVibroNet): diffuse-light fraction 0..1, wind m/s.
    kd: Mapped[float | None] = mapped_column(Float)
    wind_ms: Mapped[float | None] = mapped_column(Float)

    season = relationship("FieldSeason", lazy="joined")


class SurveyImage(Base):
    __tablename__ = "survey_images"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    survey_id: Mapped[str] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_type: Mapped[str | None] = mapped_column(String(80))
    uploaded_at: Mapped[datetime] = mapped_column(UTCDateTime)
    # Where the camera was, from the image's EXIF GPS block (None: the image carries no position).
    lat: Mapped[float | None] = mapped_column(Float)
    lon: Mapped[float | None] = mapped_column(Float)
    alt_m: Mapped[float | None] = mapped_column(Float)


class SurveySurface(Timestamped, Base):
    """The segmentation output of a survey: either a synthetic patch spec or a raster file."""

    __tablename__ = "survey_surfaces"

    survey_id: Mapped[str] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), primary_key=True)
    kind: Mapped[str] = mapped_column(String(16))  # "patches" | "raster"
    spec: Mapped[dict | None] = mapped_column(JSON)  # PatchSurface spec
    storage_key: Mapped[str | None] = mapped_column(String(255))  # RasterSurface .npz
    model_version: Mapped[str | None] = mapped_column(String(80))


class ProcessingJob(Timestamped, Base):
    """A flight's trip through the pipeline: upload -> photogrammetry -> segmentation -> zoning."""

    __tablename__ = "processing_jobs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    survey_id: Mapped[str] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    # "full": photogrammetry onwards. "resegment": segmentation and zoning on the stored outputs.
    kind: Mapped[str] = mapped_column(String(16), default="full", server_default="full")
    stage: Mapped[str | None] = mapped_column(String(32))
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    locked_by: Mapped[str | None] = mapped_column(String(80))
    locked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    started_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    result: Mapped[dict | None] = mapped_column(JSON)


class HoverClip(Timestamped, Base):
    """A 4-5 s hover video over part of a flight's field (Beyond Flat Orthomosaic, Module 3).

    The drone hovers still with the camera straight down; where it hovered (lat, lon, altitude,
    heading) and the camera's horizontal field of view place the clip on the ground. Processing
    turns it into the vibrometric tensor V, stored as an .npz (v_key)."""

    __tablename__ = "hover_clips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    survey_id: Mapped[str] = mapped_column(ForeignKey("surveys.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(255))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    content_type: Mapped[str | None] = mapped_column(String(80))
    captured_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    altitude_m: Mapped[float] = mapped_column(Float)
    heading_deg: Mapped[float] = mapped_column(Float, default=0.0)  # where the top of the frame points
    hfov_deg: Mapped[float] = mapped_column(Float)
    wind: Mapped[str | None] = mapped_column(String(16))  # CALM | LIGHT | BREEZY, as logged in the field
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), index=True)  # JobStatus
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    locked_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    error: Mapped[str | None] = mapped_column(Text)
    v_key: Mapped[str | None] = mapped_column(String(255))
    result: Mapped[dict | None] = mapped_column(JSON)
    processed_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
