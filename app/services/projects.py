from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models import Project
from app.schemas.project import ProjectCreate, ProjectUpdate


def _ensure_unique_name(db: Session, owner_id: int, name: str, exclude_id: int | None = None) -> None:
    stmt = select(Project.id).where(Project.owner_id == owner_id, func.lower(Project.name) == name.lower())
    if exclude_id is not None:
        stmt = stmt.where(Project.id != exclude_id)
    if db.scalar(stmt) is not None:
        raise ConflictError("You already have a project with this name")


def list_projects(db: Session, owner_id: int, *, q: str | None, page: int, page_size: int) -> tuple[list[Project], int]:
    stmt = select(Project).where(Project.owner_id == owner_id)
    if q:
        stmt = stmt.where(Project.name.icontains(q, autoescape=True))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(Project.created_at.desc(), Project.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return list(items), total


def get_project(db: Session, owner_id: int, project_id: int) -> Project:
    # Filtering by owner means other users' projects are indistinguishable from missing ones.
    project = db.scalar(select(Project).where(Project.id == project_id, Project.owner_id == owner_id))
    if project is None:
        raise NotFoundError("Project not found")
    return project


def create_project(db: Session, owner_id: int, data: ProjectCreate) -> Project:
    _ensure_unique_name(db, owner_id, data.name)
    project = Project(owner_id=owner_id, name=data.name, description=data.description)
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def update_project(db: Session, project: Project, data: ProjectUpdate) -> Project:
    changes = data.model_dump(exclude_unset=True)
    if changes.get("name") is not None:
        _ensure_unique_name(db, project.owner_id, changes["name"], exclude_id=project.id)
    for field, value in changes.items():
        if field == "name" and value is None:
            continue
        setattr(project, field, value)
    db.commit()
    db.refresh(project)
    return project


def delete_project(db: Session, project: Project) -> None:
    db.delete(project)
    db.commit()
