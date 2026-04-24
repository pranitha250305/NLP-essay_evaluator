# AI-Based Essay Evaluation and Feedback System

This project is a Flask-based web application for essay evaluation with a visually rich lavender and pink interface.

## Requirement Coverage

- User authentication: registration, login, logout, password hashing, protected dashboard
- User input: topic field, essay editor, support for variable essay lengths
- Preprocessing: tokenization, stopword removal, lowercasing, lemmatization
- Grammar and spell checking: detected issues, spelling suggestions, correction list
- Feature extraction: word count, sentence count, vocabulary richness, readability, grammar error count
- Essay scoring: grammar accuracy, coherence and cohesion, vocabulary usage, relevance to topic, final numerical score
- Semantic analysis: contextual relevance with transformers-aware path and fallback engine
- Feedback generation: grammar, vocabulary, sentence structure, and content depth suggestions
- Output display: score cards, errors, corrections, feedback, semantic insights, preprocessing details

## Run

```bash
python -m pip install -r requirements.txt
python app.py
```

Optional advanced NLP packages:

```bash
python -m pip install -r requirements-advanced-nlp.txt
```

## Notes

- The app runs with the main `requirements.txt` file.
- `spaCy` and `transformers` are optional extras in `requirements-advanced-nlp.txt`.
- If those advanced packages or model files are not present, the system falls back to deterministic built-in heuristics so the website remains usable.

## Deploy

### Render

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn app:app`
- Set environment variable `SECRET_KEY` to a strong random value
- Set environment variable `PYTHON_VERSION` to `3.13.1` or use the included `.python-version`
- If you want the SQLite database to persist across redeploys, attach a persistent disk and set:
  - `DATABASE_PATH=/var/data/essay_system.db`

### Railway

- Build: auto-detected from `requirements.txt`
- Start command: `gunicorn app:app`
- Set `SECRET_KEY` in service variables
- For persistent SQLite storage, set `DATABASE_PATH` to a mounted persistent volume path if you configure one
