import json
import os
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
API_URL = "https://api.themoviedb.org/3/discover/movie"


def api_response(payload=None, status=200):
    response = requests.Response()
    response.url = API_URL
    response.status_code = status
    response.encoding = "utf-8"
    response._content = json.dumps(payload).encode("utf-8")
    return response


class KinoSeansTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch("dotenv.load_dotenv"))
        self.enterContext(patch.dict(os.environ, {"TMDB_TOKEN": "mock-token"}))
        self.enterContext(patch(
            "requests.sessions.Session.request",
            side_effect=AssertionError("Только тестовые ответы"),
        ))
        self.get = self.enterContext(patch("requests.get"))
        self.app = AppTest.from_file(str(APP_PATH)).run()
        self.assertFalse(self.app.exception)
        self.get.assert_not_called()

    def choose(self, label, value):
        next(field for field in self.app.selectbox if field.label == label).select(value)

    def search(self):
        self.app.button[0].click().run()
        self.assertFalse(self.app.exception)

    def test_base_and_pro_filters(self):
        movies = [
            {"title": f"Фильм {n}", "release_date": "2018-01-01",
             "original_language": "ja", "poster_path": "/poster.jpg", "vote_average": 8}
            for n in range(4)
        ]
        payload = {"results": movies, "page": 1}
        self.get.return_value = api_response(payload)
        self.choose("Настроение", "Погрузиться в другой мир")
        self.choose("Длительность", "До 90 минут")
        self.choose("Язык оригинала", "Японский")
        self.app.slider[0].set_value(7.5)
        self.app.slider[1].set_value((2005, 2020))
        self.search()

        self.get.assert_called_once()
        self.assertEqual(self.get.call_args.args, (API_URL,))
        kwargs = self.get.call_args.kwargs
        self.assertEqual(kwargs["headers"]["Authorization"], "Bearer mock-token")
        self.assertEqual(kwargs["timeout"], 10)
        self.assertEqual(kwargs["params"], {
            "language": "ru-RU",
            "include_adult": "false",
            "sort_by": "popularity.desc",
            "with_genres": "14|878",
            "vote_average.gte": 7.5,
            "vote_count.gte": 200,
            "primary_release_date.gte": "2005-01-01",
            "primary_release_date.lte": "2020-12-31",
            "with_runtime.lte": 90,
            "with_original_language": "ja",
        })
        films = [item.label for item in self.app.expander]
        self.assertEqual(films[:3], [f"Фильм {n} · 2018" for n in range(3)])
        self.assertIn("Рейтинг — 8.0 из 10 · Язык оригинала — Японский",
                      [item.value for item in self.app.caption])
        self.assertEqual(json.loads(self.app.json[0].value), payload)

    def test_default_filters_with_missing_fields(self):
        self.get.return_value = api_response({"results": [{}]})
        self.choose("Компания", "С семьёй")
        self.search()
        params = self.get.call_args.kwargs["params"]
        self.assertEqual(params["with_genres"], "10751|16")
        self.assertNotIn("with_runtime.lte", params)
        self.assertNotIn("with_original_language", params)
        self.assertEqual(self.app.expander[0].label, "Без названия · год неизвестен")
        self.assertIn("Постер отсутствует", [item.value for item in self.app.caption])

    def test_empty_results(self):
        self.get.return_value = api_response({"results": []})
        self.search()
        self.assertIn("Ничего не найдено", self.app.warning[0].value)

    def test_http_errors(self):
        for status in (401, 429, 503):
            with self.subTest(status=status):
                self.get.return_value = api_response(status=status)
                self.search()
                self.assertIn(str(status), self.app.error[0].value)

    def test_missing_token(self):
        with patch.dict(os.environ, {"TMDB_TOKEN": ""}):
            self.search()
        self.assertIn("API Read Access Token", self.app.error[0].value)
        self.get.assert_not_called()

    def test_network_failure(self):
        self.get.side_effect = requests.exceptions.ConnectionError("offline")
        self.search()
        self.assertIn("подключение к интернету", self.app.error[0].value)
