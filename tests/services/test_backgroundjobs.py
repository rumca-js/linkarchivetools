from datetime import datetime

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
