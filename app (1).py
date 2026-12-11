import os, json, sqlite3, threading
from flask import Flask, request, jsonify, render_template
from werkzeug.security import generate_password_hash, check_password_hash

try:
    from google import genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

app = Flask(__name__)
DB_NAME = os.getenv("DATABASE_FILE", "skill_tree.db")

def init_db():
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, usn TEXT, email TEXT UNIQUE,
        password_hash TEXT, interests TEXT DEFAULT '', career_goal TEXT DEFAULT 'Full Stack Developer',
        existing_skills TEXT DEFAULT '', xp INTEGER DEFAULT 0)""")
    c.execute("""CREATE TABLE IF NOT EXISTS roadmaps (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, skill_name TEXT, level TEXT,
        status TEXT DEFAULT 'Pending', weekly_goal TEXT, resource_title TEXT,
        resource_url TEXT, mini_project TEXT)""")
    conn.commit()
    conn.close()

init_db()

KB = {
    "Full Stack Developer": [
        {"skill": "HTML5, CSS3 & Responsive UI", "level": "Beginner", "goal": "Week 1-2: Build 3 responsive pages", "res": "MDN Web Docs", "url": "https://developer.mozilla.org", "proj": "Personal Portfolio Website"},
        {"skill": "JavaScript (ES6+ & Fetch API)", "level": "Beginner", "goal": "Week 3-4: Master DOM & Async JS", "res": "JavaScript.info", "url": "https://javascript.info", "proj": "Interactive Habit Tracker"},
        {"skill": "React.js Frontend Architecture", "level": "Intermediate", "goal": "Week 5-7: Build component SPAs", "res": "React Official Docs", "url": "https://react.dev", "proj": "E-Commerce Product Dashboard"},
        {"skill": "Python Flask REST APIs", "level": "Intermediate", "goal": "Week 8-10: Build backend routes & auth", "res": "Flask Documentation", "url": "https://flask.palletsprojects.com", "proj": "Student Notes & Attendance API"},
        {"skill": "SQL & Database Design", "level": "Intermediate", "goal": "Week 11-12: Schema design & CRUD", "res": "SQLBolt Lessons", "url": "https://sqlbolt.com", "proj": "Library Management Database"},
        {"skill": "Docker & Cloud Deployment", "level": "Advanced", "goal": "Week 13-14: Containerize & deploy app", "res": "Docker Docs", "url": "https://docs.docker.com", "proj": "Cloud-Hosted SaaS Web App"}
    ],
    "AI / Machine Learning Engineer": [
        {"skill": "Python Data Stack (NumPy, Pandas)", "level": "Beginner", "goal": "Week 1-2: Data cleaning & EDA", "res": "Kaggle Learn Python", "url": "https://www.kaggle.com/learn", "proj": "College Placement Analyzer"},
        {"skill": "Linear Algebra & Statistics", "level": "Beginner", "goal": "Week 3-4: Probability & distributions", "res": "Khan Academy Math", "url": "https://www.khanacademy.org", "proj": "Statistical Hypothesis Notebook"},
        {"skill": "Machine Learning (Scikit-Learn)", "level": "Intermediate", "goal": "Week 5-7: Classification & regression", "res": "Scikit-Learn Guide", "url": "https://scikit-learn.org", "proj": "Crop Disease Prediction Model"},
        {"skill": "Deep Learning & CNNs", "level": "Intermediate", "goal": "Week 8-10: Neural nets with PyTorch", "res": "PyTorch Tutorials", "url": "https://pytorch.org/tutorials", "proj": "Handwritten Digit & Text OCR"},
        {"skill": "Generative AI & Gemini API", "level": "Advanced", "goal": "Week 11-13: Prompting & RAG systems", "res": "Google AI Docs", "url": "https://ai.google.dev", "proj": "AI PDF Study Assistant"},
        {"skill": "MLOps & Model Serving", "level": "Advanced", "goal": "Week 14: Deploy ML models via API", "res": "Made With ML", "url": "https://madewithml.com", "proj": "Live Sentiment Analysis App"}
    ],
    "Data Scientist": [
        {"skill": "Advanced SQL & Warehousing", "level": "Beginner", "goal": "Week 1-2: Joins, CTEs & window functions", "res": "Mode SQL Tutorial", "url": "https://mode.com/sql-tutorial", "proj": "Retail Sales Cohort Analysis"},
        {"skill": "Data Visualization (Matplotlib/Seaborn)", "level": "Beginner", "goal": "Week 3-4: Interactive visual storytelling", "res": "Python Graph Gallery", "url": "https://python-graph-gallery.com", "proj": "Healthcare Trend Dashboard"},
        {"skill": "Predictive Modeling & XGBoost", "level": "Intermediate", "goal": "Week 5-8: Feature engineering & tuning", "res": "Kaggle Feature Eng.", "url": "https://www.kaggle.com/learn", "proj": "Customer Churn Predictor"},
        {"skill": "A/B Testing & Experimentation", "level": "Advanced", "goal": "Week 9-11: Hypothesis testing at scale", "res": "Kaggle Datasets", "url": "https://www.kaggle.com/datasets", "proj": "Conversion Rate Simulator"}
    ],
    "Cybersecurity Analyst": [
        {"skill": "Networking & TCP/IP", "level": "Beginner", "goal": "Week 1-2: Packet inspection & OSI model", "res": "Cisco NetAcad", "url": "https://www.netacad.com", "proj": "Wireshark Traffic Inspector"},
        {"skill": "Linux & Bash Scripting", "level": "Beginner", "goal": "Week 3-4: Permissions & log automation", "res": "Linux Journey", "url": "https://linuxjourney.com", "proj": "Automated Log Auditor Script"},
        {"skill": "OWASP Top 10 Web Security", "level": "Intermediate", "goal": "Week 5-8: SQLi, XSS & CSRF defense", "res": "PortSwigger Academy", "url": "https://portswigger.net/web-security", "proj": "Web Form Vulnerability Scanner"},
        {"skill": "Cryptography & Ethical Hacking", "level": "Advanced", "goal": "Week 9-12: Encryption & pentesting", "res": "TryHackMe", "url": "https://tryhackme.com", "proj": "Encrypted File Vault"}
    ]
}

def generate_roadmap(skills_str, interests, goal, api_key=""):
    api_key = (api_key or os.getenv("GEMINI_API_KEY", "")).strip()
    existing = [s.strip().lower() for s in skills_str.split(",") if s.strip()]
    if api_key and HAS_GENAI:
        try:
            client = genai.Client(api_key=api_key.strip())
            prompt = f"User skills: {skills_str}. Interests: {interests}. Goal: {goal}. Return ONLY JSON array of 6 objects with keys: skill, level (Beginner/Intermediate/Advanced), goal, res, url, proj, known (bool)."
            resp = client.models.generate_content(model="gemini-2.5-flash", contents=prompt)
            txt = resp.text.strip().replace("```json", "").replace("```", "").strip()
            items = json.loads(txt)
            return [{"skill_name": x["skill"], "level": x["level"], "status": "Completed" if x.get("known") else "Pending",
                     "weekly_goal": x["goal"], "resource_title": x["res"], "resource_url": x.get("url", "https://coursera.org"),
                     "mini_project": x["proj"]} for x in items], "Generated via Gemini AI"
        except Exception:
            pass
    plan = KB.get(goal, KB["Full Stack Developer"])
    return [{"skill_name": x["skill"], "level": x["level"],
             "status": "Completed" if any(e in x["skill"].lower() or x["skill"].lower() in e for e in existing) else "Pending",
             "weekly_goal": x["goal"], "resource_title": x["res"], "resource_url": x["url"], "mini_project": x["proj"]} for x in plan], "Generated via AI Knowledge Graph"


@app.route("/health")
def health():
    return jsonify({"status": "ok"})

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/register", methods=["POST"])
def api_register():
    d = request.json
    try:
        conn = sqlite3.connect(DB_NAME)
        c = conn.cursor()
        c.execute("INSERT INTO users (name, usn, email, password_hash) VALUES (?,?,?,?)",
                  (d["name"], d.get("usn", ""), d["email"].lower(), generate_password_hash(d["password"])))
        uid = c.lastrowid
        conn.commit()
        conn.close()
        return jsonify({"status": "ok", "user_id": uid})
    except sqlite3.IntegrityError:
        return jsonify({"status": "error", "message": "Email already registered."}), 400

@app.route("/api/login", methods=["POST"])
def api_login():
    d = request.json
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    u = conn.execute("SELECT * FROM users WHERE email=?", (d["email"].lower(),)).fetchone()
    conn.close()
    if u and check_password_hash(u["password_hash"], d["password"]):
        return jsonify({"status": "ok", "user_id": u["id"]})
    return jsonify({"status": "error", "message": "Invalid credentials."}), 401

@app.route("/api/user/<int:uid>")
def api_user(uid):
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    u = conn.execute("SELECT id,name,usn,email,interests,career_goal,existing_skills,xp FROM users WHERE id=?", (uid,)).fetchone()
    if not u:
        conn.close()
        return jsonify({"status": "error"}), 404
    rm = conn.execute("SELECT * FROM roadmaps WHERE user_id=? ORDER BY id", (uid,)).fetchall()
    conn.close()
    return jsonify({"user": dict(u), "roadmap": [dict(r) for r in rm]})

@app.route("/api/analyze", methods=["POST"])
def api_analyze():
    d = request.json
    uid = d["user_id"]
    items, src = generate_roadmap(d.get("existing_skills", ""), d.get("interests", ""), d.get("career_goal", ""), d.get("api_key", ""))
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("DELETE FROM roadmaps WHERE user_id=?", (uid,))
    done = 0
    for x in items:
        if x["status"] == "Completed":
            done += 1
        c.execute("INSERT INTO roadmaps (user_id,skill_name,level,status,weekly_goal,resource_title,resource_url,mini_project) VALUES (?,?,?,?,?,?,?,?)",
                  (uid, x["skill_name"], x["level"], x["status"], x["weekly_goal"], x["resource_title"], x["resource_url"], x["mini_project"]))
    c.execute("UPDATE users SET interests=?, career_goal=?, existing_skills=?, xp=? WHERE id=?",
              (d.get("interests", ""), d.get("career_goal", ""), d.get("existing_skills", ""), done * 150, uid))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "source": src})

@app.route("/api/status/<int:rid>", methods=["POST"])
def api_status(rid):
    d = request.json
    conn = sqlite3.connect(DB_NAME)
    c = conn.cursor()
    c.execute("UPDATE roadmaps SET status=? WHERE id=?", (d["status"], rid))
    rows = c.execute("SELECT status FROM roadmaps WHERE user_id=?", (d["user_id"],)).fetchall()
    xp = sum(150 if r[0] == "Completed" else (50 if r[0] == "In Progress" else 0) for r in rows)
    c.execute("UPDATE users SET xp=? WHERE id=?", (xp, d["user_id"]))
    conn.commit()
    conn.close()
    return jsonify({"status": "ok", "xp": xp})



if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=False)
