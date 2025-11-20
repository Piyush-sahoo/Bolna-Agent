
import os
import time
import logging
import asyncio
from typing import List, Dict
from dotenv import load_dotenv
import requests
import gspread
from google.oauth2.service_account import Credentials
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
load_dotenv()

# Configuration
BOLNA_API_KEY = os.getenv('BOLNA_API_KEY')
BOLNA_AGENT_ID = os.getenv('BOLNA_AGENT_ID')
BOLNA_FROM_PHONE = os.getenv('BOLNA_FROM_PHONE')
GOOGLE_SHEETS_CREDENTIALS_PATH = os.getenv('GOOGLE_SHEETS_CREDENTIALS_PATH')
GOOGLE_SHEET_ID = os.getenv('GOOGLE_SHEET_ID')
CONCURRENCY_LIMIT = int(os.getenv('CONCURRENCY_LIMIT', 2))
CALLS_PER_SECOND = float(os.getenv('CALLS_PER_SECOND', 1))
USE_WEBHOOK = os.getenv('USE_WEBHOOK', 'false').lower() == 'true'

# Bolna API endpoints
BOLNA_BASE_URL = 'https://api.bolna.ai'
BOLNA_CALL_ENDPOINT = f'{BOLNA_BASE_URL}/call'


class RateLimitedCallTrigger:
    """Triggers Bolna calls with concurrency and rate limiting"""
    
    def __init__(self):
        """Initialize the call trigger"""
        self.validate_config()
        self.sheets_client = self.setup_google_sheets()
        self.worksheet = None
        self.active_calls = 0
        self.last_call_time = 0
        
    def validate_config(self):
        """Validate that all required configuration is present"""
        required_vars = {
            'BOLNA_API_KEY': BOLNA_API_KEY,
            'BOLNA_AGENT_ID': BOLNA_AGENT_ID,
            'GOOGLE_SHEETS_CREDENTIALS_PATH': GOOGLE_SHEETS_CREDENTIALS_PATH,
            'GOOGLE_SHEET_ID': GOOGLE_SHEET_ID
        }
        
        missing = [key for key, value in required_vars.items() if not value]
        if missing:
            raise ValueError(f"Missing required configuration: {', '.join(missing)}")
        
        # BOLNA_FROM_PHONE is optional
        if not BOLNA_FROM_PHONE:
            logger.info("ℹ BOLNA_FROM_PHONE not set - using Bolna's default number")
        
        logger.info("✓ Configuration validated successfully")
        logger.info(f"  Concurrency Limit: {CONCURRENCY_LIMIT} simultaneous calls")
        logger.info(f"  Rate Limit: {CALLS_PER_SECOND} calls/second")
        logger.info(f"  Webhook Mode: {'Enabled' if USE_WEBHOOK else 'Disabled (polling)'}")
    
    def setup_google_sheets(self) -> gspread.Client:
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
    
    def open_worksheet(self, worksheet_name: str = None) -> gspread.Worksheet:
        """Open a specific worksheet in the Google Sheet"""
        try:
            spreadsheet = self.sheets_client.open_by_key(GOOGLE_SHEET_ID)
            
            if worksheet_name:
                self.worksheet = spreadsheet.worksheet(worksheet_name)
            else:
                self.worksheet = spreadsheet.sheet1
            
            logger.info(f"✓ Opened worksheet: {self.worksheet.title}")
            return self.worksheet
            
        except Exception as e:
            logger.error(f"Failed to open worksheet: {e}")
            raise
    
    def apply_rate_limit(self):
        """Apply rate limiting (calls per second)"""
        if CALLS_PER_SECOND <= 0:
            return
        
        min_interval = 1.0 / CALLS_PER_SECOND
        current_time = time.time()
        time_since_last_call = current_time - self.last_call_time
        
        if time_since_last_call < min_interval:
            sleep_time = min_interval - time_since_last_call
            logger.info(f"⏱️  Rate limiting: waiting {sleep_time:.2f}s")
            time.sleep(sleep_time)
        
        self.last_call_time = time.time()
    
    def make_bolna_call(self, recipient_phone: str, user_data: Dict = None) -> tuple:
        """
        Trigger a Bolna AI call
        
        Args:
            recipient_phone: Phone number to call (E.164 format)
            user_data: Optional custom variables for the agent
            
        Returns:
            (execution_id, success) tuple
        """
        try:
            # Apply rate limiting
            self.apply_rate_limit()
            
            headers = {
                'Authorization': f'Bearer {BOLNA_API_KEY}',
                'Content-Type': 'application/json'
            }
            
            payload = {
                'agent_id': BOLNA_AGENT_ID,
                'recipient_phone_number': recipient_phone
            }
            
            # Only include from_phone_number if specified
            if BOLNA_FROM_PHONE:
                payload['from_phone_number'] = BOLNA_FROM_PHONE
            
            if user_data:
                payload['user_data'] = user_data
            
            logger.info(f"📞 Initiating call to {recipient_phone}...")
            response = requests.post(
                BOLNA_CALL_ENDPOINT,
                headers=headers,
                json=payload,
                timeout=30
            )
            
            response.raise_for_status()
            data = response.json()
            
            execution_id = data.get('execution_id')
            status = data.get('status')
            
            logger.info(f"✓ Call initiated - Execution ID: {execution_id}, Status: {status}")
            return execution_id, True
            
        except requests.exceptions.RequestException as e:
            logger.error(f"Failed to make Bolna call: {e}")
            if hasattr(e, 'response') and e.response is not None:
                logger.error(f"Response: {e.response.text}")
            return None, False
    
    def monitor_call_status(self, execution_id: str, phone_number: str) -> str:
        """
        Monitor call status in real-time until completion
        Polls every 5 seconds and displays status updates
        
        Returns final status
        """
        terminal_statuses = {
            'completed', 'call-disconnected', 'failed', 'canceled', 
            'stopped', 'error', 'no-answer', 'busy', 'balance-low'
        }
        
        headers = {
            'Authorization': f'Bearer {BOLNA_API_KEY}',
            'Content-Type': 'application/json'
        }
        
        url = f'{BOLNA_BASE_URL}/executions/{execution_id}'
        last_status = None
        
        logger.info(f"📊 Monitoring call progress for {phone_number}...")
        
        while True:
            try:
                response = requests.get(url, headers=headers, timeout=30)
                response.raise_for_status()
                data = response.json()
                
                current_status = data.get('status', 'unknown')
                
                # Only log if status changed
                if current_status != last_status:
                    if current_status == 'queued':
                        logger.info(f"  ⏳ Status: queued")
                    elif current_status == 'initiated':
                        logger.info(f"  📞 Status: initiated (dialing...)")
                    elif current_status == 'ringing':
                        logger.info(f"  📳 Status: ringing")
                    elif current_status == 'in-progress':
                        logger.info(f"  🗣️  Status: in-progress (call active)")
                    elif current_status == 'call-disconnected':
                        logger.info(f"  📴 Status: call-disconnected")
                    elif current_status == 'completed':
                        duration = data.get('conversation_duration', 0)
                        cost = data.get('total_cost', 0)
                        logger.info(f"  ✅ Status: completed (Duration: {duration}s, Cost: ${cost/100:.2f})")
                    elif current_status in ['no-answer', 'busy']:
                        logger.info(f"  ❌ Status: {current_status}")
                    elif current_status in ['failed', 'error', 'stopped']:
                        error_msg = data.get('error_message', 'No error message')
                        logger.info(f"  ❌ Status: {current_status} - {error_msg}")
                    else:
                        logger.info(f"  ℹ️  Status: {current_status}")
                    
                    last_status = current_status
                
                # Check if call is complete
                if current_status in terminal_statuses:
                    logger.info(f"📊 Call monitoring complete for {phone_number}")
                    return current_status
                
                # Wait 5 seconds before next poll
                time.sleep(5)
                
            except requests.exceptions.RequestException as e:
                logger.error(f"Error monitoring call: {e}")
                time.sleep(5)  # Wait and retry
            except KeyboardInterrupt:
                logger.info(f"\n⚠️  Monitoring stopped by user")
                return last_status or 'unknown'
    

    def mark_call_initiated(self, row_index: int, execution_id: str):
        """Mark a call as initiated in the sheet"""
        try:
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            # New structure: A=Phone, B=Property Company, C=Status, D-O=other fields
            # Only update Status column (C) when initiating
            updates = ['initiated']
            
            self.worksheet.update(values=[updates], range_name=f'C{row_index}:C{row_index}')
            logger.info(f"✓ Marked row {row_index} as initiated")
            
        except Exception as e:
            logger.error(f"Failed to mark call as initiated: {e}")


    
    def stop_all_queued_calls(self):
        """
        Stop all queued calls for the agent before starting new ones
        This prevents hitting concurrency limits
        """
        try:
            headers = {
                'Authorization': f'Bearer {BOLNA_API_KEY}',
                'Content-Type': 'application/json'
            }
            
            # First, stop all queued calls via agent endpoint
            url = f'{BOLNA_BASE_URL}/v2/agent/{BOLNA_AGENT_ID}/stop'
            
            logger.info("🛑 Stopping all queued calls for agent...")
            response = requests.post(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            stopped_executions = data.get('stopped_executions', [])
            
            if stopped_executions:
                logger.info(f"✓ Stopped {len(stopped_executions)} queued call(s)")
                for exec_id in stopped_executions:
                    logger.info(f"  - {exec_id}")
            else:
                logger.info("✓ No queued calls to stop")
            
            return True
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"Failed to stop queued calls (continuing anyway): {e}")
            return False
    
    def stop_individual_call(self, execution_id: str):
        """
        Stop a specific call by execution ID
        Works for calls with status: queued, scheduled, or in-progress
        """
        try:
            headers = {
                'Authorization': f'Bearer {BOLNA_API_KEY}',
                'Content-Type': 'application/json'
            }
            
            url = f'{BOLNA_BASE_URL}/call/{execution_id}/stop'
            
            response = requests.post(url, headers=headers, timeout=30)
            response.raise_for_status()
            
            data = response.json()
            status = data.get('status', 'unknown')
            logger.info(f"  ✓ Stopped call {execution_id}: {status}")
            return True
            
        except requests.exceptions.RequestException as e:
            logger.warning(f"  ✗ Failed to stop {execution_id}: {e}")
            return False

    
    def process_calls_with_concurrency(self):
        """
        Process all calls with concurrency and rate limiting
        
        This triggers calls respecting:
        - Concurrency limit (max simultaneous calls)
        - Rate limit (calls per second)
        - Webhook mode (no polling needed)
        """
        logger.info("=" * 60)
        logger.info("Starting Bolna AI Call Trigger (Webhook Mode)")
        logger.info("=" * 60)
        
        # Stop all queued calls first to avoid concurrency issues
        self.stop_all_queued_calls()
        logger.info("")
        
        # Open the worksheet
        self.open_worksheet()
        
        # Get all data from the sheet (including property_company)
        all_values = self.worksheet.get_all_values()
        
        if len(all_values) < 2:
            logger.warning("No data found in the sheet")
            return
        
        # Skip header row and process data rows
        data_rows = []
        for idx, row in enumerate(all_values[1:], start=2):
            phone_number = row[0] if len(row) > 0 else ''
            property_company = row[1] if len(row) > 1 else ''
            
            if phone_number and phone_number.strip():
                data_rows.append({
                    'phone': phone_number.strip(),
                    'property_company': property_company.strip() if property_company else '99acres',
                    'row_index': idx
                })
        
        total_calls = len(data_rows)
        logger.info(f"Found {total_calls} phone number(s) to process")
        logger.info("")
        
        successful_calls = 0
        failed_calls = 0
        
        # Process calls in batches based on concurrency limit
        for i in range(0, total_calls, CONCURRENCY_LIMIT):
            batch = data_rows[i:i + CONCURRENCY_LIMIT]
            batch_num = (i // CONCURRENCY_LIMIT) + 1
            total_batches = (total_calls + CONCURRENCY_LIMIT - 1) // CONCURRENCY_LIMIT
            
            logger.info(f"📦 Processing batch {batch_num}/{total_batches} ({len(batch)} calls)")
            
            for call_data in batch:
                phone_number = call_data['phone']
                property_company = call_data['property_company']
                row_index = call_data['row_index']
                
                logger.info(f"\n--- Row {row_index}: {phone_number} (Company: {property_company}) ---")
                
                # Prepare user_data with property_company
                user_data = {
                    'property_company': property_company
                }
                
                # Make the call with user_data
                execution_id, success = self.make_bolna_call(phone_number, user_data=user_data)
                
                if success and execution_id:
                    # Mark as initiated in sheet
                    self.mark_call_initiated(row_index, execution_id)
                    
                    # Monitor call status in real-time
                    final_status = self.monitor_call_status(execution_id, phone_number)
                    logger.info(f"✓ Call completed with status: {final_status}")
                    
                    successful_calls += 1
                else:
                    logger.error(f"❌ Failed to initiate call for {phone_number}")
                    failed_calls += 1
            
            # Small delay between batches
            if i + CONCURRENCY_LIMIT < total_calls:
                logger.info(f"\n⏸️  Batch complete, preparing next batch...")
                time.sleep(1)
        
        # Summary
        logger.info("\n" + "=" * 60)
        logger.info("Call Triggering Complete!")
        logger.info(f"  Total: {total_calls}")
        logger.info(f"  Successful: {successful_calls}")
        logger.info(f"  Failed: {failed_calls}")
        
        if USE_WEBHOOK:
            logger.info("")
            logger.info("🔔 Webhook mode enabled:")
            logger.info("   Results will be updated automatically when calls complete")
            logger.info("   Make sure your webhook server is running!")
        else:
            logger.info("")
            logger.info("⚠️  Webhook mode disabled:")
            logger.info("   Run the polling script to update results")
        
        logger.info("=" * 60)


def main():
    """Main entry point"""
    try:
        trigger = RateLimitedCallTrigger()
        trigger.process_calls_with_concurrency()
        
    except KeyboardInterrupt:
        logger.info("\n\nProcess interrupted by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}", exc_info=True)
        raise


if __name__ == '__main__':
    main()
