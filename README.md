# Bolna AI + Google Sheets Integration

Real-time property verification system using Bolna AI voice calls with Google Sheets integration. Features webhook-based updates, automated data extraction, and live call monitoring.

[![Python](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://www.python.org/)
[![Bolna AI](https://img.shields.io/badge/Bolna-AI-green.svg)](https://bolna.ai/)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

---

## Features

- **Real-time webhooks** - Instant call status updates via Flask server
- **Data extraction** - Automatically extracts property details in English
- **Live monitoring** - Track call progress (queued → ringing → in-progress → completed)
- **Rate limiting** - Configurable concurrency and calls-per-second controls
- **Property verification** - Purpose-built for real estate verification workflows
- **Custom variables** - Personalize calls with dynamic data from Google Sheets
- **Comprehensive logging** - Full audit trail of all call activities

---

## Quick Start

### 1. Install
```bash
pip install -r requirements.txt
```

### 2. Configure
```bash
cp .env.example .env
# Add your Bolna API key, agent ID, and Google credentials
```

### 3. Set Up Google Sheet
Import `sample_data.csv` as your template and share with your service account email.

### 4. Start Webhook Server
```bash
# Terminal 1: Start Flask server
python webhook_server.py

# Terminal 2: Expose with ngrok
ngrok http 5000
```

### 5. Configure Bolna
- Add agent prompt from `IMPROVED_AGENT_PROMPT.md`
- Add extraction prompt from `EXTRACTION_PROMPT.md`
- Set webhook URL to your ngrok URL + `/webhook/bolna`

### 6. Trigger Calls
```bash
python trigger_calls.py
```

See [QUICK_START.md](QUICK_START.md) for detailed setup instructions.

---

## How It Works

```
Google Sheet → trigger_calls.py → Bolna API → AI Call
                                        ↓
                                   Webhook Event
                                        ↓
                              webhook_server.py
                                        ↓
                              Google Sheet (Updated)
```

1. **Trigger**: Script reads phone numbers from Google Sheet
2. **Call**: Bolna AI makes the call with your configured agent
3. **Extract**: AI extracts property details during conversation
4. **Update**: Webhook receives data and updates Google Sheet in real-time

---

## Google Sheet Structure

| Column | Name | Description |
|--------|------|-------------|
| A | Phone Number | E.164 format (e.g., +919148227303) |
| B | Property Company | Company name sent to agent |
| C-N | Call Results | Auto-filled: status, cost, transcript, extracted data |

**Extracted Data** (Columns H-N):
- Customer Name (English)
- User Type (owner/broker/other)
- Call Outcome (completed/incomplete/rejected_broker)
- Property Address (JSON with 9 fields)
- Property Configuration (JSON with 6 fields)
- Property Verified (true/false)

---

## Use Case: Property Verification

**Agent**: Arya from 99acres  
**Purpose**: Verify property listings and identify property owners

**Flow**:
1. Greet caller and ask for name
2. Determine if they're the property owner or a broker
3. If broker → politely decline and end call
4. If owner → collect detailed property information
5. Extract and save all data to Google Sheet

**Data Collected**:
- **Address**: Flat number, floor, building, street, sector, landmark, PIN code, city, state
- **Configuration**: Total rooms, bedrooms, bathrooms, kitchen, facing direction, balconies

All data is extracted in English, even if the conversation is in Hindi or mixed languages.

---

## Configuration

### Environment Variables
```env
BOLNA_API_KEY=your_api_key_here
BOLNA_AGENT_ID=your_agent_id_here
GOOGLE_SHEETS_CREDENTIALS_PATH=./credentials.json
GOOGLE_SHEET_ID=your_sheet_id_here
CONCURRENCY_LIMIT=2
CALLS_PER_SECOND=1
USE_WEBHOOK=true
WEBHOOK_PORT=5000
```

### Rate Limiting
- **Concurrency**: Maximum simultaneous active calls
- **CPS**: Calls triggered per second
- Automatically stops queued calls before starting new batch

---

## Example Output

### Terminal
```
--- Row 2: +919148227303 (Company: 99acres) ---
📞 Initiating call to +919148227303...
✓ Call initiated - Execution ID: abc123, Status: queued

📊 Monitoring call progress...
  ⏳ Status: queued
  📞 Status: initiated (dialing...)
  📳 Status: ringing
  🗣️  Status: in-progress (call active)
  📴 Status: call-disconnected
  ✅ Status: completed (Duration: 157s, Cost: $0.23)
```

### Google Sheet
```
| Phone | Company | Status | Cost | Customer Name | Property Address |
|-------|---------|--------|------|---------------|------------------|
| +9191 | 99acres | completed | $0.23 | Piyush | {"city":"Bangalore",...} |
```

---

## Documentation

- **[QUICK_START.md](QUICK_START.md)** - 5-minute setup guide
- **[WEBHOOK_SETUP.md](WEBHOOK_SETUP.md)** - Webhook configuration with ngrok
- **[CUSTOM_VARIABLES_GUIDE.md](CUSTOM_VARIABLES_GUIDE.md)** - Personalize calls with dynamic data
- **[CALLBACK_FEATURE_PLAN.md](CALLBACK_FEATURE_PLAN.md)** - Future callback/reschedule feature
- **[bolna-google-sheets-tutorial.mdx](bolna-google-sheets-tutorial.mdx)** - Complete tutorial

---

## Project Structure

```
├── trigger_calls.py              # Main script to trigger calls
├── webhook_server.py             # Flask webhook server
├── bolna_sheets_integration.py   # Polling-based alternative
├── stop_all_calls.py             # Utility to stop active calls
├── requirements.txt              # Python dependencies
├── sample_data.csv               # Google Sheet template
├── .env.example                  # Environment variables template
├── IMPROVED_AGENT_PROMPT.md      # Agent conversation prompt
├── EXTRACTION_PROMPT.md          # Data extraction configuration
└── docs/                         # Additional documentation
```

---

## Security

⚠️ **Never commit sensitive files:**
- `.env` - Contains API keys and credentials
- `*.json` - Google service account credentials
- `venv/` - Python virtual environment

These are excluded via `.gitignore`.

---

## Contributing

Contributions welcome! Please:
1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

---

## License

MIT License - See LICENSE file for details

---

## Acknowledgments

- **Bolna AI** - Voice AI platform ([bolna.ai](https://bolna.ai))
- **Google Sheets API** - Data storage and management
- **ngrok** - Secure tunneling for local webhook development

---

## Support

- 📖 Check [QUICK_START.md](QUICK_START.md) for setup help
- 📝 Review [documentation](docs/) for detailed guides
- 🐛 Report issues on GitHub

---

**Built for production use** • Demonstrates Bolna API integration, webhook implementation, and real-time data extraction
