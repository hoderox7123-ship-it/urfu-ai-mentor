import csv, io
import os

import time

import sqlite3

from datetime import datetime

import streamlit as st

from dotenv import load_dotenv

from langchain_huggingface import HuggingFaceEmbeddings

from langchain_community.vectorstores import FAISS

from openai import OpenAI

load_dotenv(override=True)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

DB_PATH = os.path.join(BASE_DIR, "feedback.db")

INDEX_DIR = os.path.join(BASE_DIR, "faiss_index")

st.set_page_config(
page_title="ИИ-ментор по проектной деятельности УрФУ",

    page_icon="🎓",

    layout="wide",

    initial_sidebar_state="expanded"

)

st.markdown("""
<style>
    .block-container { padding-top: 2rem; padding-bottom: 2rem; max-width: 960px; }
    .hero-card {
        background: linear-gradient(135deg, #1e3a8a 0%, #2563eb 100%);
        padding: 1.6rem 2rem;
        border-radius: 14px;
        color: white;
        margin-bottom: 1.5rem;
        box-shadow: 0 4px 14px rgba(37, 99, 235, 0.18);
    }
    .hero-card h1 { color: white; font-size: 1.75rem; margin: 0 0 0.4rem 0; font-weight: 700; }
    .hero-card p { color: #e0e7ff; font-size: 1rem; margin: 0; }
    .stButton > button { border-radius: 10px; border: 1px solid #e2e8f0; transition: all 0.2s ease; }
    .stButton > button:hover { border-color: #2563eb; color: #2563eb; }
</style>
""", unsafe_allow_html=True)


st.markdown('''<style>
div[data-testid="stButton"] button,
div[data-testid="stButton"] button * {
    white-space: normal !important;
    overflow: visible !important;
    text-overflow: clip !important;
    word-wrap: break-word !important;
    height: auto !important;
}
div[data-testid="stButton"] button {
    min-height: 3.8rem !important;
    line-height: 1.35 !important;
    padding: 0.6rem 0.85rem !important;
}
</style>''', unsafe_allow_html=True)

def restore_db_from_github(conn):
    token = os.getenv('GITHUB_TOKEN', '')
    repo = os.getenv('GITHUB_REPO', '')
    try:
        if not token and 'GITHUB_TOKEN' in st.secrets: token = st.secrets['GITHUB_TOKEN']
        if not repo and 'GITHUB_REPO' in st.secrets: repo = st.secrets['GITHUB_REPO']
    except Exception: pass
    if not token or not repo: return
    proto = chr(104)+chr(116)+chr(116)+chr(112)+chr(115)+'://'
    host = 'api.'+'github'+'.com'
    url = f'{proto}{host}/repos/{repo}/contents/analytics/feedback_log.csv'
    headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json', 'User-Agent': 'urfu-ai-mentor'}
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            text = base64.b64decode(data['content']).decode('utf-8-sig')
            reader = csv.DictReader(io.StringIO(text))
            for row in reader:
                if row.get('created_at') and row.get('rating'):
                    conn.execute('INSERT INTO feedback (created_at, question, answer, rating) VALUES (?,?,?,?)',
                                 (row['created_at'], row.get('question',''), row.get('answer_short',''), row['rating']))
            conn.commit()
    except Exception: pass

def init_db():

    conn = sqlite3.connect(DB_PATH)

    conn.execute("CREATE TABLE IF NOT EXISTS feedback (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, question TEXT, answer TEXT, rating TEXT)")

    conn.commit()

    
    cur = conn.execute('SELECT COUNT(*) FROM feedback')
    if cur.fetchone()[0] == 0:
        restore_db_from_github(conn)
    conn.close()


import base64, json, urllib.request

def push_feedback_to_github(ts, question, answer, rating):
    token = os.getenv('GITHUB_TOKEN', '')
    repo = os.getenv('GITHUB_REPO', '')
    try:
        if not token and 'GITHUB_TOKEN' in st.secrets:
            token = st.secrets['GITHUB_TOKEN']
        if not repo and 'GITHUB_REPO' in st.secrets:
            repo = st.secrets['GITHUB_REPO']
    except Exception:
        pass
    if not token or not repo:
        st.session_state['gh_sync_err'] = 'Не заданы GITHUB_TOKEN или GITHUB_REPO в Secrets'
        return
    path = 'analytics/feedback_log.csv'
    url = f'https://api.github.com/repos/{repo}/contents/{path}'
    headers = {'Authorization': f'Bearer {token}', 'Accept': 'application/vnd.github+json', 'User-Agent': 'urfu-ai-mentor'}
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = json.loads(resp.read().decode('utf-8'))
            sha = data['sha']
            old_text = base64.b64decode(data['content']).decode('utf-8-sig')
    except Exception:
        sha = None
        old_text = 'created_at,question,answer_short,rating' + chr(10)
    q_clean = question.replace(',', ' ').replace(';', ' ').replace(chr(10), ' ').strip()
    a_clean = answer[:120].replace(',', ' ').replace(';', ' ').replace(chr(10), ' ').strip()
    new_line = f'{ts},{q_clean},{a_clean},{rating}' + chr(10)
    encoded = base64.b64encode((old_text + new_line).encode('utf-8')).decode('utf-8')
    payload = {'message': f'analytics: add {rating} feedback', 'content': encoded}
    if sha:
        payload['sha'] = sha
    put_req = urllib.request.Request(url, data=json.dumps(payload).encode('utf-8'), headers=headers, method='PUT')
    try:
        urllib.request.urlopen(put_req, timeout=8)
        st.session_state['gh_sync_err'] = ''
    except Exception as e:
        st.session_state['gh_sync_err'] = f'Ошибка GitHub API: {e}'

def save_feedback(question, answer, rating):

    conn = sqlite3.connect(DB_PATH)

    conn.execute("INSERT INTO feedback (created_at, question, answer, rating) VALUES (?, ?, ?, ?)", (datetime.now().strftime("%Y-%m-%d %H:%M"), question, answer, rating))

    conn.commit()

    conn.close()

    push_feedback_to_github(datetime.now().strftime('%Y-%m-%d %H:%M'), question, answer, rating)

def get_feedback_stats():

    conn = sqlite3.connect(DB_PATH)

    c = conn.cursor()

    c.execute("SELECT COUNT(*) FROM feedback WHERE rating = 'positive'")

    pos = next(iter(c.fetchone()))

    c.execute("SELECT COUNT(*) FROM feedback WHERE rating = 'negative'")

    neg = next(iter(c.fetchone()))

    conn.close()

    return pos, neg

init_db()

def get_secret(key, default=""):

    if key in os.environ and os.environ[key]:

        return os.environ[key]

    try:

        return st.secrets.get(key, default)

    except Exception:

        return default

@st.cache_resource

def load_rag():

    emb = HuggingFaceEmbeddings(model_name="intfloat/multilingual-e5-base")

    db = FAISS.load_local(INDEX_DIR, emb, allow_dangerous_deserialization=True)

    client = OpenAI(api_key=get_secret("OPENAI_API_KEY"), base_url="https://" + "api.vsegpt.ru" + "/v1")

    return db, client

try:

    vector_db, client = load_rag()

except Exception as e:

    st.error(f"Не удалось загрузить базу знаний: {e}")

    st.stop()

if "messages" not in st.session_state:

    st.session_state.messages = []

if "voted_ids" not in st.session_state:

    st.session_state.voted_ids = set()

with st.sidebar:

    st.markdown("### 🎓 Навигация и статистика")

    if st.button("✨ Новый диалог", use_container_width=True):

        st.session_state.messages = []

        st.session_state.voted_ids = set()

        st.rerun()

    if st.session_state.messages:

        md_export = "# Консультация ИИ-ментора УрФУ\n\n"

        for m in st.session_state.messages:

            role_title = "**Студент:**" if m["role"] == "user" else "**ИИ-ментор:**"

            md_export += f"{role_title}\n{m['content']}\n\n---\n\n"

        st.download_button("📥 Скачать диалог (.md)", data=md_export, file_name="mentor_consultation.md", mime="text/markdown", use_container_width=True)

    st.divider()

    st.markdown("#### 📊 Оценка ответов")

    pos, neg = get_feedback_stats()

    total = pos + neg

    c1, c2 = st.columns(2)

    c1.metric("👍 Полезно", pos)

    c2.metric("👎 Неточно", neg)

    if total > 0:

        st.progress(pos / total, text=f"Удовлетворенность: {int(pos / total * 100)}% (оценок: {total})")

    else:

        st.progress(0.0, text="Оценок пока нет (0)")

    st.divider()

    with st.expander("📚 База знаний ментора"):

        catalog = {

            "📐 ГОСТы и стандарты": ["ГОСТ 34.602-2020 (ТЗ на создание АС)", "ГОСТ 19.201-78 (ЕСПД. Техническое задание)", "ГОСТ 19.201-78 (Полный текст стандарта)", "ГОСТ 19.402-78 (ЕСПД. Описание программы)", "ГОСТ 19.402-78 (Полный текст стандарта)", "ГОСТ Р ИСО/МЭК 12207 (Жизненный цикл ПО)"],

            "📋 Управление проектами": ["Руководство по Scrum (Scrum Guide)", "Гибкая разработка Agile (ценности и принципы)", "Практики и церемонии Agile-команд", "Методология Kanban и метрики потока", "Оценка задач: Planning Poker и Story Points"],

            "⚙️ Инженерные практики": ["Модель ветвления Git-flow", "Соглашение о коммитах (Conventional Commits)", "Регламент проведения Code Review", "Пайплайны непрерывной интеграции (CI/CD)", "Контейнеризация Docker и Docker Compose", "Принципы проектирования REST API"],

            "🎓 Практикум УрФУ": ["Регламент проектного обучения УрФУ", "Рабочая программа «Проектная деятельность»", "Методическое пособие по проектной работе", "Роли в команде ИРИТ-РТФ и артефакты сдачи"]

        }

        st.caption("Проверенных источников: 21")

        for section, items in catalog.items():

            st.markdown(f"**{section}**")

            for item in items:

                st.write(f"• {item}")

st.markdown("""
<div class="hero-card">
    <h1>🎓 ИИ-ментор по проектной деятельности</h1>
</div>
""", unsafe_allow_html=True)

if not st.session_state.messages:

    st.markdown("##### С чего начать? Выберите популярный вопрос или напишите свой:")

    cols = st.columns(3)

    suggestions = ["Как правильно составить техническое задание?", "Как распределить роли в проектной команде?", "Как организовать работу с задачами и ветками в Git?"]

    for i, text in enumerate(suggestions):

        if cols[i].button(text, use_container_width=True):

            st.session_state.quick_prompt = text

            st.rerun()

for idx, msg in enumerate(st.session_state.messages):

    with st.chat_message(msg["role"]):

        st.markdown(msg["content"])

        if msg["role"] == "assistant" and "sources" in msg:

            with st.expander("📎 Источники из базы знаний"):

                for s in msg["sources"]:

                    st.write(f"- `{s}`")

            if idx not in st.session_state.voted_ids:

                b1, b2, _ = st.columns((1, 1, 8))

                if b1.button("👍", key=f"up_{idx}"):

                    save_feedback(msg["question"], msg["content"], "positive")

                    st.session_state.voted_ids.add(idx)

                    st.toast("Спасибо за оценку!")

                    st.rerun()

                if b2.button("👎", key=f"dn_{idx}"):

                    save_feedback(msg["question"], msg["content"], "negative")

                    st.session_state.voted_ids.add(idx)

                    st.toast("Отзыв учтен для улучшения базы.")

                    st.rerun()

            else:

                st.caption("✓ Оценка учтена в общей статистике")

user_input = st.chat_input("Задайте вопрос по организации и ведению проекта...")

prompt = st.session_state.pop("quick_prompt", None) or user_input

if prompt:

    if len(prompt.strip()) > 1500:

        st.warning("Вопрос слишком длинный (максимум 1500 символов).")

        st.stop()

    st.session_state.messages.append({"role": "user", "content": prompt})

    with st.chat_message("user"):

        st.markdown(prompt)

    with st.chat_message("assistant"):

        with st.spinner("Ищу ответ в базе знаний..."):

            docs = vector_db.similarity_search("query: " + prompt, k=6)

            context = "\n\n---\n\n".join([d.page_content for d in docs])

            sources = sorted(list(set([os.path.basename(d.metadata.get("source", "")) for d in docs])))

            sys_msg = (

                "Ты — ИИ-ментор по проектной деятельности для студентов УрФУ. "

                "Отвечай на вопрос ИСКЛЮЧИТЕЛЬНО на основе приведенного контекста из проверенной базы знаний. "

                "Если в контексте нет ответа на вопрос, вежливо напиши: 'В моей базе знаний нет информации по этому вопросу.' "

                "Не выдумывай факты от себя. Структурируй ответ понятно и по делу.\n\n"

                f"КОНТЕКСТ:\n{context}"

            )

            msgs = [{"role": "system", "content": sys_msg}]

            for m in st.session_state.messages[-5:-1]:

                msgs.append({"role": m["role"], "content": m["content"]})

            msgs.append({"role": "user", "content": prompt})

            ans = None

            last_error = None

            for attempt in range(3):

                try:

                    resp = client.chat.completions.create(model=get_secret("MODEL_NAME", "openai/gpt-4o-mini"), messages=msgs, temperature=0.1, timeout=30)

                    first_choice = next(iter(resp.choices))

                    ans = first_choice.message.content

                    break

                except Exception as e:

                    last_error = e

                    time.sleep(1.5)

            if ans is None:

                st.error(f"Сервис временно перегружен. Попробуйте повторить запрос. ({last_error})")

                st.stop()

            st.markdown(ans)

            st.session_state.messages.append({"role": "assistant", "content": ans, "question": prompt, "sources": sources})

            st.rerun()

if st.session_state.get('gh_sync_err'):
    st.error(st.session_state['gh_sync_err'])
