"""
Slack Handler - Send escalations to Slack and handle responses
"""
import logging
import os
from datetime import datetime, timezone
from typing import Dict, Optional
import httpx

from config import Config

logger = logging.getLogger(__name__)


class SlackHandler:
    """Handle Slack integration for escalations"""
    
    def __init__(self):
        self.config = Config()
        self.token = self.config.SLACK_BOT_TOKEN
        self.channel_id = self.config.SLACK_CHANNEL_ID
        self.base_url = "https://slack.com/api"
        
        if not self.token:
            logger.warning("SLACK_BOT_TOKEN not configured - Slack integration disabled")
        if not self.channel_id:
            logger.warning("SLACK_CHANNEL_ID not configured - Slack integration disabled")
    
    @property
    def is_configured(self) -> bool:
        """Check if Slack is properly configured"""
        return bool(self.token and self.channel_id)
    
    async def send_escalation(self, escalation: Dict) -> Optional[str]:
        """
        Send an escalation to Slack channel.
        Returns the message timestamp (ts) for threading.
        """
        if not self.is_configured:
            logger.warning("Slack not configured, skipping escalation send")
            return None
        
        try:
            # Build the Slack message blocks
            blocks = self._build_escalation_blocks(escalation)
            
            # Get priority color
            priority = escalation.get('priority', 'medium')
            color = self.config.PRIORITY_COLORS.get(priority, '#808080')
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/chat.postMessage",
                    headers={
                        "Authorization": f"Bearer {self.token}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "channel": self.channel_id,
                        "text": f"🚨 New Escalation: Ticket #{escalation['ticket_id']}",
                        "blocks": blocks,
                        "attachments": [{
                            "color": color,
                            "blocks": []
                        }]
                    },
                    timeout=10.0
                )
                
                data = response.json()
                
                if data.get('ok'):
                    ts = data.get('ts')
                    logger.info(f"Sent escalation to Slack: {escalation['id']} (ts: {ts})")
                    return ts
                else:
                    logger.error(f"Slack API error: {data.get('error')}")
                    return None
                    
        except Exception as e:
            logger.error(f"Failed to send escalation to Slack: {e}")
            return None
    
    def _build_escalation_blocks(self, escalation: Dict) -> list:
        """Build Slack Block Kit blocks for an escalation"""
        
        # Priority indicator
        priority = escalation.get('priority', 'medium')
        priority_emoji = {
            'critical': '🔴',
            'high': '🟠',
            'medium': '🟡',
            'low': '🟢'
        }.get(priority, '⚪')
        
        created_at = escalation.get('created_at', '')
        if created_at:
            try:
                dt = datetime.fromisoformat(created_at.replace('Z', '+00:00'))
                created_at = dt.strftime('%b %d, %Y %I:%M %p UTC')
            except:
                pass
        
        blocks = [
            {
                "type": "header",
                "text": {
                    "type": "plain_text",
                    "text": f"🚨 ESCALATION {escalation['id']}",
                    "emoji": True
                }
            },
            {
                "type": "section",
                "fields": [
                    {
                        "type": "mrkdwn",
                        "text": f"*🎫 Original Ticket:*\n`{escalation['ticket_id']}`"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*{priority_emoji} Priority:*\n{priority.upper()}"
                    }
                ]
            },
            {
                "type": "section",
                "fields": [
                    {
                        "type": "mrkdwn",
                        "text": f"*👤 User:*\n{escalation['user_name']} (@{escalation.get('username') or 'N/A'})"
                    },
                    {
                        "type": "mrkdwn",
                        "text": f"*🆔 Telegram ID:*\n`{escalation['user_id']}`"
                    }
                ]
            },
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*⚠️ Reason:*\n{escalation['reason_label']}"
                }
            },
            {"type": "divider"}
        ]
        
        # Add context if provided
        context = escalation.get('context')
        if context and context.lower() != 'skip':
            blocks.append({
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": f"*📝 Additional Context:*\n>{context}"
                }
            })
            blocks.append({"type": "divider"})
        
        # Add timestamp and action buttons
        blocks.extend([
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": f"⏰ Submitted: {created_at}"
                    }
                ]
            },
            {
                "type": "actions",
                "elements": [
                    {
                        "type": "button",
                        "text": {
                            "type": "plain_text",
                            "text": "💬 Respond",
                            "emoji": True
                        },
                        "style": "primary",
                        "action_id": f"respond_{escalation['id']}"
                    },
                    {
                        "type": "button",
                        "text": {
                            "type": "plain_text",
                            "text": "👤 Assign to Me",
                            "emoji": True
                        },
                        "action_id": f"assign_{escalation['id']}"
                    },
                    {
                        "type": "button",
                        "text": {
                            "type": "plain_text",
                            "text": "✅ Mark Resolved",
                            "emoji": True
                        },
                        "style": "danger",
                        "action_id": f"resolve_{escalation['id']}"
                    }
                ]
            }
        ])
        
        return blocks
    
    async def send_thread_reply(self, thread_ts: str, message: str, responder: str = None) -> bool:
        """Send a reply in a Slack thread"""
        if not self.is_configured:
            return False
        
        try:
            text = message
            if responder:
                text = f"*{responder}:*\n{message}"
            
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/chat.postMessage",
                    headers={
                        "Authorization": f"Bearer {self.token}",
                        "Content-Type": "application/json"
                    },
                    json={
                        "channel": self.channel_id,
                        "thread_ts": thread_ts,
                        "text": text
                    },
                    timeout=10.0
                )
                
                data = response.json()
                return data.get('ok', False)
                
        except Exception as e:
            logger.error(f"Failed to send Slack thread reply: {e}")
            return False
    
    async def update_escalation_status(self, thread_ts: str, status: str, resolved_by: str = None) -> bool:
        """Update the escalation message with new status"""
        if not self.is_configured:
            return False
        
        # For now, just add a reply to the thread
        status_messages = {
            'in_progress': f"📋 Status updated to *In Progress*" + (f" by {resolved_by}" if resolved_by else ""),
            'resolved': f"✅ *Resolved*" + (f" by {resolved_by}" if resolved_by else "")
        }
        
        message = status_messages.get(status, f"Status: {status}")
        return await self.send_thread_reply(thread_ts, message)
    
    async def test_connection(self) -> bool:
        """Test the Slack connection"""
        if not self.is_configured:
            return False
        
        try:
            async with httpx.AsyncClient() as client:
                response = await client.post(
                    f"{self.base_url}/auth.test",
                    headers={
                        "Authorization": f"Bearer {self.token}",
                        "Content-Type": "application/json"
                    },
                    timeout=10.0
                )
                
                data = response.json()
                if data.get('ok'):
                    logger.info(f"Slack connected as: {data.get('user')}")
                    return True
                else:
                    logger.error(f"Slack auth failed: {data.get('error')}")
                    return False
                    
        except Exception as e:
            logger.error(f"Slack connection test failed: {e}")
            return False
