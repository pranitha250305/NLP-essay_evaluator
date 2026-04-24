from __future__ import annotations

import os
import re
import sqlite3
from collections import Counter
from dataclasses import dataclass
from difflib import get_close_matches
from functools import wraps
from pathlib import Path
from typing import Any

from flask import (
    Flask,
    flash,
    g,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash


BASE_DIR = Path(__file__).resolve().parent
DATABASE = Path(os.environ.get("DATABASE_PATH", BASE_DIR / "essay_system.db"))

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "lavender-lens-dev-secret")


COMMON_MISSPELLINGS = {
    "teh": "the",
    "recieve": "receive",
    "definately": "definitely",
    "seperate": "separate",
    "becuase": "because",
    "enviroment": "environment",
    "goverment": "government",
    "arguement": "argument",
    "occured": "occurred",
    "responsiblity": "responsibility",
    "writting": "writing",
    "adress": "address",
    "refering": "referring",
    "occuring": "occurring",
    "transfered": "transferred",
    "prefered": "preferred",
    "sence": "sense",
    "teperature": "temperature",
    "wether": "weather",
    "enviornment": "environment",
    "acheive": "achieve",
    "goverments": "governments",
    "langauge": "language",
    "developement": "development",
    "succesful": "successful",
    "neccessary": "necessary",
    "occurence": "occurrence",
    "untill": "until",
    "commited": "committed",
}

STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "been",
    "but",
    "by",
    "for",
    "from",
    "if",
    "in",
    "into",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "their",
    "there",
    "this",
    "to",
    "was",
    "were",
    "with",
}

TOPIC_KEYWORDS = {
    "technology": {"technology", "digital", "software", "automation", "internet", "innovation", "ai"},
    "education": {"education", "student", "teacher", "school", "learning", "classroom", "knowledge"},
    "environment": {"environment", "climate", "green", "pollution", "nature", "earth", "sustainability"},
    "health": {"health", "wellness", "fitness", "medical", "care", "nutrition", "mental"},
}

TRANSITION_WORDS = {
    "however",
    "therefore",
    "moreover",
    "furthermore",
    "because",
    "although",
    "meanwhile",
    "consequently",
    "first",
    "second",
    "finally",
}

COMMON_VERBS = {
    "is", "are", "was", "were", "be", "have", "has", "had", "do", "does", "did",
    "can", "could", "should", "would", "may", "might", "must", "will", "need",
    "helps", "help", "improves", "improve", "shows", "show", "creates", "create",
    "causes", "cause", "affects", "affect", "supports", "support", "reduces", "reduce",
    "explains", "explain", "means", "mean", "refers", "refer", "leads", "lead",
    "protects", "protect", "promotes", "promote", "encourages", "encourage",
}

REFERENCE_VOCABULARY = STOPWORDS | TRANSITION_WORDS | COMMON_VERBS | {
    "ability", "access", "achieve", "action", "activities", "agriculture", "analysis", "argument",
    "article", "benefit", "benefits", "biodiversity", "burning", "business", "carbon", "case",
    "change", "changes", "classroom", "climate", "coherence", "communication", "community",
    "companies", "content", "context", "correction", "data", "deforestation", "development",
    "digital", "discussion", "earth", "education", "effect", "effective", "effectively",
    "efforts", "emissions", "energy", "environment", "essential", "essay", "event", "events",
    "example", "examples", "extreme", "feedback", "fossil", "future", "generation", "generations",
    "global", "goal", "goals", "grammar", "greenhouse", "health", "human", "ideas", "important",
    "improvement", "improve", "include", "includes", "increase", "increases", "industry",
    "individuals", "innovation", "issue", "issues", "knowledge", "language", "learning", "level",
    "levels", "long", "management", "melting", "modern", "nature", "patterns", "people",
    "planet", "policies", "pollution", "practice", "practices", "preprocessing", "problem",
    "promote", "protect", "quality", "reduce", "referring", "relevance", "renewable", "resource",
    "resources", "rising", "school", "score", "scoring", "sea", "semantic", "sentence",
    "skill", "skills", "software", "sources", "spelling", "structure", "student", "students",
    "such", "sustainable", "system", "teacher", "teachers", "technology", "temperature",
    "temperatures", "text", "their", "these", "today", "topic", "topics", "understanding",
    "usage", "using", "vocabulary", "warming", "weather", "widely", "world", "worldwide", "writing",
}

NLP_STATUS = {
    "nltk": False,
    "spacy": False,
    "transformers": False,
}

try:
    import nltk
    from nltk.stem import WordNetLemmatizer

    NLP_STATUS["nltk"] = True
except ImportError:
    nltk = None
    WordNetLemmatizer = None

try:
    import spacy

    SPACY_NLP = spacy.blank("en")
    if "sentencizer" not in SPACY_NLP.pipe_names:
        SPACY_NLP.add_pipe("sentencizer")
    NLP_STATUS["spacy"] = True
except ImportError:
    spacy = None
    SPACY_NLP = None

try:
    from transformers import pipeline

    NLP_STATUS["transformers"] = True
except ImportError:
    pipeline = None


LEMMATIZER = WordNetLemmatizer() if WordNetLemmatizer else None
TRANSFORMER_PIPELINE = None
TRANSFORMER_ATTEMPTED = False


@dataclass
class EssayMetrics:
    word_count: int
    sentence_count: int
    vocabulary_richness: float
    readability_score: float
    grammar_error_count: int
    spelling_error_count: int


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_: BaseException | None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db() -> None:
    db = get_db()
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS submissions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            topic TEXT,
            essay TEXT NOT NULL,
            final_score REAL NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(user_id) REFERENCES users(id)
        );
        """
    )
    db.commit()


with app.app_context():
    init_db()


def login_required(view: Any) -> Any:
    @wraps(view)
    def wrapped_view(*args: Any, **kwargs: Any) -> Any:
        if session.get("user_id") is None:
            flash("Please log in to access the essay workspace.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)

    return wrapped_view


@app.context_processor
def inject_user() -> dict[str, Any]:
    user = None
    if session.get("user_id"):
        user = get_db().execute(
            "SELECT id, full_name, email FROM users WHERE id = ?",
            (session["user_id"],),
        ).fetchone()
    return {"current_user": user}


def tokenize_words(text: str) -> list[str]:
    if SPACY_NLP:
        doc = SPACY_NLP.make_doc(text.lower())
        return [token.text for token in doc if token.is_alpha]
    return re.findall(r"[A-Za-z']+", text.lower())


def split_sentences(text: str) -> list[str]:
    if SPACY_NLP:
        doc = SPACY_NLP(text)
        sentences = [sentence.text.strip() for sentence in doc.sents if sentence.text.strip()]
        if sentences:
            return sentences
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]
    return sentences or ([text.strip()] if text.strip() else [])


def get_stopwords() -> set[str]:
    if nltk:
        try:
            return set(nltk.corpus.stopwords.words("english"))
        except LookupError:
            return STOPWORDS
    return STOPWORDS


def simple_lemmatize(word: str) -> str:
    for suffix in ("ing", "edly", "edly", "ed", "ies", "s"):
        if word.endswith(suffix) and len(word) > len(suffix) + 2:
            if suffix == "ies":
                return word[:-3] + "y"
            return word[: -len(suffix)]
    return word


def lemmatize_word(word: str) -> str:
    if LEMMATIZER:
        try:
            return LEMMATIZER.lemmatize(word)
        except LookupError:
            return simple_lemmatize(word)
    return simple_lemmatize(word)


def preprocess_text(text: str) -> dict[str, Any]:
    lowered = text.lower()
    tokens = tokenize_words(lowered)
    stopword_set = get_stopwords()
    filtered_tokens = [token for token in tokens if token not in stopword_set]
    lemmas = [lemmatize_word(token) for token in filtered_tokens]
    return {
        "lowercased_preview": lowered[:160],
        "tokens": tokens[:18],
        "filtered_tokens": filtered_tokens[:18],
        "lemmas": lemmas[:18],
        "token_count": len(tokens),
        "filtered_count": len(filtered_tokens),
    }


def count_syllables(word: str) -> int:
    lowered = re.sub(r"[^a-z]", "", word.lower())
    if not lowered:
        return 1
    count = 0
    prev_vowel = False
    for char in lowered:
        is_vowel = char in "aeiouy"
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel
    if lowered.endswith("e") and count > 1:
        count -= 1
    return max(count, 1)


def flesch_reading_ease(words: list[str], sentences: list[str]) -> float:
    if not words or not sentences:
        return 0.0
    syllables = sum(count_syllables(word) for word in words)
    score = 206.835 - 1.015 * (len(words) / len(sentences)) - 84.6 * (syllables / len(words))
    return round(max(0.0, min(100.0, score)), 1)


def detect_spelling_errors(words: list[str]) -> list[dict[str, str]]:
    seen = set()
    errors = []
    for word in words:
        if word in COMMON_MISSPELLINGS and word not in seen:
            seen.add(word)
            errors.append({"word": word, "suggestion": COMMON_MISSPELLINGS[word]})
            continue

        if word in seen or len(word) < 5 or word in REFERENCE_VOCABULARY:
            continue

        close_matches = get_close_matches(word, list(REFERENCE_VOCABULARY), n=1, cutoff=0.88)
        if close_matches:
            suggestion = close_matches[0]
            if suggestion != word:
                seen.add(word)
                errors.append({"word": word, "suggestion": suggestion})
    return errors


def detect_grammar_issues(text: str, sentences: list[str]) -> list[str]:
    issues = []
    if re.search(r"\bi\b", text):
        issues.append("Capitalize the pronoun 'I' consistently.")
    if re.search(r"\b(\w+)\s+\1\b", text.lower()):
        issues.append("Remove repeated words that interrupt sentence flow.")
    if re.search(r"\s{2,}", text):
        issues.append("Replace double spaces with single spaces.")
    if re.search(r"\bdiscuss about\b", text.lower()):
        issues.append("Use 'discuss' instead of 'discuss about'.")
    if re.search(r"\bmore better\b|\bmore worse\b", text.lower()):
        issues.append("Avoid double comparatives such as 'more better'.")
    if re.search(r"\brefer(?:ing|ring)? with\b", text.lower()):
        issues.append("Use 'refers to' instead of 'referring with'.")
    for sentence in sentences:
        stripped = sentence.strip()
        if stripped and stripped[-1] not in ".!?":
            issues.append("Add sentence-ending punctuation where needed.")
            break
    for sentence in sentences:
        cleaned = sentence.strip()
        if cleaned and cleaned[0].islower():
            issues.append("Start each sentence with a capital letter.")
            break
    for index, sentence in enumerate(sentences, start=1):
        lowered = sentence.lower()
        words = tokenize_words(lowered)
        if len(words) >= 5 and not any(word in COMMON_VERBS for word in words):
            issues.append(f"Sentence {index} may be incomplete because it lacks a clear main verb.")
        if re.search(r"\b(it|this|these|climate change|technology|education)\s+(are|is)\b", lowered):
            if re.search(r"\bit are\b|\bthis are\b|\bclimate change are\b|\beducation are\b|\btechnology are\b", lowered):
                issues.append(f"Sentence {index} may have a subject-verb agreement problem.")
        if re.search(r"\bit affect\b|\bit make\b|\bit cause\b|\bthis affect\b|\bthis make\b", lowered):
            issues.append(f"Sentence {index} may have a singular subject with the wrong verb form.")
        if len(issues) >= 6:
            break
    if any(len(sentence.split()) > 35 for sentence in sentences):
        issues.append("Split very long sentences for better readability.")
    return list(dict.fromkeys(issues))


def get_transformer_pipeline() -> Any:
    global TRANSFORMER_PIPELINE, TRANSFORMER_ATTEMPTED
    if TRANSFORMER_PIPELINE or TRANSFORMER_ATTEMPTED or not pipeline:
        return TRANSFORMER_PIPELINE
    TRANSFORMER_ATTEMPTED = True
    try:
        TRANSFORMER_PIPELINE = pipeline(
            "feature-extraction",
            model="distilbert-base-uncased",
            tokenizer="distilbert-base-uncased",
            local_files_only=True,
        )
    except Exception:
        TRANSFORMER_PIPELINE = None
    return TRANSFORMER_PIPELINE


def cosine_similarity(vector_a: list[float], vector_b: list[float]) -> float:
    dot = sum(a * b for a, b in zip(vector_a, vector_b))
    mag_a = sum(a * a for a in vector_a) ** 0.5
    mag_b = sum(b * b for b in vector_b) ** 0.5
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


def average_embedding(raw_output: Any) -> list[float]:
    sequence = raw_output[0] if raw_output and isinstance(raw_output[0], list) else []
    if not sequence:
        return []
    width = len(sequence[0])
    return [sum(token[i] for token in sequence) / len(sequence) for i in range(width)]


def infer_topic(words: list[str]) -> tuple[str, int]:
    counts = Counter(words)
    topic_scores = {
        topic: sum(counts.get(keyword, 0) for keyword in keywords)
        for topic, keywords in TOPIC_KEYWORDS.items()
    }
    topic, score = max(topic_scores.items(), key=lambda item: item[1], default=("general", 0))
    return topic, score


def semantic_analysis(text: str, topic: str, lemmas: list[str]) -> dict[str, Any]:
    topic_words = tokenize_words(topic) if topic else []
    detected_topic, detected_score = infer_topic(lemmas)
    overlap = len(set(lemmas) & set(topic_words))
    denominator = max(len(set(topic_words)), 1)
    heuristic_score = 48.0 + (overlap / denominator) * 42 if topic_words else min(95.0, 40 + detected_score * 14)
    engine = "Keyword similarity fallback"

    transformer = get_transformer_pipeline()
    if transformer and topic:
        try:
            essay_embedding = average_embedding(transformer(text[:700]))
            topic_embedding = average_embedding(transformer(topic[:200]))
            similarity = cosine_similarity(essay_embedding, topic_embedding) if essay_embedding and topic_embedding else 0.0
            heuristic_score = max(heuristic_score, similarity * 100)
            engine = "Transformers feature extraction"
        except Exception:
            engine = "Keyword similarity fallback"

    relevance = round(max(0.0, min(100.0, heuristic_score)), 1)
    note = (
        f"Semantic engine: {engine}. The essay aligns with '{topic or detected_topic}' at {relevance}% contextual relevance."
    )
    return {
        "detected_topic": (topic or detected_topic).title(),
        "contextual_relevance": relevance,
        "semantic_note": note,
        "engine": engine,
    }


def calculate_metrics(text: str, words: list[str], sentences: list[str], grammar_issues: list[str], spelling_errors: list[dict[str, str]]) -> EssayMetrics:
    unique_words = len(set(words))
    vocabulary_richness = round((unique_words / len(words) * 100) if words else 0.0, 1)
    return EssayMetrics(
        word_count=len(words),
        sentence_count=len(sentences),
        vocabulary_richness=vocabulary_richness,
        readability_score=flesch_reading_ease(words, sentences),
        grammar_error_count=len(grammar_issues),
        spelling_error_count=len(spelling_errors),
    )


def score_essay(metrics: EssayMetrics, words: list[str], sentences: list[str], relevance: float) -> dict[str, float]:
    grammar_accuracy = max(0.0, 100 - (metrics.grammar_error_count * 11 + metrics.spelling_error_count * 8))
    avg_sentence_length = len(words) / max(len(sentences), 1)
    transitions = sum(1 for word in words if word in TRANSITION_WORDS)
    coherence = min(100.0, 55 + transitions * 8 + max(0, 20 - abs(avg_sentence_length - 18)))
    advanced_words = len([word for word in words if len(word) >= 7])
    vocabulary = min(100.0, 35 + metrics.vocabulary_richness * 0.7 + advanced_words * 0.6)
    final = round((grammar_accuracy + coherence + vocabulary + relevance) / 4, 1)
    return {
        "final": final,
        "grammar_accuracy": round(grammar_accuracy, 1),
        "coherence": round(coherence, 1),
        "vocabulary": round(vocabulary, 1),
        "relevance": round(relevance, 1),
    }


def build_feedback(metrics: EssayMetrics, words: list[str], grammar_issues: list[str], spelling_errors: list[dict[str, str]], semantic_summary: dict[str, Any]) -> dict[str, Any]:
    repeated_words = [word for word, count in Counter(words).items() if count >= 3 and word not in STOPWORDS][:4]
    grammar_suggestions = grammar_issues or ["Grammar looks mostly stable, but review sentence links for smoother flow."]
    spelling_suggestions = [f"Change '{item['word']}' to '{item['suggestion']}'." for item in spelling_errors]

    if repeated_words:
        vocabulary_suggestions = [f"The word '{repeated_words[0]}' appears several times. Replace one or two repetitions with a more specific synonym."]
    elif metrics.vocabulary_richness < 45:
        vocabulary_suggestions = ["Vocabulary is a bit repetitive. Add more precise descriptive words to strengthen the essay."]
    else:
        vocabulary_suggestions = ["Vocabulary choice is reasonably strong. Keep matching word choice to the essay topic."]

    avg_sentence_length = metrics.word_count / max(metrics.sentence_count, 1)
    if avg_sentence_length > 24:
        sentence_structure = [f"Average sentence length is about {avg_sentence_length:.0f} words, so a few sentences feel dense. Break them into shorter units."]
    elif avg_sentence_length < 8:
        sentence_structure = [f"Average sentence length is only about {avg_sentence_length:.0f} words. Combine a few ideas to improve flow and development."]
    elif metrics.readability_score < 45:
        sentence_structure = ["Sentence flow is a little difficult to read. Simplify phrasing and use smoother transitions."]
    else:
        sentence_structure = ["Sentence structure is mostly clear. Add a stronger transition between ideas to improve cohesion."]

    if metrics.word_count < 90:
        depth_feedback = ["The response is short for a full evaluation. Add more explanation, examples, or supporting detail."]
    elif semantic_summary["contextual_relevance"] < 70:
        depth_feedback = [f"The essay needs stronger focus on '{semantic_summary['detected_topic']}'. Add more directly relevant ideas and evidence."]
    elif any(marker in words for marker in {"example", "examples", "such", "because"}):
        depth_feedback = ["The content has some support already. Add one sharper real-world example or explanation to deepen the argument."]
    else:
        depth_feedback = ["Add a concrete example or supporting reason so the main idea feels more convincing."]

    corrections = [f"Replace '{item['word']}' with '{item['suggestion']}'." for item in spelling_errors]
    identified_errors = (grammar_suggestions + corrections)[:6]
    if not identified_errors:
        identified_errors = ["No clear grammar or spelling issues were flagged, but manual review is still recommended."]

    suggested_corrections = (spelling_suggestions + grammar_suggestions[:2])[:6]
    if not suggested_corrections:
        suggested_corrections = ["No direct corrections were generated for this essay."]

    return {
        "identified_errors": identified_errors,
        "suggested_corrections": suggested_corrections,
        "overall_feedback": [
            f"Grammar improvement: {grammar_suggestions[0]}",
            f"Vocabulary enhancement: {vocabulary_suggestions[0]}",
            f"Sentence structure: {sentence_structure[0]}",
            f"Content depth: {depth_feedback[0]}",
        ],
        "semantic_summary": semantic_summary,
    }


def analyze_essay(text: str, topic: str) -> dict[str, Any]:
    preprocessing = preprocess_text(text)
    words = tokenize_words(text)
    sentences = split_sentences(text)
    spelling_errors = detect_spelling_errors(words)
    grammar_issues = detect_grammar_issues(text, sentences)
    semantic_summary = semantic_analysis(text, topic, preprocessing["lemmas"])
    metrics = calculate_metrics(text, words, sentences, grammar_issues, spelling_errors)
    scores = score_essay(metrics, words, sentences, semantic_summary["contextual_relevance"])
    feedback = build_feedback(metrics, words, grammar_issues, spelling_errors, semantic_summary)
    return {
        "preprocessing": preprocessing,
        "metrics": {
            "word_count": metrics.word_count,
            "sentence_count": metrics.sentence_count,
            "vocabulary_richness": metrics.vocabulary_richness,
            "readability_score": metrics.readability_score,
            "grammar_error_count": metrics.grammar_error_count,
            "spelling_error_count": metrics.spelling_error_count,
        },
        "scores": scores,
        "feedback": feedback,
        "system_status": {
            "authentication": "Enabled with SQLite + password hashing",
            "nltk": "Available" if NLP_STATUS["nltk"] else "Fallback mode",
            "spacy": "Available" if NLP_STATUS["spacy"] else "Fallback mode",
            "transformers": feedback["semantic_summary"]["engine"],
        },
    }


def save_submission(user_id: int, topic: str, essay: str, final_score: float) -> None:
    db = get_db()
    db.execute(
        "INSERT INTO submissions (user_id, topic, essay, final_score) VALUES (?, ?, ?, ?)",
        (user_id, topic, essay, final_score),
    )
    db.commit()


def get_recent_submissions(user_id: int) -> list[sqlite3.Row]:
    return get_db().execute(
        """
        SELECT topic, essay, final_score, created_at
        FROM submissions
        WHERE user_id = ?
        ORDER BY created_at DESC
        LIMIT 5
        """,
        (user_id,),
    ).fetchall()


@app.get("/")
def index() -> str:
    return render_template("index.html")


@app.route("/register", methods=["GET", "POST"])
def register() -> Any:
    if request.method == "POST":
        full_name = request.form.get("full_name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not full_name or not email or len(password) < 6:
            flash("Enter a full name, a valid email, and a password with at least 6 characters.", "error")
            return render_template("auth.html", mode="register")
        db = get_db()
        existing = db.execute("SELECT id FROM users WHERE email = ?", (email,)).fetchone()
        if existing:
            flash("An account with that email already exists.", "error")
            return render_template("auth.html", mode="register")
        db.execute(
            "INSERT INTO users (full_name, email, password_hash) VALUES (?, ?, ?)",
            (full_name, email, generate_password_hash(password)),
        )
        db.commit()
        flash("Registration successful. You can log in now.", "success")
        return redirect(url_for("login"))
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login() -> Any:
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        user = get_db().execute(
            "SELECT id, full_name, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Invalid email or password.", "error")
            return render_template("auth.html", mode="login")
        session.clear()
        session["user_id"] = user["id"]
        flash(f"Welcome back, {user['full_name']}.", "success")
        return redirect(url_for("dashboard"))
    return render_template("auth.html", mode="login")


@app.get("/logout")
def logout() -> Any:
    session.clear()
    flash("You have been logged out.", "success")
    return redirect(url_for("index"))


@app.get("/dashboard")
@login_required
def dashboard() -> str:
    recent_submissions = get_recent_submissions(session["user_id"])
    return render_template("dashboard.html", recent_submissions=recent_submissions, nlp_status=NLP_STATUS)


@app.post("/api/evaluate")
@login_required
def evaluate() -> Any:
    payload = request.get_json(silent=True) or {}
    essay = (payload.get("essay") or "").strip()
    topic = (payload.get("topic") or "").strip()

    if len(essay) < 50:
        return jsonify({"error": "Please enter at least 50 characters so the evaluator has enough content to analyze."}), 400

    result = analyze_essay(essay, topic)
    save_submission(session["user_id"], topic, essay, result["scores"]["final"])
    return jsonify(result)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "5000")),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
