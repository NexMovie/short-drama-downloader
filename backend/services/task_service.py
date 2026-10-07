from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session
from models.task import TaskModel, TaskStatus, TaskType

class TaskService:
    @staticmethod
    def create_task(db: Session, name: str, description: str, task_type: TaskType, config: Dict = {}) -> TaskModel:
        task = TaskModel(
            name=name,
            description=description,
            type=task_type.value if hasattr(task_type, 'value') else str(task_type),
            status=TaskStatus.PENDING.value,
            progress=0,
            config=config or {}
        )
        db.add(task)
        db.commit()
        db.refresh(task)
        return task

    @staticmethod
    def update_task_progress(db: Session, task_id: int, progress: int, status: Optional[TaskStatus] = None) -> Optional[TaskModel]:
        task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
        if not task:
            return None
        task.progress = progress
        if status:
            task.status = status.value if hasattr(status, 'value') else str(status)
        db.commit()
        db.refresh(task)
        return task

    @staticmethod
    def update_task_config(db: Session, task_id: int, config_updates: Dict[str, Any]) -> Optional[TaskModel]:
        task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
        if not task:
            return None
        current = dict(task.config or {})
        current.update(config_updates)
        task.config = current
        db.commit()
        db.refresh(task)
        return task

    @staticmethod
    def get_all_tasks(db: Session) -> List[TaskModel]:
        return db.query(TaskModel).order_by(TaskModel.created_at.desc()).all()

    @staticmethod
    def get_task(db: Session, task_id: int) -> Optional[TaskModel]:
        return db.query(TaskModel).filter(TaskModel.id == task_id).first()

    @staticmethod
    def delete_task(db: Session, task_id: int) -> bool:
        task = db.query(TaskModel).filter(TaskModel.id == task_id).first()
        if not task:
            return False
        db.delete(task)
        db.commit()
        return True
