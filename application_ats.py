"""Smart ATS: local Streamlit version.

Scores a resume against a job description with the keyword-coverage engine in
ats/engine.py. No API key is needed. If OPENAI_API_KEY is set, you can also ask
an OpenAI model for rewrite tips based on the gaps the engine found.

Run: streamlit run application_ats.py
"""

import html
import os

import streamlit as st
from dotenv import load_dotenv

from ats import rule_based_tips, score_resume
from ats.extract import resume_text

load_dotenv()
st.set_page_config(page_title="Smart ATS", page_icon="📄", layout="wide")
with open("style.css", encoding="utf-8") as f:
    st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)


def ai_tips(result, jd: str) -> list[str] | None:
    """Ask OpenAI for tips, grounded in the gaps the engine found. None if unavailable."""
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None
    from openai import OpenAI

    missing = ", ".join(f"{s.label} ({s.importance})" for s in result.missing) or "none"
    prompt = (
        "You help a job seeker improve a resume for one job ad. "
        f"These skills from the job ad are missing from the resume: {missing}. "
        "Give at most 5 short, specific tips. Never suggest claiming a skill the person "
        "does not have: phrase each tip as 'if you have done X, say it like this'.\n\n"
        f"Job ad:\n{jd[:4000]}"
    )
    try:
        reply = OpenAI(api_key=key).chat.completions.create(
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
            messages=[{"role": "user", "content": prompt}],
            max_tokens=400, temperature=0.3,
        )
    except Exception as exc:  # network, quota or key problems: fall back to the rules
        st.warning(f"AI tips unavailable ({type(exc).__name__}); showing rule-based tips instead.")
        return None
    lines = reply.choices[0].message.content.splitlines()
    return [ln.lstrip("-*• ").strip() for ln in lines if ln.strip()]


st.title("Smart ATS")
st.caption("Keyword coverage of your resume against a job ad. Same input, same score, and every point is explained.")

left, right = st.columns(2)
with left:
    jd = st.text_area("Job description", height=260, placeholder="Paste the job ad here")
with right:
    uploaded = st.file_uploader("Resume (PDF, DOCX or TXT)", type=["pdf", "docx", "txt"])
    use_ai = st.checkbox("Also ask OpenAI for rewrite tips (sends the job ad and gap list to OpenAI)",
                         disabled=not os.getenv("OPENAI_API_KEY"),
                         help="Needs OPENAI_API_KEY in your .env file.")

if st.button("Score my resume", type="primary"):
    if not uploaded or not jd.strip():
        st.error("Add both a job description and a resume.")
        st.stop()
    try:
        text = resume_text(uploaded, uploaded.name)
    except ValueError as exc:
        st.error(str(exc))
        st.stop()

    result = score_resume(text, jd)
    if result.score is None:
        st.info("The job ad doesn't name any skill from the skills list, so there is nothing to score.")
        st.stop()

    c1, c2, c3 = st.columns(3)
    c1.metric("Keyword coverage", f"{result.score}%")
    c2.metric("Required skills found", f"{result.required_matched} / {result.required_total}")
    c3.metric("Nice-to-have found", f"{result.preferred_matched} / {result.preferred_total}")

    found, missing = st.columns(2)
    with found:
        st.subheader("Found in your resume")
        for s in result.matched:
            st.markdown(f"- **{html.escape(s.label)}** ({s.importance}) — you wrote “{html.escape(s.resume_phrase)}”")
    with missing:
        st.subheader("Missing")
        for s in result.missing:
            st.markdown(f"- **{html.escape(s.label)}** ({s.importance}) — job ad says “{html.escape(s.jd_phrase)}”")

    st.subheader("What to fix")
    tips = (ai_tips(result, jd) if use_ai else None) or rule_based_tips(result)
    for tip in tips:
        st.markdown(f"- {tip}")

    st.caption("This is keyword coverage against the skills in ats/skills.json, not how any real "
               "applicant tracking system ranks candidates. Use it to spot gaps, not as a verdict.")
