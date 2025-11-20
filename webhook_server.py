import os
import logging
from datetime import datetime
from flask import Flask, request, jsonify
from dotenv import load_dotenv
import gspread
from google.oauth2.service_account import Credentials

# Load environment variables
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
GOOGLE_SHEETS_CREDENTIALS_PATH = os.getenv('GOOGLE_SHEETS_CREDENTIALS_PATH')
GOOGLE_SHEET_ID = os.getenv('GOOGLE_SHEET_ID')
WEBHOOK_PORT = int(os.getenv('WEBHOOK_PORT', 5000))

# Initialize Flask app
app = Flask(__name__)

# Initialize Google Sheets client
def setup_google_sheets():
    """Set up Google Sheets API client"""
    try:
        scopes = [
            'https://www.googleapis.com/auth/spreadsheets',
            'https://www.googleapis.com/auth/drive'
        ]
        
        credentials = Credentials.from_service_account_file(
            GOOGLE_SHEETS_CREDENTIALS_PATH,
            scopes=scopes
        )
        
        client = gspread.authorize(credentials)
        logger.info("✓ Google Sheets client initialized")
        return client
        
    except Exception as e:
        logger.error(f"Failed to initialize Google Sheets client: {e}")
        raise

# Global sheets client
sheets_client = setup_google_sheets()


def extract_call_results(execution_data):
    """Extract relevant information from execution data"""
    telephony_data = execution_data.get('telephony_data') or {}
    extracted_data = execution_data.get('extracted_data') or {}
    
    # Convert nested JSON to string for sheet storage
    import json
    property_address = extracted_data.get('property_address', {})
    property_config = extracted_data.get('property_configuration', {})
    
    return {
        'status': execution_data.get('status', 'unknown'),
        'duration': telephony_data.get('duration', 0),
        'conversation_time': execution_data.get('conversation_time', 0),
        'total_cost': execution_data.get('total_cost', 0),
        'transcript': execution_data.get('transcript', ''),
        'recording_url': telephony_data.get('recording_url', ''),
        'error_message': execution_data.get('error_message', ''),
        'answered_by_voicemail': execution_data.get('answered_by_voice_mail', False),
        'extracted_data': extracted_data,
        # Extracted fields for property verification
        'user_name': extracted_data.get('user_name', ''),
        'user_type': extracted_data.get('user_type', ''),
        'call_outcome': extracted_data.get('call_outcome', ''),
        'property_address': json.dumps(property_address) if property_address else '',
        'property_configuration': json.dumps(property_config) if property_config else '',
        'property_verified': extracted_data.get('property_verified', ''),
        'to_number': telephony_data.get('to_number', ''),
        'created_at': execution_data.get('created_at', ''),
        'updated_at': execution_data.get('updated_at', '')
    }


def find_phone_number_row(worksheet, phone_number):
    """Find the row index for a given phone number"""
    try:
        # Get all phone numbers from column A
        phone_numbers = worksheet.col_values(1)
        
        # Find matching row (1-indexed, skip header)
        for idx, number in enumerate(phone_numbers[1:], start=2):
            if number.strip() == phone_number.strip():
                return idx
        
        logger.warning(f"Phone number {phone_number} not found in sheet")
        return None
    except Exception as e:
        logger.error(f"Error finding phone number row: {e}")
        return None


def update_sheet_row(worksheet: gspread.Worksheet, row_index: int, results: dict) -> bool:
    """
    Update a row in the Google Sheet with call results
    
    Sheet columns:
    A: Phone Number
    B: Property Company
    C: Status
    D: Cost
    E: Transcript
    F: Recording URL
    G: Error
    H: Customer Name (extracted)
    I: User Type (extracted)
    J: Call Outcome (extracted)
    K: Property Address (JSON)
    L: Property Configuration (JSON)
    M: Property Verified (extracted)
    N: Notes
    """
    try:
        # Format cost as currency
        cost = results.get('total_cost', 0)
        cost_str = f"${cost/100:.2f}" if cost else "$0.00"
        
        # Prepare update values (columns C-N) - NO DURATION
        updates = [
            results.get('status', ''),
            cost_str,
            results.get('transcript', ''),
            results.get('recording_url', ''),
            results.get('error_message', ''),
            results.get('user_name', ''),  # This is Customer Name
            results.get('user_type', ''),
            results.get('call_outcome', ''),
            results.get('property_address', ''),
            results.get('property_configuration', ''),
            str(results.get('property_verified', '')),
            ''  # Notes column (empty for now)
        ]
        
        # Update columns C through N
        worksheet.update(values=[updates], range_name=f'C{row_index}:N{row_index}')
        
        logger.info(f"✓ Updated row {row_index} with call results and extracted property data")
        return True
        
    except Exception as e:
        logger.error(f"Failed to update sheet row {row_index}: {e}")
        return False

@app.route('/webhook/bolna', methods=['POST'])
def bolna_webhook():
    """
    Webhook endpoint for Bolna call completion notifications
    
    Bolna sends a POST request here when a call completes with the full execution data
    """
    try:
        # Get the webhook payload
        execution_data = request.json
        
        if not execution_data:
            logger.warning("Received empty webhook payload")
            return jsonify({'error': 'Empty payload'}), 400
        
        # Log the webhook event
        execution_id = execution_data.get('id', 'unknown')
        status = execution_data.get('status', 'unknown')
        logger.info(f"📞 Webhook received - Execution ID: {execution_id}, Status: {status}")
        
        # Only process terminal statuses (completed, failed, etc.)
        # Ignore intermediate statuses (initiated, ringing, in-progress)
        terminal_statuses = {
            'completed', 'call-disconnected', 'failed', 'canceled', 
            'stopped', 'error', 'no-answer', 'busy', 'balance-low'
        }
        
        if status not in terminal_statuses:
            logger.info(f"ℹ️  Skipping intermediate status: {status}")
            return jsonify({'status': 'acknowledged', 'message': 'Intermediate status ignored'}), 200
        
        # Extract call results
        results = extract_call_results(execution_data)
        
        # Get phone number from telephony_data or execution_data
        telephony_data = execution_data.get('telephony_data') or {}
        phone_number = telephony_data.get('to_number')
        
        if not phone_number:
            logger.warning("No phone number in webhook payload")
            return jsonify({'error': 'No phone number'}), 400
        
        # Open the worksheet
        spreadsheet = sheets_client.open_by_key(GOOGLE_SHEET_ID)
        worksheet = spreadsheet.sheet1
        
        # Find the row for this phone number
        row_index = find_phone_number_row(worksheet, phone_number)
        
        if not row_index:
            logger.warning(f"Could not find row for phone number: {phone_number}")
            return jsonify({'warning': 'Phone number not found in sheet'}), 200
        
        # Update the sheet
        success = update_sheet_row(worksheet, row_index, results)
        
        if success:
            logger.info(f"✓ Successfully processed webhook for {phone_number}")
            return jsonify({
                'status': 'success',
                'execution_id': execution_id,
                'phone_number': phone_number,
                'row_updated': row_index
            }), 200
        else:
            return jsonify({'error': 'Failed to update sheet'}), 500
        
    except Exception as e:
        logger.error(f"Error processing webhook: {e}", exc_info=True)
        return jsonify({'error': str(e)}), 500


@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now().isoformat(),
        'service': 'Bolna Webhook Server'
    }), 200


@app.route('/', methods=['GET'])
def index():
    """Root endpoint"""
    return jsonify({
        'service': 'Bolna AI + Google Sheets Webhook Server',
        'version': '1.0',
        'endpoints': {
            'webhook': '/webhook/bolna (POST)',
            'health': '/health (GET)'
        }
    }), 200


if __name__ == '__main__':
    logger.info("=" * 60)
    logger.info("Starting Bolna Webhook Server")
    logger.info(f"Port: {WEBHOOK_PORT}")
    logger.info(f"Google Sheet ID: {GOOGLE_SHEET_ID}")
    logger.info("=" * 60)
    logger.info("")
    logger.info("🔗 To expose this server with ngrok, run:")
    logger.info(f"   ngrok http {WEBHOOK_PORT}")
    logger.info("")
    logger.info("Then add the ngrok URL to your Bolna agent webhook configuration:")
    logger.info("   https://your-ngrok-url.ngrok.io/webhook/bolna")
    logger.info("")
    logger.info("=" * 60)
    
    # Run the Flask app
    app.run(
        host='0.0.0.0',
        port=WEBHOOK_PORT,
        debug=False
    )
