"""
Support Escalation Bot - Configuration
"""
import os
from typing import List, Dict


class Config:
    """Bot configuration"""
    
    # Telegram Bot Token
    TELEGRAM_BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN', '')
    
    # Slack Configuration
    SLACK_BOT_TOKEN = os.getenv('SLACK_BOT_TOKEN', '')  # xoxb-...
    SLACK_CHANNEL_ID = os.getenv('SLACK_CHANNEL_ID', '')  # Channel for escalations
    SLACK_SIGNING_SECRET = os.getenv('SLACK_SIGNING_SECRET', '')
    
    # Allowed Telegram Groups (where /escalate command works)
    # Leave empty to allow all groups, or specify group IDs
    ALLOWED_GROUP_IDS: List[int] = [
        int(x) for x in os.getenv('ALLOWED_GROUP_IDS', '').split(',') if x.strip()
    ]
    
    # Support Contact (shown when user doesn't have a ticket)
    SUPPORT_EMAIL = os.getenv('SUPPORT_EMAIL', 'support@mudrex.com')
    SUPPORT_URL = os.getenv('SUPPORT_URL', 'https://support.mudrex.com')
    
    # Ticket Number Pattern (regex to validate ticket format)
    # Examples: TICKET-12345, #12345, MUD-12345
    TICKET_PATTERN = r'(?:TICKET-?|MUD-?|#)?(\d{4,10})'
    
    # Auto-delete command messages in group (seconds, 0 to disable)
    AUTO_DELETE_SECONDS = 5
    
    # Escalation Reasons
    ESCALATION_REASONS: List[Dict] = [
        {
            "id": "no_response",
            "label": "⏰ No response for 48+ hours",
            "emoji": "⏰",
            "priority": "high"
        },
        {
            "id": "unsatisfied",
            "label": "😕 Unsatisfied with response",
            "emoji": "😕",
            "priority": "medium"
        },
        {
            "id": "urgent",
            "label": "🚨 Urgent / Time-sensitive",
            "emoji": "🚨",
            "priority": "critical"
        },
        {
            "id": "other",
            "label": "📋 Other reason",
            "emoji": "📋",
            "priority": "medium"
        },
    ]
    
    # Priority Colors for Slack
    PRIORITY_COLORS = {
        "critical": "#FF0000",  # Red
        "high": "#FFA500",      # Orange
        "medium": "#FFFF00",    # Yellow
        "low": "#00FF00",       # Green
    }
    
    # Response timeout (hours) - for SLA tracking
    RESPONSE_SLA_HOURS = 24
    
    # Data Storage
    DATA_DIR = os.getenv('DATA_DIR', 'data')
    ESCALATIONS_FILE = os.path.join(DATA_DIR, 'escalations.json')
    
    # Logging
    LOG_DIR = os.getenv('LOG_DIR', 'logs')
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')
    
    # Bot Messages
    MESSAGES = {
        "group_response": "📩 Check your DMs for escalation support.",
        
        "dm_welcome": """🚨 <b>Escalation Request</b>

Please provide your <b>existing support ticket number</b>.

Example: <code>TICKET-12345</code> or <code>#12345</code>

━━━━━━━━━━━━━━━━━━━━━━━━━━━━
ℹ️ <b>Don't have a ticket yet?</b>
Please contact {support_email} first.
Escalations are for existing unresolved tickets.""",
        
        "invalid_ticket": """❌ That doesn't look like a valid ticket number.

Please enter your ticket number in this format:
<code>TICKET-12345</code> or just <code>12345</code>

Need help? Contact {support_email}""",
        
        "ticket_received": """✅ <b>Ticket #{ticket_id} received.</b>

Why are you escalating this ticket?""",
        
        "ask_context": """📝 <b>Any additional context for our team?</b>

Describe what's happening and what you've already tried.

<i>(or type "skip" if you have nothing to add)</i>""",
        
        "escalation_submitted": """✅ <b>Escalation Submitted!</b>

📋 <b>Summary:</b>
• Ticket: #{ticket_id}
• Reason: {reason}
• Status: <b>Pending Review</b>

Our team will prioritize this and respond in this DM within {sla_hours} hours.""",
        
        "escalation_received": """💬 <b>Update on your escalation:</b>

{message}

━━━━━━━━━━━━━━━━━━━━━━
Is this resolved?""",
        
        "already_pending": """⚠️ You already have a pending escalation for ticket #{ticket_id}.

Our team is reviewing it. You'll receive a response here soon.

Want to add more information? Just type your message.""",
        
        "cooldown": """⏳ Please wait before submitting another escalation.

You can submit a new escalation in {minutes} minutes.""",
        
        "start_dm": """👋 <b>Support Escalation Bot</b>

Use /escalate in the community group to escalate an existing support ticket.

This ensures your escalation is properly tracked and prioritized.""",
    }
