## Resume Critique App

This folder contains the `resumes.py` Streamlit app for resume-specific feedback using LangChain and SingleStore.

### What it does
- Upload a candidate resume in PDF, TXT, or Markdown format
- Automatically chunk and index the resume text into SingleStore
- Generate structured resume feedback, including:
  - overall recommendation
  - strengths and weaknesses
  - concrete improvement suggestions
  - line-by-line feedback
  - suggested rewrites for key sections
  - one follow-up question

### Files in this folder
- `resumes.py` — Streamlit entry point for the resume critique workflow
- `loaders.py` — document loading utilities for PDF and text files
- `resume_prompts.py` — prompt template for resume critique responses
- `rag_singlestore.py` — chunking, embeddings, and SingleStore vector store helpers
- `requirements.txt` — Python dependencies for this app
- `.env` — environment configuration for OpenAI and SingleStore

### Usage
1. Install requirements:
```bash
pip install -r requirements.txt
```
2. Configure `.env` with your OpenAI and SingleStore credentials.
3. Run the app:
```bash
streamlit run resumes.py
```

### Notes
- This README is specific to the resume critique application.
- The general document QA app is maintained separately in `project2/`.
