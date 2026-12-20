from linkarchivetools.services import CredentialsService

from ..dbtestcase import DbTestCase


class CredentialsServiceTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")

    def test_create_list_and_get_credentials(self):
        with self.open_session("input.db") as session:
            service = CredentialsService(session=session)
            c1 = service.create_credential(
                {
                    "name": "github",
                    "username": "octocat",
                    "password": "secret",
                    "credential_type": "token",
                }
            )
            c2 = service.create_credential({"name": "alpha", "username": "user1"})
            session.commit()

            by_name = service.list_credentials()
            self.assertEqual([c.name for c in by_name], ["alpha", "github"])
            self.assertEqual(service.get_credential(c1.id).username, "octocat")
            self.assertEqual(service.get_by_name("alpha").id, c2.id)

    def test_create_validation_and_uniqueness(self):
        with self.open_session("input.db") as session:
            service = CredentialsService(session=session)
            with self.assertRaises(ValueError):
                service.create_credential({"name": "   "})

            service.create_credential({"name": "reddit"})
            with self.assertRaises(ValueError):
                service.create_credential({"name": "reddit"})

    def test_update_preserves_password_when_omitted_and_checks_conflicts(self):
        with self.open_session("input.db") as session:
            service = CredentialsService(session=session)
            c1 = service.create_credential(
                {"name": "svc1", "username": "u1", "password": "pw1"}
            )
            service.create_credential({"name": "svc2", "username": "u2"})

            updated = service.update_credential(
                c1.id, {"name": "svc1-renamed", "username": "u1-new", "password": ""}
            )
            self.assertEqual(updated.name, "svc1-renamed")
            self.assertEqual(updated.username, "u1-new")
            self.assertEqual(updated.password, "pw1")

            with self.assertRaises(ValueError):
                service.update_credential(c1.id, {"name": "svc2"})

            with self.assertRaises(ValueError):
                service.update_credential(9999, {"name": "missing"})

    def test_delete_credential(self):
        with self.open_session("input.db") as session:
            service = CredentialsService(session=session)
            c1 = service.create_credential({"name": "temp"})
            self.assertTrue(service.delete_credential(c1.id))
            self.assertFalse(service.delete_credential(c1.id))
            self.assertIsNone(service.get_credential(c1.id))
