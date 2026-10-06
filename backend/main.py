# MMO Tools Backend API
# Python FastAPI backend for MergeVideo, Facebook, and TikTok automation

from fastapi import FastAPI, HTTPException, BackgroundTasks, UploadFile, File, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from enum import Enum
import uvicorn
from datetime import datetime
import asyncio
import httpx
import os
import shutil
from loguru import logger
from sqlalchemy.orm import Session

from services.task_service import TaskService
from services.sora_watermark import SoraWatermarkService
from services.reelshort import ReelShortService
from database import get_db, engine, Base
from models.task import TaskModel, YouTubeShortModel, ChannelConfigModel, TaskStatus as DBTaskStatus, TaskType as DBTaskType
from redis_config import get_redis, close_redis, RedisCache
from models.viral_content import ViralContent
from services.video.video_controller import router as video_router
from services.setting.setting_controller import router as setting_router
from services.google.google_auth_controller import router as google_auth_router
from services.config_controller import router as config_router
from services.social.social_controller import router as social_router
from services.social.viral_controller import router as viral_router

from services.video.browse_controller import router as browse_router

app = FastAPI(
    title="MMO Tools Backend API",
    description="Backend bridge for Sora Watermark tools",
    version="1.0.0"
)

# CORS middleware - allow all origins for flexibility
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include Routers
app.include_router(video_router)
app.include_router(setting_router)
app.include_router(google_auth_router)
app.include_router(config_router)
app.include_router(social_router)
app.include_router(viral_router)
app.include_router(browse_router)


# ==================== Models ====================

class TaskStatus(str, Enum):
    PENDING = "Pending"
    RUNNING = "Running"
    COMPLETED = "Completed"
    FAILED = "Failed"

class TaskType(str, Enum):
    SORA_WATERMARK = "SoraWatermark"
    REELSHORT_DOWNLOAD = "ReelShortDownload"
    # Deprecated/Old types (Restored to prevent crashes)
    SORA_GENERATION = "SoraGeneration"
    VIDEO_MERGE = "VideoMerge"
    MONEY_PRINTER = "MoneyPrinter"
    TIKTOK_AUTOMATION = "TikTokAutomation"
    YOUTUBE_ADB = "YouTubeADB"

class Task(BaseModel):
    id: Optional[int] = None
    name: str
    description: str
    type: TaskType
    status: TaskStatus = TaskStatus.PENDING
    progress: int = 0
    created_at: Optional[str] = None
    config: Optional[Dict[str, Any]] = {}

class VideoMergeRequest(BaseModel):
    video_paths: List[str]
    output_path: str
    transition: Optional[str] = "fade"
    audio_track: Optional[str] = None
    video_width: Optional[int] = 1920
    video_height: Optional[int] = 1080
    max_clip_duration: Optional[int] = 30


class SoraWatermarkRequest(BaseModel):
    """Request to remove watermark from Sora video"""
    shareLink: str
    channelName: Optional[str] = None
    ytsTitle: Optional[str] = None
    ytsDescription: Optional[str] = None
    ytsTag: Optional[str] = None

class SoraBatchWatermarkRequest(BaseModel):
    """Request to batch remove watermarks from Sora videos"""
    items: List[SoraWatermarkRequest]

class YouTubeShort(BaseModel):
    id: Optional[int] = None
    channel_name: Optional[str] = None
    yts_title: Optional[str] = None
    yts_description: Optional[str] = None
    yts_tag: Optional[str] = None
    link: str
    path: Optional[str] = None
    post_status: Optional[str] = "Draft"
    posted_at: Optional[str] = None
    created_at: Optional[str] = None

class ChannelConfig(BaseModel):
    id: Optional[int] = None
    channel_name: str
    output_path: str
    created_at: Optional[str] = None
    updated_at: Optional[str] = None




class ReelShortScanRequest(BaseModel):
    url: str

class ReelShortEpisode(BaseModel):
    ep_num: int
    title: str
    url: str
    m3u8: Optional[str] = None
    thumbnail: Optional[str] = None

class ReelShortDownloadRequest(BaseModel):
    seriesTitle: str
    episodes: List[ReelShortEpisode]
    outputPath: str = "./downloads/reelshort"
    concurrency: int = 1
    channelConfigId: Optional[int] = None

# ==================== Database Initialization ====================

# Create tables on startup
@app.on_event("startup")
async def startup_event():
    logger.info("🚀 Starting MMO Tools Backend...")
    
    # Initialize database
    logger.info("Creating database tables...")
    Base.metadata.create_all(bind=engine)
    logger.info("✅ Database tables created successfully!")
    
    # Initialize Redis
    logger.info("Connecting to Redis...")
    redis_client = get_redis()
    if redis_client:
        logger.info("✅ Redis connected successfully!")
    else:
        logger.warning("⚠️  Running without Redis cache")

@app.on_event("shutdown")
async def shutdown_event():
    logger.info("Shutting down MMO Tools Backend...")
    close_redis()
    logger.info("✅ Shutdown complete")

# ==================== Helper Functions ====================

def create_task_in_db(db: Session, name: str, description: str, task_type: TaskType, config: Dict = {}) -> Task:
    """Create a task in the database and return Pydantic model"""
    db_task = TaskService.create_task(
        db=db,
        name=name,
        description=description,
        task_type=DBTaskType(task_type.value),
        config=config
    )
    return Task(
        id=db_task.id,
        name=db_task.name,
        description=db_task.description,
        type=TaskType(db_task.type),
        status=TaskStatus(db_task.status),
        progress=db_task.progress,
        created_at=db_task.created_at.isoformat(),
        config=db_task.config
    )

async def update_task_progress(task_id: int, progress: int, status: TaskStatus = None):
    """Update task progress in database"""
    from database import SessionLocal
    db = SessionLocal()
    try:
        TaskService.update_task_progress(
            db=db,
            task_id=task_id,
            progress=progress,
            status=DBTaskStatus(status.value) if status else None
        )
    finally:
        db.close()

# ==================== MoneyPrinterTurbo Integration ====================



async def download_external_video(url: str, filename: str, output_dir: str = "./output/videos") -> str:
    """Download a video from an external URL to the local storage"""
    os.makedirs(output_dir, exist_ok=True)
    
    # Clean filename
    safe_filename = "".join([c for c in filename if c.isalnum() or c in "._-"]).strip()
    if not safe_filename.endswith(".mp4"):
        safe_filename += ".mp4"
        
    local_path = os.path.join(output_dir, safe_filename)
    
    # Unique name if exists
    if os.path.exists(local_path):
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_filename = f"{timestamp}_{safe_filename}"
        local_path = os.path.join(output_dir, safe_filename)

    logger.info(f"Downloading external video to: {local_path}")
    
    try:
        async with httpx.AsyncClient(timeout=600.0, follow_redirects=True) as client:
            async with client.stream("GET", url) as response:
                response.raise_for_status()
                with open(local_path, "wb") as f:
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        f.write(chunk)
        
        logger.success(f"Successfully downloaded to {local_path}")
        return os.path.abspath(local_path)
    except Exception as e:
        logger.error(f"Failed to download external video: {str(e)}")
        # Return none or raise? Let's return the URL as fallback if download fails, 
        # but for this logic we'll raise so we know it failed
        raise

# ==================== API Endpoints ====================

@app.get("/")
async def root():
    return {
        "message": "MMO Tools Backend API",
        "version": "1.0.0",
        "services": ["SoraWatermark", "ShortsLibrary", "ReelShort"]
    }

@app.get("/health")
async def health_check(db: Session = Depends(get_db)):
    """Health check endpoint with service status"""
    health_status = {
        "status": "healthy",
        "timestamp": datetime.now().isoformat(),
        "services": {}
    }
    
    # Check database
    try:
        db.execute("SELECT 1")
        health_status["services"]["database"] = "connected"
    except Exception as e:
        health_status["services"]["database"] = f"error: {str(e)}"
        health_status["status"] = "degraded"
    
    # Check Redis
    try:
        redis_client = get_redis()
        if redis_client and redis_client.ping():
            health_status["services"]["redis"] = "connected"
        else:
            health_status["services"]["redis"] = "disconnected"
    except Exception as e:
        health_status["services"]["redis"] = f"error: {str(e)}"
    
    return health_status

# ==================== Task Management ====================

@app.get("/api/tasks", response_model=List[Task])
async def get_tasks(db: Session = Depends(get_db)):
    """Get all tasks"""
    db_tasks = TaskService.get_all_tasks(db)
    return [
        Task(
            id=t.id,
            name=t.name,
            description=t.description,
            type=TaskType(t.type),
            status=TaskStatus(t.status),
            progress=t.progress,
            created_at=t.created_at.isoformat(),
            config=t.config
        )
        for t in db_tasks
    ]

@app.get("/api/tasks/{task_id}", response_model=Task)
async def get_task(task_id: int, db: Session = Depends(get_db)):
    """Get specific task"""
    db_task = TaskService.get_task(db, task_id)
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    return Task(
        id=db_task.id,
        name=db_task.name,
        description=db_task.description,
        type=TaskType(db_task.type),
        status=TaskStatus(db_task.status),
        progress=db_task.progress,
        created_at=db_task.created_at.isoformat(),
        config=db_task.config
    )

@app.delete("/api/tasks/{task_id}")
async def delete_task(task_id: int, db: Session = Depends(get_db)):
    """Delete a task"""
    success = TaskService.delete_task(db, task_id)
    if not success:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"message": "Task deleted successfully"}

@app.get("/api/debug/files")
async def debug_files():
    """Debug endpoint to list output files"""
    try:
        output_dir = "./output/videos"
        files = []
        
        if os.path.exists(output_dir):
            for filename in os.listdir(output_dir):
                file_path = os.path.join(output_dir, filename)
                if os.path.isfile(file_path):
                    files.append({
                        "filename": filename,
                        "path": file_path,
                        "absolute_path": os.path.abspath(file_path),
                        "exists": os.path.exists(file_path),
                        "size": os.path.getsize(file_path)
                    })
        
        return {
            "output_dir": output_dir,
            "absolute_output_dir": os.path.abspath(output_dir),
            "current_dir": os.getcwd(),
            "files": files
        }
    except Exception as e:
        return {"error": str(e)}

# ==================== File Upload ====================

# Create uploads directory
UPLOAD_DIR = "./uploads/videos"
os.makedirs(UPLOAD_DIR, exist_ok=True)

@app.post("/api/upload-video")
async def upload_video(file: UploadFile = File(...)):
    """Upload a video file"""
    try:
        # Validate file type
        allowed_extensions = ['.mp4', '.avi', '.mov', '.mkv', '.webm']
        file_ext = os.path.splitext(file.filename)[1].lower()
        
        if file_ext not in allowed_extensions:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed: {', '.join(allowed_extensions)}"
            )
        
        # Generate unique filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safe_filename = f"{timestamp}_{file.filename}"
        file_path = os.path.join(UPLOAD_DIR, safe_filename)
        
        # Save file
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        logger.info(f"File uploaded: {file_path}")
        
        return {
            "filename": safe_filename,
            "path": file_path,
            "size": os.path.getsize(file_path),
            "message": "File uploaded successfully"
        }
        
    except Exception as e:
        logger.error(f"Upload error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/uploaded-videos")
async def list_uploaded_videos():
    """List all uploaded videos"""
    try:
        files = []
        if os.path.exists(UPLOAD_DIR):
            for filename in os.listdir(UPLOAD_DIR):
                file_path = os.path.join(UPLOAD_DIR, filename)
                if os.path.isfile(file_path):
                    files.append({
                        "filename": filename,
                        "path": file_path,
                        "size": os.path.getsize(file_path),
                        "created": datetime.fromtimestamp(os.path.getctime(file_path)).isoformat()
                    })
        return {"files": files, "count": len(files)}
    except Exception as e:
        logger.error(f"List files error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/download-video")
async def download_video(path: str):
    """Download a video file"""
    from fastapi.responses import FileResponse
    
    try:
        logger.info(f"=== Download Request ===")
        logger.info(f"Requested path: {path}")
        
        # Fix paths missing leading / (e.g. "Users/sokhorn/..." should be "/Users/sokhorn/...")
        if not path.startswith("/") and path.startswith("Users/"):
            path = "/" + path
            logger.info(f"Fixed missing leading slash: {path}")
        
        # Handle both absolute and relative paths
        if not os.path.isabs(path):
            # If relative path, make it absolute from current directory
            abs_path = os.path.abspath(path)
            logger.info(f"Converted relative to absolute: {abs_path}")
        else:
            abs_path = path
            logger.info(f"Already absolute path: {abs_path}")
        
        # Check if file exists
        if not os.path.exists(abs_path):
            logger.error(f"❌ File not found: {abs_path}")
            
            # Try to list files in the directory to help debug
            dir_path = os.path.dirname(abs_path)
            logger.info(f"Checking directory: {dir_path}")
            
            if os.path.exists(dir_path):
                files = os.listdir(dir_path)
                logger.info(f"Files in directory: {files}")
            else:
                logger.error(f"Directory doesn't exist: {dir_path}")
            
            raise HTTPException(
                status_code=404, 
                detail=f"Video file not found at: {abs_path}"
            )
        
        # Check if it's a file (not a directory)
        if not os.path.isfile(abs_path):
            logger.error(f"❌ Path is not a file: {abs_path}")
            raise HTTPException(
                status_code=400,
                detail=f"Path is not a file: {abs_path}"
            )
        
        # Check file permissions
        if not os.access(abs_path, os.R_OK):
            logger.error(f"❌ File not readable: {abs_path}")
            raise HTTPException(
                status_code=403,
                detail=f"File not readable: {abs_path}"
            )
        
        filename = os.path.basename(abs_path)
        file_size = os.path.getsize(abs_path)
        
        logger.info(f"✅ Sending file: {filename}")
        logger.info(f"File size: {file_size} bytes")
        logger.info(f"Full path: {abs_path}")
        
        return FileResponse(
            path=abs_path,
            filename=filename,
            media_type='video/mp4',
            headers={
                'Content-Disposition': f'attachment; filename="{filename}"',
                'Access-Control-Expose-Headers': 'Content-Disposition'
            }
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Download error: {str(e)}")
        logger.exception(e)
        raise HTTPException(status_code=500, detail=f"Download error: {str(e)}")

@app.get("/api/sora/proxy-download")
async def proxy_sora_download(url: str, filename: Optional[str] = None):
    """Proxy download for Sora videos from external URLs (e.g., Cloudflare R2)"""
    from fastapi.responses import StreamingResponse
    import urllib.parse
    
    try:
        logger.info(f"=== Proxy Download Request ===")
        logger.info(f"URL: {url[:100]}...")
        
        # Validate URL
        if not url.startswith(('http://', 'https://')):
            raise HTTPException(status_code=400, detail="Invalid URL")
        
        # Extract filename from URL if not provided
        if not filename:
            # Try to get filename from Content-Disposition or URL
            parsed_url = urllib.parse.urlparse(url)
            query_params = urllib.parse.parse_qs(parsed_url.query)
            
            # Check for filename in response-content-disposition parameter
            if 'response-content-disposition' in query_params:
                disposition = query_params['response-content-disposition'][0]
                if 'filename=' in disposition:
                    filename = disposition.split('filename=')[1].strip('"')
            
            # Fallback to timestamp-based filename
            if not filename:
                filename = f"sora-video-{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
        
        logger.info(f"Downloading as: {filename}")
        
        # Stream the video from the external URL
        async with httpx.AsyncClient(timeout=300.0) as client:
            async with client.stream('GET', url) as response:
                if response.status_code != 200:
                    logger.error(f"Failed to fetch video: {response.status_code}")
                    raise HTTPException(
                        status_code=response.status_code,
                        detail=f"Failed to fetch video from source: {response.status_code}"
                    )
                
                # Get content type and length
                content_type = response.headers.get('content-type', 'video/mp4')
                content_length = response.headers.get('content-length')
                
                logger.info(f"Content-Type: {content_type}")
                logger.info(f"Content-Length: {content_length}")
                
                # Stream the response
                async def stream_video():
                    async for chunk in response.aiter_bytes(chunk_size=8192):
                        yield chunk
                
                headers = {
                    'Content-Disposition': f'attachment; filename="{filename}"',
                    'Access-Control-Expose-Headers': 'Content-Disposition',
                }
                
                if content_length:
                    headers['Content-Length'] = content_length
                
                return StreamingResponse(
                    stream_video(),
                    media_type=content_type,
                    headers=headers
                )
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"❌ Proxy download error: {str(e)}")
        logger.exception(e)
        raise HTTPException(status_code=500, detail=f"Proxy download error: {str(e)}")





# ==================== Sora Watermark Service ====================

sora_watermark_service = SoraWatermarkService(
    proxy_file="./proxy.txt"  # Optional: provide proxy file path
)

# ==================== Sora Generation Service ====================

async def process_sora_watermark(task_id: int, request: SoraWatermarkRequest):
    """Background task for Sora watermark removal"""
    from database import SessionLocal
    db = SessionLocal()
    
    try:
        await update_task_progress(task_id, 10, TaskStatus.RUNNING)
        
        # Call the watermark removal service
        result = sora_watermark_service.remove_watermark(request.shareLink)
        
        await update_task_progress(task_id, 80)
        
        if result.get("success"):
            # Store result in task config with downloadUrl at top level for easy access
            TaskService.update_task_config(
                db=db,
                task_id=task_id,
                config_updates={
                    "result": result,  # Store complete result
                    "downloadUrl": result.get("downloadUrl"),  # Top-level for easy access
                    "filename": result.get("filename"),
                    "taskId": result.get("taskId"),
                    "expiresAt": result.get("expiresAt"),
                    "message": result.get("message"),
                    "shareLink": request.shareLink,
                    "channelName": request.channelName,
                    "ytsTitle": request.ytsTitle,
                    "ytsDescription": request.ytsDescription,
                    "ytsTag": request.ytsTag
                }
            )
            
            # Store in the youtube_shorts table (Always create a record if removal is successful)
            try:
                # Try to download the video locally
                local_path = None
                if result.get("downloadUrl"):
                    try:
                        filename = result.get("filename") or f"sora_{task_id}.mp4"
                        
                        # Check for custom path in channel config
                        custom_output_dir = "./output/videos"
                        if request.channelName:
                            channel_config = db.query(ChannelConfigModel).filter(ChannelConfigModel.channel_name == request.channelName).first()
                            if channel_config and channel_config.output_path:
                                output_path = channel_config.output_path
                                # Ensure absolute path (fix paths missing leading /)
                                if not output_path.startswith("/") and output_path.startswith("Users/"):
                                    output_path = "/" + output_path
                                custom_output_dir = output_path
                                logger.info(f"Using custom output directory for channel {request.channelName}: {custom_output_dir}")
                        
                        local_path = await download_external_video(result.get("downloadUrl"), filename, custom_output_dir)
                        logger.info(f"Local path saved: {local_path}")
                    except Exception as e:
                        logger.error(f"Auto-download failed: {str(e)}")
                
                # Check if a record with the same link and channel already exists
                existing_short = db.query(YouTubeShortModel).filter(
                    YouTubeShortModel.link == (result.get("downloadUrl") or request.shareLink),
                    YouTubeShortModel.channel_name == request.channelName
                ).first()

                if existing_short:
                    # Update metadata but preserve post_status and posted_at
                    existing_short.yts_title = request.ytsTitle or existing_short.yts_title
                    existing_short.yts_description = request.ytsDescription or existing_short.yts_description
                    existing_short.yts_tag = request.ytsTag or existing_short.yts_tag
                    existing_short.path = local_path or existing_short.path
                    db.commit()
                    db.refresh(existing_short)
                    yt_short_id = existing_short.id
                    logger.info(f"Updated existing YouTube Short record {yt_short_id}")
                else:
                    # Create new record
                    yt_short = YouTubeShortModel(
                        channel_name=request.channelName,
                        yts_title=request.ytsTitle or f"Sora Video {task_id}",
                        yts_description=request.ytsDescription,
                        yts_tag=request.ytsTag,
                        link=result.get("downloadUrl") or request.shareLink,
                        path=local_path or result.get("filename")
                    )
                    db.add(yt_short)
                    db.commit()
                    db.refresh(yt_short)
                    yt_short_id = yt_short.id
                    logger.info(f"Created new YouTube Short record {yt_short_id}")

            except Exception as e:
                logger.error(f"Failed to create YouTube Short record: {str(e)}")
            
            # Always mark task as completed if watermark removal was successful
            await update_task_progress(task_id, 100, TaskStatus.COMPLETED)
        else:
            # Store error from the service result
            TaskService.update_task_config(
                db=db,
                task_id=task_id,
                config_updates={
                    "error": result.get("error"),
                    "message": result.get("message"),
                    "shareLink": request.shareLink
                }
            )
            await update_task_progress(task_id, 0, TaskStatus.FAILED)
            
    except Exception as e:
        logger.error(f"Sora watermark removal error: {str(e)}")
        TaskService.update_task_config(
            db=db,
            task_id=task_id,
            config_updates={"error": str(e)}
        )
        db_task = TaskService.get_task(db, task_id)
        if db_task:
            await update_task_progress(task_id, db_task.progress, TaskStatus.FAILED)
    finally:
        db.close()

@app.post("/api/sora/remove-watermark", response_model=Task)
async def remove_sora_watermark(request: SoraWatermarkRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Remove watermark from Sora video"""
    task = create_task_in_db(
        db=db,
        name="Sora Watermark Removal",
        description=f"Removing watermark from: {request.shareLink[:50]}...",
        task_type=TaskType.SORA_WATERMARK,
        config=request.dict()
    )
    
    background_tasks.add_task(process_sora_watermark, task.id, request)
    return task

@app.post("/api/sora/batch-remove-watermark")
async def batch_remove_sora_watermark(request: SoraBatchWatermarkRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Batch remove watermarks from Sora videos"""
    tasks = []
    
    for item in request.items:
        task = create_task_in_db(
            db=db,
            name="Sora Watermark Removal (Batch)",
            description=f"Removing watermark from: {item.shareLink[:50]}...",
            task_type=TaskType.SORA_WATERMARK,
            config=item.dict()
        )
        background_tasks.add_task(process_sora_watermark, task.id, item)
        tasks.append(task)
        
    return {
        "message": f"Started batch removal for {len(request.items)} videos",
        "tasks": tasks,
        "total": len(tasks)
    }

# ==================== Statistics ====================

@app.get("/api/stats")
async def get_statistics(db: Session = Depends(get_db)):
    """Get task statistics"""
    total = db.query(TaskModel).count()
    pending = db.query(TaskModel).filter(TaskModel.status == TaskStatus.PENDING.value).count()
    running = db.query(TaskModel).filter(TaskModel.status == TaskStatus.RUNNING.value).count()
    completed = db.query(TaskModel).filter(TaskModel.status == TaskStatus.COMPLETED.value).count()
    failed = db.query(TaskModel).filter(TaskModel.status == TaskStatus.FAILED.value).count()
    
    return {
        "total": total,
        "pending": pending,
        "running": running,
        "completed": completed,
        "failed": failed
    }

# ==================== YouTube Shorts Endpoints ====================

@app.get("/api/youtube/shorts", response_model=List[YouTubeShort])
async def get_youtube_shorts(db: Session = Depends(get_db)):
    """Get all stored YouTube Shorts records"""
    shorts = db.query(YouTubeShortModel).order_by(YouTubeShortModel.created_at.desc()).all()
    return [
        YouTubeShort(
            id=s.id,
            channel_name=s.channel_name,
            yts_title=s.yts_title,
            yts_description=s.yts_description,
            yts_tag=s.yts_tag,
            link=s.link,
            path=s.path,
            post_status=s.post_status,
            posted_at=s.posted_at.isoformat() if s.posted_at else None,
            created_at=s.created_at.isoformat() if s.created_at else None
        ) for s in shorts
    ]

class YouTubeShortUpdate(BaseModel):
    post_status: Optional[str] = None
    posted_at: Optional[str] = None
    channel_name: Optional[str] = None
    yts_title: Optional[str] = None
    yts_description: Optional[str] = None
    yts_tag: Optional[str] = None

@app.patch("/api/youtube/shorts/{short_id}", response_model=YouTubeShort)
async def update_youtube_short(short_id: int, update: YouTubeShortUpdate, db: Session = Depends(get_db)):
    """Update a YouTube Short record (status, date)"""
    from models.task import YouTubeShortModel
    short = db.query(YouTubeShortModel).filter(YouTubeShortModel.id == short_id).first()
    if not short:
        raise HTTPException(status_code=404, detail="Short not found")
    
    if update.post_status is not None:
        short.post_status = update.post_status
    
    if update.posted_at is not None:
        try:
            from datetime import datetime
            short.posted_at = datetime.fromisoformat(update.posted_at.replace('Z', '+00:00'))
        except:
            short.posted_at = None
    
    if update.channel_name is not None:
        short.channel_name = update.channel_name
    if update.yts_title is not None:
        short.yts_title = update.yts_title
    if update.yts_description is not None:
        short.yts_description = update.yts_description
    if update.yts_tag is not None:
        short.yts_tag = update.yts_tag
            
    db.commit()
    
    # Sync status back to any tasks that reference this short
    try:
        from models.task import TaskModel
        tasks = db.query(TaskModel).filter(TaskModel.config["youtube_short_id"].astext == str(short_id)).all()
        for t in tasks:
            new_config = dict(t.config)
            new_config["post_status"] = update.post_status
            t.config = new_config
        db.commit()
    except Exception as e:
        logger.warning(f"Failed to sync post_status to tasks: {str(e)}")

    db.refresh(short)
    return YouTubeShort(
        id=short.id,
        channel_name=short.channel_name,
        yts_title=short.yts_title,
        yts_description=short.yts_description,
        yts_tag=short.yts_tag,
        link=short.link,
        path=short.path,
        post_status=short.post_status,
        posted_at=short.posted_at.isoformat() if short.posted_at else None,
        created_at=short.created_at.isoformat() if short.created_at else None
    )

@app.delete("/api/youtube/shorts/{short_id}")
async def delete_youtube_short(short_id: int, db: Session = Depends(get_db)):
    """Delete a YouTube Short record"""
    short = db.query(YouTubeShortModel).filter(YouTubeShortModel.id == short_id).first()
    if not short:
        logger.warning(f"Attempted to delete non-existent short: {short_id}")
        raise HTTPException(status_code=404, detail="Short not found")
    
    try:
        db.delete(short)
        db.commit()
        logger.info(f"Successfully deleted YouTube Short record: {short_id}")
        return {"message": "Record deleted successfully"}
    except Exception as e:
        db.rollback()
        logger.error(f"Failed to delete short {short_id}: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

# ==================== Channel Config Endpoints ====================

@app.get("/api/youtube/configs", response_model=List[ChannelConfig])
async def get_channel_configs(db: Session = Depends(get_db)):
    """Get all channel configurations"""
    configs = db.query(ChannelConfigModel).all()
    return [
        ChannelConfig(
            id=c.id,
            channel_name=c.channel_name,
            output_path=c.output_path,
            created_at=c.created_at.isoformat() if c.created_at else None,
            updated_at=c.updated_at.isoformat() if c.updated_at else None
        ) for c in configs
    ]

@app.post("/api/youtube/configs", response_model=ChannelConfig)
async def save_channel_config(config: ChannelConfig, db: Session = Depends(get_db)):
    """Save or update a channel configuration"""
    db_config = db.query(ChannelConfigModel).filter(ChannelConfigModel.channel_name == config.channel_name).first()
    
    if db_config:
        db_config.output_path = config.output_path
        db_config.updated_at = datetime.now()
    else:
        db_config = ChannelConfigModel(
            channel_name=config.channel_name,
            output_path=config.output_path
        )
        db.add(db_config)
    
    db.commit()
    db.refresh(db_config)
    
    return ChannelConfig(
        id=db_config.id,
        channel_name=db_config.channel_name,
        output_path=db_config.output_path,
        created_at=db_config.created_at.isoformat() if db_config.created_at else None,
        updated_at=db_config.updated_at.isoformat() if db_config.updated_at else None
    )

@app.delete("/api/youtube/configs/{channel_name}")
async def delete_channel_config(channel_name: str, db: Session = Depends(get_db)):
    """Delete a channel configuration"""
    db_config = db.query(ChannelConfigModel).filter(ChannelConfigModel.channel_name == channel_name).first()
    if not db_config:
        raise HTTPException(status_code=404, detail="Configuration not found")
    
    db.delete(db_config)
    db.commit()
    return {"message": f"Configuration for {channel_name} deleted successfully"}



# ==================== ReelShort Service ====================

reelshort_service = ReelShortService()

@app.post("/api/reelshort/scan")
async def scan_reelshort_series(request: ReelShortScanRequest):
    """Scan a ReelShort series and return episode info"""
    try:
        result = await reelshort_service.scan_series(request.url)
        return result
    except Exception as e:
        logger.error(f"ReelShort scan error: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))

async def process_reelshort_download(task_id: int, request: ReelShortDownloadRequest):
    """Background task for ReelShort batch download"""
    from database import SessionLocal
    db = SessionLocal()
    
    try:
        await update_task_progress(task_id, 5, TaskStatus.RUNNING)
        total_eps = len(request.episodes)
        
        for i, ep in enumerate(request.episodes):
            # Convert Pydantic model to dict
            ep_dict = ep.dict()
            
            # Progress callback for this episode
            def ep_progress(p):
                # Calculate overall progress
                base_progress = int((i / total_eps) * 100)
                current_ep_contribution = int((p / 100) * (100 / total_eps))
                asyncio.run_coroutine_threadsafe(
                    update_task_progress(task_id, base_progress + current_ep_contribution),
                    asyncio.get_event_loop()
                )

            success = await reelshort_service.download_episode(
                ep=ep_dict,
                series_title=request.seriesTitle,
                output_path=request.outputPath
            )
            
            if not success:
               logger.warning(f"Failed to download episode {ep.ep_num}")
            else:
                # Create DownloadVideo record if channelConfigId is provided
                if request.channelConfigId:
                    try:
                        from models.task import DownloadVideo
                        filename = f"{request.seriesTitle}_EP{ep.ep_num}.mp4" # Basic naming convention
                        # Fix path - reelshort_service handles the actual path, let's assume it follows outputPath
                        file_path = os.path.abspath(os.path.join(request.outputPath, filename))
                        
                        db_video = DownloadVideo(
                            channel_config_id=request.channelConfigId,
                            video_provider="reelshort",
                            link=ep.url,
                            path=file_path
                        )
                        db.add(db_video)
                        db.commit()
                        logger.info(f"Saved DownloadVideo record for episode {ep.ep_num}")
                    except Exception as db_err:
                        logger.error(f"Failed to save DB record for episode {ep.ep_num}: {str(db_err)}")
                        db.rollback()
            
            # Update progress after each episode
            await update_task_progress(task_id, int(((i + 1) / total_eps) * 100))

        await update_task_progress(task_id, 100, TaskStatus.COMPLETED)
        
    except Exception as e:
        logger.error(f"ReelShort download error: {str(e)}")
        TaskService.update_task_config(
            db=db,
            task_id=task_id,
            config_updates={"error": str(e)}
        )
        db_task = TaskService.get_task(db, task_id)
        if db_task:
            await update_task_progress(task_id, db_task.progress, TaskStatus.FAILED)
    finally:
        db.close()

@app.post("/api/reelshort/download", response_model=Task)
async def start_reelshort_download(request: ReelShortDownloadRequest, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    """Start batch download for ReelShort episodes"""
    task = create_task_in_db(
        db=db,
        name=f"ReelShort: {request.seriesTitle}",
        description=f"Downloading {len(request.episodes)} episodes",
        task_type=TaskType.REELSHORT_DOWNLOAD,
        config=request.dict()
    )
    
    background_tasks.add_task(process_reelshort_download, task.id, request)
    return task

if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )
