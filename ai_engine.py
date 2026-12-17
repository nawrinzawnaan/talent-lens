import re
import math
from collections import Counter

# Common words that carry no meaning for matching
STOPWORDS = set("""
a an the and or of to in for on with at by from is are was were be been this that it as
your you we our i my me he she they them their will can should would could has have had
not but if then so such into over under about using use used also etc
""".split())

# Different ways people write the same skill
ALIASES = {
    "rest api": ["rest api", "rest apis", "restful", "rest"],
    "html/css": ["html", "css"],
    "javascript": ["javascript", "js"],
    "mysql": ["mysql", "sql"],
    "data structures": ["data structures", "dsa"],
    "dbms": ["dbms", "database management"],
    "machine learning": ["machine learning", "ml"],
}


def normalize(text):
    """Lowercase the text and squeeze extra spaces."""
    return re.sub(r"\s+", " ", text.lower())


def skill_in_text(skill, text):
    """True if the skill (or one of its other spellings) appears as a whole word."""
    variants = ALIASES.get(skill.lower(), [skill.lower()])
    for v in variants:
        pattern = r"(?<![a-z0-9])" + re.escape(v) + r"(?![a-z0-9])"
        if re.search(pattern, text):
            return True
    return False


def tokens(text):
    """Split text into meaningful words."""
    words = re.findall(r"[a-z][a-z0-9+#.]*", text.lower())
    return [w.strip(".") for w in words if w not in STOPWORDS and len(w) > 1]


def cosine_similarity(a, b):
    """How similar two lists of words are, from 0 (nothing shared) to 1 (identical)."""
    ca, cb = Counter(a), Counter(b)
    dot = sum(ca[w] * cb[w] for w in set(ca) & set(cb))
    na = math.sqrt(sum(v * v for v in ca.values()))
    nb = math.sqrt(sum(v * v for v in cb.values()))
    return dot / (na * nb) if na and nb else 0.0


def make_feedback(score, missing):
    if score >= 80:
        start = "Great match for this role."
    elif score >= 60:
        start = "Good match, with a few gaps."
    elif score >= 40:
        start = "Partial match."
    else:
        start = "Low match for this role."

    if missing:
        tip = (" To improve, add or learn: " + ", ".join(missing) +
               ". If you already have these skills, mention them clearly in your resume with a project.")
    else:
        tip = " Your resume covers every required skill."
    return start + tip


def screen_resume(resume_text, required_skills, job_description=""):
    """Scores one resume against one job. Returns score, matched, missing and feedback."""
    text = normalize(resume_text)
    skills = [s.strip() for s in required_skills.split(",") if s.strip()]

    matched = [s for s in skills if skill_in_text(s, text)]
    missing = [s for s in skills if s not in matched]

    skill_score = (len(matched) / len(skills) * 100) if skills else 0

    job_words = tokens(job_description + " " + " ".join(skills))
    sim = cosine_similarity(job_words, tokens(resume_text))
    sim_score = min(sim * 2, 1.0) * 100  # raw similarity is usually low, so we scale it up

    score = round(0.8 * skill_score + 0.2 * sim_score)

    return {
        "score": score,
        "matched": matched,
        "missing": missing,
        "feedback": make_feedback(score, missing),
    }