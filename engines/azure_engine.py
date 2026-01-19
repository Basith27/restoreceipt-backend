import os
from azure.core.credentials import AzureKeyCredential
from azure.ai.formrecognizer import DocumentAnalysisClient
from datetime import date, datetime

class AzureEngine:
    def __init__(self):
        self.client = DocumentAnalysisClient(os.getenv("DOCUMENT_INTELLIGENCE_ENDPOINT"), 
        AzureKeyCredential(os.getenv("DOCUMENT_INTELLIGENCE_KEY")))

    def _val(self, field, v_type="str"):
        if not field or not field.value: return None, 0.0
        val = field.value
        # Handle non-serializable Azure objects
        if not isinstance(val, (str, int, float, date, datetime)): val = field.content
        if v_type == "amt" and hasattr(field.value, 'amount'): val = field.value.amount
        return val, round(field.confidence * 100, 2)

    def analyze(self, path):
        with open(path, "rb") as f:
            poller = self.client.begin_analyze_document("prebuilt-receipt", document=f)
        result = poller.result()
        doc = result.documents[0]

        confidences = [
            doc.fields.get("MerchantName").confidence if doc.fields.get("MerchantName") else 0,
            doc.fields.get("Total").confidence if doc.fields.get("Total") else 0,
            doc.fields.get("TransactionDate").confidence if doc.fields.get("TransactionDate") else 0
        ]
        avg_conf = round((sum(confidences) / len(confidences)) * 100, 1) if confidences else 50.0
        
        res = {
            "merchant_name": self._val(doc.fields.get("MerchantName")),
            "vendor_address": self._val(doc.fields.get("MerchantAddress")),
            "total": self._val(doc.fields.get("Total"), "amt"),
            "tax_amount": self._val(doc.fields.get("TotalTax"), "amt"),
            "gstin": (None, 0), # Handled by Regex in Normalizer/Score
            "items": [],
            "raw_content": result.content,
            "ocr_avg_confidence": avg_conf
        }

        items_field = doc.fields.get("Items")
        if items_field and items_field.value:
            for item in items_field.value:
                res["items"].append({
                    "description": self._val(item.value.get("Description")),
                    "total_price": self._val(item.value.get("TotalPrice"), "amt"),
                    "quantity": self._val(item.value.get("Quantity"))
                })

        dt, conf = self._val(doc.fields.get("TransactionDate"))
        res["transaction_date"] = (dt.isoformat() if hasattr(dt, 'isoformat') else dt, conf)
        return res