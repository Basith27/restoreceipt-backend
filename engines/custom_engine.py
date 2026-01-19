import os
import io
import json
import re
import base64
import logging
import fitz  # PyMuPDF
from PIL import Image
from google import genai
from openai import OpenAI

logger = logging.getLogger(__name__)

class CustomLLMEngine:
    def __init__(self):
        # Load Google Credentials
        try:
            with open("service-account.json") as f:
                creds = json.load(f)
            self.client = genai.Client(
                vertexai=True, 
                project=creds['project_id'], 
                location="us-central1"
            )
        except Exception as e:
            logger.error(f"Failed to initialize Google Client: {e}")
            self.client = None

        # Load OpenAI Credentials
        self.oa_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        
        # Production-Ready System Prompt
        self.prompt = """
        Act as a professional data extractor. Extract data from this receipt into a strictly valid JSON object.
        JSON Structure:
        {
          "Merchant_Name": {"value": "string", "model_confidence": 0.95},
          "Address": {"value": "string", "model_confidence": 0.9},
          "Date": {"value": "YYYY-MM-DD", "model_confidence": 0.85},
          "Total_Amount": {"value": number, "model_confidence": 0.95},
          "Tax_Amount": {"value": number, "model_confidence": 0.9},
          "GSTIN": {"value": "string", "model_confidence": 0.9},
          "Items": [{"name": "string", "price": number, "qty": number}]
        }
        Return ONLY the JSON. No markdown backticks.
        """

    def _get_image_bytes(self, path):
        """Converts document to image bytes. Handles PDF and Images."""
        if path.lower().endswith(".pdf"):
            doc = fitz.open(path)
            # Render first page at 300 DPI for high accuracy
            pix = doc[0].get_pixmap(matrix=fitz.Matrix(2, 2))
            return pix.tobytes("jpeg")
        
        with open(path, "rb") as f:
            return f.read()

    def _clean_json(self, text):
        """Removes markdown tags and ensures valid JSON string."""
        clean = re.sub(r"```json|```", "", text).strip()
        return json.loads(clean)

    def analyze(self, path):
        """Main entry point for the engine."""
        img_bytes = self._get_image_bytes(path)
        
        # --- WATERFALL STRATEGY ---
        
        # 1. Primary: Gemini (Vertex AI)
        if self.client:
            try:
                logger.info("Attempting extraction with Gemini 2.0 Flash...")
                img = Image.open(io.BytesIO(img_bytes))
                res = self.client.models.generate_content(
                    model="gemini-2.0-flash-exp", 
                    contents=[self.prompt, img]
                )
                return self._clean_json(res.text)
            except Exception as e:
                logger.warning(f"Gemini failed: {e}. Falling back to OpenAI...")

        # 2. Secondary: OpenAI (GPT-4o-mini)
        try:
            logger.info("Attempting extraction with GPT-4o-mini...")
            b64_img = base64.b64encode(img_bytes).decode('utf-8')
            res = self.oa_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": self.prompt},
                        {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64_img}"}}
                    ]
                }],
                response_format={"type": "json_object"}
            )
            return json.loads(res.choices[0].message.content)
        except Exception as e:
            logger.error(f"OpenAI failed: {e}")
            # Raise exception so Orchestrator knows to switch to Azure Engine
            raise RuntimeError("Both LLM engines failed to process document.")