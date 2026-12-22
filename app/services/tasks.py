from dataclasses import dataclass
from datetime import date
from typing import Literal

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models import Task, TaskPriority, TaskStatus, TaskTag
from app.models.base import utcnow
from app.models.task import PRIORITY_RANK
from app.schemas.task import TaskCreate, TaskUpdate
from app.services.projects import get_project

SortField = Literal["created_at", "updated_at", "due_date", "priority", "title", "status"]
SortOrder = Literal["asc", "desc"]


@dataclass(frozen=True)
class TaskFilters:
    project_id: int | None = None
    status: list[TaskStatus] | None = None
    priority: list[TaskPriority] | None = None
    tag: str | None = None
    q: str | None = None
    due_before: date | None = None
    due_after: date | None = None
    sort: SortField = "created_at"
    order: SortOrder = "desc"


def _sort_expression(field: SortField):  # type: ignore[no-untyped-def]
    if field == "priority":
        return case(PRIORITY_RANK, value=Task.priority)
    return getattr(Task, field)


def list_tasks(
    db: Session, owner_id: int, filters: TaskFilters, *, page: int, page_size: int
) -> tuple[list[Task], int]:
    stmt = select(Task).where(Task.owner_id == owner_id)
    if filters.project_id is not None:
        stmt = stmt.where(Task.project_id == filters.project_id)
    if filters.status:
        stmt = stmt.where(Task.status.in_(filters.status))
    if filters.priority:
        stmt = stmt.where(Task.priority.in_(filters.priority))
    if filters.tag:
        stmt = stmt.where(Task.tags.any(TaskTag.name == filters.tag.strip().lower()))
    if filters.q:
        stmt = stmt.where(
            or_(
                Task.title.icontains(filters.q, autoescape=True),
                Task.description.icontains(filters.q, autoescape=True),
            )
        )
    if filters.due_before is not None:
        stmt = stmt.where(Task.due_date <= filters.due_before)
    if filters.due_after is not None:
        stmt = stmt.where(Task.due_date >= filters.due_after)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0

    expr = _sort_expression(filters.sort)
    ordered = expr.asc() if filters.order == "asc" else expr.desc()
    if filters.sort == "due_date":
        ordered = ordered.nulls_last()
    tie_breaker = Task.id.asc() if filters.order == "asc" else Task.id.desc()
    items = db.scalars(stmt.order_by(ordered, tie_breaker).offset((page - 1) * page_size).limit(page_size)).all()
    return list(items), total


def get_task(db: Session, owner_id: int, task_id: int) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.owner_id == owner_id))
    if task is None:
        raise NotFoundError("Task not found")
    return task


def _apply_status(task: Task, status: TaskStatus) -> None:
    if status == TaskStatus.DONE and task.status != TaskStatus.DONE:
        task.completed_at = utcnow()
    elif status != TaskStatus.DONE:
        task.completed_at = None
    task.status = status


def create_task(db: Session, owner_id: int, project_id: int, data: TaskCreate) -> Task:
    project = get_project(db, owner_id, project_id)
    task = Task(
        project_id=project.id,
        owner_id=owner_id,
        title=data.title,
        description=data.description,
        priority=data.priority,
        due_date=data.due_date,
        status=TaskStatus.TODO,
        tags=[TaskTag(name=name) for name in data.tags],
    )
    _apply_status(task, data.status)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


def update_task(db: Session, task: Task, data: TaskUpdate) -> Task:
    changes = data.model_dump(exclude_unset=True)
    if changes.get("project_id") is not None:
        target = get_project(db, task.owner_id, changes["project_id"])
        task.project_id = target.id
    if changes.get("status") is not None:
        _apply_status(task, changes["status"])
    if "tags" in changes:
        task.tags = [TaskTag(name=name) for name in changes["tags"] or []]
    for field in ("title", "description", "priority", "due_date"):
        if field in changes:
            if field in ("title", "priority") and changes[field] is None:
                continue
            setattr(task, field, changes[field])
    db.commit()
    db.refresh(task)
    return task


def delete_task(db: Session, task: Task) -> None:
    db.delete(task)
    db.commit()
