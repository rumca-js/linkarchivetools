import os
from unittest.mock import MagicMock, patch

import requests
from webtoolkit import BaseUrl, RemoteUrl, SocialData

from linkarchivetools.services import ConfigurationEntryService, UrlWrapper

from ..dbtestcase import DbTestCase


class UrlWrapperTest(DbTestCase):
    def setUp(self):
        self.create_db("input.db")
        self.clean_out()

    def test_resolve_remote_server_location_from_db_and_env(self):
        with self.open_session("input.db") as session:
            config_svc = ConfigurationEntryService(session=session)
            config_svc.truncate()
            config_svc.update({"remote_webtools_server_location": ""})
            session.commit()

            with patch.dict(os.environ, {}, clear=True):
                self.assertIsNone(
                    UrlWrapper.resolve_remote_server_location(session=session)
                )
                self.assertFalse(UrlWrapper.is_remote_enabled(session=session))

            with patch.dict(
                os.environ,
                {"REMOTE_WEBTOOLS_SERVER_LOCATION": " http://env-host:3000 "},
                clear=True,
            ):
                self.assertEqual(
                    UrlWrapper.resolve_remote_server_location(session=session),
                    "http://env-host:3000",
                )
                self.assertTrue(UrlWrapper.is_remote_enabled(session=session))

            config_svc.update({"remote_webtools_server_location": " http://db-host:3000 "})
            session.commit()
            with patch.dict(
                os.environ,
                {"REMOTE_WEBTOOLS_SERVER_LOCATION": "http://env-host:3000"},
                clear=True,
            ):
                self.assertEqual(
                    UrlWrapper.resolve_remote_server_location(session=session),
                    "http://db-host:3000",
                )

    def test_handler_selection_local_vs_remote(self):
        with patch.dict(os.environ, {}, clear=True):
            local = UrlWrapper(url=" https://example.com ", use_remote=False, timeout_s=15)
            self.assertFalse(local.is_remote)
            self.assertIsInstance(local.url_handler, BaseUrl)
            self.assertEqual(local.url_handler.request.timeout_s, 15)

            remote = UrlWrapper(
                url="https://example.com",
                remote_server_location="http://127.0.0.1:3000",
            )
            self.assertTrue(remote.is_remote)
            self.assertIsInstance(remote.url_handler, RemoteUrl)

            created = UrlWrapper.create_url(
                "https://example.com",
                remote_server_location="",
                use_remote=False,
            )
            self.assertIsInstance(created, BaseUrl)

    def test_get_response_caches_and_handles_missing_url_or_error(self):
        wrapper_no_url = UrlWrapper(use_remote=False)
        with self.assertRaises(ValueError):
            wrapper_no_url.get_response()

        mock_handler = MagicMock()
        mock_resp = MagicMock()
        mock_handler.get_response.return_value = mock_resp

        with patch.object(UrlWrapper, "_create_handler", return_value=mock_handler):
            wrapper = UrlWrapper(url="https://example.com", use_remote=False)
            self.assertIs(wrapper.get_response(), mock_resp)
            self.assertIs(wrapper.get_response(), mock_resp)
            mock_handler.get_response.assert_called_once()

        failing_handler = MagicMock()
        failing_handler.get_response.side_effect = RuntimeError("network error")
        with patch.object(
            UrlWrapper, "_create_handler", return_value=failing_handler
        ):
            wrapper = UrlWrapper(url="https://example.com", use_remote=False)
            self.assertIsNone(wrapper.get_response())

    def test_text_binary_status_and_validity(self):
        mock_resp = MagicMock()
        mock_resp.get_text.return_value = "hello world"
        mock_resp.get_binary.return_value = b"raw-bytes"
        mock_resp.get_status_code.return_value = 200
        mock_resp.is_valid.return_value = True

        mock_handler = MagicMock()
        mock_handler.get_response.return_value = mock_resp

        with patch.object(UrlWrapper, "_create_handler", return_value=mock_handler):
            wrapper = UrlWrapper(url="https://example.com", use_remote=False)
            self.assertEqual(wrapper.get_text(), "hello world")
            self.assertEqual(wrapper.get_binary(), b"raw-bytes")
            self.assertEqual(wrapper.get_status_code(), 200)
            self.assertTrue(wrapper.is_valid())

            mock_resp.get_binary.return_value = None
            self.assertEqual(wrapper.get_binary(), b"hello world")

    def test_remote_get_text_preferred_before_get_response(self):
        mock_handler = MagicMock()
        mock_handler.get_text.return_value = "remote text"

        with patch.object(UrlWrapper, "_create_handler", return_value=mock_handler):
            wrapper = UrlWrapper(
                url="https://example.com",
                remote_server_location="http://127.0.0.1:3000",
            )
            self.assertEqual(wrapper.get_text(), "remote text")
            mock_handler.get_response.assert_not_called()

    def test_metadata_getters_and_convenience_functions(self):
        mock_handler = MagicMock()
        mock_handler.get_response.return_value = MagicMock()
        mock_handler.get_title.return_value = "  Page Title  "
        mock_handler.get_description.return_value = "  Page Desc  "
        mock_handler.get_date_published.return_value = "2026-01-01"
        mock_handler.get_author.return_value = "  Alice  "
        mock_handler.get_language.return_value = " en "
        mock_handler.get_thumbnail.return_value = " https://img.test/a.png "
        mock_handler.get_album.return_value = " Album "
        mock_handler.get_tags.return_value = ["tag1", "tag2"]
        mock_handler.get_hash.return_value = b"h1"
        mock_handler.get_body_hash.return_value = b"h2"
        mock_handler.get_meta_hash.return_value = b"h3"
        mock_handler.get_canonical_url.return_value = " https://example.com/canon "
        mock_handler.get_content_links.return_value = ["https://example.com/a"]
        mock_handler.get_entries.return_value = [{"link": "https://example.com/1"}]

        with patch.object(UrlWrapper, "_create_handler", return_value=mock_handler):
            wrapper = UrlWrapper(url="https://example.com", use_remote=False)
            self.assertEqual(wrapper.get_title(), "Page Title")
            self.assertEqual(wrapper.get_description(), "Page Desc")
            self.assertEqual(wrapper.get_date_published(), "2026-01-01")
            self.assertEqual(wrapper.get_author(), "Alice")
            self.assertEqual(wrapper.get_language(), "en")
            self.assertEqual(wrapper.get_thumbnail(), "https://img.test/a.png")
            self.assertEqual(wrapper.get_album(), "Album")
            self.assertEqual(wrapper.get_tags(), ["tag1", "tag2"])
            self.assertEqual(wrapper.get_hash(), b"h1")
            self.assertEqual(wrapper.get_body_hash(), b"h2")
            self.assertEqual(wrapper.get_meta_hash(), b"h3")
            self.assertEqual(wrapper.get_canonical_url(), "https://example.com/canon")
            self.assertEqual(wrapper.get_content_links(), ["https://example.com/a"])
            self.assertEqual(wrapper.get_entries(), [{"link": "https://example.com/1"}])

            self.assertEqual(
                UrlWrapper.fetch_title("https://example.com", use_remote=False),
                "Page Title",
            )
            self.assertEqual(
                UrlWrapper.fetch_description("https://example.com", use_remote=False),
                "Page Desc",
            )
            self.assertEqual(
                UrlWrapper.fetch_date_published("https://example.com", use_remote=False),
                "2026-01-01",
            )
            self.assertEqual(
                UrlWrapper.fetch_author("https://example.com", use_remote=False),
                "Alice",
            )
            self.assertEqual(
                UrlWrapper.fetch_content_links("https://example.com", use_remote=False),
                ["https://example.com/a"],
            )
            self.assertIsNotNone(
                UrlWrapper.fetch_response("https://example.com", use_remote=False)
            )

        mock_handler.get_response.return_value.get_text.return_value = "text"
        with patch.object(UrlWrapper, "_create_handler", return_value=mock_handler):
            self.assertEqual(
                UrlWrapper.fetch_text("https://example.com", use_remote=False), "text"
            )

    def test_get_social_properties_handles_dict_and_social_data(self):
        mock_handler = MagicMock()
        mock_handler.get_response.return_value = MagicMock()

        with patch.object(UrlWrapper, "_create_handler", return_value=mock_handler):
            wrapper = UrlWrapper(url="https://example.com", use_remote=False)

            mock_handler.get_social_properties.return_value = {"stars": 5}
            self.assertEqual(wrapper.get_social_properties(), {"stars": 5})

            social = SocialData()
            with patch.object(social, "to_dict", return_value={"thumbs_up": 10}):
                mock_handler.get_social_properties.return_value = social
                self.assertEqual(wrapper.get_social_properties(), {"thumbs_up": 10})

    def test_get_entries_falls_back_to_rss_page(self):
        mock_resp = MagicMock()
        mock_resp.get_text.return_value = "<rss/>"
        mock_handler = MagicMock()
        mock_handler.get_entries.return_value = []
        mock_handler.get_response.return_value = mock_resp

        mock_rss = MagicMock()
        mock_rss.is_valid.return_value = True
        mock_rss.get_entries.return_value = [{"title": "Item 1"}]

        with (
            patch.object(UrlWrapper, "_create_handler", return_value=mock_handler),
            patch("webtoolkit.RssPage", return_value=mock_rss),
        ):
            wrapper = UrlWrapper(url="https://example.com/feed", use_remote=False)
            self.assertEqual(wrapper.get_entries(), [{"title": "Item 1"}])

    def test_check_remote_status_and_is_active(self):
        with patch.dict(os.environ, {}, clear=True):
            res = UrlWrapper.check_remote_status(remote_server_location="")
            self.assertFalse(res["configured"])
            self.assertFalse(res["online"])

            local = UrlWrapper(use_remote=False)
            self.assertTrue(local.is_active())
            self.assertTrue(UrlWrapper.is_status_active())

        ok_resp = MagicMock(status_code=200)
        with patch("requests.get", return_value=ok_resp) as mock_get:
            res = UrlWrapper.check_remote_status(remote_server_location="127.0.0.1:3000/")
            self.assertTrue(res["configured"])
            self.assertTrue(res["online"])
            self.assertEqual(res["url"], "http://127.0.0.1:3000")
            self.assertEqual(res["status_code"], 200)
            mock_get.assert_called_once_with(
                "http://127.0.0.1:3000", timeout=2.5, verify=False
            )

        err_resp = MagicMock(status_code=503)
        with patch("requests.get", return_value=err_resp):
            res = UrlWrapper.check_remote_status(remote_server_location="http://127.0.0.1:3000")
            self.assertTrue(res["configured"])
            self.assertFalse(res["online"])
            self.assertEqual(res["status_code"], 503)

        with patch("requests.get", side_effect=requests.exceptions.Timeout("timed out")):
            res = UrlWrapper.check_remote_status(remote_server_location="http://127.0.0.1:3000")
            self.assertTrue(res["configured"])
            self.assertFalse(res["online"])
            self.assertIn("timed out", res["error"].lower())

        with patch("requests.get", side_effect=ConnectionError("refused")):
            res = UrlWrapper.check_remote_status(remote_server_location="http://127.0.0.1:3000")
            self.assertTrue(res["configured"])
            self.assertFalse(res["online"])
            self.assertIn("refused", res["error"])
