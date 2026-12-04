"""Repository management service."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.analysis.ast_parser import analyze_project
from app.core.config import Settings
from app.core.logging import get_logger
from app.models.entities import Repository, RepositoryVersion
from app.repositories.importer import (
    ImportError_,
    import_github_repository,
    import_local_repository,
)

logger = get_logger("repository_service")


class RepositoryService:
    def __init__(self, settings: Settings):
        self.settings = settings

    async def import_repository(
        self,
        session: AsyncSession,
        name: str,
        source_type: str,
        source_uri: str,
        commit: str | None = None,
    ) -> Repository:
        if source_type == "local":
            result = import_local_repository(source_uri, self.settings, commit)
        elif source_type == "github":
            result = import_github_repository(source_uri, self.settings, commit)
        else:
            raise ImportError_(f"Unsupported source type: {source_type}")

        repo = Repository(
            name=name,
            source_type=source_type,
            source_uri=result.source_uri,
            default_commit=result.commit_sha,
            workspace_path=str(result.workspace_path),
            indexed=False,
            metadata_json={
                "file_count": result.file_count,
                "total_bytes": result.total_bytes,
            },
        )
        session.add(repo)
        await session.flush()
        session.add(
            RepositoryVersion(
                repository_id=repo.id,
                commit_sha=result.commit_sha,
                checked_out_path=str(result.workspace_path),
            )
        )
        await session.flush()
        logger.info("repository_imported", repo_id=repo.id, commit=result.commit_sha)
        return repo

    async def get(self, session: AsyncSession, repo_id: str) -> Repository | None:
        result = await session.execute(select(Repository).where(Repository.id == repo_id))
        return result.scalar_one_or_none()

    async def list_all(self, session: AsyncSession) -> list[Repository]:
        result = await session.execute(select(Repository).order_by(Repository.created_at.desc()))
        return list(result.scalars().all())

    def inspect(self, repo: Repository) -> dict[str, Any]:
        structure = analyze_project(Path(repo.workspace_path))
        return structure.summary()

    def tree(self, repo: Repository) -> list[dict[str, Any]]:
        structure = analyze_project(Path(repo.workspace_path))
        return [
            {
                "path": f.path,
                "is_test": f.is_test,
                "loc": f.loc,
                "symbols": [
                    {"name": s.name, "kind": s.kind, "line": s.start_line}
                    for s in f.symbols
                ],
            }
            for f in structure.python_files
        ]
