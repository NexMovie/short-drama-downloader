"""
Database models for MMO Tools
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Enum as SQLEnum, JSON, ForeignKey
from sqlalchemy.sql import func
from sqlalchemy.orm import relationship
from database import Base
from enum import Enum
from datetime import datetime

class TaskStatus(str, Enum):
    PENDING = "Pending"
    RUNNING = "Running"
    COMPLETED = "Completed"
    FAILED = "Failed"

class TaskType(str, Enum):
    SORA_WATERMARK = "SoraWatermark"
    REELSHORT_DOWNLOAD = "ReelShortDownload"
    SUBTITLE_CREATION = "SubtitleCreation"

class VideoType(str, Enum):
    SHORT = "short"
    LONG = "long"

class StorageType(str, Enum):
    LOCAL = "local"
    SERVER = "server"
    OTHER = "other"

class TaskModel(Base):
    """Database model for tasks"""
    __tablename__ = "tasks"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    type = Column(String(50), nullable=False, index=True)
    status = Column(String(50), default=TaskStatus.PENDING.value, nullable=False, index=True)
    progress = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    config = Column(JSON, nullable=True)

    def to_dict(self):
        """Convert model to dictionary"""
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "type": self.type,
            "status": self.status,
            "progress": self.progress,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "config": self.config or {}
        }

class YouTubeShortModel(Base):
    """Database model for YouTube Shorts ready videos"""
    __tablename__ = "youtube_shorts"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    channel_name = Column(String(255), nullable=True)
    yts_title = Column(String(255), nullable=True)
    yts_description = Column(Text, nullable=True)
    yts_tag = Column(Text, nullable=True)
    link = Column(Text, nullable=False) # The watermark link
    path = Column(String(1024), nullable=True) # local file path
    post_status = Column(String(50), default="Draft", nullable=False) # Draft, Scheduled, Posted
    posted_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    def to_dict(self):
        """Convert model to dictionary"""
        return {
            "id": self.id,
            "channel_name": self.channel_name,
            "yts_title": self.yts_title,
            "yts_description": self.yts_description,
            "yts_tag": self.yts_tag,
            "link": self.link,
            "path": self.path,
            "post_status": self.post_status,
            "posted_at": self.posted_at.isoformat() if self.posted_at else None,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }

class ChannelConfigModel(Base):
    """Database model for per-channel configuration"""
    __tablename__ = "channel_configs"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    channel_name = Column(String(255), unique=True, nullable=False, index=True)
    output_path = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)
    download_videos = relationship("DownloadVideo", back_populates="channel_config")

    def to_dict(self):
        return {
            "id": self.id,
            "channel_name": self.channel_name,
            "output_path": self.output_path,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None
        }

class DownloadVideo(Base):
    __tablename__ = "download_videos"
    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    channel_config_id = Column(Integer, ForeignKey("channel_configs.id"), nullable=False)
    channel_config = relationship("ChannelConfigModel", back_populates="download_videos")
    video_provider = Column(SQLEnum("reelshort", "sora", "dub", name="video_provider_type"), nullable=False)
    link = Column(Text, nullable=False)
    path = Column(String(1024), nullable=True)
    
    video_type = Column(SQLEnum("short", "long", name="video_type_enum"), default="short", nullable=False)
    storage_type = Column(SQLEnum("local", "server", "other", name="storage_type_enum"), default="server", nullable=False)
    thumbnail = Column(String(1024), nullable=True)
    metadata_info = Column(JSON, nullable=True) # Renamed to metadata_info to avoid conflict with SQLAlchemy metadata property
    
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    def to_dict(self):
        return {
            "id": self.id,
            "video_provider": self.video_provider,
            "link": self.link,
            "path": self.path,
            "video_type": self.video_type,
            "storage_type": self.storage_type,
            "thumbnail": self.thumbnail,
            "metadata": self.metadata_info,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }
