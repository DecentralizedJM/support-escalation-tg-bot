# Support Escalation Bot 🎫

A Telegram bot that allows community members to escalate existing support tickets to your team via Slack.

## Flow

```
1. USER: /escalate (in group)
   ↓
2. BOT: "Check your DMs" (auto-deletes)
   ↓
3. BOT (DM): "Enter your ticket number"
   ↓
4. USER: TICKET-12345
   ↓
5. BOT: "Why are you escalating?" [buttons]
   ↓
6. USER: [clicks reason]
   ↓
7. BOT: "Any additional context?"
   ↓
8. USER: "Been waiting 5 days..."
   ↓
9. → SLACK: Escalation posted with all details
   ↓
10. TEAM: Responds in Slack thread
    ↓
11. USER: Gets response in Telegram DM
```

## Features

- ✅ **Privacy-first**: No sensitive info shared in group
- ✅ **Ticket required**: Must have existing support ticket
- ✅ **Categorized reasons**: No response, unsatisfied, urgent, other
- ✅ **Slack integration**: Rich message with action buttons
- ✅ **Two-way sync**: Team responses forwarded to user
- ✅ **Auto-cleanup**: Group messages auto-delete

## Setup

### 1. Create Telegram Bot

1. Message [@BotFather](https://t.me/BotFather)
2. `/newbot` → follow prompts
3. Save the bot token

### 2. Create Slack App

1. Go to [api.slack.com/apps](https://api.slack.com/apps)
2. Create New App → From scratch
3. Add Bot Token Scopes:
   - `chat:write`
   - `channels:read`
   - `users:read`
4. Install to Workspace
5. Copy the Bot User OAuth Token (`xoxb-...`)
6. Create a channel for escalations, copy the Channel ID

### 3. Configure Environment

```bash
cp .env.example .env
# Edit .env with your tokens
```

### 4. Run Locally

```bash
pip install -r requirements.txt
python escalation_bot.py
```

### 5. Deploy to Railway

```bash
# Push to GitHub first
railway login
railway init
railway up
```

Set environment variables in Railway dashboard:
- `TELEGRAM_BOT_TOKEN`
- `SLACK_BOT_TOKEN`
- `SLACK_CHANNEL_ID`

## Configuration

| Variable | Description | Required |
|----------|-------------|----------|
| `TELEGRAM_BOT_TOKEN` | Bot token from BotFather | ✅ |
| `SLACK_BOT_TOKEN` | Slack bot OAuth token | ✅ |
| `SLACK_CHANNEL_ID` | Channel for escalations | ✅ |
| `ALLOWED_GROUP_IDS` | Restrict to specific groups | ❌ |
| `SUPPORT_EMAIL` | Shown to users without tickets | ❌ |

## Escalation Reasons

Configurable in `config.py`:

```python
ESCALATION_REASONS = [
    {"id": "no_response", "label": "⏰ No response for 48+ hours", "priority": "high"},
    {"id": "unsatisfied", "label": "😕 Unsatisfied with response", "priority": "medium"},
    {"id": "urgent", "label": "🚨 Urgent / Time-sensitive", "priority": "critical"},
    {"id": "other", "label": "📋 Other reason", "priority": "medium"},
]
```

## Slack Message Example

```
┌─────────────────────────────────────────────────────────┐
│ 🚨 ESCALATION ESC-20251211-0001               🔴 CRITICAL│
├─────────────────────────────────────────────────────────┤
│ 🎫 Original Ticket: 12345                               │
│ 👤 User: John Doe (@johndoe)                            │
│ 🆔 Telegram ID: 123456789                               │
│ ⚠️ Reason: No response for 48+ hours                    │
├─────────────────────────────────────────────────────────┤
│ 📝 Additional Context:                                  │
│ > Been waiting 5 days, sent 2 follow-ups...             │
├─────────────────────────────────────────────────────────┤
│ [💬 Respond] [👤 Assign to Me] [✅ Mark Resolved]       │
└─────────────────────────────────────────────────────────┘
```

## License

MIT
