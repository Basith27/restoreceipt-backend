import json
import os
import google.generativeai as genai

class ReceiptCategorizer:
    def __init__(self):
        # We reuse the Gemini API key for categorization
        api_key = os.getenv("GOOGLE_API_KEY")
        if api_key:
            genai.configure(api_key=api_key)
            self.model = genai.GenerativeModel('gemini-1.5-flash')
        else:
            self.model = None

        # Load valid categories from your JSON file
        try:
            with open('valid_categories.json', 'r') as f:
                self.valid_categories = json.load(f)
        except:
            self.valid_categories = ["Uncategorized"]

    def categorize(self, merchant_name, items):
        if not self.model:
            return "Uncategorized"

        prompt = f"""
        Assign one category from {self.valid_categories} to this receipt.
        Vendor: {merchant_name}
        Items: {items}
        Return only the category name.
        """
        try:
            response = self.model.generate_content(prompt)
            cat = response.text.strip()
            return cat if cat in self.valid_categories else "Uncategorized"
        except:
            return "Uncategorized"