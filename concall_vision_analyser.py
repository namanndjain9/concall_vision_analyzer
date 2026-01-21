import time
import os
import re
import requests
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.chrome.options import Options
import pandas as pd

# For PDF to image conversion
import fitz  # PyMuPDF
from io import BytesIO
import base64

# For Ollama (local LLM)
import ollama


class PDFAnalyzer:
    """
    Analyzes PDF content using Ollama Vision models by converting PDF pages to images.
    The LLM directly "sees" the PDF content!
    """
    
    def __init__(self, model_name="llama3.2"):
        self.model_name = model_name
        self.request_count = 0
        
        # Verify Ollama is running
        try:
            ollama.list()
            print(f"[INFO] Ollama connected successfully. Using model: {model_name}")
        except Exception as e:
            raise Exception(
                f"Ollama is not running. Please start Ollama first.\n"
                f"Error: {e}\n"
                f"Run 'ollama serve' in a terminal to start it."
            )
    
    def pdf_bytes_to_base64_images(self, pdf_bytes, max_pages=100, dpi=150):
        """
        Converts PDF pages to base64-encoded images.
        
        Args:
            pdf_bytes: PDF file content as bytes
            max_pages: Maximum number of pages to convert
            dpi: Resolution for rendering
        
        Returns:
            List of base64-encoded PNG images
        """
        images = []
        try:
            # Open PDF from bytes
            pdf_document = fitz.open(stream=pdf_bytes, filetype="pdf")
            
            num_pages = min(len(pdf_document), max_pages)
            print(f"[INFO] Converting {num_pages} PDF pages to images...")
            
            for page_num in range(num_pages):
                page = pdf_document[page_num]
                
                # Render page to image
                zoom = dpi / 72
                matrix = fitz.Matrix(zoom, zoom)
                pixmap = page.get_pixmap(matrix=matrix)
                
                # Convert to PNG bytes
                png_bytes = pixmap.tobytes("png")
                
                # Encode to base64
                base64_image = base64.b64encode(png_bytes).decode('utf-8')
                images.append(base64_image)
                
                print(f"[INFO] Converted page {page_num + 1}/{num_pages}")
            
            pdf_document.close()
            
        except Exception as e:
            print(f"[ERROR] Failed to convert PDF to images: {e}")
        
        return images
    
    def extract_metrics_with_vision_llm(self, base64_images, company_name):
        """
        Uses Ollama Vision model to extract key financial metrics directly from PDF images.
        """
        if not base64_images:
            return {"error": "No images to analyze", "company_name": company_name}
        
        prompt = f"""You are a financial analyst assistant. I'm showing you pages from a concall/investor presentation for {company_name}. 

Analyze these images and extract the following financial metrics. If a metric is not visible, put "Not Found". Extract the most recent values shown.

Extract these metrics:
1. Revenue (in Crores or the unit mentioned)
2. EBITDA (in Crores or the unit mentioned)
3. EBITDA Margin (%)
4. Net Profit / PAT (in Crores or the unit mentioned)
5. Net Profit Margin (%)
6. Gross Margin (%)
7. Debt (in Crores or the unit mentioned)
8. Cash & Cash Equivalents (in Crores)
9. Order Book / Bookings (if applicable)
10. Guidance / Outlook (brief summary)
11. Quarter/Period the data refers to
12. Year-over-Year Revenue Growth (%)
13. Year-over-Year EBITDA Growth (%)

Respond ONLY in this exact JSON format with no additional text or markdown:
{{
    "company_name": "{company_name}",
    "period": "Q3 FY24",
    "revenue": "500 Cr",
    "revenue_yoy_growth": "15%",
    "ebitda": "100 Cr",
    "ebitda_margin": "20%",
    "ebitda_yoy_growth": "10%",
    "net_profit": "50 Cr",
    "net_profit_margin": "10%",
    "gross_margin": "35%",
    "debt": "200 Cr",
    "cash": "50 Cr",
    "order_book": "1000 Cr",
    "guidance": "Expecting 20% growth in FY25"
}}"""
        
        try:
            self.request_count += 1
            print(f"[OLLAMA VISION] Processing request #{self.request_count} with {len(base64_images)} images...")
            
            # Call Ollama with images
            response = ollama.chat(
                model=self.model_name,
                messages=[
                    {
                        "role": "user",
                        "content": prompt,
                        "images": base64_images
                    }
                ]
            )
            
            response_text = response['message']['content'].strip()
            
            # Clean up markdown code blocks if present
            if response_text.startswith("```"):
                response_text = re.sub(r'^```json?\n?', '', response_text)
                response_text = re.sub(r'\n?```$', '', response_text)
            
            # Try to find JSON in the response
            json_match = re.search(r'\{[\s\S]*\}', response_text)
            if json_match:
                response_text = json_match.group()
            
            import json
            metrics = json.loads(response_text)
            print(f"[OLLAMA VISION] Successfully extracted metrics")
            return metrics
            
        except Exception as e:
            print(f"[ERROR] Ollama Vision extraction failed: {e}")
            return {"error": str(e), "company_name": company_name}


class ScreenerBot:
    """
    A Selenium-based bot for automating tasks on Screener.in
    """

    def __init__(self, username, password):
        self.username = username
        self.password = password
        self.driver = None
        self.main_window = None

    def __enter__(self):
        chrome_options = Options()
        
        # Enable CDP (Chrome DevTools Protocol) for PDF fetching
        chrome_options.set_capability('goog:loggingPrefs', {'performance': 'ALL'})
        
        self.driver = webdriver.Chrome(options=chrome_options)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        if self.driver:
            self.driver.quit()

    def get_cookies_for_requests(self):
        """
        Converts Selenium cookies to a format usable by the requests library.
        """
        selenium_cookies = self.driver.get_cookies()
        cookies = {}
        for cookie in selenium_cookies:
            cookies[cookie['name']] = cookie['value']
        return cookies

    def login(self):
        """Logs into Screener using the provided username and password."""
        self.driver.get("https://www.screener.in/login/")

        email_field = WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located(
                (By.XPATH, "/html/body/main/div[2]/div[2]/form/div[1]/input")
            )
        )
        email_field.clear()
        email_field.send_keys(self.username)

        password_field = WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located(
                (By.XPATH, "/html/body/main/div[2]/div[2]/form/div[2]/input")
            )
        )
        password_field.clear()
        password_field.send_keys(self.password)

        login_button = WebDriverWait(self.driver, 10).until(
            EC.element_to_be_clickable(
                (By.XPATH, "/html/body/main/div[2]/div[2]/form/button")
            )
        )
        login_button.click()
        time.sleep(3)
        
        self.main_window = self.driver.current_window_handle

    def search_company(self, company_name):
        """Searches for the specified company by name."""
        search_box = WebDriverWait(self.driver, 10).until(
            EC.presence_of_element_located((By.XPATH, '//*[@id="desktop-search"]/div/input'))
        )
        search_box.clear()
        search_box.send_keys(company_name)

        time.sleep(1)
        search_box.send_keys(Keys.SPACE)
        time.sleep(1)
        search_box.send_keys(Keys.ARROW_DOWN)
        time.sleep(1)
        search_box.send_keys(Keys.ARROW_UP)
        time.sleep(2)
        search_box.send_keys(Keys.ENTER)
        time.sleep(5)

    def go_to_documents_tab(self):
        """Opens the Documents tab after searching for the company."""
        documents_tab = WebDriverWait(self.driver, 10).until(
            EC.element_to_be_clickable(
                (By.XPATH, "/html/body/div/div[2]/div/div[1]/a[11]")
            )
        )
        documents_tab.click()
        time.sleep(3)

    def load_more_concall(self):
        """Clicks the 'load more' arrow in the Concall section, if it exists."""
        try:
            load_more_button = WebDriverWait(self.driver, 5).until(
                EC.element_to_be_clickable(
                    (By.XPATH, '//*[@id="documents"]/div[2]/div[4]/div[2]/button')
                )
            )
            load_more_button.click()
            time.sleep(2)
        except:
            print("[WARNING] 'Load more' arrow not found or not clickable.")

    def fetch_pdf_from_tab(self, pdf_url):
        """
        Fetches PDF bytes from a URL using the session cookies.
        Works even when PDF opens in browser tab.
        """
        try:
            cookies = self.get_cookies_for_requests()
            headers = {
                "User-Agent": self.driver.execute_script("return navigator.userAgent;")
            }
            
            response = requests.get(pdf_url, headers=headers, cookies=cookies, timeout=60)
            response.raise_for_status()
            
            # Check if it's actually a PDF
            content_type = response.headers.get('Content-Type', '')
            if 'pdf' in content_type.lower() or pdf_url.lower().endswith('.pdf'):
                print(f"[INFO] Successfully fetched PDF: {len(response.content) / 1024:.1f} KB")
                return response.content
            else:
                print(f"[WARNING] Content-Type is {content_type}, attempting to use content anyway")
                return response.content
                
        except Exception as e:
            print(f"[ERROR] Failed to fetch PDF: {e}")
            return None

    def get_pdf_data_from_tabs(self, limit=1):
        """
        Clicks each PPT link, captures the PDF URL from the new tab,
        fetches the PDF content, closes the tab, and returns to the main window.
        
        Returns:
            List of tuples: (pdf_url, pdf_bytes)
        """
        pdf_data_list = []
        
        ppt_links = self.driver.find_elements(
            By.XPATH, 
            '//*[@id="documents"]/div[2]//a[contains(text(), "PPT")]'
        )

        if not ppt_links:
            print("[WARNING] No PPT links found on the Documents page.")
            return pdf_data_list

        for index, link in enumerate(ppt_links[:limit], start=1):
            try:
                print(f"[INFO] Processing PPT link #{index}")
                
                windows_before = set(self.driver.window_handles)
                
                link.click()
                time.sleep(3)
                
                windows_after = set(self.driver.window_handles)
                new_windows = windows_after - windows_before
                
                if new_windows:
                    new_window = new_windows.pop()
                    
                    self.driver.switch_to.window(new_window)
                    time.sleep(2)
                    
                    pdf_url = self.driver.current_url
                    print(f"[INFO] PDF URL: {pdf_url}")
                    
                    # Close the PDF tab first
                    self.driver.close()
                    
                    # Switch back to main window
                    self.driver.switch_to.window(self.main_window)
                    time.sleep(1)
                    
                    # Now fetch the PDF using requests with session cookies
                    print(f"[INFO] Fetching PDF content...")
                    pdf_bytes = self.fetch_pdf_from_tab(pdf_url)
                    
                    if pdf_bytes:
                        pdf_data_list.append((pdf_url, pdf_bytes))
                    else:
                        pdf_data_list.append((pdf_url, None))
                    
                else:
                    print(f"[WARNING] No new tab opened for link #{index}")
                    
            except Exception as e:
                print(f"[ERROR] Failed to process link #{index}: {e}")
                try:
                    self.driver.switch_to.window(self.main_window)
                except:
                    pass
        
        print(f"[INFO] Collected {len(pdf_data_list)} PDF(s).")
        return pdf_data_list


def run_screener_analysis(
    username, 
    password, 
    company_name="Marathon Nextgen Realty Ltd",
    output_excel="concall_analysis.xlsx",
    limit=1,
    model_name="llama3.2",
    max_pages=100
):
    """
    Complete pipeline using Ollama Vision (FREE, no API limits!):
        1. Collects PDF URLs from Screener and fetches PDF content
        2. Converts PDFs to images and analyzes with Vision LLM
        3. Exports results to Excel
    """
    
    pdf_data_list = []
    
    # Step 1: Collect PDFs
    print("=" * 50)
    print("STEP 1: Collecting PDF from Screener")
    print("=" * 50)
    
    with ScreenerBot(username, password) as bot:
        bot.login()
        bot.search_company(company_name)
        bot.go_to_documents_tab()
        bot.load_more_concall()
        pdf_data_list = bot.get_pdf_data_from_tabs(limit=limit)
    
    if not pdf_data_list:
        print("[ERROR] No PDFs were collected. Exiting.")
        return None
    
    # Step 2: Analyze PDFs with Vision
    print("\n" + "=" * 50)
    print("STEP 2: Analyzing PDF with Ollama Vision (Local LLM)")
    print(f"[INFO] Using model: {model_name}")
    print(f"[INFO] Max pages per PDF: {max_pages}")
    print("[INFO] The LLM will directly 'see' the PDF pages!")
    print("=" * 50)
    
    analyzer = PDFAnalyzer(model_name=model_name)
    all_metrics = []
    
    for index, (pdf_url, pdf_bytes) in enumerate(pdf_data_list, start=1):
        print(f"\n{'─' * 40}")
        print(f"[INFO] Analyzing PDF {index}/{len(pdf_data_list)}")
        print(f"[URL] {pdf_url[:80]}...")
        
        if pdf_bytes is None:
            print(f"[ERROR] No PDF content available for this URL")
            all_metrics.append({
                "company_name": company_name,
                "error": "Failed to fetch PDF",
                "source_url": pdf_url
            })
            continue
        
        # Convert PDF to images
        base64_images = analyzer.pdf_bytes_to_base64_images(pdf_bytes, max_pages=max_pages)
        
        if not base64_images:
            print(f"[ERROR] Failed to convert PDF to images")
            all_metrics.append({
                "company_name": company_name,
                "error": "Failed to convert PDF to images",
                "source_url": pdf_url
            })
            continue
        
        # Analyze with Vision LLM
        metrics = analyzer.extract_metrics_with_vision_llm(base64_images, company_name)
        metrics["source_url"] = pdf_url
        all_metrics.append(metrics)
        
        if "error" not in metrics:
            print(f"[SUCCESS] Extracted metrics for period: {metrics.get('period', 'N/A')}")
        else:
            print(f"[WARNING] Extraction had issues: {metrics.get('error', 'Unknown')}")
    
    # Step 3: Export to Excel
    print("\n" + "=" * 50)
    print("STEP 3: Exporting to Excel")
    print("=" * 50)
    
    df = pd.DataFrame(all_metrics)
    
    # Reorder columns for better readability
    preferred_order = [
        'company_name', 'period', 
        'revenue', 'revenue_yoy_growth',
        'ebitda', 'ebitda_margin', 'ebitda_yoy_growth',
        'net_profit', 'net_profit_margin', 'gross_margin',
        'debt', 'cash', 'order_book', 'guidance', 'source_url'
    ]
    
    columns = [col for col in preferred_order if col in df.columns]
    columns += [col for col in df.columns if col not in columns]
    df = df[columns]
    
    df.to_excel(output_excel, index=False, sheet_name='Concall Analysis')
    print(f"[SUCCESS] Results saved to {output_excel}")
    
    # Print summary
    print("\n" + "=" * 50)
    print("SUMMARY")
    print("=" * 50)
    print(f"Total PDFs processed: {len(pdf_data_list)}")
    print(f"Successful extractions: {len([m for m in all_metrics if 'error' not in m])}")
    print(f"Failed extractions: {len([m for m in all_metrics if 'error' in m])}")
    print(f"Total Vision LLM requests made: {analyzer.request_count}")
    print("\n" + df.to_string())
    
    return df


if __name__ == "__main__":
    # Configuration
    SCREENER_USERNAME = os.getenv("SCREENER_USERNAME")
    SCREENER_PASSWORD = os.getenv("SCREENER_PASSWORD")
    COMPANY_NAME = ""
    
    # Vision-capable Ollama models
    # Run: ollama pull llama3.2
    MODEL_NAME = "llama3.2"
    
    # Max pages to analyze per PDF
    MAX_PAGES = 100
    
    # Run the analysis
    results = run_screener_analysis(
        username=SCREENER_USERNAME,
        password=SCREENER_PASSWORD,
        company_name=COMPANY_NAME,
        output_excel="marathon_concall_analysis.xlsx",
        limit=1,
        model_name=MODEL_NAME,
        max_pages=MAX_PAGES
    )