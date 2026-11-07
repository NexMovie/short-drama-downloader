"""Start local subtitle jobs; use the existing task endpoints to poll them."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from loguru import logger
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, HttpUrl
from sqlalchemy.orm import Session
import os

from database import SessionLocal, get_db
from models.task import TaskStatus, TaskType
from services.subtitles import SubtitleService
from services.task_service import TaskService


def _web_url(value: str) -> str:
    HttpUrl(value)
    return value


class SubtitleRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: Annotated[str, AfterValidator(_web_url)]
    output_dir: str = Field(default="./downloads/subtitles", min_length=1, max_length=4096)
    language: str | None = Field(default=None, pattern=r"^[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]+)*$")
    video_path: str | None = Field(default=None, min_length=1, max_length=4096)
    initial_prompt: str | None = Field(default=None, max_length=2000)
    original_only: bool = False


class SubtitleTask(BaseModel):
    id: int
    name: str
    description: str | None
    type: str
    status: str
    progress: int
    created_at: str | None
    config: dict


router = APIRouter(prefix="/api/subtitles", tags=["Subtitles"])
subtitle_service = SubtitleService()


def process_subtitles(task_id: int, request: SubtitleRequest):
    # FastAPI runs synchronous background tasks in its thread pool. Inference and
    # subprocess waits must not block the event loop or task-polling requests.
    with SessionLocal() as db:
        def progress(percent, stage):
            TaskService.update_task_config(db, task_id, {"stage": stage})
            TaskService.update_task_progress(db, task_id, percent, TaskStatus.RUNNING)
        try:
            result = subtitle_service.create(**request.model_dump(), progress=progress)
            TaskService.update_task_config(db, task_id, {"result": result, "stage": "completed"})
            TaskService.update_task_progress(db, task_id, 100, TaskStatus.COMPLETED)
        except Exception as exc:
            db.rollback()
            logger.error("Subtitle task {} failed: {}", task_id, type(exc).__name__)
            TaskService.update_task_config(db, task_id, {"error": str(exc), "stage": "failed"})
            task = TaskService.get_task(db, task_id)
            if task:
                TaskService.update_task_progress(db, task_id, task.progress, TaskStatus.FAILED)


@router.post("", status_code=202, response_model=SubtitleTask, summary="Create SRT using original subtitles before Whisper")
def create_subtitles(request: SubtitleRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Start a local background job and poll GET /api/tasks/{id}.

    Prefer original source or embedded text subtitles for the requested language.
    Whisper large-v3 runs only after successful inspection finds none. Failures
    stop the job. config.result reports backend paths, provenance and review
    counts; config.error describes failure. Requires a long-lived local backend.
    """
    if os.getenv("VERCEL"):
        raise HTTPException(503, "SRT jobs require the local long-lived backend; serverless background tasks are not supported.")
    task = TaskService.create_task(
        db, name="Create SRT", description="Check original subtitles before Whisper transcription",
        task_type=TaskType.SUBTITLE_CREATION, config={**request.model_dump(), "stage": "pending"},
    )
    response = task.to_dict()
    background_tasks.add_task(process_subtitles, task.id, request)
    return response
