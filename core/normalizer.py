class DataNormalizer:
    @staticmethod
    def normalize(raw, score, source):
        if source == "Custom-LLM":
            # Map LLM keys to Frontend keys
            data = {
                "merchant_name": (raw.get("Merchant_Name", {}).get("value"), 100),
                "vendor_address": (raw.get("Address", {}).get("value"), 100),
                "transaction_date": (raw.get("Date", {}).get("value"), 100),
                "total": (raw.get("Total_Amount", {}).get("value"), 100),
                "tax_amount": (raw.get("Tax_Amount", {}).get("value"), 100),
                "gstin": (raw.get("GSTIN", {}).get("value"), 100),
                "items": DataNormalizer._norm_items(raw.get("Items", []), "custom")
            }
        else:
            data = raw # Azure is already normalized in engine

        data.update({
            "overall_confidence": score,
            "extraction_source": source,
            "currency": "₹",
            "status": "Approved" if score >= 90 else "Needs Review"
        })
        return data

    @staticmethod
    def _norm_items(items, source):
        return [{"description": (i.get("name"), 100), "total_price": (i.get("price"), 100), "quantity": (i.get("qty"), 100)} for i in items]