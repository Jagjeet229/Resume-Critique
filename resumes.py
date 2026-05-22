from __future__ import annotations

import os

import streamlit as st
from dotenv import load_dotenv
import singlestoredb as s2

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI

from loaders import uploaded_files_to_documents
from resume_prompts import RESUME_SYSTEM_PROMPT
from rag_singlestore import RagConfig, chunk_documents, format_sources, get_vectorstore

load_dotenv()

st.set_page_config(page_title="Resume Critique — InsightMate", page_icon="🎯", layout="wide")


# ---------------- Helpers ----------------
def drop_table(table_name: str):
    conn = s2.connect(
        host=os.getenv("SINGLESTORE_HOST"),
        port=int(os.getenv("SINGLESTORE_PORT", "3306")),
        user=os.getenv("SINGLESTORE_USER"),
        password=os.getenv("SINGLESTORE_PASSWORD"),
        database=os.getenv("SINGLESTORE_DATABASE"),
    )
    with conn.cursor() as cur:
        cur.execute(f"DROP TABLE IF EXISTS `{table_name}`;")
    conn.commit()
    conn.close()


# ---------------- Sidebar ----------------
uploaded = st.sidebar.file_uploader(
    "Upload resume (TXT/MD/PDF)",
    type=["txt", "md", "pdf"],
    accept_multiple_files=False,
)

# fixed limits and defaults (no user input required)
chunk_size = 800
chunk_overlap = 150
top_k = 4
table_name = os.getenv("SINGLESTORE_TABLE", "resume_critique_vectors")
max_upload_mb = 10

if uploaded:
    files = [uploaded]
else:
    files = []

if files:
    oversized = [f for f in files if getattr(f, "size", 0) > max_upload_mb * 1024 * 1024]
    if oversized:
        names = ", ".join(f.name for f in oversized)
        st.sidebar.error(f"File too large: {names}. Maximum per-file size is {max_upload_mb} MB.")
        st.stop()

if "messages" not in st.session_state:
    st.session_state.messages = []


# ---------------- Main UI ----------------
st.title("Resume Critique")
st.caption("Upload candidate resumes and get focused, actionable feedback.")

if "messages" not in st.session_state:
    st.session_state.messages = []

# Render history
for m in st.session_state.messages:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])
        if m.get("sources"):
            with st.expander("Sources"):
                for title, snippet in m["sources"]:
                    st.markdown(f"**{title}**")
                    st.write(snippet)

# Auto-analyze on upload: clear old embeddings, upsert new chunks, then critique
if uploaded:
    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key:
        st.error("OpenAI API key not found in environment. Deploy must set OPENAI_API_KEY.")
        st.stop()

    cfg = RagConfig(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        top_k=top_k,
        table_name=table_name,
    )

    with st.spinner("Reading uploaded resumes…"):
        docs = uploaded_files_to_documents(files)

    if not docs:
        st.warning("No readable text found in uploaded files.")
        st.stop()

    with st.spinner("Chunking documents…"):
        chunks = chunk_documents(docs, cfg)

    # Clear existing embeddings table to avoid old vectors
    with st.spinner(f"Clearing existing embeddings table `{table_name}`..."):
        drop_table(table_name)

    # Connect and upsert new chunks
    with st.spinner("Connecting to SingleStore and upserting new embeddings…"):
        vs = get_vectorstore(table_name=table_name)

    st.info(f"Upserting {len(chunks)} chunks (large PDFs can take time)…")
    progress = st.progress(0)
    batch_size = 50
    for i in range(0, len(chunks), batch_size):
        vs.add_documents(chunks[i : i + batch_size])
        progress.progress(min((i + batch_size) / len(chunks), 1.0))

    # Save docs and context for follow-ups
    context = "\n\n---\n\n".join(d.page_content for d in chunks)
    st.session_state["resume_context"] = context
    st.session_state["resume_docs"] = docs

    # Default question to trigger full structured critique
    default_question = (
        "Please provide a full resume critique following the required structure: overall recommendation, strengths, weaknesses, concrete recommendations, line-by-line improvements, suggested rewrites for key sections, and one follow-up question."
    )

    # Default to a widely available model; can be overridden with RESUME_MODEL env var
    llm = ChatOpenAI(
        api_key=api_key,
        model=os.getenv("RESUME_MODEL", "gpt-4o-mini"),
        temperature=float(os.getenv("RESUME_TEMPERATURE", "0.2")),
        max_tokens=int(os.getenv("RESUME_MAX_TOKENS", "8000")),
        streaming=True
    )

    prompt = ChatPromptTemplate.from_messages(
        [
            ("system", RESUME_SYSTEM_PROMPT),
            ("human", "Context:\n{context}\n\nQuestion:\n{question}"),
        ]
    )

    with st.chat_message("assistant"):
        placeholder = st.empty()
        answer = ""

        messages = prompt.format_messages(context=context, question=default_question)

        for chunk in llm.stream(messages):
            token = getattr(chunk, "content", "") or ""
            answer += token
            placeholder.markdown(answer)

    st.session_state.messages.append({"role": "assistant", "content": answer, "sources": format_sources(docs)})


# No chat input: the app runs a single automated critique on upload and shows results.
