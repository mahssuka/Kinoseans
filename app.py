import os
from datetime import date
from pathlib import Path

import requests
import streamlit as st
from dotenv import load_dotenv


API_URL = "https://api.themoviedb.org/3/discover/movie"
POSTER_BASE = "https://image.tmdb.org/t/p/w342"
MOODS = {
    "Развеяться": "35",
    "Посмотреть что-то трогательное": "18|10749",
    "Погрузиться в другой мир": "14|878",
    "Увидеть реальную историю": "36|99",
}
FAMILY = "С семьёй"
RUNTIMES = {
    "Любая": None,
    "До 90 минут": 90,
    "До 120 минут": 120,
    "До 150 минут": 150,
}
LANGUAGES = {
    "Любой": None,
    "Английский": "en",
    "Французский": "fr",
    "Японский": "ja",
    "Русский": "ru",
}
LANGUAGE_NAMES = {code: name for name, code in LANGUAGES.items() if code}


def get_movies(mood, company, min_rating, years, runtime, original_language):
    load_dotenv(Path(__file__).with_name(".env"))
    token = os.getenv("TMDB_TOKEN", "").strip()
    if not token:
        raise ValueError("Добавь API Read Access Token в файл .env рядом с app.py.")

    first_year, last_year = years
    params = {
        "language": "ru-RU",
        "include_adult": "false",
        "sort_by": "popularity.desc",
        "with_genres": "10751|16" if company == FAMILY else MOODS[mood],
        "vote_average.gte": min_rating,
        "vote_count.gte": 200,
        "primary_release_date.gte": f"{first_year}-01-01",
        "primary_release_date.lte": min(date(last_year, 12, 31), date.today()).isoformat(),
    }
    if runtime is not None:
        params["with_runtime.lte"] = runtime
    if original_language:
        params["with_original_language"] = original_language

    headers = {"Authorization": f"Bearer {token}", "accept": "application/json"}
    response = requests.get(API_URL, headers=headers, params=params, timeout=10)
    response.raise_for_status()
    try:
        data = response.json()
    except ValueError:
        raise ValueError("TMDB вернул ответ, который не удалось прочитать как JSON.") from None
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, list) or not all(isinstance(movie, dict) for movie in results):
        raise ValueError("В ответе TMDB нет корректного списка фильмов.")
    return results[:3], data


def search_movies(mood, company, min_rating, years, runtime, original_language):
    st.session_state.pop("film_selection", None)
    try:
        st.session_state.film_selection = get_movies(
            mood, company, min_rating, years, RUNTIMES[runtime], LANGUAGES[original_language]
        )
    except requests.exceptions.HTTPError as error:
        status = error.response.status_code
        messages = {
            401: "Ошибка 401. Проверь токен TMDB в файле .env.",
            429: "Ошибка 429. Слишком много запросов. Попробуй позже.",
        }
        st.error(messages.get(status, f"TMDB вернул ошибку HTTP {status}."))
    except requests.exceptions.Timeout:
        st.error("TMDB не ответил вовремя. Попробуй ещё раз.")
    except requests.exceptions.RequestException:
        st.error("Не удалось связаться с TMDB. Проверь подключение к интернету.")
    except ValueError as error:
        st.error(str(error))


def render_movie(movie, expanded=False):
    title = movie.get("title") or "Без названия"
    year = (movie.get("release_date") or "")[:4] or "год неизвестен"
    with st.expander(f"{title} · {year}", expanded=expanded):
        poster, details = st.columns([1, 3])
        with poster:
            if movie.get("poster_path"):
                st.image(POSTER_BASE + movie["poster_path"], width=150)
            else:
                st.caption("Постер отсутствует")
        with details:
            score = movie.get("vote_average")
            rating = f"{score:.1f} из 10" if score is not None else "нет оценки"
            language = movie.get("original_language")
            language_name = LANGUAGE_NAMES.get(language, language or "не указан")
            st.caption(f"Рейтинг — {rating} · Язык оригинала — {language_name}")
            st.write(movie.get("overview") or "Описание отсутствует.")


def main():
    st.set_page_config(page_title="КиноСеанс", page_icon="🍿", layout="centered")
    st.title("🍿 КиноСеанс")
    st.write("Подбери фильм по настроению, времени и языку оригинала.")

    current_year = date.today().year
    with st.form("filters"):
        left, right = st.columns(2)
        mood = left.selectbox("Настроение", list(MOODS))
        company = right.selectbox("Компания", ["Смотрю один", "С друзьями", FAMILY])
        runtime = left.selectbox("Длительность", list(RUNTIMES))
        original_language = right.selectbox("Язык оригинала", list(LANGUAGES))
        min_rating = st.slider("Рейтинг от", 5.0, 9.0, 7.0, 0.1)
        years = st.slider("Годы выпуска", 1980, current_year, (2000, current_year))
        submitted = st.form_submit_button("Найти фильмы", type="primary")

    if submitted:
        search_movies(mood, company, min_rating, years, runtime, original_language)

    if "film_selection" in st.session_state:
        movies, raw_data = st.session_state.film_selection
        if not movies:
            st.warning("Ничего не найдено. Попробуй увеличить длительность или снизить рейтинг.")
        for position, movie in enumerate(movies):
            render_movie(movie, expanded=position == 0)
        with st.expander("Посмотреть сырой ответ API"):
            st.json(raw_data)

    st.caption("This product uses the TMDB API but is not endorsed or certified by TMDB.")


if __name__ == "__main__":
    main()
