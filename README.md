# Concall Vision Analyzer

An automated investment research tool that extracts key financial metrics from company concall and investor presentation PDFs using **computer vision + LLMs**.

This project integrates **Selenium web automation**, **PDF processing**, and **Vision-enabled Large Language Models (LLMs)** to convert unstructured investor documents into structured financial data for analysis.

---

## 🚀 Key Features

- 🔍 **Automated PDF Collection**
  - Logs into Screener.in
  - Navigates to company Documents section
  - Fetches concall / investor presentation PDFs programmatically

- 🧠 **Vision-Based Financial Extraction**
  - Converts PDF pages to images using PyMuPDF
  - Uses **Ollama Vision LLMs** (local, no API cost)
  - Extracts financial metrics directly from slides (no OCR rules)

- 📊 **Structured Output**
  - Revenue, EBITDA, margins, PAT, debt, cash
  - YoY growth metrics
  - Management guidance and outlook
  - Period / quarter identification
  - Exports clean Excel output for analysis

- 🔐 **Secure by Design**
  - Credentials managed via environment variables
  - `.gitignore` configured to avoid sensitive data leaks

---

## 🛠️ Tech Stack

- **Python**
- **Selenium** – Web automation
- **Requests** – Authenticated PDF downloads
- **PyMuPDF (fitz)** – PDF → Image conversion
- **Ollama** – Local Vision LLM inference
- **Pandas** – Data processing
- **Excel (OpenPyXL)** – Final output formatting

---

## 📁 Project Structure

