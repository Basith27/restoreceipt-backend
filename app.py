import os
import io
import json
import csv
import logging
from flask import Flask, request, jsonify, send_file
from flask_cors import CORS
from xml.dom import minidom
from dotenv import load_dotenv
from werkzeug.utils import secure_filename
import xml.etree.ElementTree as ET
from core.orchestrator import ReceiptOrchestrator

load_dotenv()
load_dotenv()
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
CORS(app)

app.config['UPLOAD_FOLDER'] = 'uploads'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

orch = ReceiptOrchestrator()

@app.route('/analyze', methods=['POST'])
def analyze():
    file = request.files.get('receipt')
    if not file: return jsonify({"error": "No file"}), 400
    
    os.makedirs("uploads", exist_ok=True)
    path = os.path.join("uploads", file.filename)
    file.save(path)
    
    try:
        result = orch.process(path)
        return jsonify({"success": True, "data": result})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/export', methods=['POST'])
def export_receipts():
    """
    Receives formatted receipt objects from the frontend and converts
    them into the requested accounting format (CSV, JSON, or XML).
    """
    try:
        request_data = request.get_json()
        export_format = request_data.get('format')
        receipts = request_data.get('data', []) # The "Real" data from frontend

        if not receipts:
            return jsonify({"success": False, "error": "No receipts selected for export"}), 400

        # --- CSV EXPORT ---
        if export_format == 'csv':
            si = io.StringIO()
            writer = csv.writer(si)
            # Header matching your requested columns
            writer.writerow(['Date', 'Vendor', 'Address', 'Category', 'GSTIN', 'Tax', 'Total', 'Currency'])
            
            for r in receipts:
                writer.writerow([
                    r.get('date'),
                    r.get('vendorName'),
                    r.get('vendorAddress', ''),
                    r.get('category'),
                    r.get('gstin', ''),
                    r.get('taxAmount', 0),
                    r.get('totalAmount', 0),
                    r.get('currency', '₹')
                ])
            
            output = io.BytesIO(si.getvalue().encode('utf-8'))
            return send_file(output, mimetype='text/csv', as_attachment=True, download_name='receipt_export.csv')

        # --- JSON EXPORT ---
        elif export_format == 'json':
            output = io.BytesIO(json.dumps(receipts, indent=2).encode('utf-8'))
            return send_file(output, mimetype='application/json', as_attachment=True, download_name='receipt_export.json')

        # --- TALLY XML EXPORT ---
        elif export_format == 'xml':
            envelope = ET.Element("ENVELOPE")
            header = ET.SubElement(envelope, "HEADER")
            ET.SubElement(header, "TALLYREQUEST").text = "Import Data"
            
            body = ET.SubElement(envelope, "BODY")
            import_data = ET.SubElement(body, "IMPORTDATA")
            request_desc = ET.SubElement(import_data, "REQUESTDESC")
            ET.SubElement(request_desc, "REPORTNAME").text = "Vouchers"
            
            request_data_tag = ET.SubElement(import_data, "REQUESTDATA")
            
            for r in receipts:
                tally_msg = ET.SubElement(request_data_tag, "TALLYMESSAGE", {"xmlns:UDF": "TallyUDF"})
                voucher = ET.SubElement(tally_msg, "VOUCHER", {"VCHTYPE": "Purchase", "ACTION": "Create"})
                
                # Format Date for Tally (YYYYMMDD)
                clean_date = r.get('date', '').replace('-', '')
                ET.SubElement(voucher, "DATE").text = clean_date
                ET.SubElement(voucher, "VOUCHERTYPENAME").text = "Purchase"
                ET.SubElement(voucher, "PARTYLEDGERNAME").text = r.get('vendorName', 'Cash')
                ET.SubElement(voucher, "PERSISTEDVIEW").text = "Accounting Voucher View"
                
                # Ledger Entries (Simplified for Tally compatibility)
                # entry 1: Expense
                all_ledger = ET.SubElement(voucher, "ALLLEDGERENTRIES.LIST")
                ET.SubElement(all_ledger, "LEDGERNAME").text = r.get('category', 'Purchase')
                ET.SubElement(all_ledger, "ISDEEMEDPOSITIVE").text = "YES"
                ET.SubElement(all_ledger, "AMOUNT").text = f"-{r.get('totalAmount', 0)}"

            xml_str = ET.tostring(envelope, 'utf-8')
            pretty_xml = minidom.parseString(xml_str).toprettyxml(indent="  ")
            output = io.BytesIO(pretty_xml.encode('utf-8'))
            return send_file(output, mimetype='application/xml', as_attachment=True, download_name='tally_import.xml')

        return jsonify({"success": False, "error": "Invalid format"}), 400

    except Exception as e:
        logger.error(f"Export Error: {str(e)}")
        return jsonify({"success": False, "error": "Failed to generate export file"}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)