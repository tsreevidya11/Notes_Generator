import streamlit as st
import mysql.connector
from datetime import datetime
from google import genai
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.pagesizes import A4
from docx import Document
import io
import bcrypt
from xml.sax.saxutils import escape

# ------------------- PAGE CONFIG -------------------
st.set_page_config(page_title="📚 Notes Generator", layout="wide")

# ------------------- UI -------------------
st.markdown("""
<style>
.stApp {
    background: linear-gradient(to right, #eef2f3, #dfe9f3);
}

h1 {
    text-align: center;
}

/* Buttons */
.stButton>button {
    background-color: #4CAF50;
    color: white;
    border-radius: 10px;
}
            /* Input Fields Fix */
.stTextInput>div>div>input,
.stTextArea textarea {
    border-radius: 10px;
    border: 1px solid #ccc;
    padding: 10px;
    background-color: #ffffff;   /* White background */
    color: #000000;              /* BLACK text (important) */
    font-weight: 500;
}

/* When typing (focus) */
.stTextInput>div>div>input:focus,
.stTextArea textarea:focus {
    border: 2px solid #4CAF50;   /* Green highlight */
    outline: none;
    background-color: #ffffff;
    color: #000000;
}

/* Placeholder text */
::placeholder {
    color: #888 !important;
}

/* History Styling */
.stExpander {
    border-radius: 12px !important;
    border: 1px solid #ddd !important;
    margin-bottom: 10px;
    background-color: white;
    padding: 5px;
}
</style>
""", unsafe_allow_html=True)

# ------------------- SECRETS -------------------
api_key = st.secrets["general"]["GOOGLE_API_KEY"]
db_password = st.secrets["mysql"]["password"]

client = genai.Client(api_key=api_key)

# ------------------- DATABASE -------------------
conn = mysql.connector.connect(
    host="localhost",
    user="root",
    password=db_password,
    database="notes_app"
)
cursor = conn.cursor()

cursor.execute("""
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(100) UNIQUE,
    password VARCHAR(255),
    role VARCHAR(20)
)
""")

cursor.execute("""
CREATE TABLE IF NOT EXISTS notes_data (
    id INT AUTO_INCREMENT PRIMARY KEY,
    title TEXT,
    lecture_text TEXT,
    generated_notes TEXT,
    difficulty VARCHAR(50),
    created_at DATETIME,
    username VARCHAR(100)
)
""")
conn.commit()

# ------------------- PASSWORD -------------------
def hash_password(password):
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()

def check_password(password, hashed):
    try:
        return bcrypt.checkpw(password.encode(), hashed.encode())
    except:
        return password == hashed

# ------------------- ADMIN -------------------
admin_username = st.secrets["admin"]["username"]
admin_password = st.secrets["admin"]["password"]

cursor.execute("SELECT * FROM users WHERE username=%s", (admin_username,))
if cursor.fetchone() is None:
    cursor.execute(
        "INSERT INTO users (username, password, role) VALUES (%s,%s,%s)",
        (admin_username, hash_password(admin_password), "admin")
    )
    conn.commit()

# ------------------- AUTH -------------------
def login_user(username, password):
    cursor.execute("SELECT password, role FROM users WHERE username=%s", (username,))
    result = cursor.fetchone()
    if result and check_password(password, result[0]):
        return result[1]
    return None

def register_user(username, password):
    try:
        cursor.execute(
            "INSERT INTO users (username, password, role) VALUES (%s,%s,%s)",
            (username, hash_password(password), "user")
        )
        conn.commit()
        return True
    except:
        return False

# ------------------- AI -------------------
def generate_notes(text, difficulty):
    prompt = f"""
Convert this lecture into structured notes.

Include:
- Title
- Introduction
- Definitions
- Key Concepts
- Tables
- Diagrams
- Formulas
- Examples
- Exam Questions
- Summary

Difficulty: {difficulty}

{text}
"""
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt
    )
    return response.text

# ------------------- DB FUNCTIONS -------------------
def save_notes(title, text, notes, difficulty, user):
    cursor.execute("""
    INSERT INTO notes_data (title, lecture_text, generated_notes, difficulty, created_at, username)
    VALUES (%s,%s,%s,%s,%s,%s)
    """, (title, text, notes, difficulty, datetime.now(), user))
    conn.commit()

def fetch_user_notes(user):
    cursor.execute("SELECT * FROM notes_data WHERE username=%s ORDER BY id DESC", (user,))
    return cursor.fetchall()

def fetch_all_notes():
    cursor.execute("SELECT * FROM notes_data ORDER BY id DESC")
    return cursor.fetchall()

def delete_note(id):
    cursor.execute("DELETE FROM notes_data WHERE id=%s", (id,))
    conn.commit()

# ------------------- PDF -------------------
def generate_pdf(notes):
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4)

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle('Title', parent=styles['Heading1'], alignment=1)
    heading_style = ParagraphStyle('Heading', parent=styles['Heading2'])
    body_style = ParagraphStyle('Body', parent=styles['BodyText'])

    story = []
    lines = notes.split("\n")

    for i, line in enumerate(lines):
        line = line.strip()
        if not line:
            story.append(Spacer(1, 10))
            continue

        safe = escape(line)

        if i == 0:
            story.append(Paragraph(f"<b>{safe}</b>", title_style))
        elif line.endswith(":") or len(line) < 40:
            story.append(Paragraph(f"<b>{safe}</b>", heading_style))
        else:
            story.append(Paragraph(safe, body_style))

    doc.build(story)
    buffer.seek(0)
    return buffer.getvalue()

# ------------------- DOCX -------------------
def generate_docx(notes):
    buffer = io.BytesIO()
    doc = Document()

    for line in notes.split("\n"):
        doc.add_paragraph(line)

    doc.save(buffer)
    buffer.seek(0)
    return buffer.getvalue()

# ------------------- SESSION -------------------
if "login" not in st.session_state:
    st.session_state.login = False

# ------------------- LOGIN -------------------
if not st.session_state.login:
    st.title("🔐 Login")

    option = st.radio("Choose", ["Login", "Register"])
    username = st.text_input("Username")
    password = st.text_input("Password", type="password")

    if option == "Login":
        if st.button("Login"):
            role = login_user(username, password)
            if role:
                st.session_state.login = True
                st.session_state.user = username
                st.session_state.role = role
                st.rerun()
            else:
                st.error("Invalid credentials")

    else:
        if st.button("Register"):
            if register_user(username, password):
                st.success("Registered Successfully")
            else:
                st.error("User already exists")

    st.stop()

# ------------------- MAIN -------------------
st.title("📚 Notes Generator")
st.success(f"Welcome {st.session_state.user}")

if st.button("Logout"):
    st.session_state.login = False
    st.rerun()

# ------------------- TABS -------------------
if st.session_state.role == "admin":
    tab1, tab2, tab3 = st.tabs(["Generate", "History", "Admin"])
else:
    tab1, tab2 = st.tabs(["Generate", "History"])

# ------------------- GENERATE -------------------
with tab1:
    title = st.text_input("Title")
    text = st.text_area("Lecture Text")
    difficulty = st.selectbox("Difficulty", ["Simple", "Medium", "Exam"])

    if st.button("Generate Notes"):
        notes = generate_notes(text, difficulty)
        st.write(notes)

        save_notes(title, text, notes, difficulty, st.session_state.user)

        st.download_button(
            "📄 Download PDF",
            generate_pdf(notes),
            file_name="notes.pdf",
            mime="application/pdf"
        )

        st.download_button(
            "📝 Download DOCX",
            generate_docx(notes),
            file_name="notes.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )

# ------------------- HISTORY -------------------
with tab2:
    st.subheader("📜 History")

    search = st.text_input("Search")

    rows = fetch_user_notes(st.session_state.user)

    if search:
        rows = [
            row for row in rows
            if search.lower() in str(row[1]).lower()
        ]

    if not rows:
        st.info("No notes found")
    else:
        for row in rows:
            id, title, lec, notes, diff, time, user = row

            header = f"▶ {title} | {diff} | {time}"

            with st.expander(header):
                st.write(notes)

                col1, col2 = st.columns(2)

                with col1:
                    st.download_button(
                        "📄 PDF",
                        generate_pdf(notes),
                        file_name=f"{title}.pdf",
                        mime="application/pdf",
                        key=f"p{id}"
                    )

                with col2:
                    st.download_button(
                        "📝 DOCX",
                        generate_docx(notes),
                        file_name=f"{title}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"d{id}"
                    )

# ------------------- ADMIN -------------------
if st.session_state.role == "admin":
    with tab3:
        st.subheader("👑 Admin Dashboard")

        rows = fetch_all_notes()

        for row in rows:
            id, title, lec, notes, diff, time, user = row

            with st.expander(f"{title} | {user} | {diff}"):
                st.write(notes)

                if st.button("❌ Delete", key=f"del{id}"):
                    delete_note(id)
                    st.rerun()