from datetime import datetime, timezone
import json
import logging
from typing import Any, Dict, List, Optional
from sqlalchemy import delete, distinct, func, select

from ..model.definitions import BackgroundJob, BackgroundJobHistory
from .ormservice import OrmService

logger = logging.getLogger(__name__)


class BackgroundJobService(OrmService):
    model_class = BackgroundJob

    JOB_PROCESS_SOURCE = "process-source"
    JOB_LINK_ADD = "link-add"
    JOB_LINK_SAVE = "link-save"
    JOB_LINK_UPDATE_DATA = "link-update-data"
    JOB_LINK_RESET_DATA = "link-reset-data"
    JOB_LINK_RESET_LOCAL_DATA = "link-reset-local-data"
    JOB_LINK_DOWNLOAD_SOCIAL = "link-social-data"
    JOB_LINK_DOWNLOAD = "link-download"
    JOB_LINK_DOWNLOAD_MUSIC = "download-music"
    JOB_LINK_DOWNLOAD_VIDEO = "download-video"
    JOB_DOWNLOAD_FILE = "download-file"  # TODO stor file, should mention DB
    JOB_LINK_SCAN = "link-scan"
    JOB_SOURCE_ADD = "source-add"
    JOB_MOVE_TO_ARCHIVE = "move-to-archive"
    JOB_EXPORT_DATA = "data-export"
    JOB_DATA_EXPORT = "data-export"
    JOB_IMPORT_DATA = "data-import"
    JOB_CLEANUP = "cleanup"
    JOB_TRUNCATE_TABLE = "truncate-table"
    JOB_REMOVE = "remove"
    JOB_CHECK_DOMAINS = "check-domains"
    JOB_RUN_RULE = "run-rule"
    JOB_INITIALIZE = "initialize"
    JOB_INITIALIZE_BLOCK_LIST = (
        "initialize-block-list"  # initializes one specific block list
    )
    JOB_REFRESH = "refresh"
    JOB_WORKER_RESTART = "worker-restart"

    JOB_WRITE_DAILY_DATA = "write-daily-data" # TODO obsolete?
    JOB_WRITE_YEAR_DATA = "write-year-data" # TODO obsolete?
    JOB_WRITE_NOTIME_DATA = "write-notime-data" # TODO obsolete?
    JOB_WRITE_TOPIC_DATA = "write-topic-data" # TODO obsolete?
    JOB_IMPORT_DAILY_DATA = "import-daily-data"  # TODO obsolete?
    JOB_IMPORT_BOOKMARKS = "import-bookmarks"  # TODO obsolete?
    JOB_IMPORT_SOURCES = "import-sources"  # TODO obsolete?
    JOB_IMPORT_INSTANCE = "import-instance"  # TODO obsolete?

    @staticmethod
    def _normalize_optional_str(value: Optional[str]) -> str:
        return value.strip() if isinstance(value, str) and value.strip() else ""

    def find_job(
        self,
        job: str,
        subject: str,
        task: Optional[str] = None,
        args: Optional[str] = None,
    ) -> Optional[BackgroundJob]:
        """Find an existing background job matching job, subject, task, and args."""
        norm_task = self._normalize_optional_str(task)
        norm_args = self._normalize_optional_str(args)

        stmt = select(BackgroundJob).where(
            BackgroundJob.job == job,
            BackgroundJob.subject == subject,
        )

        if norm_task:
            stmt = stmt.where(BackgroundJob.task == norm_task)
        else:
            stmt = stmt.where(BackgroundJob.task.is_(None) | (BackgroundJob.task == ""))

        if norm_args:
            stmt = stmt.where(BackgroundJob.args == norm_args)
        else:
            stmt = stmt.where(BackgroundJob.args.is_(None) | (BackgroundJob.args == ""))

        return self.session.scalar(stmt.limit(1))

    def create_single_job(
        self,
        job_name,
        subject="",
        args="",
        user=None,
        cfg=None,
        task=None,
        priority=1,
        enabled=True,
        raise_on_duplicate=False,
    ):
        args_text = args
        if args_text == "" and cfg:
            args_text = json.dumps(cfg)

        norm_task = self._normalize_optional_str(task)
        norm_args = self._normalize_optional_str(args_text)

        existing = self.find_job(
            job=job_name,
            subject=subject,
            task=norm_task,
            args=norm_args,
        )
        if existing:
            if raise_on_duplicate:
                raise ValueError(
                    f"A job with the same properties already exists in the queue (Job #{existing.id})."
                )
            logger.info(
                "Job '%s' for subject '%s' (task=%s, args=%s) already exists as #%d; skipping duplicate insert.",
                job_name,
                subject,
                norm_task,
                norm_args,
                existing.id,
            )
            return None

        job = BackgroundJob(
            job=job_name,
            task=norm_task,
            subject=subject,
            args=norm_args,
            priority=priority,
            errors=0,
            enabled=enabled,
            date_created=datetime.now(timezone.utc),
            user_id=getattr(user, "id", 0) if user is not None else 0,
        )
        self.session.add(job)
        self._finish_write()
        return job.id

    def is_job(self, job_name, subject=None):
        statement = select(BackgroundJob.id).where(BackgroundJob.job == job_name)
        if subject:
            statement = statement.where(BackgroundJob.subject == subject)
        return self.session.scalar(statement.limit(1)) is not None

    def get_cfg(self, id):
        job = self.get(id)
        if job:
            cfg = {}
            if job.args != "":
                try:
                    cfg = json.loads(job.args)
                except ValueError as E:
                    pass
                except TypeError as E:
                    pass
            return cfg

    @staticmethod
    def _apply_job_filters(
        stmt,
        enabled: Optional[bool] = None,
        has_errors: Optional[bool] = None,
        job_type: Optional[str] = None,
    ):
        if enabled is not None:
            stmt = stmt.where(BackgroundJob.enabled == enabled)
        if has_errors is True:
            stmt = stmt.where(BackgroundJob.errors > 0)
        elif has_errors is False:
            stmt = stmt.where(
                (BackgroundJob.errors == 0) | (BackgroundJob.errors.is_(None))
            )
        if job_type:
            stmt = stmt.where(BackgroundJob.job == job_type)
        return stmt

    def list_jobs(
        self,
        enabled: Optional[bool] = None,
        order_by: str = "priority",
        limit: Optional[int] = 50,
        offset: Optional[int] = 0,
        has_errors: Optional[bool] = None,
        job_type: Optional[str] = None,
    ) -> List[BackgroundJob]:
        """List background jobs with optional filtering, sorting, and pagination."""
        stmt = self._apply_job_filters(
            select(BackgroundJob),
            enabled=enabled,
            has_errors=has_errors,
            job_type=job_type,
        )

        if order_by == "date_created":
            stmt = stmt.order_by(BackgroundJob.date_created.desc())
        elif order_by == "errors":
            stmt = stmt.order_by(
                BackgroundJob.errors.desc(), BackgroundJob.priority.asc()
            )
        elif order_by == "enabled":
            stmt = stmt.order_by(
                BackgroundJob.enabled.desc(), BackgroundJob.priority.asc()
            )
        else:
            stmt = stmt.order_by(
                BackgroundJob.priority.asc(), BackgroundJob.date_created.asc()
            )

        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        return list(self.session.scalars(stmt).all())

    def count_jobs(
        self,
        enabled: Optional[bool] = None,
        has_errors: Optional[bool] = None,
        job_type: Optional[str] = None,
    ) -> int:
        """Count background jobs matching the given filters."""
        stmt = self._apply_job_filters(
            select(func.count(BackgroundJob.id)),
            enabled=enabled,
            has_errors=has_errors,
            job_type=job_type,
        )
        return self.session.scalar(stmt) or 0

    def get_job_types(self) -> List[str]:
        """Return distinct job type names currently in the queue."""
        stmt = select(distinct(BackgroundJob.job)).order_by(BackgroundJob.job)
        return [str(j) for j in self.session.scalars(stmt).all() if j]

    def count_error_jobs(self) -> int:
        """Count jobs with errors > 0."""
        stmt = select(func.count(BackgroundJob.id)).where(BackgroundJob.errors > 0)
        return self.session.scalar(stmt) or 0

    def _set_job_status(self, job_id: int, enabled: bool) -> bool:
        job = self.get(job_id)
        if not job:
            return False
        job.enabled = enabled
        self._finish_write()
        return True

    def pause_job(self, job_id: int) -> bool:
        """Pause an active job by setting enabled = False."""
        return self._set_job_status(job_id, enabled=False)

    def resume_job(self, job_id: int) -> bool:
        """Resume a paused job by setting enabled = True."""
        return self._set_job_status(job_id, enabled=True)

    def delete_job(self, job_id: int) -> bool:
        """Delete a background job by ID."""
        job = self.get(job_id)
        if not job:
            return False
        self.session.delete(job)
        self._finish_write()
        return True

    def batch_action(self, job_ids: List[int], action: str) -> int:
        """Execute a batch mutation ('pause', 'resume', or 'delete') on job_ids."""
        if not job_ids:
            return 0

        if action == "pause":
            return self._batch_set_status(job_ids, enabled=False)
        if action == "resume":
            return self._batch_set_status(job_ids, enabled=True)
        if action == "delete":
            result = self.session.execute(
                delete(BackgroundJob).where(BackgroundJob.id.in_(job_ids))
            )
            self._finish_write()
            return result.rowcount or 0
        raise ValueError(f"Unsupported batch action: {action}")

    def _batch_set_status(self, job_ids: List[int], enabled: bool) -> int:
        jobs = list(
            self.session.scalars(
                select(BackgroundJob).where(BackgroundJob.id.in_(job_ids))
            ).all()
        )
        for job in jobs:
            job.enabled = enabled
        self._finish_write()
        return len(jobs)

    def clear_all_jobs(self) -> int:
        """Delete all jobs from the queue and return the deleted count."""
        result = self.session.execute(delete(BackgroundJob))
        self._finish_write()
        return result.rowcount or 0

    def clear_error_jobs(self) -> int:
        """Delete all jobs with errors > 0 and return the deleted count."""
        result = self.session.execute(
            delete(BackgroundJob).where(BackgroundJob.errors > 0)
        )
        self._finish_write()
        return result.rowcount or 0

    def list_history(
        self,
        job_type: Optional[str] = None,
        order_by: str = "date_created",
        limit: Optional[int] = None,
        offset: Optional[int] = None,
    ) -> List[BackgroundJobHistory]:
        """List historical background jobs with optional filtering, sorting, and pagination."""
        stmt = select(BackgroundJobHistory)
        if job_type:
            stmt = stmt.where(BackgroundJobHistory.job == job_type)

        if order_by == "date_created_asc":
            stmt = stmt.order_by(
                BackgroundJobHistory.date_created.asc(), BackgroundJobHistory.id.asc()
            )
        elif order_by == "job":
            stmt = stmt.order_by(
                BackgroundJobHistory.job.asc(), BackgroundJobHistory.date_created.desc()
            )
        elif order_by == "id":
            stmt = stmt.order_by(BackgroundJobHistory.id.desc())
        else:
            stmt = stmt.order_by(
                BackgroundJobHistory.date_created.desc(), BackgroundJobHistory.id.desc()
            )

        if offset is not None:
            stmt = stmt.offset(offset)
        if limit is not None:
            stmt = stmt.limit(limit)

        return list(self.session.scalars(stmt).all())

    def count_history(self, job_type: Optional[str] = None) -> int:
        """Count historical background jobs matching optional job_type filter."""
        stmt = select(func.count(BackgroundJobHistory.id))
        if job_type:
            stmt = stmt.where(BackgroundJobHistory.job == job_type)
        return self.session.scalar(stmt) or 0

    def get_history_job_types(self) -> List[str]:
        """Return distinct job type names present in backgroundjobhistory."""
        stmt = select(distinct(BackgroundJobHistory.job)).order_by(
            BackgroundJobHistory.job
        )
        return [str(j) for j in self.session.scalars(stmt).all() if j]

    def clear_history(self) -> int:
        """Delete all records in backgroundjobhistory and return the deleted count."""
        result = self.session.execute(delete(BackgroundJobHistory))
        self._finish_write()
        return result.rowcount or 0

    def get_jobs_for_subjects(
        self,
        subjects: List[str],
        include_history: bool = True,
        limit_history: int = 20,
    ) -> Dict[str, Any]:
        """Retrieve active jobs and optional history records matching any given subject."""
        if not subjects:
            return {"jobs": [], "history": []}

        active_stmt = (
            select(BackgroundJob)
            .where(BackgroundJob.subject.in_(subjects))
            .order_by(BackgroundJob.priority.asc(), BackgroundJob.date_created.desc())
        )
        active_jobs = list(self.session.scalars(active_stmt).all())

        history_jobs: List[BackgroundJobHistory] = []
        if include_history:
            history_stmt = (
                select(BackgroundJobHistory)
                .where(BackgroundJobHistory.subject.in_(subjects))
                .order_by(BackgroundJobHistory.date_created.desc())
                .limit(limit_history)
            )
            history_jobs = list(self.session.scalars(history_stmt).all())

        return {
            "jobs": active_jobs,
            "history": history_jobs,
        }

    def get_next_pending_job(self) -> Optional[BackgroundJob]:
        """Return the highest-priority enabled job (priority ASC, date_created ASC)."""
        stmt = (
            select(BackgroundJob)
            .where(BackgroundJob.enabled.is_(True))
            .order_by(BackgroundJob.priority.asc(), BackgroundJob.date_created.asc())
            .limit(1)
        )
        return self.session.scalar(stmt)

    def complete_job(self, job_id: int) -> bool:
        """Archive a completed job to backgroundjobhistory and delete it from backgroundjob."""
        job = self.get(job_id)
        if not job:
            return False

        history_entry = BackgroundJobHistory(
            job=job.job,
            subject=job.subject,
            task=job.task,
            args=job.args,
            date_created=job.date_created,
        )
        self.session.add(history_entry)
        self.session.delete(job)
        self._finish_write()
        return True

    def record_job_error(
        self,
        job_id: int,
        max_retries: int = 3,
        consume_on_max_retries: bool = False,
    ) -> Optional[BackgroundJob]:
        """Increment job errors; disable or archive the job when max_retries is reached."""
        job = self.get(job_id)
        if not job:
            return None

        job.errors = (job.errors or 0) + 1
        if job.errors >= max_retries:
            if consume_on_max_retries:
                logger.info(
                    "Job id=%d (%s) consumed after reaching %d failures",
                    job.id,
                    job.job,
                    job.errors,
                )
                self.complete_job(job_id)
                return None
            job.enabled = False
            logger.warning(
                "Job id=%d (%s) disabled after reaching %d failures",
                job.id,
                job.job,
                job.errors,
            )

        self._finish_write()
        return job
