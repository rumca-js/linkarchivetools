from datetime import datetime

from linkarchivetools.model.definitions import BackgroundJobHistory
from linkarchivetools.services import BackgroundJobService

from ..dbtestcase import DbTestCase


class BackgroundJobTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_constructor(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()
            self.assertEqual(jobs.count(), 0)

    def test_insert_json_data(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            json_data = {
                "enabled": True,
                "job": "Test name",
                "subject": "Test subject",
                "date_created": datetime.now(),
                "priority": 0,
                "errors": 0,
            }
            jobs.insert_json_data(json_data)
            self.assertEqual(jobs.count(), 1)

    def test_create_single_job(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            job_id = jobs.create_single_job(job_name="test-job", subject="test subject")
            self.assertEqual(jobs.count(), 1)
            self.assertIsNotNone(job_id)

    def test_is_job__job_name(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            job_id = jobs.create_single_job(job_name="test-job", subject="test subject")
            self.assertEqual(jobs.count(), 1)
            self.assertIsNotNone(job_id)

            self.assertTrue(jobs.is_job(job_name="test-job"))
            self.assertFalse(jobs.is_job(job_name="test_job"))

    def test_is_job__job_name__and_subject(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            job_id = jobs.create_single_job(job_name="test-job", subject="test subject")
            self.assertEqual(jobs.count(), 1)
            self.assertIsNotNone(job_id)

            self.assertTrue(jobs.is_job(job_name="test-job", subject="test subject"))
            self.assertFalse(jobs.is_job(job_name="test-job", subject="test subject 2"))

    def test_job_constants(self):
        self.assertEqual(BackgroundJobService.JOB_DATA_EXPORT, "data-export")
        self.assertEqual(BackgroundJobService.JOB_EXPORT_DATA, "data-export")
        self.assertEqual(BackgroundJobService.JOB_WORKER_RESTART, "worker-restart")

    def test_find_job_and_normalization(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            jobs.insert_json_data(
                {
                    "job": "link-save",
                    "subject": "https://example.com",
                    "task": None,
                    "args": "",
                    "date_created": datetime.now(),
                }
            )
            found = jobs.find_job(
                "link-save", "https://example.com", task="  ", args=None
            )
            self.assertIsNotNone(found)
            self.assertIsNone(
                jobs.find_job("link-save", "https://example.com", task="subtask")
            )

    def test_create_single_job_dedup_and_options(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            id1 = jobs.create_single_job(
                job_name="link-add",
                subject="https://example.com",
                task="  fetch  ",
                cfg={"depth": 2},
                priority=5,
                enabled=False,
            )
            self.assertIsNotNone(id1)
            job1 = jobs.get(id1)
            self.assertEqual(job1.task, "fetch")
            self.assertEqual(job1.args, '{"depth": 2}')
            self.assertEqual(job1.priority, 5)
            self.assertFalse(job1.enabled)

            # Duplicate returns None by default
            dup = jobs.create_single_job(
                job_name="link-add",
                subject="https://example.com",
                task="fetch",
                args='{"depth": 2}',
            )
            self.assertIsNone(dup)

            # Duplicate raises ValueError when requested
            with self.assertRaises(ValueError):
                jobs.create_single_job(
                    job_name="link-add",
                    subject="https://example.com",
                    task="fetch",
                    args='{"depth": 2}',
                    raise_on_duplicate=True,
                )

            # Different task creates a new job
            id2 = jobs.create_single_job(
                job_name="link-add",
                subject="https://example.com",
                task="parse",
                args='{"depth": 2}',
            )
            self.assertIsNotNone(id2)
            self.assertNotEqual(id1, id2)

    def test_list_count_and_types(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            jobs.insert_json_data(
                {
                    "job": "link-add",
                    "subject": "s1",
                    "priority": 2,
                    "enabled": True,
                    "errors": 0,
                    "date_created": datetime(2026, 1, 1),
                }
            )
            jobs.insert_json_data(
                {
                    "job": "process-source",
                    "subject": "s2",
                    "priority": 1,
                    "enabled": False,
                    "errors": 2,
                    "date_created": datetime(2026, 1, 2),
                }
            )
            jobs.insert_json_data(
                {
                    "job": "link-add",
                    "subject": "s3",
                    "priority": 3,
                    "enabled": True,
                    "errors": 1,
                    "date_created": datetime(2026, 1, 3),
                }
            )

            self.assertEqual(jobs.count_jobs(), 3)
            self.assertEqual(jobs.count_jobs(enabled=True), 2)
            self.assertEqual(jobs.count_jobs(has_errors=True), 2)
            self.assertEqual(jobs.count_jobs(has_errors=False), 1)
            self.assertEqual(jobs.count_jobs(job_type="link-add"), 2)
            self.assertEqual(jobs.count_error_jobs(), 2)
            self.assertEqual(jobs.get_job_types(), ["link-add", "process-source"])

            ordered_prio = jobs.list_jobs(order_by="priority")
            self.assertEqual([j.subject for j in ordered_prio], ["s2", "s1", "s3"])

            ordered_date = jobs.list_jobs(order_by="date_created", limit=2, offset=1)
            self.assertEqual([j.subject for j in ordered_date], ["s2", "s1"])

            ordered_err = jobs.list_jobs(order_by="errors")
            self.assertEqual(ordered_err[0].subject, "s2")

            ordered_en = jobs.list_jobs(order_by="enabled", job_type="link-add")
            self.assertEqual(len(ordered_en), 2)

    def test_pause_resume_delete_batch_and_clear(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()

            id1 = jobs.create_single_job("link-add", "s1")
            id2 = jobs.create_single_job("link-add", "s2")
            id3 = jobs.create_single_job("link-add", "s3")

            self.assertFalse(jobs.pause_job(99999))
            self.assertFalse(jobs.resume_job(99999))
            self.assertFalse(jobs.delete_job(99999))

            self.assertTrue(jobs.pause_job(id1))
            self.assertFalse(jobs.get(id1).enabled)
            self.assertTrue(jobs.resume_job(id1))
            self.assertTrue(jobs.get(id1).enabled)

            self.assertEqual(jobs.batch_action([], "pause"), 0)
            self.assertEqual(jobs.batch_action([id1, id2], "pause"), 2)
            self.assertFalse(jobs.get(id1).enabled)
            self.assertFalse(jobs.get(id2).enabled)

            self.assertEqual(jobs.batch_action([id1, id2], "resume"), 2)
            self.assertTrue(jobs.get(id1).enabled)

            with self.assertRaises(ValueError):
                jobs.batch_action([id1], "unknown")

            self.assertTrue(jobs.delete_job(id3))
            self.assertIsNone(jobs.get(id3))

            self.assertEqual(jobs.batch_action([id1], "delete"), 1)
            self.assertEqual(jobs.count_jobs(), 1)

            # Test clear_error_jobs and clear_all_jobs
            jobs.get(id2).errors = 1
            jobs._finish_write()
            jobs.create_single_job("link-add", "s4")
            self.assertEqual(jobs.clear_error_jobs(), 1)
            self.assertEqual(jobs.count_jobs(), 1)
            self.assertEqual(jobs.clear_all_jobs(), 1)
            self.assertEqual(jobs.count_jobs(), 0)

    def test_history_and_jobs_for_subjects(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()
            jobs.clear_history()

            jobs.create_single_job("link-add", "https://a.com", priority=1)
            jobs.create_single_job("link-save", "https://b.com", priority=2)

            session.add_all(
                [
                    BackgroundJobHistory(
                        job="link-add",
                        subject="https://a.com",
                        task="",
                        args="",
                        date_created=datetime(2026, 1, 1),
                    ),
                    BackgroundJobHistory(
                        job="process-source",
                        subject="https://a.com",
                        task="",
                        args="",
                        date_created=datetime(2026, 1, 2),
                    ),
                    BackgroundJobHistory(
                        job="link-add",
                        subject="https://c.com",
                        task="",
                        args="",
                        date_created=datetime(2026, 1, 3),
                    ),
                ]
            )
            session.flush()

            self.assertEqual(jobs.count_history(), 3)
            self.assertEqual(jobs.count_history(job_type="link-add"), 2)
            self.assertEqual(
                jobs.get_history_job_types(), ["link-add", "process-source"]
            )

            hist_desc = jobs.list_history(order_by="date_created", limit=2, offset=0)
            self.assertEqual(
                [h.subject for h in hist_desc], ["https://c.com", "https://a.com"]
            )
            hist_asc = jobs.list_history(order_by="date_created_asc")
            self.assertEqual(hist_asc[0].subject, "https://a.com")
            hist_job = jobs.list_history(order_by="job")
            self.assertEqual(hist_job[0].job, "link-add")
            hist_id = jobs.list_history(order_by="id")
            self.assertEqual(len(hist_id), 3)

            self.assertEqual(
                jobs.get_jobs_for_subjects([]), {"jobs": [], "history": []}
            )

            res = jobs.get_jobs_for_subjects(
                ["https://a.com"], include_history=True, limit_history=1
            )
            self.assertEqual(len(res["jobs"]), 1)
            self.assertEqual(len(res["history"]), 1)
            self.assertEqual(res["history"][0].job, "process-source")

            res_no_hist = jobs.get_jobs_for_subjects(
                ["https://a.com", "https://b.com"], include_history=False
            )
            self.assertEqual(len(res_no_hist["jobs"]), 2)
            self.assertEqual(res_no_hist["history"], [])

            self.assertEqual(jobs.clear_history(), 3)
            self.assertEqual(jobs.count_history(), 0)

    def test_worker_lifecycle_methods(self):
        with self.open_session("input.db") as session:
            jobs = BackgroundJobService(session=session)
            jobs.truncate()
            jobs.clear_history()

            self.assertIsNone(jobs.get_next_pending_job())
            self.assertFalse(jobs.complete_job(99999))
            self.assertIsNone(jobs.record_job_error(99999))

            id_low = jobs.create_single_job("link-add", "low", priority=10)
            id_disabled = jobs.create_single_job(
                "link-add", "disabled", priority=0, enabled=False
            )
            id_high = jobs.create_single_job("link-add", "high", priority=1)

            next_job = jobs.get_next_pending_job()
            self.assertIsNotNone(next_job)
            self.assertEqual(next_job.id, id_high)

            # record_job_error below max_retries keeps job enabled
            updated = jobs.record_job_error(id_high, max_retries=2)
            self.assertIsNotNone(updated)
            self.assertEqual(updated.errors, 1)
            self.assertTrue(updated.enabled)

            # record_job_error at max_retries with consume_on_max_retries=False disables job
            updated = jobs.record_job_error(
                id_high, max_retries=2, consume_on_max_retries=False
            )
            self.assertIsNotNone(updated)
            self.assertEqual(updated.errors, 2)
            self.assertFalse(updated.enabled)

            # Next pending is now id_low
            self.assertEqual(jobs.get_next_pending_job().id, id_low)

            # record_job_error with consume_on_max_retries=True archives & deletes job
            consumed = jobs.record_job_error(
                id_low, max_retries=1, consume_on_max_retries=True
            )
            self.assertIsNone(consumed)
            self.assertIsNone(jobs.get(id_low))
            self.assertEqual(jobs.count_history(), 1)

            # complete_job archives & deletes remaining disabled job
            self.assertTrue(jobs.complete_job(id_disabled))
            self.assertIsNone(jobs.get(id_disabled))
            self.assertEqual(jobs.count_history(), 2)
