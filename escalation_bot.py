"""
Support Escalation Bot - Main Telegram Bot
"""
import asyncio
import logging
import os
import re
import sys
from datetime import datetime, timezone
from typing import Optional, Dict, List
import httpx
from dotenv import load_dotenv

from config import Config
from escalation_store import EscalationStore
from slack_handler import SlackHandler

load_dotenv()

# Setup logging
os.makedirs("logs", exist_ok=True)
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('logs/bot.log')
    ]
)
logger = logging.getLogger(__name__)


class EscalationBot:
    """Telegram bot for support escalations"""
    
    def __init__(self):
        self.token = os.getenv('TELEGRAM_BOT_TOKEN', '')
        
        if not self.token:
            logger.error("Missing TELEGRAM_BOT_TOKEN!")
            sys.exit(1)
        
        self.config = Config()
        self.store = EscalationStore()
        self.slack = SlackHandler()
        
        self.running = True
        self.offset = 0
        self.bot_user_id = None
        
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(35.0),
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5)
        )
        
        # Compile ticket pattern
        self.ticket_pattern = re.compile(self.config.TICKET_PATTERN, re.IGNORECASE)
        
        logger.info("🎫 Support Escalation Bot initialized")
    
    async def start(self):
        """Start the bot"""
        logger.info("🚀 Support Escalation Bot starting...")
        
        # Test Slack connection
        if self.slack.is_configured:
            if await self.slack.test_connection():
                logger.info("✅ Slack connection verified")
            else:
                logger.warning("⚠️ Slack connection failed - escalations won't be sent to Slack")
        
        # Get bot info
        bot_info = await self._get_bot_info()
        if bot_info:
            self.bot_user_id = bot_info.get('id')
            logger.info(f"Bot: @{bot_info.get('username', 'unknown')} (ID: {self.bot_user_id})")
        
        # Start polling
        await self._poll_updates()
    
    async def _get_bot_info(self) -> Optional[Dict]:
        """Get bot information"""
        try:
            url = f"https://api.telegram.org/bot{self.token}/getMe"
            response = await self.client.get(url, timeout=10.0)
            data = response.json()
            if data.get('ok'):
                return data.get('result')
        except Exception as e:
            logger.error(f"Failed to get bot info: {e}")
        return None
    
    async def _poll_updates(self):
        """Poll for updates"""
        logger.info("Starting update polling...")
        
        while self.running:
            try:
                url = f"https://api.telegram.org/bot{self.token}/getUpdates"
                params = {
                    'offset': self.offset,
                    'timeout': 30,
                    'allowed_updates': ['message', 'callback_query']
                }
                
                response = await self.client.get(url, params=params, timeout=35.0)
                data = response.json()
                
                if data.get('ok'):
                    updates = data.get('result', [])
                    for update in updates:
                        self.offset = update['update_id'] + 1
                        await self._handle_update(update)
                else:
                    logger.error(f"API error: {data}")
                    await asyncio.sleep(5)
                    
            except httpx.TimeoutException:
                continue
            except Exception as e:
                logger.error(f"Polling error: {e}")
                await asyncio.sleep(5)
    
    async def _handle_update(self, update: Dict):
        """Handle incoming update"""
        try:
            # Handle callback queries (button clicks)
            if 'callback_query' in update:
                await self._handle_callback(update['callback_query'])
                return
            
            message = update.get('message', {})
            if not message:
                return
            
            chat = message.get('chat', {})
            chat_id = chat.get('id')
            chat_type = chat.get('type')
            
            user = message.get('from', {})
            user_id = user.get('id')
            user_name = user.get('first_name', 'User')
            username = user.get('username', '')
            
            text = message.get('text', '')
            message_id = message.get('message_id')
            
            # Handle /escalate command in groups
            if chat_type in ['group', 'supergroup']:
                if text.startswith('/escalate'):
                    await self._handle_group_escalate(chat_id, message_id, user_id, user_name)
                return
            
            # Handle private messages (DM)
            if chat_type == 'private':
                await self._handle_private_message(chat_id, user_id, user_name, username, text)
                
        except Exception as e:
            logger.error(f"Error handling update: {e}", exc_info=True)
    
    async def _handle_group_escalate(self, chat_id: int, message_id: int, user_id: int, user_name: str):
        """Handle /escalate command in group"""
        logger.info(f"Escalate command from {user_name} ({user_id}) in group {chat_id}")
        
        # Check if group is allowed (if restrictions configured)
        if self.config.ALLOWED_GROUP_IDS and chat_id not in self.config.ALLOWED_GROUP_IDS:
            logger.info(f"Group {chat_id} not in allowed list, ignoring")
            return
        
        # Try to send DM to user
        dm_sent = await self._send_escalation_dm(user_id)
        
        if dm_sent:
            # Reply in group and delete after delay
            reply = self.config.MESSAGES['group_response']
            sent_msg = await self._send_message(chat_id, reply)
            
            # Auto-delete both messages
            if self.config.AUTO_DELETE_SECONDS > 0:
                asyncio.create_task(self._delete_after_delay(
                    chat_id, message_id, self.config.AUTO_DELETE_SECONDS
                ))
                if sent_msg:
                    asyncio.create_task(self._delete_after_delay(
                        chat_id, sent_msg, self.config.AUTO_DELETE_SECONDS
                    ))
        else:
            # User hasn't started the bot - send button to start
            await self._send_start_bot_prompt(chat_id, message_id)
    
    async def _send_escalation_dm(self, user_id: int) -> bool:
        """Send escalation welcome message to user's DM"""
        try:
            message = self.config.MESSAGES['dm_welcome'].format(
                support_email=self.config.SUPPORT_EMAIL
            )
            
            result = await self._send_message(user_id, message)
            
            if result:
                # Set user state to awaiting ticket
                self.store.set_user_state(user_id, 'awaiting_ticket')
                return True
            return False
            
        except Exception as e:
            logger.error(f"Failed to send DM to {user_id}: {e}")
            return False
    
    async def _send_start_bot_prompt(self, chat_id: int, message_id: int):
        """Send a message prompting user to start the bot"""
        try:
            bot_info = await self._get_bot_info()
            bot_username = bot_info.get('username', 'bot') if bot_info else 'bot'
            
            url = f"https://api.telegram.org/bot{self.token}/sendMessage"
            
            await self.client.post(url, json={
                'chat_id': chat_id,
                'text': "📩 To escalate, please start the bot first:",
                'reply_to_message_id': message_id,
                'reply_markup': {
                    'inline_keyboard': [[{
                        'text': '🚀 Start Escalation Bot',
                        'url': f'https://t.me/{bot_username}?start=escalate'
                    }]]
                }
            }, timeout=10.0)
            
        except Exception as e:
            logger.error(f"Failed to send start prompt: {e}")
    
    async def _handle_private_message(self, chat_id: int, user_id: int, user_name: str, username: str, text: str):
        """Handle private message (DM) from user"""
        
        # Handle /start command
        if text.startswith('/start'):
            if 'escalate' in text:
                # Started from group button
                await self._send_escalation_dm(user_id)
            else:
                await self._send_message(chat_id, self.config.MESSAGES['start_dm'])
            return
        
        # Handle /cancel command
        if text.startswith('/cancel'):
            self.store.clear_user_state(user_id)
            await self._send_message(chat_id, "❌ Escalation cancelled.")
            return
        
        # Get user's current conversation state
        state = self.store.get_user_state(user_id)
        step = state.get('step', 'idle')
        
        if step == 'idle':
            # User sent a message without starting escalation
            await self._send_message(
                chat_id,
                "Use /escalate in the community group to start an escalation, or click the button below:",
                reply_markup={
                    'inline_keyboard': [[{
                        'text': '🚨 Start Escalation',
                        'callback_data': 'start_escalation'
                    }]]
                }
            )
            return
        
        elif step == 'awaiting_ticket':
            # User should provide ticket number
            await self._handle_ticket_input(chat_id, user_id, user_name, username, text)
            return
        
        elif step == 'awaiting_reason':
            # Shouldn't reach here - reasons are button-based
            await self._send_reason_buttons(chat_id, state.get('ticket_id', ''))
            return
        
        elif step == 'awaiting_context':
            # User providing additional context
            await self._handle_context_input(chat_id, user_id, user_name, username, text, state)
            return
        
        elif step == 'pending_escalation':
            # User has pending escalation - add as follow-up
            escalation_id = state.get('escalation_id')
            if escalation_id:
                await self._handle_followup_message(chat_id, user_id, text, escalation_id)
            return
    
    async def _handle_ticket_input(self, chat_id: int, user_id: int, user_name: str, username: str, text: str):
        """Handle ticket number input"""
        # Try to extract ticket number
        match = self.ticket_pattern.search(text)
        
        if not match:
            # Invalid ticket format
            await self._send_message(
                chat_id,
                self.config.MESSAGES['invalid_ticket'].format(
                    support_email=self.config.SUPPORT_EMAIL
                )
            )
            return
        
        ticket_id = match.group(1)  # Just the number part
        
        # Check if user already has pending escalation for this ticket
        existing = self.store.get_user_pending_escalation(user_id, ticket_id)
        if existing:
            await self._send_message(
                chat_id,
                self.config.MESSAGES['already_pending'].format(ticket_id=ticket_id)
            )
            return
        
        # Update state and ask for reason
        self.store.set_user_state(user_id, 'awaiting_reason', ticket_id=ticket_id)
        
        await self._send_reason_buttons(chat_id, ticket_id)
    
    async def _send_reason_buttons(self, chat_id: int, ticket_id: str):
        """Send escalation reason buttons"""
        buttons = []
        for reason in self.config.ESCALATION_REASONS:
            buttons.append([{
                'text': reason['label'],
                'callback_data': f"reason_{reason['id']}"
            }])
        
        await self._send_message(
            chat_id,
            self.config.MESSAGES['ticket_received'].format(ticket_id=ticket_id),
            reply_markup={'inline_keyboard': buttons}
        )
    
    async def _handle_callback(self, callback_query: Dict):
        """Handle callback query (button click)"""
        query_id = callback_query.get('id')
        data = callback_query.get('data', '')
        user = callback_query.get('from', {})
        user_id = user.get('id')
        user_name = user.get('first_name', 'User')
        username = user.get('username', '')
        message = callback_query.get('message', {})
        chat_id = message.get('chat', {}).get('id')
        
        # Answer the callback to remove loading state
        await self._answer_callback(query_id)
        
        if data == 'start_escalation':
            await self._send_escalation_dm(user_id)
            return
        
        if data.startswith('reason_'):
            reason_id = data.replace('reason_', '')
            await self._handle_reason_selection(chat_id, user_id, user_name, username, reason_id)
            return
        
        if data.startswith('resolved_'):
            # User confirmed resolution
            escalation_id = data.replace('resolved_', '')
            await self._handle_user_resolved(chat_id, user_id, escalation_id, confirmed=True)
            return
        
        if data.startswith('not_resolved_'):
            # User said not resolved
            escalation_id = data.replace('not_resolved_', '')
            await self._handle_user_resolved(chat_id, user_id, escalation_id, confirmed=False)
            return
    
    async def _handle_reason_selection(self, chat_id: int, user_id: int, user_name: str, username: str, reason_id: str):
        """Handle reason button selection"""
        state = self.store.get_user_state(user_id)
        ticket_id = state.get('ticket_id')
        
        if not ticket_id:
            await self._send_escalation_dm(user_id)
            return
        
        # Find the reason
        reason = None
        for r in self.config.ESCALATION_REASONS:
            if r['id'] == reason_id:
                reason = r
                break
        
        if not reason:
            logger.error(f"Unknown reason ID: {reason_id}")
            return
        
        # Update state
        self.store.set_user_state(
            user_id, 
            'awaiting_context',
            ticket_id=ticket_id,
            reason_id=reason_id,
            reason_label=reason['label'],
            priority=reason['priority']
        )
        
        # Ask for additional context
        await self._send_message(chat_id, self.config.MESSAGES['ask_context'])
    
    async def _handle_context_input(self, chat_id: int, user_id: int, user_name: str, username: str, text: str, state: Dict):
        """Handle additional context input and create escalation"""
        ticket_id = state.get('ticket_id')
        reason_id = state.get('reason_id')
        reason_label = state.get('reason_label')
        priority = state.get('priority', 'medium')
        
        context = text if text.lower() != 'skip' else None
        
        # Create the escalation
        escalation = self.store.create_escalation(
            user_id=user_id,
            username=username,
            user_name=user_name,
            ticket_id=ticket_id,
            reason_id=reason_id,
            reason_label=reason_label,
            priority=priority,
            context=context
        )
        
        # Send to Slack
        if self.slack.is_configured:
            slack_ts = await self.slack.send_escalation(escalation)
            if slack_ts:
                self.store.set_slack_ts(escalation['id'], slack_ts)
        
        # Update user state
        self.store.set_user_state(
            user_id,
            'pending_escalation',
            escalation_id=escalation['id']
        )
        
        # Confirm to user
        await self._send_message(
            chat_id,
            self.config.MESSAGES['escalation_submitted'].format(
                ticket_id=ticket_id,
                reason=reason_label,
                sla_hours=self.config.RESPONSE_SLA_HOURS
            )
        )
        
        logger.info(f"Created escalation {escalation['id']} for ticket {ticket_id} by user {user_id}")
    
    async def _handle_followup_message(self, chat_id: int, user_id: int, text: str, escalation_id: str):
        """Handle follow-up message from user with pending escalation"""
        escalation = self.store.get_escalation(escalation_id)
        if not escalation:
            return
        
        # Add as response/follow-up
        self.store.add_response(escalation_id, f"User ({user_id})", text)
        
        # Send to Slack thread if available
        if escalation.get('slack_ts') and self.slack.is_configured:
            await self.slack.send_thread_reply(
                escalation['slack_ts'],
                f"📩 *User follow-up:*\n{text}"
            )
        
        await self._send_message(chat_id, "✅ Your message has been added to the escalation.")
    
    async def _handle_user_resolved(self, chat_id: int, user_id: int, escalation_id: str, confirmed: bool):
        """Handle user's resolution confirmation"""
        if confirmed:
            self.store.resolve_escalation(escalation_id, resolved_by="user")
            self.store.clear_user_state(user_id)
            
            escalation = self.store.get_escalation(escalation_id)
            if escalation and escalation.get('slack_ts'):
                await self.slack.update_escalation_status(
                    escalation['slack_ts'], 
                    'resolved', 
                    'user confirmed'
                )
            
            await self._send_message(
                chat_id,
                "✅ Great! Glad your issue is resolved. Thank you for your patience!"
            )
        else:
            await self._send_message(
                chat_id,
                "📝 Understood. Please describe what's still not working, and we'll follow up."
            )
    
    # ===== Telegram API Helpers =====
    
    async def _send_message(self, chat_id: int, text: str, reply_markup: Dict = None) -> Optional[int]:
        """Send a message and return message_id"""
        try:
            url = f"https://api.telegram.org/bot{self.token}/sendMessage"
            payload = {
                'chat_id': chat_id,
                'text': text,
                'parse_mode': 'HTML'
            }
            if reply_markup:
                payload['reply_markup'] = reply_markup
            
            response = await self.client.post(url, json=payload, timeout=10.0)
            data = response.json()
            
            if data.get('ok'):
                return data.get('result', {}).get('message_id')
            else:
                logger.error(f"Send message failed: {data.get('description')}")
                return None
                
        except Exception as e:
            logger.error(f"Failed to send message: {e}")
            return None
    
    async def _delete_message(self, chat_id: int, message_id: int) -> bool:
        """Delete a message"""
        try:
            url = f"https://api.telegram.org/bot{self.token}/deleteMessage"
            response = await self.client.post(url, json={
                'chat_id': chat_id,
                'message_id': message_id
            }, timeout=10.0)
            return response.json().get('ok', False)
        except Exception as e:
            logger.error(f"Failed to delete message: {e}")
            return False
    
    async def _delete_after_delay(self, chat_id: int, message_id: int, delay: int):
        """Delete a message after a delay"""
        await asyncio.sleep(delay)
        await self._delete_message(chat_id, message_id)
    
    async def _answer_callback(self, query_id: str, text: str = None):
        """Answer a callback query"""
        try:
            url = f"https://api.telegram.org/bot{self.token}/answerCallbackQuery"
            payload = {'callback_query_id': query_id}
            if text:
                payload['text'] = text
            await self.client.post(url, json=payload, timeout=10.0)
        except Exception as e:
            logger.error(f"Failed to answer callback: {e}")
    
    async def send_response_to_user(self, escalation_id: str, message: str, responder: str = None):
        """Send a response from team to user (called from Slack webhook)"""
        escalation = self.store.get_escalation(escalation_id)
        if not escalation:
            logger.error(f"Escalation not found: {escalation_id}")
            return False
        
        user_id = escalation['user_id']
        
        # Add response to store
        self.store.add_response(escalation_id, responder or "Support Team", message)
        
        # Send to user
        response_msg = self.config.MESSAGES['escalation_received'].format(message=message)
        
        await self._send_message(
            user_id,
            response_msg,
            reply_markup={
                'inline_keyboard': [
                    [
                        {'text': '✅ Yes, resolved', 'callback_data': f'resolved_{escalation_id}'},
                        {'text': '❌ No, need more help', 'callback_data': f'not_resolved_{escalation_id}'}
                    ]
                ]
            }
        )
        
        return True
    
    async def shutdown(self):
        """Shutdown the bot"""
        self.running = False
        await self.client.aclose()
        logger.info("Bot shutdown complete")


async def main():
    """Main entry point"""
    bot = EscalationBot()
    
    try:
        await bot.start()
    except KeyboardInterrupt:
        logger.info("Received interrupt, shutting down...")
    finally:
        await bot.shutdown()


if __name__ == '__main__':
    asyncio.run(main())
