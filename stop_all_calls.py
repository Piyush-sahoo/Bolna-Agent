
import os
import requests
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

BOLNA_API_KEY = os.getenv('BOLNA_API_KEY')
BOLNA_AGENT_ID = os.getenv('BOLNA_AGENT_ID')
BOLNA_BASE_URL = 'https://api.bolna.ai'

def stop_all_agent_calls():
    """Stop all queued calls for the agent using the bulk endpoint"""
    try:
        headers = {
            'Authorization': f'Bearer {BOLNA_API_KEY}',
            'Content-Type': 'application/json'
        }
        
        url = f'{BOLNA_BASE_URL}/v2/agent/{BOLNA_AGENT_ID}/stop'
        
        print("🛑 Stopping all queued calls for agent...")
        response = requests.post(url, headers=headers, timeout=30)
        response.raise_for_status()
        
        data = response.json()
        stopped_executions = data.get('stopped_executions', [])
        
        if stopped_executions:
            print(f"✓ Stopped {len(stopped_executions)} queued call(s)")
            for exec_id in stopped_executions:
                print(f"  - {exec_id}")
        else:
            print("✓ No queued calls to stop")
        
        return stopped_executions
        
    except Exception as e:
        print(f"✗ Failed to stop agent calls: {e}")
        return []

print("=" * 60)
print("Stop All Active Calls")
print("=" * 60)
print()

# Stop all queued calls via agent endpoint
stopped = stop_all_agent_calls()

print()
print("=" * 60)
print(f"Done! Stopped {len(stopped)} call(s)")
print("=" * 60)
print()
print("✓ You can now run trigger_calls.py")
