# AI Product Comparison Assistant (LLM-powered)

## What it does
- Upload multiple laptop/product brochures in PDF format.
- Extract brochure text using PyMuPDF.
- Use a Groq-hosted LLM to extract structured product specifications.
- Compare extracted products against a user-entered budget and requirements.
- Generate a ranked recommendation, strengths, weaknesses, trade-offs and final advice.
- Download a JSON report.
- Sign up, log in and log out with a secure local account (passwords stored as salted PBKDF2 hashes in `users.db`).
- Dashboard with session overview at the top of the page.

## Technology
- Python
- Streamlit UI
- Groq LLM API (`openai/gpt-oss-120b` by default)
- PyMuPDF for PDF text extraction
- Pandas for comparison tables
- python-dotenv for environment variables

## Setup (Windows PowerShell)
```powershell
cd path\to\AI_Product_Comparison_Assistant_Groq
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

If PowerShell blocks activation:
```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.venv\Scripts\Activate.ps1
```

## Configure API key
1. Create an account / API key in the official Groq Console: https://console.groq.com/keys
2. In the project root, make a copy of `.env.example` and name it `.env`.
3. Open `.env` and replace the placeholder:
```env
GROQ_API_KEY=your_actual_key
GROQ_MODEL=openai/gpt-oss-120b
```
4. Do not share `.env`, commit it to GitHub, or paste your key into `app.py`.

## Run
```powershell
streamlit run app.py
```
On first launch, use the **Sign up** tab to create an account, then log in. `users.db` is created automatically next to `app.py` and is excluded from Git.

## Assessment demonstration
Upload three laptop PDF brochures. Enter:
- Budget: ₹70,000
- Requirements: Programming and multitasking, minimum 16GB RAM, SSD storage, good battery life.

Click **Extract specifications using AI**, review/edit the table, then click **Generate AI comparison and recommendation**.

## Important limitations
- Text-based PDFs work best. Scanned/image-only PDFs need OCR, which is not included.
- The LLM must only use brochure information; nevertheless, review extracted values and verify the original brochure before purchasing.
- API usage is subject to the provider's current account limits and pricing. No API key is included in this ZIP.
- Model availability can change; update `GROQ_MODEL` to a model currently enabled for your Groq account if necessary.
