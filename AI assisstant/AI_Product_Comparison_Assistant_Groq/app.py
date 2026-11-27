import os
import json
import re
import hmac
import hashlib
import sqlite3
from pathlib import Path
from typing import Any

import fitz
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

st.set_page_config(page_title="AI Product Comparison Assistant", page_icon="💻", layout="wide")

MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b")
API_KEY = os.getenv("GROQ_API_KEY", "").strip()

st.markdown(
    """
    <style>
    [data-testid="stSidebar"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"],
    .stAppDeployButton, [data-testid="stAppDeployButton"], .stDeployButton {display: none !important;}
    </style>
    """,
    unsafe_allow_html=True,
)

DB_PATH = Path(__file__).parent / "users.db"


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "CREATE TABLE IF NOT EXISTS users ("
        "username TEXT PRIMARY KEY, full_name TEXT NOT NULL, "
        "salt BLOB NOT NULL, password_hash BLOB NOT NULL)"
    )
    return conn


def hash_password(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 200_000)


def register_user(full_name: str, username: str, password: str, confirm: str):
    username = username.strip().lower()
    full_name = full_name.strip()
    if not full_name or not username or not password:
        return False, "Please fill in all the fields."
    if not re.fullmatch(r"[a-z0-9_.-]{3,30}", username):
        return False, "Username must be 3-30 characters: letters, numbers, dot, dash or underscore."
    if len(password) < 8:
        return False, "Password must be at least 8 characters long."
    if password != confirm:
        return False, "Passwords do not match."
    salt = os.urandom(16)
    conn = get_db()
    try:
        conn.execute(
            "INSERT INTO users (username, full_name, salt, password_hash) VALUES (?, ?, ?, ?)",
            (username, full_name, salt, hash_password(password, salt)),
        )
        conn.commit()
    except sqlite3.IntegrityError:
        return False, "That username is already taken."
    finally:
        conn.close()
    return True, "Account created. You can now log in."


def authenticate_user(username: str, password: str):
    username = username.strip().lower()
    conn = get_db()
    row = conn.execute(
        "SELECT full_name, salt, password_hash FROM users WHERE username = ?", (username,)
    ).fetchone()
    conn.close()
    if row is None:
        return None
    full_name, salt, stored_hash = row
    if hmac.compare_digest(hash_password(password, salt), stored_hash):
        return {"username": username, "full_name": full_name}
    return None


def logout():
    for key in list(st.session_state.keys()):
        del st.session_state[key]
    st.rerun()


def show_login_page():
    st.title("💻 AI Product Comparison Assistant")
    st.write("Please log in to continue.")
    _, centre, _ = st.columns([1, 2, 1])
    with centre:
        login_tab, signup_tab = st.tabs(["Login", "Sign up"])
        with login_tab:
            with st.form("login_form"):
                username = st.text_input("Username")
                password = st.text_input("Password", type="password")
                submitted = st.form_submit_button("Log in", type="primary", use_container_width=True)
            if submitted:
                user = authenticate_user(username, password)
                if user:
                    st.session_state["auth_user"] = user
                    st.rerun()
                else:
                    st.error("Invalid username or password.")
        with signup_tab:
            with st.form("signup_form"):
                full_name = st.text_input("Full name")
                new_username = st.text_input("Choose a username")
                new_password = st.text_input("Choose a password", type="password")
                confirm_password = st.text_input("Confirm password", type="password")
                created = st.form_submit_button("Create account", use_container_width=True)
            if created:
                ok, message = register_user(full_name, new_username, new_password, confirm_password)
                if ok:
                    st.success(message)
                else:
                    st.error(message)


if "auth_user" not in st.session_state:
    show_login_page()
    st.stop()

current_user = st.session_state["auth_user"]

st.title("💻 AI Product Comparison Assistant")
st.write("Upload product brochures and let an LLM extract specifications, compare products, and recommend the best match for your needs.")

header_left, header_right = st.columns([5, 1])
with header_left:
    st.subheader(f"👋 Welcome, {current_user['full_name']}")
with header_right:
    if st.button("Logout", use_container_width=True):
        logout()

dashboard = st.container()


def render_dashboard():
    analysis_state = st.session_state.get("analysis")
    with dashboard:
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Signed in as", current_user["username"])
        m2.metric("LLM model", MODEL)
        m3.metric("Products extracted", len(st.session_state.get("products", [])))
        m4.metric("Comparison", "Completed" if analysis_state else "Pending")
        if analysis_state:
            st.success(f"Latest recommendation: {analysis_state.get('recommended_product', 'Recommendation unavailable')}")
        with st.expander("About this project"):
            st.markdown("""
            **GenAI workflow**
            1. Upload multiple PDF brochures.
            2. Extract brochure text with PyMuPDF.
            3. Send the text to Groq LLM.
            4. Receive structured product specifications.
            5. Compare products against your budget and needs.
            6. Generate an AI recommendation.
            """)
            st.caption("Keep your API key private. Never upload your .env file to GitHub.")
    st.divider()


if not API_KEY:
    render_dashboard()
    st.error("Groq API key not found. Create a .env file in the same folder as app.py and add GROQ_API_KEY=your_key_here.")
    st.markdown("Get an API key from the official Groq Console: https://console.groq.com/keys")
    st.stop()

client = Groq(api_key=API_KEY)


def extract_pdf_text(uploaded_file: Any) -> str:
    pdf = fitz.open(stream=uploaded_file.getvalue(), filetype="pdf")
    return "\n".join(page.get_text("text") for page in pdf).strip()


def call_llm(system_prompt: str, user_prompt: str, max_tokens: int = 3500) -> str:
    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        temperature=0.2,
        max_tokens=max_tokens
    )
    return response.choices[0].message.content or ""


def parse_json_response(text: str):
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
        if not match:
            raise ValueError("The AI did not return valid JSON. Please try again.")
        return json.loads(match.group(0))


def extract_product_specs(filename: str, brochure_text: str) -> dict:
    system = """
You are an expert product catalogue analyst. Extract only facts explicitly supported by the brochure.
Never invent missing specifications or prices. Use "Not specified" when absent.
Return ONLY valid JSON, no markdown, with this exact structure:
{
 "product_name": "string",
 "brand": "string",
 "price_inr": "string",
 "processor": "string",
 "ram": "string",
 "storage": "string",
 "display": "string",
 "graphics": "string",
 "battery": "string",
 "weight": "string",
 "operating_system": "string",
 "warranty": "string",
 "other_features": ["string"],
 "source_file": "string"
}
"""
    user = f"Filename: {filename}\n\nBROCHURE TEXT:\n{brochure_text[:18000]}"
    result = parse_json_response(call_llm(system, user, 2200))
    result["source_file"] = filename
    return result


def recommend_products(products: list, budget: float, needs: str) -> dict:
    system = """
You are an unbiased laptop purchasing advisor. Compare only the supplied product data.
Do not assume missing specifications. Do not invent prices, benchmarks, battery results, or features.
Respect the user's budget and requirements. Clearly identify trade-offs and missing information.
Return ONLY valid JSON in this structure:
{
 "recommended_product": "exact product name",
 "recommendation_summary": "short paragraph",
 "ranking": [
   {
     "product_name": "exact product name",
     "fit_score": 0,
     "budget_status": "Within budget / Above budget / Price not available",
     "strengths": ["string"],
     "weaknesses": ["string"]
   }
 ],
 "comparison_points": ["string"],
 "final_advice": "string"
}
fit_score must be an integer from 0 to 100. Explain uncertainty where data is missing.
"""
    user = f"User budget in INR: {budget}\nUser requirements: {needs}\n\nPRODUCT DATA:\n{json.dumps(products, ensure_ascii=False)}"
    return parse_json_response(call_llm(system, user, 3500))


st.subheader("1. Upload product brochures")
files = st.file_uploader("Upload two or more PDF brochures", type=["pdf"], accept_multiple_files=True)

if files:
    if len(files) < 2:
        st.warning("Upload at least two brochures. The assessment challenge recommends comparing three laptops.")
    else:
        if st.button("Extract specifications using AI", type="primary"):
            extracted = []
            progress = st.progress(0)
            status = st.empty()
            for index, file in enumerate(files):
                status.write(f"Reading and analysing: {file.name}")
                try:
                    text = extract_pdf_text(file)
                    if not text:
                        st.warning(f"{file.name}: no selectable text found. This may be a scanned PDF.")
                        continue
                    extracted.append(extract_product_specs(file.name, text))
                except Exception as exc:
                    st.error(f"Could not analyse {file.name}: {exc}")
                progress.progress((index + 1) / len(files))

            if extracted:
                st.session_state["products"] = extracted
                st.success(f"AI extracted specifications from {len(extracted)} brochure(s).")
            status.empty()
            progress.empty()

if "products" in st.session_state and st.session_state["products"]:
    products = st.session_state["products"]

    st.subheader("2. Extracted specifications")
    st.caption("Review the AI-extracted values. You can edit the table if the brochure text was interpreted incorrectly.")
    display_rows = []
    for p in products:
        display_rows.append({
            "Product": p.get("product_name", "Not specified"),
            "Brand": p.get("brand", "Not specified"),
            "Price (INR)": p.get("price_inr", "Not specified"),
            "Processor": p.get("processor", "Not specified"),
            "RAM": p.get("ram", "Not specified"),
            "Storage": p.get("storage", "Not specified"),
            "Display": p.get("display", "Not specified"),
            "Graphics": p.get("graphics", "Not specified"),
            "Battery": p.get("battery", "Not specified"),
            "Weight": p.get("weight", "Not specified"),
            "OS": p.get("operating_system", "Not specified"),
            "Warranty": p.get("warranty", "Not specified"),
            "Source": p.get("source_file", "")
        })

    edited = st.data_editor(pd.DataFrame(display_rows), use_container_width=True, hide_index=True)
    edited_products = []
    for _, row in edited.iterrows():
        edited_products.append({
            "product_name": str(row["Product"]),
            "brand": str(row["Brand"]),
            "price_inr": str(row["Price (INR)"]),
            "processor": str(row["Processor"]),
            "ram": str(row["RAM"]),
            "storage": str(row["Storage"]),
            "display": str(row["Display"]),
            "graphics": str(row["Graphics"]),
            "battery": str(row["Battery"]),
            "weight": str(row["Weight"]),
            "operating_system": str(row["OS"]),
            "warranty": str(row["Warranty"]),
            "source_file": str(row["Source"])
        })

    st.subheader("3. Enter budget and requirements")
    col1, col2 = st.columns(2)
    with col1:
        budget = st.number_input("Maximum budget (₹)", min_value=0, value=70000, step=5000)
    with col2:
        needs = st.text_area(
            "Your requirements",
            value="For programming and multitasking. Minimum 16GB RAM, SSD storage, good battery life and reliable performance.",
            height=110
        )

    st.subheader("4. Compare and get AI recommendation")
    if st.button("Generate AI comparison and recommendation", type="primary"):
        with st.spinner("Groq LLM is comparing the products..."):
            try:
                analysis = recommend_products(edited_products, float(budget), needs)
                st.session_state["analysis"] = analysis
                st.session_state["analysed_products"] = edited_products
            except Exception as exc:
                st.error(f"AI analysis failed: {exc}")
                st.info("Check your API key, model availability, internet connection, and Groq usage limits.")

    if "analysis" in st.session_state:
        analysis = st.session_state["analysis"]
        st.markdown("### 🏆 Recommended laptop")
        st.success(analysis.get("recommended_product", "Recommendation unavailable"))
        st.write(analysis.get("recommendation_summary", ""))

        st.markdown("### Product ranking")
        ranking = analysis.get("ranking", [])
        if ranking:
            ranking_df = pd.DataFrame(ranking)
            st.dataframe(ranking_df, use_container_width=True, hide_index=True)

        st.markdown("### Important comparison points")
        for point in analysis.get("comparison_points", []):
            st.write(f"- {point}")

        st.markdown("### Final advice")
        st.info(analysis.get("final_advice", ""))
        report = {
            "user_budget_inr": budget,
            "user_requirements": needs,
            "products": st.session_state.get("analysed_products", []),
            "ai_analysis": analysis
        }
        st.download_button(
            "Download full AI comparison report (JSON)",
            data=json.dumps(report, indent=2, ensure_ascii=False),
            file_name="ai_product_comparison_report.json",
            mime="application/json"
        )

render_dashboard()
st.divider()
st.caption("AI Product Comparison Assistant | Built with Streamlit, PyMuPDF, Pandas and Groq LLM")
