from datetime import date
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models import Task, TaskPriority, TaskStatus
from app.schemas.common import Page
from app.schemas.task import TaskRead, TaskUpdate
from app.services import tasks as task_service
from app.services.tasks import SortField, SortOrder, TaskFilters

router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskRead])
def list_tasks(
    db: DbSession,
    user: CurrentUser,
    project_id: Annotated[int | None, Query(gt=0)] = None,
    status_filter: Annotated[list[TaskStatus] | None, Query(alias="status")] = None,
    priority: Annotated[list[TaskPriority] | None, Query()] = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    q: Annotated[str | None, Query(max_length=200, description="Search title and description")] = None,
    due_before: date | None = None,
    due_after: date | None = None,
    sort: SortField = "created_at",
    order: SortOrder = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[TaskRead]:
    filters = TaskFilters(
        project_id=project_id,
        status=status_filter,
        priority=priority,
        tag=tag,
        q=q,
        due_before=due_before,
        due_after=due_after,
        sort=sort,
        order=order,
    )
    items, total = task_service.list_tasks(db, user.id, filters, page=page, page_size=page_size)
    return Page[TaskRead].build([TaskRead.model_validate(t) for t in items], total, page, page_size)


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: int, db: DbSession, user: CurrentUser) -> Task:
    return task_service.get_task(db, user.id, task_id)


@router.patch("/{task_id}", response_model=TaskRead)
def update_task(task_id: int, payload: TaskUpdate, db: DbSession, user: CurrentUser) -> Task:
    task = task_service.get_task(db, user.id, task_id)
    return task_service.update_task(db, task, payload)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: DbSession, user: CurrentUser) -> Response:
    task = task_service.get_task(db, user.id, task_id)
    task_service.delete_task(db, task)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
