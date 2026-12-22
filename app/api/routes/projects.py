from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models import Project, Task
from app.schemas.common import Page
from app.schemas.project import ProjectCreate, ProjectRead, ProjectUpdate
from app.schemas.task import TaskCreate, TaskRead
from app.services import projects as project_service
from app.services import tasks as task_service

router = APIRouter(prefix="/projects", tags=["projects"])


@router.get("", response_model=Page[ProjectRead])
def list_projects(
    db: DbSession,
    user: CurrentUser,
    q: Annotated[str | None, Query(max_length=120, description="Case-insensitive name search")] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[ProjectRead]:
    items, total = project_service.list_projects(db, user.id, q=q, page=page, page_size=page_size)
    return Page[ProjectRead].build([ProjectRead.model_validate(p) for p in items], total, page, page_size)


@router.post("", response_model=ProjectRead, status_code=status.HTTP_201_CREATED)
def create_project(payload: ProjectCreate, db: DbSession, user: CurrentUser) -> Project:
    return project_service.create_project(db, user.id, payload)


@router.get("/{project_id}", response_model=ProjectRead)
def get_project(project_id: int, db: DbSession, user: CurrentUser) -> Project:
    return project_service.get_project(db, user.id, project_id)


@router.patch("/{project_id}", response_model=ProjectRead)
def update_project(project_id: int, payload: ProjectUpdate, db: DbSession, user: CurrentUser) -> Project:
    project = project_service.get_project(db, user.id, project_id)
    return project_service.update_project(db, project, payload)


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project(project_id: int, db: DbSession, user: CurrentUser) -> Response:
    project = project_service.get_project(db, user.id, project_id)
    project_service.delete_project(db, project)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{project_id}/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(project_id: int, payload: TaskCreate, db: DbSession, user: CurrentUser) -> Task:
    return task_service.create_task(db, user.id, project_id, payload)
