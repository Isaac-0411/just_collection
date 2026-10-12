"""Database models. Images are stored as bytes so nothing relies on local disk."""

import uuid
from datetime import datetime, timezone

import sqlalchemy as sa

from .extensions import db


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _uuid() -> str:
    return str(uuid.uuid4())


class Folder(db.Model):
    """An artist/band album that groups videos."""

    __tablename__ = "folders"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    name = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, default="")
    color = db.Column(db.String(32))
    image_id = db.Column(db.String(36))
    created_at = db.Column(db.String(40), default=now_iso)

    videos = db.relationship(
        "Video",
        back_populates="folder",
        cascade="all, delete-orphan",
        order_by="Video.added_at",
        lazy="selectin",
    )

    def to_public(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description or "",
            "image": f"/uploads/{self.image_id}" if self.image_id else None,
            "color": self.color,
            "createdAt": self.created_at,
            "videos": [v.to_public() for v in self.videos],
        }


class Image(db.Model):
    """A cover image, kept in the database to survive ephemeral filesystems."""

    __tablename__ = "images"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    content_type = db.Column(db.String(80), nullable=False)
    data = db.Column(db.LargeBinary, nullable=False)


class Video(db.Model):
    """A single YouTube video inside a folder."""

    __tablename__ = "videos"

    id = db.Column(db.String(36), primary_key=True, default=_uuid)
    folder_id = db.Column(
        db.String(36), db.ForeignKey("folders.id", ondelete="CASCADE"), nullable=False
    )
    title = db.Column(db.Text, default="")
    youtube_id = db.Column(db.String(20), nullable=False)
    embeddable = db.Column(db.Boolean, default=True, nullable=False)
    embed_url = db.Column(db.String(500))  # exact src YouTube gave when the user pasted an <iframe>
    added_at = db.Column(db.String(40), default=now_iso)

    folder = db.relationship("Folder", back_populates="videos")

    def to_public(self) -> dict:
        return {
            "id": self.id,
            "title": self.title or "",
            "youtubeId": self.youtube_id,
            "embeddable": bool(self.embeddable),
            "embedUrl": self.embed_url,
            "addedAt": self.added_at,
        }


def run_migrations() -> None:
    """Adds columns introduced after a database was first created.

    ``create_all`` only creates missing tables; it never alters existing ones,
    so pre-existing local databases get new columns added here.
    """
    inspector = sa.inspect(db.engine)
    table_names = {name: name for name in inspector.get_table_names()}
    if "videos" not in table_names:
        return
    columns = {col["name"] for col in inspector.get_columns("videos")}
    changes = []
    if "embeddable" not in columns:
        changes.append("ALTER TABLE videos ADD COLUMN embeddable BOOLEAN NOT NULL DEFAULT 1")
    if "embed_url" not in columns:
        changes.append("ALTER TABLE videos ADD COLUMN embed_url VARCHAR(500)")
    for statement in changes:
        db.session.execute(sa.text(statement))
    db.session.commit()
