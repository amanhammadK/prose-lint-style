import re
import math
import statistics
from collections import Counter
from datetime import datetime


FORMAL_MARKERS = {
    "hereby", "therefore", "furthermore", "moreover", "consequently",
    "notwithstanding", "aforementioned", "subsequent", "whereas",
    "whereby", "henceforth", "pursuant", "shall", "herein",
    "aforesaid", "heretofore", "therein", "hereunder", "thereof",
    "indemnify", "covenant", "warrant", "stipulate", "render",
    "accommodate", "endeavor", "commence", "terminate", "ascertain",
    "sufficient", "appropriate", "substantiate", "exacerbate", "facilitate",
}

CASUAL_MARKERS = {
    "gonna", "wanna", "gotta", "kinda", "sorta", "y'all", "ain't",
    "hey", "cool", "awesome", "stuff", "thing", "pretty much",
    "basically", "literally", "totally", "super", "crazy", "insane",
    "lol", "omg", "tbh", "imo", "smh", "btw", "fyi", "idk",
    "chill", "vibe", "nope", "yep", "nah", "yeah", "ok", "okay",
}

TECHNICAL_MARKERS = {
    "algorithm", "implementation", "parameter", "optimization", "throughput",
    "latency", "bandwidth", "iteration", "heuristic", "scalability",
    "distributed", "concurrent", "asynchronous", "encryption", "protocol",
    "repository", "deployment", "infrastructure", "architecture", "framework",
    "paradigm", "abstraction", "encapsulation", "polymorphism", "inheritance",
    "idempotent", "mutex", "semaphore", "callback", "middleware",
    "schema", "endpoint", "payload", "serialization", "deserialization",
    "normalization", "orthogonal", "empirical", "deterministic", "stochastic",
}

PLAYFUL_MARKERS = {
    "lol", "haha", "hehe", "rofl", "lmao", "joke", "funny",
    "hilarious", "silly", "goofy", "wacky", "zany", "quirky",
    "yay", "woohoo", "yeehaw", "huzzah", "ta-da", "boom",
    "boom", "pow", "bam", "wham", "zap", "zing",
    "party", "celebrate", "festive", "joy", "delight", "glee",
    "wonderful", "fantastic", "amazing", "fabulous", "marvelous",
}

AUTHORITATIVE_MARKERS = {
    "must", "shall", "will", "required", "mandatory", "mandatory",
    "imperative", "essential", "critical", "mandatory", "non-negotiable",
    "absolute", "unquestionable", "undeniable", "indisputable", "final",
    "command", "direct", "instruct", "decree", "mandate",
    "authority", "power", "control", "dominance", "supremacy",
    "executive", "board", "director", "management", "leadership",
}

POSITIVE_SENTIMENT = {
    "good", "great", "excellent", "amazing", "wonderful", "fantastic",
    "outstanding", "superb", "brilliant", "perfect", "love", "best",
    "happy", "pleased", "thrilled", "delighted", "satisfied", "enjoy",
    "beautiful", "elegant", "smooth", "efficient", "effective", "strong",
}

NEGATIVE_SENTIMENT = {
    "bad", "terrible", "horrible", "awful", "poor", "worst", "hate",
    "ugly", "broken", "failed", "error", "bug", "issue", "problem",
    "slow", "laggy", "crash", "fail", "wrong", "missing", "weak",
    "confusing", "complicated", "difficult", "frustrating", "annoying",
}


def _tokenize(text):
    return re.findall(r"\b[a-zA-Z']+\b", text)


def _sentences(text):
    sents = re.split(r'[.!?]+', text)
    return [s.strip() for s in sents if s.strip()]


def _syllable_count(word):
    word = word.lower()
    if len(word) <= 2:
        return 1
    vowels = "aeiouy"
    count = 0
    prev_vowel = False
    for ch in word:
        is_vowel = ch in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel
    if word.endswith("e") and count > 1:
        count -= 1
    return max(1, count)


def _detect_tone(text):
    words = _tokenize(text)
    lower_words = [w.lower() for w in words]
    word_set = set(lower_words)
    total = len(words) if words else 1

    formal_hits = len(word_set & FORMAL_MARKERS)
    casual_hits = len(word_set & CASUAL_MARKERS)
    technical_hits = len(word_set & TECHNICAL_MARKERS)
    playful_hits = len(word_set & PLAYFUL_MARKERS)
    authoritative_hits = len(word_set & AUTHORITATIVE_MARKERS)

    sentences = _sentences(text)
    avg_sentence_len = statistics.mean([len(_tokenize(s)) for s in sentences]) if sentences else 0
    exclamations = text.count("!")
    questions = text.count("?")
    ellipses = text.count("...")
    caps_ratio = sum(1 for c in text if c.isupper()) / max(1, len(text))
    avg_word_len = statistics.mean([len(w) for w in words]) if words else 0

    scores = {}

    scores["formal"] = (
        (formal_hits / total * 10) +
        (1.0 if avg_sentence_len > 15 else 0) * 2 +
        (1.0 if avg_word_len > 5.5 else 0) * 2 -
        casual_hits * 0.5 -
        exclamations * 0.5
    )

    scores["casual"] = (
        (casual_hits / total * 10) +
        exclamations * 1.5 +
        (1.0 if avg_sentence_len < 10 else 0) * 2 -
        formal_hits * 0.5 -
        technical_hits * 0.3
    )

    scores["technical"] = (
        (technical_hits / total * 10) +
        (1.0 if avg_word_len > 6 else 0) * 3 +
        (1.0 if avg_sentence_len > 12 else 0) * 1 -
        playful_hits * 0.5 -
        casual_hits * 0.3
    )

    scores["playful"] = (
        (playful_hits / total * 10) +
        exclamations * 2 +
        ellipses * 1 +
        caps_ratio * 5 -
        formal_hits * 0.5 -
        technical_hits * 0.3
    )

    scores["authoritative"] = (
        (authoritative_hits / total * 10) +
        (1.0 if avg_sentence_len > 12 else 0) * 2 +
        caps_ratio * 3 -
        playful_hits * 0.5 -
        casual_hits * 0.3
    )

    best_tone = max(scores, key=scores.get)
    return best_tone, scores


def _formality_score(text):
    words = _tokenize(text)
    lower_words = [w.lower() for w in words]
    total = len(words) if words else 1
    word_set = set(lower_words)

    formal_count = len(word_set & FORMAL_MARKERS)
    casual_count = len(word_set & CASUAL_MARKERS)

    sentences = _sentences(text)
    avg_sentence_len = statistics.mean([len(_tokenize(s)) for s in sentences]) if sentences else 0
    avg_word_len = statistics.mean([len(w) for w in words]) if words else 0

    contractions = len(re.findall(r"\b\w+'\w+\b", text))
    contraction_ratio = contractions / max(1, len(sentences))

    passive_voice = len(re.findall(r'\b(is|are|was|were|been|being)\s+\w+ed\b', text, re.IGNORECASE))

    score = 0.5
    score += formal_count / total * 3
    score -= casual_count / total * 3
    score += (avg_sentence_len - 10) / 20
    score += (avg_word_len - 4) / 4
    score -= contraction_ratio * 0.1
    score += passive_voice / max(1, len(sentences)) * 0.1

    return max(0.0, min(1.0, score))


def _readability_metrics(text):
    words = _tokenize(text)
    sentences = _sentences(text)
    word_count = len(words)
    sentence_count = len(sentences)

    if word_count == 0 or sentence_count == 0:
        return {
            "flesch_kincaid_grade": 0,
            "flesch_reading_ease": 0,
            "avg_sentence_length": 0,
            "avg_word_length": 0,
            "avg_syllables_per_word": 0,
            "complex_word_ratio": 0,
        }

    syllables = [_syllable_count(w) for w in words]
    total_syllables = sum(syllables)
    avg_sentence_len = word_count / sentence_count
    avg_syllables = total_syllables / word_count

    fk_grade = (
        0.39 * avg_sentence_len +
        11.8 * avg_syllables -
        15.59
    )

    fre = (
        206.835 -
        1.015 * avg_sentence_len -
        84.6 * avg_syllables
    )

    complex_words = sum(1 for s in syllables if s >= 3)
    complex_ratio = complex_words / word_count

    avg_word_len = statistics.mean([len(w) for w in words])

    return {
        "flesch_kincaid_grade": round(fk_grade, 2),
        "flesch_reading_ease": round(max(0, min(100, fre)), 2),
        "avg_sentence_length": round(avg_sentence_len, 2),
        "avg_word_length": round(avg_word_len, 2),
        "avg_syllables_per_word": round(avg_syllables, 2),
        "complex_word_ratio": round(complex_ratio, 3),
    }


def _consistency_score(texts):
    if len(texts) < 2:
        return 1.0

    tones = []
    formality_scores = []
    avg_lengths = []
    exclamation_rates = []
    vocab_sets = []

    for text in texts:
        tone, _ = _detect_tone(text)
        tones.append(tone)
        formality_scores.append(_formality_score(text))
        words = _tokenize(text)
        sents = _sentences(text)
        avg_lengths.append(len(words) / max(1, len(sents)))
        exclamation_rates.append(text.count("!") / max(1, len(words)))
        vocab_sets.append(set(w.lower() for w in words))

    tone_consistency = len(set(tones)) == 1
    tone_score = 1.0 if tone_consistency else 1.0 - (len(set(tones)) - 1) / 4

    if len(formality_scores) > 1:
        form_std = statistics.stdev(formality_scores)
        form_score = max(0, 1.0 - form_std * 2)
    else:
        form_score = 1.0

    if len(avg_lengths) > 1:
        len_std = statistics.stdev(avg_lengths)
        mean_len = statistics.mean(avg_lengths)
        len_score = max(0, 1.0 - len_std / max(1, mean_len))
    else:
        len_score = 1.0

    if len(exclamation_rates) > 1:
        excl_std = statistics.stdev(exclamation_rates)
        excl_score = max(0, 1.0 - excl_std * 10)
    else:
        excl_score = 1.0

    vocab_overlaps = []
    for i in range(len(vocab_sets)):
        for j in range(i + 1, len(vocab_sets)):
            union = vocab_sets[i] | vocab_sets[j]
            intersection = vocab_sets[i] & vocab_sets[j]
            if union:
                vocab_overlaps.append(len(intersection) / len(union))
    vocab_score = statistics.mean(vocab_overlaps) if vocab_overlaps else 1.0

    overall = (
        tone_score * 0.3 +
        form_score * 0.25 +
        len_score * 0.2 +
        excl_score * 0.1 +
        vocab_score * 0.15
    )

    return round(max(0, min(1, overall)), 3)


def _brand_alignment(text, guidelines=None):
    if not guidelines:
        return {
            "score": 1.0,
            "matched": [],
            "violations": [],
            "note": "No guidelines provided; default alignment score of 1.0",
        }

    words = set(w.lower() for w in _tokenize(text))
    matched = []
    violations = []

    if "preferred_vocabulary" in guidelines:
        preferred = set(w.lower() for w in guidelines["preferred_vocabulary"])
        matched.extend(list(words & preferred))

    if "avoid_words" in guidelines:
        avoid = set(w.lower() for w in guidelines["avoid_words"])
        found_avoid = words & avoid
        violations.extend(list(found_avoid))

    if "tone" in guidelines:
        desired_tone = guidelines["tone"].lower()
        actual_tone, _ = _detect_tone(text)
        if actual_tone == desired_tone:
            matched.append(f"tone:{desired_tone}")
        else:
            violations.append(f"tone_mismatch:expected_{desired_tone}_got_{actual_tone}")

    if "min_sentence_length" in guidelines:
        sents = _sentences(text)
        min_len = guidelines["min_sentence_length"]
        short = [i for i, s in enumerate(sents) if len(_tokenize(s)) < min_len]
        if short:
            violations.append(f"short_sentences_at:{short}")

    if "max_sentence_length" in guidelines:
        sents = _sentences(text)
        max_len = guidelines["max_sentence_length"]
        long = [i for i, s in enumerate(sents) if len(_tokenize(s)) > max_len]
        if long:
            violations.append(f"long_sentences_at:{long}")

    total_checks = max(1, len(matched) + len(violations))
    score = len(matched) / total_checks

    return {
        "score": round(score, 3),
        "matched": matched,
        "violations": violations,
    }


TONE_REWRITE_MAP = {
    "formal": {
        "casual": {"gonna": "going to", "wanna": "want to", "gotta": "must",
                    "hey": "hello", "cool": "acceptable", "awesome": "excellent",
                    "stuff": "items", "thing": "element", "pretty much": "approximately",
                    "basically": "fundamentally", "totally": "completely", "super": "very"},
        "playful": {"gonna": "going to", "wanna": "want to", "hey": "hello",
                    "cool": "acceptable", "awesome": "excellent", "lol": "",
                    "haha": "", "yay": "excellent"},
    },
    "casual": {
        "formal": {"therefore": "so", "furthermore": "also", "moreover": "plus",
                   "consequently": "so", "hereby": "by this", "shall": "will",
                   "commence": "start", "terminate": "end", "endeavor": "try"},
        "authoritative": {"therefore": "so", "furthermore": "also",
                          "shall": "must", "commence": "start", "terminate": "end"},
    },
    "authoritative": {
        "casual": {"must": "should", "shall": "will", "required": "needed",
                   "mandatory": "important", "imperative": "important"},
        "formal": {"must": "shall", "required": "necessary", "mandatory": "obligatory"},
    },
}


def _suggest_rewrite(text, target_tone):
    current_tone, _ = _detect_tone(text)
    if current_tone == target_tone:
        return {
            "original_tone": current_tone,
            "target_tone": target_tone,
            "rewritten": text,
            "changes_made": [],
        }

    changes = []
    result = text

    replacements = TONE_REWRITE_MAP.get(current_tone, {}).get(target_tone, {})

    for word, replacement in replacements.items():
        pattern = r'\b' + re.escape(word) + r'\b'
        if re.search(pattern, result, re.IGNORECASE):
            result = re.sub(pattern, replacement, result, flags=re.IGNORECASE)
            changes.append(f"'{word}' -> '{replacement}'")

    sentences = _sentences(result)
    new_sentences = []
    for sent in sentences:
        words = _tokenize(sent)
        if target_tone == "formal" and len(words) < 5 and sent[0].islower():
            sent = sent[0].upper() + sent[1:]
        if target_tone == "casual" and sent.endswith("."):
            sent = sent[:-1]
        new_sentences.append(sent)

    result = ". ".join(new_sentences)
    if not result.endswith((".", "!", "?")):
        result += "."

    return {
        "original_tone": current_tone,
        "target_tone": target_tone,
        "rewritten": result,
        "changes_made": changes,
    }


class RealPredictor:
    def __init__(self):
        self._guidelines = None

    def predict(self, text, guidelines=None):
        self._guidelines = guidelines
        tone, tone_scores = _detect_tone(text)
        formality = _formality_score(text)
        readability = _readability_metrics(text)
        brand = _brand_alignment(text, guidelines)

        return {
            "tone": tone,
            "tone_scores": {k: round(v, 3) for k, v in tone_scores.items()},
            "formality_score": round(formality, 3),
            "readability_score": {
                "flesch_kincaid_grade": readability["flesch_kincaid_grade"],
                "flesch_reading_ease": readability["flesch_reading_ease"],
                "avg_sentence_length": readability["avg_sentence_length"],
                "avg_word_length": readability["avg_word_length"],
                "avg_syllables_per_word": readability["avg_syllables_per_word"],
                "complex_word_ratio": readability["complex_word_ratio"],
            },
            "brand_alignment": brand,
            "suggestions": {},
        }

    def consistency_score(self, texts):
        return _consistency_score(texts)

    def suggest_rewrite(self, text, target_tone):
        return _suggest_rewrite(text, target_tone)


if __name__ == "__main__":
    model = RealPredictor()
    result = model.predict("This is an amazing and incredibly valuable enterprise product!")
    print(result)
