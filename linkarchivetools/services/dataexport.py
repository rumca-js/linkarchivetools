"""Data export service and JSON entry exporter strategies."""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import tempfile
from typing import Any, Dict, IO, List, Optional, Tuple, Union

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .configurationentry import ConfigurationEntryService
from ..model.definitions import DataExport, LinkDataModel
from .ormservice import OrmService

logger = logging.getLogger(__name__)

SUPPORTED_EXPORT_TYPES = ("local",)
SUPPORTED_EXPORT_DATA_MODES = ("notime", "yearly", "daily")
DEFAULT_EXPORT_BATCH_SIZE = 1000


def _iso_or_none(value: Optional[datetime]) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is not None:
        return value.astimezone(timezone.utc).isoformat()
    return value.isoformat()


class BaseExporter(ABC):
    """Abstract base strategy for data exporters."""

    @abstractmethod
    def export(
        self,
        session: Session,
        config: DataExport,
        target_dir: Path,
        batch_size: int = DEFAULT_EXPORT_BATCH_SIZE,
    ) -> Dict[str, Any]:
        """Executes the export and returns a summary dictionary."""


class JsonEntryExporter(BaseExporter):
    """Streams LinkDataModel entries in batches to JSON files."""

    create_empty_root_file: bool = False

    @staticmethod
    def _serialize_entry(entry: LinkDataModel) -> Dict[str, Any]:
        tags = []
        raw_tags = getattr(entry, "tags", None)
        if raw_tags:
            for tag_obj in raw_tags:
                tag_name = getattr(tag_obj, "tag", None)
                if tag_name is not None:
                    tags.append(tag_name)

        return {
            "id": entry.id,
            "link": entry.link,
            "source_url": entry.source_url,
            "title": entry.title,
            "description": entry.description,
            "author": entry.author,
            "album": entry.album,
            "language": entry.language,
            "thumbnail": entry.thumbnail,
            "status_code": entry.status_code,
            "bookmarked": bool(entry.bookmarked),
            "permanent": bool(entry.permanent),
            "page_rating": entry.page_rating,
            "date_published": _iso_or_none(entry.date_published),
            "date_created": _iso_or_none(entry.date_created),
            "date_update_last": _iso_or_none(entry.date_update_last),
            "date_last_modified": _iso_or_none(entry.date_last_modified),
            "tags": tags,
        }

    @staticmethod
    def _entry_timestamp(entry: LinkDataModel) -> Optional[datetime]:
        dt = entry.date_published or entry.date_created
        if dt is None:
            return None
        if dt.tzinfo is not None:
            return dt.astimezone(timezone.utc)
        return dt

    def _bucket_for_entry(self, entry: LinkDataModel) -> str:
        return "."

    @staticmethod
    def _build_base_query(config: DataExport):
        stmt = select(LinkDataModel)
        bookmarks = bool(getattr(config, "export_entries_bookmarks", False))
        permanents = bool(getattr(config, "export_entries_permanents", False))

        if bookmarks and permanents:
            stmt = stmt.where(
                or_(
                    LinkDataModel.bookmarked.is_(True),
                    LinkDataModel.permanent.is_(True),
                )
            )
        elif bookmarks:
            stmt = stmt.where(LinkDataModel.bookmarked.is_(True))
        elif permanents:
            stmt = stmt.where(LinkDataModel.permanent.is_(True))
        return stmt

    def export(
        self,
        session: Session,
        config: DataExport,
        target_dir: Path,
        batch_size: int = DEFAULT_EXPORT_BATCH_SIZE,
    ) -> Dict[str, Any]:
        target_dir.mkdir(parents=True, exist_ok=True)
        effective_batch_size = max(1, int(batch_size or DEFAULT_EXPORT_BATCH_SIZE))

        # Map bucket -> (tmp_path, file_handle, count_written)
        writers: Dict[str, Tuple[Path, IO[str], int]] = {}
        exported = 0
        files_written = 0
        buckets: List[str] = []

        def _get_writer(bucket: str) -> Tuple[Path, IO[str], int]:
            if bucket in writers:
                return writers[bucket]
            bucket_dir = target_dir if bucket == "." else (target_dir / bucket)
            bucket_dir.mkdir(parents=True, exist_ok=True)
            fd, tmp_name = tempfile.mkstemp(
                prefix=".entries.", suffix=".json.tmp", dir=str(bucket_dir)
            )
            handle = os.fdopen(fd, "w", encoding="utf-8")
            handle.write("[\n")
            writers[bucket] = (Path(tmp_name), handle, 0)
            return writers[bucket]

        try:
            last_id = 0
            base_stmt = self._build_base_query(config)
            while True:
                batch_stmt = (
                    base_stmt.where(LinkDataModel.id > last_id)
                    .order_by(LinkDataModel.id.asc())
                    .limit(effective_batch_size)
                )
                rows = list(session.execute(batch_stmt).scalars().all())
                if not rows:
                    break

                for entry in rows:
                    last_id = entry.id
                    bucket = self._bucket_for_entry(entry)
                    tmp_path, handle, count = _get_writer(bucket)
                    if count > 0:
                        handle.write(",\n")
                    json.dump(
                        self._serialize_entry(entry),
                        handle,
                        ensure_ascii=False,
                    )
                    writers[bucket] = (tmp_path, handle, count + 1)
                    exported += 1

                if len(rows) < effective_batch_size:
                    break

            if not writers and self.create_empty_root_file:
                _get_writer(".")

            for bucket, (tmp_path, handle, _count) in writers.items():
                handle.write("\n]\n")
                handle.close()
                bucket_dir = target_dir if bucket == "." else (target_dir / bucket)
                final_path = bucket_dir / "entries.json"
                os.replace(tmp_path, final_path)
                files_written += 1
                buckets.append(bucket)
        except Exception:
            for tmp_path, handle, _count in writers.values():
                try:
                    if not handle.closed:
                        handle.close()
                except Exception:
                    pass
                try:
                    if tmp_path.exists():
                        tmp_path.unlink()
                except Exception:
                    pass
            raise

        return {
            "exported": exported,
            "files_written": files_written,
            "buckets": sorted(buckets),
            "errors": [],
        }


class NotimeJsonEntryExporter(JsonEntryExporter):
    """Exports all matching entries directly into target_dir/entries.json."""

    create_empty_root_file = True

    def _bucket_for_entry(self, entry: LinkDataModel) -> str:
        return "."


class YearlyJsonEntryExporter(JsonEntryExporter):
    """Exports matching entries grouped into per-year directories (YYYY/entries.json)."""

    def _bucket_for_entry(self, entry: LinkDataModel) -> str:
        dt = self._entry_timestamp(entry)
        return dt.strftime("%Y") if dt is not None else "unknown"


class DailyJsonEntryExporter(JsonEntryExporter):
    """Exports matching entries grouped into year/month/date directories (YYYY/MM/YYYY-MM-DD/entries.json)."""

    def _bucket_for_entry(self, entry: LinkDataModel) -> str:
        dt = self._entry_timestamp(entry)
        return dt.strftime("%Y/%m/%Y-%m-%d") if dt is not None else "unknown"


EXPORTER_STRATEGIES: Dict[str, type[BaseExporter]] = {
    "notime": NotimeJsonEntryExporter,
    "yearly": YearlyJsonEntryExporter,
    "daily": DailyJsonEntryExporter,
}


class DataExportService(OrmService):
    """ORM service coordinating sandboxed local data exports."""

    model_class = DataExport

    def get_export_root(
        self,
        export_root: Optional[Union[str, Path]] = None,
        create: bool = True,
    ) -> Path:
        """Resolve the export root from ``export_root``, ``ConfigurationEntry.data_export_path``, or env vars."""
        if export_root is not None:
            raw_root: Optional[Union[str, Path]] = export_root
            if not str(raw_root).strip():
                raise ValueError(
                    "Export root is required (pass export_root or set ConfigurationEntry.data_export_path)."
                )
            root = Path(raw_root).expanduser().resolve()
        else:
            resolved = ConfigurationEntryService(session=self.session).get_export_dir()
            if resolved is None:
                raise ValueError(
                    "Export root is required (pass export_root or set ConfigurationEntry.data_export_path)."
                )
            root = resolved

        if create:
            root.mkdir(parents=True, exist_ok=True)
        return root

    def resolve_export_path(
        self,
        raw_path: Optional[str] = None,
        export_root: Optional[Union[str, Path]] = None,
        create_root: bool = True,
    ) -> Path:
        """Resolve a relative or absolute path strictly within the export root."""
        root = self.get_export_root(export_root=export_root, create=create_root)
        cleaned = (raw_path or "").strip()
        if not cleaned or cleaned == ".":
            return root

        candidate = Path(cleaned).expanduser()
        if not candidate.is_absolute():
            candidate = root / candidate
        resolved = candidate.resolve()

        if not resolved.is_relative_to(root):
            raise ValueError(
                f"Export path '{cleaned}' must stay inside the export directory ({root})."
            )
        return resolved

    def list_export_entries(
        self, export_root: Optional[Union[str, Path]] = None
    ) -> List[Dict[str, Any]]:
        """List non-hidden files and directories present inside the export root."""
        root = self.get_export_root(export_root=export_root, create=True)
        entries: List[Dict[str, Any]] = []

        for item in sorted(root.rglob("*")):
            if any(part.startswith(".") for part in item.relative_to(root).parts):
                continue
            stat = item.stat()
            rel = str(item.relative_to(root))
            entries.append(
                {
                    "name": item.name,
                    "path": rel,
                    "is_dir": item.is_dir(),
                    "size": 0 if item.is_dir() else stat.st_size,
                    "modified_at": datetime.fromtimestamp(
                        stat.st_mtime, tz=timezone.utc
                    ).isoformat(),
                }
            )
        return entries

    @staticmethod
    def validate_config(config: DataExport) -> List[str]:
        """Validate a DataExport profile for local JSON entry export."""
        export_type = (config.export_type or "").strip().lower()
        if export_type not in SUPPORTED_EXPORT_TYPES:
            raise ValueError(
                f"Unsupported export_type '{config.export_type}'. Supported: {SUPPORTED_EXPORT_TYPES}."
            )

        export_data = (config.export_data or "notime").strip().lower()
        if export_data not in SUPPORTED_EXPORT_DATA_MODES:
            raise ValueError(
                f"Unsupported export_data '{config.export_data}'. Supported: {SUPPORTED_EXPORT_DATA_MODES}."
            )

        if not config.format_json:
            raise ValueError("V1 export requires format_json=True.")
        if not config.export_entries:
            raise ValueError("V1 export requires export_entries=True.")

        warnings: List[str] = []
        deferred_flags = (
            "export_sources",
            "export_keywords",
            "format_md",
            "format_rss",
            "format_html",
            "format_sources_opml",
            "output_zip",
            "output_sqlite",
        )
        for flag in deferred_flags:
            if getattr(config, flag, False):
                warnings.append(
                    f"Flag '{flag}' is not supported in V1 and was skipped."
                )
        return warnings

    def run_export(
        self,
        config: Union[DataExport, int],
        export_root: Optional[Union[str, Path]] = None,
        batch_size: int = DEFAULT_EXPORT_BATCH_SIZE,
    ) -> Dict[str, Any]:
        """Execute a DataExport configuration (instance or id) and return a summary dictionary."""
        if isinstance(config, int):
            loaded = self.get(config)
            if loaded is None:
                raise ValueError(f"DataExport id={config} not found.")
            config = loaded

        warnings = self.validate_config(config)
        target_dir = self.resolve_export_path(
            config.local_path, export_root=export_root
        )

        export_mode = (config.export_data or "notime").strip().lower()
        exporter_cls = EXPORTER_STRATEGIES[export_mode]
        exporter: BaseExporter = exporter_cls()
        summary = exporter.export(
            session=self.session,
            config=config,
            target_dir=target_dir,
            batch_size=batch_size,
        )
        if warnings:
            summary["errors"].extend(warnings)
            for msg in warnings:
                logger.warning("DataExport %s: %s", getattr(config, "id", "?"), msg)
        return summary
