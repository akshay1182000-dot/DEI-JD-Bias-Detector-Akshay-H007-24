from flask import Flask, render_template, request, jsonify
import re, csv, json, os

app = Flask(__name__)

BASE_DIR = os.path.dirname(__file__)
LEX_DIR = os.path.join(BASE_DIR, "lexicons")

# --- helper: load lexicon csv into set ---
def load_lexicon(fname):
    path = os.path.join(LEX_DIR, fname)
    if not os.path.exists(path):
        return set()
    with open(path, encoding='utf-8') as f:
        return set([line.strip() for line in f if line.strip()])


# Load lexicons
MASC = load_lexicon("masculine_terms.csv")
FEM = load_lexicon("feminine_terms.csv")
EXCL = load_lexicon("exclusionary_phrases.csv")


# Industry settings
INDUSTRIES = {
    "Tech": {"file": "industry_tech.csv", "IndustryBiasWeight": 0.12, "EduMult": 0.9, "ExpMult": 0.9, "LocMult": 1.0, "MustMult": 1.0},
    "Finance": {"file": "industry_finance.csv", "IndustryBiasWeight": 0.14, "EduMult": 1.0, "ExpMult": 1.05, "LocMult": 1.0, "MustMult": 1.0},
    "Healthcare": {"file": "industry_healthcare.csv", "IndustryBiasWeight": 0.08, "EduMult": 1.25, "ExpMult": 1.10, "LocMult": 1.05, "MustMult": 1.0},
    "Manufacturing": {"file": "industry_manufacturing.csv", "IndustryBiasWeight": 0.16, "EduMult": 0.9, "ExpMult": 1.0, "LocMult": 1.15, "MustMult": 1.05},
    "Consulting": {"file": "industry_consulting.csv", "IndustryBiasWeight": 0.13, "EduMult": 1.1, "ExpMult": 1.05, "LocMult": 1.0, "MustMult": 1.05},
    "Retail": {"file": "industry_retail.csv", "IndustryBiasWeight": 0.15, "EduMult": 0.85, "ExpMult": 0.9, "LocMult": 1.1, "MustMult": 1.0},
    "Education": {"file": "industry_education.csv", "IndustryBiasWeight": 0.11, "EduMult": 1.15, "ExpMult": 1.0, "LocMult": 1.0, "MustMult": 1.0},
}

# Load industry-specific lexicons
for k, v in INDUSTRIES.items():
    INDUSTRIES[k]["terms"] = load_lexicon(v["file"])


# --- Regex patterns ---
years_regex = re.compile(r"\b(\d+)\+?\s*(?:years|yrs)\b", re.IGNORECASE)
degree_regex = re.compile(r"\b(MBA|PhD|B\.?Sc|BSc|Bachelor|Master|BA|MSc|B\.A\.|B\.?Eng)\b", re.IGNORECASE)
must_regex = re.compile(r"\b(must|required|essential|necessary|mandatory)\b", re.IGNORECASE)
location_regex = re.compile(r"\b(based in|must be in|local only|only from|must be located)\b", re.IGNORECASE)
age_regex = re.compile(r"\b(young|recent graduate|fresh graduate|under \d{2}|below \d{2})\b", re.IGNORECASE)
ableist_regex = re.compile(r"\b(physically fit|able-bodied|no disabilities|able to climb|able to lift)\b", re.IGNORECASE)
tone_regex = re.compile(r"\b(rockstar|ninja|guru|killer|crush|dominate|aggressive|alpha|fearless|relentless)\b", re.IGNORECASE)


# --- Utility functions ---
def tokenize_words(text):
    return re.findall(r"\w+", text.lower())


def per_1000(count, W):
    if W == 0: 
        return 0.0
    return (count / W) * 1000.0


def clamp(x, a=0, b=100):
    return max(a, min(b, x))


# --- Main analysis logic ---
def analyze_text(text, industry):

    # basic preprocess
    text_proc = text.replace("\r", "\n")
    sentences = [s.strip() for s in re.split(r'[.!?\n]+', text_proc) if s.strip()]
    words = tokenize_words(text_proc)
    W = len(words)

    # Requirement lines detection
    lines = [l.strip() for l in text_proc.splitlines() if l.strip()]
    req_lines = []
    in_req = False
    for l in lines:
        if re.search(r'qualifications|requirements|must have|what you need', l, re.IGNORECASE):
            in_req = True
            continue
        if in_req:
            if l and not re.search(r'benefits|about|responsibilities|role', l, re.IGNORECASE):
                req_lines.append(l)
            else:
                in_req = False

    req_count = len(req_lines)
    if req_count == 0:
        for l in lines:
            if l.startswith('-') or l.startswith('*') or l.lower().startswith('•'):
                req_lines.append(l)
        req_count = len(req_lines)

    # Token matches
    G = sum(1 for w in words if w in MASC)
    F = sum(1 for w in words if w in FEM)
    Excl = sum(1 for phrase in EXCL if phrase in text.lower())
    Abl = len(ableist_regex.findall(text))
    Age = len(age_regex.findall(text))
    Tone = len(tone_regex.findall(text))
    IT = sum(1 for term in INDUSTRIES[industry]["terms"] if term in text.lower())

    ExpMust = 0
    for m in years_regex.finditer(text):
        try:
            ExpMust += int(m.group(1))
        except:
            ExpMust += 1

    EduBias = len(degree_regex.findall(text))
    MustFlags = len(must_regex.findall(text))
    LocationPenaltyFlag = 1 if location_regex.search(text) else 0

    # Densities
    GD = per_1000(G, W)
    AD = per_1000(Abl, W)
    AgD = per_1000(Age, W)
    CD = per_1000(Excl, W)
    TD = per_1000(Tone, W)
    IndustryDensity = per_1000(IT, W)

    # RAW BIAS
    RBF = min(1, (EduBias / 2.0) + (ExpMust / 5.0))

    RawBias = (
        0.30 * GD +
        0.18 * AD +
        0.15 * AgD +
        0.12 * CD +
        0.15 * TD +
        0.10 * (RBF * 100)
    )

    industry_meta = INDUSTRIES.get(industry)
    RawBias += industry_meta["IndustryBiasWeight"] * IndustryDensity
    BiasScore = clamp(RawBias, 0, 100)

    # STRICTNESS
    EduScore = min(1, EduBias / 3.0)
    ExpScore = min(1, ExpMust / 5.0)
    Mustness = min(1, MustFlags / max(1, req_count))
    LocPenalty = LocationPenaltyFlag

    EduScore *= industry_meta["EduMult"]
    ExpScore *= industry_meta["ExpMult"]
    Mustness *= industry_meta["MustMult"]
    LocPenalty *= industry_meta["LocMult"]

    RawStrict = (0.40 * EduScore) + (0.35 * ExpScore) + (0.15 * Mustness) + (0.10 * LocPenalty)
    RequirementStrictness = int(round(RawStrict * 100))

    FairnessScore = int(round((100 - BiasScore) * 0.6 + (100 - RequirementStrictness) * 0.4))

    # -------------------------
    # HIGHLIGHTS (improved snippet extraction)
    # -------------------------
    highlights = []

    def push_highlight(itype, token, sent, sev='Medium'):
        s_low = sent.lower()
        try:
            idx = s_low.index(token.lower())
            start = max(0, idx - 40)
            end = min(len(sent), idx + len(token) + 40)
            snippet = sent[start:end].strip()
        except:
            snippet = sent.strip()

        highlights.append({
            "issue_type": itype,
            "matched_token": token,
            "sentence": snippet,
            "severity": sev
        })

    # Scan sentences
    for sent in sentences:
        s = sent.lower()

        for token in MASC:
            if token in s:
                push_highlight("Masculine", token, sent, "Medium")

        for token in FEM:
            if token in s:
                push_highlight("Feminine", token, sent, "Low")

        for phrase in EXCL:
            if phrase in s:
                push_highlight("Exclusionary", phrase, sent, "High")

        ym = years_regex.search(sent)
        if ym:
            push_highlight("Experience", ym.group(0), sent, "High")

        dm = degree_regex.search(sent)
        if dm:
            push_highlight("Degree", dm.group(0), sent, "High")

        abm = ableist_regex.search(sent)
        if abm:
            push_highlight("Ableist", abm.group(0), sent, "High")

        locm = location_regex.search(sent)
        if locm:
            push_highlight("Location", locm.group(0), sent, "Medium")

        tonem = tone_regex.search(sent)
        if tonem:
            push_highlight("Tone", tonem.group(0), sent, "Medium")


    # -------------------------
    # RECOMMENDATIONS
    # -------------------------
    recommendations = []
    for h in highlights[:10]:
        token = h["matched_token"]
        itype = h["issue_type"]

        if itype == "Masculine":
            rec = {
                "for": token,
                "suggestion": f"Replace '{token}' with skill-focused wording (e.g., 'experienced' or 'skilled').",
                "rationale": "Masculine-coded wording can discourage some candidates."
            }
        elif itype == "Experience":
            rec = {
                "for": token,
                "suggestion": "Consider making years of experience 'preferred' instead of 'required', or allow 'equivalent experience'.",
                "rationale": "Rigid year requirements reduce diversity of applicants."
            }
        elif itype == "Degree":
            rec = {
                "for": token,
                "suggestion": "Use 'preferred' instead of 'required' unless the role legally needs a fixed credential.",
                "rationale": "Hard degree requirements often exclude qualified non-traditional candidates."
            }
        elif itype == "Exclusionary":
            rec = {
                "for": token,
                "suggestion": "Avoid exclusionary phrasing unless there is a legal requirement for it.",
                "rationale": "Directly exclusionary words reduce fairness and perceived openness."
            }
        elif itype == "Ableist":
            rec = {
                "for": token,
                "suggestion": "Describe essential job functions and mention reasonable accommodations.",
                "rationale": "Avoid implying certain abilities unless essential for the role."
            }
        else:
            rec = {
                "for": token,
                "suggestion": "Rewrite using clear, neutral, skill-focused phrasing.",
                "rationale": "Inclusive language broadens the qualified applicant pool."
            }

        recommendations.append(rec)

    # -------------------------
    # RESULT
    # -------------------------
    result = {
        "W": W,
        "counts": {
            "G": G, "F": F, "Excl": Excl, "Abl": Abl, "Age": Age, "Tone": Tone,
            "IT": IT, "ExpMust": ExpMust, "EduBias": EduBias,
            "ReqCount": req_count, "MustFlags": MustFlags
        },
        "scores": {
            "BiasScore": round(BiasScore, 2),
            "RequirementStrictness": RequirementStrictness,
            "FairnessScore": FairnessScore
        },
        "highlights": highlights[:10],
        "recommendations": recommendations[:10]
    }

    return result


# -------------------------
# ROUTES
# -------------------------
@app.route("/")
def index():
    return render_template("index.html", industries=list(INDUSTRIES.keys()))


@app.route("/analyze", methods=["POST"])
def analyze():
    text = request.form.get("text", "")
    industry = request.form.get("industry", "Tech")

    if len(text.strip()) < 30:
        return jsonify({"error": "Text too short. Please provide a fuller job description."}), 400

    res = analyze_text(text, industry)
    return jsonify(res)


# -------------------------
# RUN
# -------------------------
if __name__ == "__main__":
    # IMPORTANT — you may be running on 5001 due to macOS port issue
    app.run(host="0.0.0.0", port=5001, debug=True)