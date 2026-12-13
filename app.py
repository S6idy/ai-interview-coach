import os
import sqlite3
import datetime
import io
import streamlit as st
from dotenv import load_dotenv
from google import genai
from google.genai import types
from gtts import gTTS
from pypdf import PdfReader

# 1. .env फाइल से सुरक्षित API Key लोड करें
load_dotenv()
API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    st.error("⚠️ GEMINI_API_KEY नहीं मिली! कृपया अपने फोल्डर में .env फाइल बनाकर उसमें अपनी Key डालें।")
    st.stop()

client = genai.Client(api_key=API_KEY)

# 2. लोकल डेटाबेस (SQLite) सेटअप - प्रोग्रेस सेव करने के लिए
conn = sqlite3.connect("interview_history.db", check_same_thread=False)
c = conn.cursor()
c.execute('''
    CREATE TABLE IF NOT EXISTS history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        role TEXT,
        strictness TEXT,
        report TEXT
    )
''')
conn.commit()

st.set_page_config(page_title="AI Interview Pro V3", page_icon="🎙️", layout="wide")
st.title("🎙️ AI Mock Interview & Communication Coach (V3)")

if "messages" not in st.session_state:
    st.session_state.messages = []
if "started" not in st.session_state:
    st.session_state.started = False
if "resume_text" not in st.session_state:
    st.session_state.resume_text = ""

# --- SIDEBAR ---
with st.sidebar:
    st.header("1. Interview Settings")
    target_role = st.selectbox(
        "Target Exam / Job:",
        ["UPSC / Civil Services", "Software Engineer (IT)", "Bank PO / SSC", "MBA Admission", "Sales & Marketing", "Custom Role"]
    )
    if target_role == "Custom Role":
        target_role = st.text_input("अपना एग्जाम या जॉब रोल लिखें:", "Data Analyst")
        
    language = st.selectbox("Language:", ["English", "Hinglish (Hindi + English)"])
    strictness = st.select_slider("Interviewer Mood:", options=["Friendly", "Balanced", "Strict Panel"])
    
    st.header("2. Upload Resume / DAF")
    uploaded_pdf = st.file_uploader("Upload PDF Resume", type=["pdf"])
    if uploaded_pdf is not None:
        reader = PdfReader(uploaded_pdf)
        text = "".join([page.extract_text() or "" for page in reader.pages])
        st.session_state.resume_text = text[:3000]
        st.success("✅ Resume Loaded!")

    st.divider()
    if st.button("🔄 Reset / New Interview"):
        st.session_state.messages = []
        st.session_state.started = False
        st.rerun()

system_instruction = f"""
You are an expert interviewer taking a mock interview for: {target_role}.
Interviewer Mood: {strictness}.
Language: {language}.
Candidate's Resume/Background: {st.session_state.resume_text if st.session_state.resume_text else "Not provided"}

Rules:
1. Ask ONLY ONE concise, realistic interview question at a time.
2. If Resume is provided, ask specific questions about their projects, degree, or background.
3. React briefly to the candidate's answer (probe deeper if they hesitate or give vague answers).
4. Keep responses under 3 sentences so it feels like a real spoken interview. No markdown or bullet points.
"""

def speak_text(text):
    lang_code = "hi" if "Hinglish" in language else "en"
    tts = gTTS(text=text, lang=lang_code, slow=False)
    fp = io.BytesIO()
    tts.write_to_fp(fp)
    st.audio(fp.getvalue(), format="audio/mp3", autoplay=True)

# --- 3 TABS ---
tab1, tab2, tab3 = st.tabs(["🎤 Live Mock Interview", "⚡ 60-Sec Communication Gym", "📈 My Progress & History"])

with tab1:
    if not st.session_state.started:
        st.info("👈 बाईं तरफ अपना Role चुनें (और चाहें तो Resume अपलोड करें), फिर नीचे बटन दबाएं।")
        if st.button("▶️ Start Mock Interview", type="primary"):
            st.session_state.started = True
            res = client.models.generate_content(
                model="gemini-2.5-flash",
                contents="Start the interview now. Greet briefly and ask your first question.",
                config=types.GenerateContentConfig(system_instruction=system_instruction)
            )
            st.session_state.messages.append({"role": "assistant", "content": res.text})
            st.rerun()

    for i, msg in enumerate(st.session_state.messages):
        with st.chat_message(msg["role"]):
            st.write(msg["content"])
            if msg["role"] == "assistant" and i == len(st.session_state.messages) - 1:
                speak_text(msg["content"])

    if st.session_state.started:
        st.markdown("### 🎙️ अपना जवाब बोलें या लिखें:")
        col1, col2 = st.columns([1, 1])
        
        with col1:
            audio_value = st.audio_input("माइक दबाकर जवाब रिकॉर्ड करें:")
        with col2:
            text_value = st.chat_input("या यहाँ टाइप करें...")

        if audio_value is not None:
            audio_bytes = audio_value.read()
            if "last_audio" not in st.session_state or st.session_state.last_audio != audio_bytes:
                st.session_state.last_audio = audio_bytes
                with st.spinner("AI आपकी आवाज़ और कॉन्फिडेंस सुन रहा है..."):
                    chat_history = "\n".join([f"{m['role']}: {m['content']}" for m in st.session_state.messages])
                    response = client.models.generate_content(
                        model="gemini-2.5-flash",
                        contents=[
                            f"Conversation so far:\n{chat_history}\n\nListen to the candidate's audio answer. First, write '[Transcript of what candidate said]' in 1 line, then respond as the interviewer with the next question.",
                            types.Part.from_bytes(data=audio_bytes, mime_type="audio/wav")
                        ],
                        config=types.GenerateContentConfig(system_instruction=system_instruction)
                    )
                    st.session_state.messages.append({"role": "user", "content": "🎤 *(Voice Answer Submitted)*"})
                    st.session_state.messages.append({"role": "assistant", "content": response.text})
                    st.rerun()

        if text_value:
            st.session_state.messages.append({"role": "user", "content": text_value})
            chat_history = "\n".join([f"{m['role']}: {m['content']}" for m in st.session_state.messages])
            response = client.models.generate_content(
                model="gemini-2.5-flash",
                contents=f"Conversation so far:\n{chat_history}\n\nRespond as the interviewer and ask the next question.",
                config=types.GenerateContentConfig(system_instruction=system_instruction)
            )
            st.session_state.messages.append({"role": "assistant", "content": response.text})
            st.rerun()

        if len(st.session_state.messages) >= 4:
            st.divider()
            if st.button("📊 Finish Interview & Save Scorecard", type="primary"):
                with st.spinner("आपका स्कोरकार्ड तैयार और सेव हो रहा है..."):
                    transcript = "\n".join([f"{m['role']}: {m['content']}" for m in st.session_state.messages])
                    eval_prompt = f"""
                    Evaluate this mock interview for {target_role}. Give a detailed report:
                    1. **Overall Score:** X/10
                    2. **Communication & Fluency:** X/10
                    3. **Content & Knowledge:** X/10
                    4. **Key Mistakes & Filler Words:** List specific weaknesses.
                    5. **Ideal Sample Answer:** Rewrite their weakest answer professionally.
                    
                    Transcript:
                    {transcript}
                    """
                    report = client.models.generate_content(model="gemini-2.5-flash", contents=eval_prompt)
                    
                    # डेटाबेस में सेव करें
                    now = datetime.datetime.now().strftime("%d-%b-%Y %I:%M %p")
                    c.execute("INSERT INTO history (date, role, strictness, report) VALUES (?, ?, ?, ?)",
                              (now, target_role, strictness, report.text))
                    conn.commit()
                    
                    st.success("🎉 Interview Completed & Saved to History!")
                    st.markdown(report.text)

with tab2:
    st.subheader("⚡ 60-Second Extempore Speaking Test")
    topic = st.selectbox("टॉपिक चुनें:", [
        "Is Artificial Intelligence a threat or opportunity for youth?",
        "Social Media: Boon or Bane for Students?",
        "Why should we hire you over other candidates?",
        "Work from Home vs Work from Office"
    ])
    gym_audio = st.audio_input("Record your 1-minute speech:")
    if gym_audio is not None:
        if st.button("🔍 Analyze My Speaking"):
            with st.spinner("Analyzing fluency, WPM, and filler words..."):
                g_bytes = gym_audio.read()
                gym_res = client.models.generate_content(
                    model="gemini-2.5-flash",
                    contents=[
                        f"Analyze this spoken response on the topic '{topic}'. Give: 1) Exact Transcript, 2) Estimated Words Per Minute (WPM), 3) Count of filler words (um, uh, like, etc.), 4) Confidence & Clarity rating out of 10, 5) 3 tips to improve.",
                        types.Part.from_bytes(data=g_bytes, mime_type="audio/wav")
                    ]
                )
                st.markdown(gym_res.text)

with tab3:
    st.subheader("📈 Past Interviews & Saved Scorecards")
    c.execute("SELECT id, date, role, strictness, report FROM history ORDER BY id DESC")
    rows = c.fetchall()
    if not rows:
        st.info("अभी तक कोई इंटरव्यू सेव नहीं हुआ है। पहला इंटरव्यू पूरा करके 'Finish Interview & Save Scorecard' दबाएं!")
    else:
        for row in rows:
            with st.expander(f"🗓️ {row[1]} | 🎯 {row[2]} ({row[3]})"):
                st.markdown(row[4])