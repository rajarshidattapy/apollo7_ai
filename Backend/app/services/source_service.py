from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.core.script_parsers import parse_script_file
from app.core.storage import build_storage_key, get_storage
from app.domain.enums import ProjectStatus, SourceType
from app.models.orm import ProjectORM, SourceAssetORM
from app.orchestration.engine import orchestration_engine
from app.schemas.common import SourceCreateTextRequest, SourceResponse


def _normalize_text(text: str) -> str:
    return " ".join(text.split()).strip()


def _to_response(source: SourceAssetORM) -> SourceResponse:
    return SourceResponse(
        id=source.id,
        project_id=source.project_id,
        source_type=SourceType(source.source_type),
        original_filename=source.original_filename,
        mime_type=source.mime_type,
        normalized_text=source.normalized_text,
        created_at=source.created_at,
    )


class SourceService:
    async def add_text(
        self,
        session: AsyncSession,
        project: ProjectORM,
        data: SourceCreateTextRequest,
    ) -> SourceResponse:
        normalized = _normalize_text(data.text)
        source = SourceAssetORM(
            project_id=project.id,
            source_type=SourceType.TEXT,
            mime_type="text/plain",
            normalized_text=normalized,
        )
        session.add(source)
        await self._mark_ingesting(session, project)
        await session.flush()
        return _to_response(source)

    async def add_file(
        self,
        session: AsyncSession,
        project: ProjectORM,
        filename: str,
        mime_type: str,
        content: bytes,
    ) -> SourceResponse:
        storage = get_storage()
        key = build_storage_key(project.id, "sources", filename)
        await storage.put(key, content, mime_type)

        source_type = SourceType.DOCUMENT
        normalized_text = None
        if mime_type.startswith("text/"):
            source_type = SourceType.TEXT
            normalized_text = _normalize_text(content.decode("utf-8", errors="replace"))

        source = SourceAssetORM(
            project_id=project.id,
            source_type=source_type,
            original_filename=filename,
            mime_type=mime_type,
            storage_key=key,
            normalized_text=normalized_text,
        )
        session.add(source)
        await self._mark_ingesting(session, project)
        await session.flush()
        return _to_response(source)

    async def upload_script_file(
        self,
        session: AsyncSession,
        project: ProjectORM,
        filename: str,
        mime_type: str | None,
        content: bytes,
    ) -> SourceResponse:
        """Parse .txt / .docx / .pdf into normalized script text, then store as source."""
        normalized_text, resolved_mime = parse_script_file(
            filename=filename,
            content=content,
            mime_type=mime_type,
        )

        storage = get_storage()
        key = build_storage_key(project.id, "scripts", filename)
        await storage.put(key, content, resolved_mime)

        lower = filename.lower()
        source_type = SourceType.TEXT if lower.endswith(".txt") else SourceType.DOCUMENT

        source = SourceAssetORM(
            project_id=project.id,
            source_type=source_type,
            original_filename=filename,
            mime_type=resolved_mime,
            storage_key=key,
            normalized_text=normalized_text,
            metadata_={
                "upload_kind": "script_file",
                "char_count": len(normalized_text),
                "word_count": len(normalized_text.split()),
            },
        )
        session.add(source)
        await self._mark_ingesting(session, project)
        await session.flush()
        return _to_response(source)

    async def _mark_ingesting(self, session: AsyncSession, project: ProjectORM) -> None:
        if project.status == ProjectStatus.DRAFT:
            await orchestration_engine.transition_project(
                session,
                project,
                ProjectStatus.INGESTING_SOURCE,
                project.current_workflow_run_id,
                event_type="source_ingested",
            )

    async def list_sources(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> list[SourceResponse]:
        result = await session.execute(
            select(SourceAssetORM)
            .where(SourceAssetORM.project_id == project_id)
            .order_by(SourceAssetORM.created_at.desc())
        )
        return [_to_response(s) for s in result.scalars().all()]

    async def get_normalized_story(
        self,
        session: AsyncSession,
        project_id: UUID,
    ) -> str:
        result = await session.execute(
            select(SourceAssetORM)
            .where(SourceAssetORM.project_id == project_id)
            .order_by(SourceAssetORM.created_at.desc())
        )
        sources = result.scalars().all()
        texts = [s.normalized_text for s in sources if s.normalized_text]
        if not texts:
            raise AppError(
                code="NO_SOURCE_TEXT",
                message="No normalized source text found for this project.",
                status_code=422,
            )
        return "\n\n".join(texts)


source_service = SourceService()
