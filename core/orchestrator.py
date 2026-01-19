import logging
import re
from engines.custom_engine import CustomLLMEngine
from engines.azure_engine import AzureEngine
from core.normalizer import DataNormalizer
from utils.confidence import calculate_gstin_confidence, calculate_score

logger = logging.getLogger(__name__)

class ReceiptOrchestrator:
    def __init__(self):
        self.custom_engine = CustomLLMEngine()
        self.azure_engine = AzureEngine()
        self.normalizer = DataNormalizer()
        self.threshold = 90

    def _sanitize_gstin(self, raw_gstin):
        """
        Heuristic cleaning for Indian GSTIN.
        Fixes common OCR errors: '2' -> 'Z', '7' -> 'Z', 'S' -> 'Z' at index 13.
        """
        if not raw_gstin or len(raw_gstin) != 15:
            return raw_gstin

        gst_chars = list(raw_gstin.upper())
        
        # Position 14 (Index 13) is almost always 'Z' in India
        # Common OCR substitutions for 'Z' are '2', '7', and 'S'
        if gst_chars[13] in ['2', '7', 'S']:
            logger.info(f"GSTIN Sanitizer: Correcting index 13 from {gst_chars[13]} to Z")
            gst_chars[13] = 'Z'
            
        return "".join(gst_chars)

    def _extract_gstin_via_regex(self, text):
        if not text: return None
    
        # 1. Look for the label first to be precise
        label_pattern = r"(?:GSTIN|GST|GST\s?No)[:\s]*([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[A-Z0-9]{3})"
        
        # re.search naturally finds the FIRST occurrence
        match = re.search(label_pattern, text, re.IGNORECASE)

        if match:
            gstin_candidate = match.group(1).upper()
            logger.info(f"GSTIN candidate found via label: {gstin_candidate}")
        else:
            # 2. Fallback: General GSTIN pattern search
            pattern = r"\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[A-Z0-9]{3}\b"
            match = re.search(pattern, text)
            if match:
                gstin_candidate = match.group(0).upper()
                logger.info(f"GSTIN candidate found via pattern: {gstin_candidate}")

        # ✅ FIX: ALWAYS sanitize the result if a candidate was found
        if gstin_candidate:
            return self._sanitize_gstin(gstin_candidate)

        return None

    def process(self, file_path):
        # 1. Primary: Custom LLM (Gemini 2.5 / OpenAI)
        try:
            raw_custom = self.custom_engine.analyze(file_path)
            score = calculate_score(raw_custom, source="custom")
            print(f"DEBUG: Custom Engine Confidence Score: {score}%")
            
            if score >= self.threshold:
                logger.info(f"Custom Model Success ({score}%).")
                return self.normalizer.normalize(raw_custom, score, "Custom-LLM")
        except Exception as e:
            logger.error(f"Custom Engine Error: {e}")

        # 2. Fallback: Azure AI
        logger.warning("Low confidence or error in Custom Model. Falling back to Azure...")
        raw_azure = self.azure_engine.analyze(file_path)
        raw_text = raw_azure.get("raw_content", "")
        if not raw_azure.get("gstin") or not raw_azure["gstin"][0]:
            found_gst = self._extract_gstin_via_regex(raw_text)
            # Calculate REAL confidence (context aware)
            conf = calculate_gstin_confidence(found_gst, raw_text, raw_azure.get("ocr_avg_confidence", 80.0))
            raw_azure["gstin"] = (found_gst, conf)

        azure_score = calculate_score(raw_azure, source="azure")
        return self.normalizer.normalize(raw_azure, azure_score, "Azure-DI")