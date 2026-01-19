import re

def calculate_gstin_confidence(gstin_string, raw_text_content, document_ocr_accuracy):
    """
    Calculates a real confidence score for a GSTIN based on OCR quality, 
    regex structure, and nearby keywords.
    """
    if not gstin_string:
        return 0.0

    # Start with the average OCR accuracy of the document as a baseline
    base_score = document_ocr_accuracy
    
    # 1. Structural Validation (Strict Pattern)
    gstin_pattern = r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[A-Z0-9]{3}$"
    is_pattern_valid = bool(re.match(gstin_pattern, gstin_string.upper()))

    # 2. Contextual Validation (Keywords)
    has_nearby_label = False
    if raw_text_content:
        # Find position of GSTIN in raw text to check the surrounding 30 characters
        gstin_index = raw_text_content.find(gstin_string)
        if gstin_index != -1:
            nearby_text = raw_text_content[max(0, gstin_index-30):gstin_index].upper()
            if any(label in nearby_text for label in ["GST", "GSTIN", "VAT", "TIN"]):
                has_nearby_label = True

    # Adjust score based on evidence
    final_gstin_score = base_score
    
    if is_pattern_valid:
        final_gstin_score += 5.0   # Bonus for perfect checksum structure
    else:
        final_gstin_score -= 20.0  # Penalty for non-standard format
        
    if has_nearby_label:
        final_gstin_score += 10.0  # High probability it's a tax ID
    else:
        final_gstin_score -= 5.0   # Penalty if found in isolation

    return round(max(0.0, min(100.0, final_gstin_score)), 1)

def calculate_score(data, source="azure"):
    """
    The Unified Scoring Engine (Weighted Average)
    Calculates a final percentage (0-100) based on AI confidence and hard rule validation.
    """
    weights = {
        "total": 0.40, 
        "merchant": 0.25, 
        "gstin": 0.20, 
        "date": 0.15
    }
    
    def extract_field_data(key_name, data_source):
        """Helper to handle Azure tuple vs Custom LLM dictionary formats."""
        if data_source == "azure":
            # Azure Engine returns: (value, confidence_0_to_100)
            return data.get(key_name, (None, 0))
        
        # Custom LLM returns: {"value": X, "model_confidence": 0_to_1}
        field_group = data.get(key_name, {})
        if not isinstance(field_group, dict):
            return field_group, 0
        return field_group.get("value"), field_group.get("model_confidence", 0) * 100

    # Validation Logic (Hard Rules)
    is_valid_numeric_amount = lambda val: 1.0 if val and re.sub(r'[^\d.]', '', str(val)) else 0.0
    is_valid_gstin_length = lambda val: 1.0 if val and len(str(val)) == 15 else 0.0
    is_date_present = lambda val: 1.0 if val else 0.0

    # --- 1. TOTAL AMOUNT ---
    total_val, total_conf = extract_field_data("total" if source == "azure" else "Total_Amount", source)
    total_component = ((total_conf / 100 + is_valid_numeric_amount(total_val)) / 2) * weights["total"]

    # --- 2. MERCHANT NAME ---
    merch_val, merch_conf = extract_field_data("merchant_name" if source == "azure" else "Merchant_Name", source)
    merchant_component = (merch_conf / 100) * weights["merchant"]

    # --- 3. GSTIN ---
    gstin_val, gstin_conf = extract_field_data("gstin", source)
    gstin_component = ((gstin_conf / 100 + is_valid_gstin_length(gstin_val)) / 2) * weights["gstin"]

    # --- 4. TRANSACTION DATE ---
    date_val, date_conf = extract_field_data("transaction_date" if source == "azure" else "Date", source)
    date_component = ((date_conf / 100 + is_date_present(date_val)) / 2) * weights["date"]

    # Calculate final percentage
    final_weighted_percentage = int((total_component + merchant_component + gstin_component + date_component) * 100)

    # --- FINAL ANCHOR RULE ---
    # If the Total Amount is missing or invalid, the document is untrustworthy.
    # We cap the score at 40% to force "Needs Review" status in the UI.
    if is_valid_numeric_amount(total_val) == 0:
        return min(final_weighted_percentage, 40)
        
    return final_weighted_percentage