"""
Slack Webhook Handler - Receive events from Slack
For handling button clicks and thread replies from Slack
"""
import hashlib
import hmac
import json
import logging
import time
from typing import Dict, Optional

logger = logging.getLogger(__name__)


class SlackWebhookHandler:
    """
    Handle incoming webhooks from Slack.
    
    This requires setting up a web server (e.g., FastAPI or Flask) to receive
    Slack events. This class handles the event parsing and verification.
    
    Note: For Railway deployment, you'll need to expose an HTTP endpoint.
    """
    
    def __init__(self, signing_secret: str, bot_callback=None):
        self.signing_secret = signing_secret
        self.bot_callback = bot_callback  # Reference to EscalationBot for sending responses
    
    def verify_signature(self, body: bytes, timestamp: str, signature: str) -> bool:
        """Verify that the request came from Slack"""
        if not self.signing_secret:
            logger.warning("No signing secret configured, skipping verification")
            return True
        
        # Check timestamp to prevent replay attacks
        try:
            request_timestamp = int(timestamp)
            current_time = int(time.time())
            if abs(current_time - request_timestamp) > 60 * 5:  # 5 minutes
                logger.warning("Request timestamp too old")
                return False
        except:
            return False
        
        # Compute signature
        sig_basestring = f"v0:{timestamp}:{body.decode('utf-8')}"
        computed_signature = 'v0=' + hmac.new(
            self.signing_secret.encode(),
            sig_basestring.encode(),
            hashlib.sha256
        ).hexdigest()
        
        return hmac.compare_digest(computed_signature, signature)
    
    async def handle_event(self, event: Dict) -> Optional[Dict]:
        """Handle an incoming Slack event"""
        event_type = event.get('type')
        
        # URL verification challenge
        if event_type == 'url_verification':
            return {'challenge': event.get('challenge')}
        
        # Event callback
        if event_type == 'event_callback':
            inner_event = event.get('event', {})
            return await self._process_event(inner_event)
        
        return None
    
    async def _process_event(self, event: Dict) -> Optional[Dict]:
        """Process a Slack event"""
        event_type = event.get('type')
        
        if event_type == 'message':
            # Handle message in thread (team response)
            await self._handle_thread_message(event)
        
        return None
    
    async def _handle_thread_message(self, event: Dict):
        """Handle a message in a thread (potential team response)"""
        thread_ts = event.get('thread_ts')
        text = event.get('text', '')
        user = event.get('user', '')
        
        # Ignore bot messages
        if event.get('bot_id'):
            return
        
        if not thread_ts:
            return  # Not a thread reply
        
        logger.info(f"Thread reply from {user}: {text[:50]}...")
        
        # If we have a bot callback, forward to user
        if self.bot_callback:
            # This would be called from the web server
            # The bot needs to look up the escalation by slack_ts
            pass
    
    async def handle_interaction(self, payload: Dict) -> Optional[Dict]:
        """Handle a Slack interactive component (button click)"""
        action_type = payload.get('type')
        
        if action_type == 'block_actions':
            actions = payload.get('actions', [])
            user = payload.get('user', {})
            user_name = user.get('real_name', user.get('name', 'Unknown'))
            
            for action in actions:
                action_id = action.get('action_id', '')
                
                if action_id.startswith('respond_'):
                    escalation_id = action_id.replace('respond_', '')
                    # Open a modal for response
                    return await self._open_response_modal(payload, escalation_id)
                
                elif action_id.startswith('assign_'):
                    escalation_id = action_id.replace('assign_', '')
                    # Assign to the user who clicked
                    logger.info(f"Escalation {escalation_id} assigned to {user_name}")
                    # Update in store...
                
                elif action_id.startswith('resolve_'):
                    escalation_id = action_id.replace('resolve_', '')
                    # Mark as resolved
                    logger.info(f"Escalation {escalation_id} resolved by {user_name}")
                    # Update in store and notify user...
        
        return None
    
    async def _open_response_modal(self, payload: Dict, escalation_id: str) -> Dict:
        """Return a modal view for responding to escalation"""
        return {
            'response_action': 'open_modal',
            'modal': {
                'type': 'modal',
                'callback_id': f'respond_modal_{escalation_id}',
                'title': {
                    'type': 'plain_text',
                    'text': 'Respond to Escalation'
                },
                'submit': {
                    'type': 'plain_text',
                    'text': 'Send'
                },
                'blocks': [
                    {
                        'type': 'input',
                        'block_id': 'response_block',
                        'element': {
                            'type': 'plain_text_input',
                            'action_id': 'response_input',
                            'multiline': True,
                            'placeholder': {
                                'type': 'plain_text',
                                'text': 'Type your response to the user...'
                            }
                        },
                        'label': {
                            'type': 'plain_text',
                            'text': 'Your Response'
                        }
                    }
                ]
            }
        }
