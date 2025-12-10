"""
Escalation Store - Persistent storage for escalations
"""
import json
import os
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional
from config import Config

logger = logging.getLogger(__name__)


class EscalationStore:
    """Store and manage escalation data"""
    
    def __init__(self):
        self.config = Config()
        self.escalations: Dict[str, Dict] = {}  # escalation_id -> data
        self.user_escalations: Dict[int, List[str]] = {}  # user_id -> [escalation_ids]
        self.user_state: Dict[int, Dict] = {}  # user_id -> conversation state
        self._load()
    
    def _load(self):
        """Load escalations from file"""
        os.makedirs(self.config.DATA_DIR, exist_ok=True)
        
        if os.path.exists(self.config.ESCALATIONS_FILE):
            try:
                with open(self.config.ESCALATIONS_FILE, 'r') as f:
                    data = json.load(f)
                    self.escalations = data.get('escalations', {})
                    self.user_escalations = {
                        int(k): v for k, v in data.get('user_escalations', {}).items()
                    }
                    logger.info(f"Loaded {len(self.escalations)} escalations")
            except Exception as e:
                logger.error(f"Failed to load escalations: {e}")
                self.escalations = {}
                self.user_escalations = {}
    
    def _save(self):
        """Save escalations to file"""
        try:
            os.makedirs(self.config.DATA_DIR, exist_ok=True)
            with open(self.config.ESCALATIONS_FILE, 'w') as f:
                json.dump({
                    'escalations': self.escalations,
                    'user_escalations': {str(k): v for k, v in self.user_escalations.items()},
                    'updated_at': datetime.now(timezone.utc).isoformat()
                }, f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save escalations: {e}")
    
    def _generate_id(self) -> str:
        """Generate unique escalation ID"""
        # Format: ESC-YYYYMMDD-XXXX
        date_part = datetime.now(timezone.utc).strftime('%Y%m%d')
        count = len([e for e in self.escalations if date_part in e]) + 1
        return f"ESC-{date_part}-{count:04d}"
    
    def create_escalation(
        self,
        user_id: int,
        username: str,
        user_name: str,
        ticket_id: str,
        reason_id: str,
        reason_label: str,
        priority: str,
        context: str = None
    ) -> Dict:
        """Create a new escalation"""
        escalation_id = self._generate_id()
        
        escalation = {
            'id': escalation_id,
            'ticket_id': ticket_id,
            'user_id': user_id,
            'username': username,
            'user_name': user_name,
            'reason_id': reason_id,
            'reason_label': reason_label,
            'priority': priority,
            'context': context,
            'status': 'pending',  # pending, in_progress, resolved
            'created_at': datetime.now(timezone.utc).isoformat(),
            'updated_at': datetime.now(timezone.utc).isoformat(),
            'slack_ts': None,  # Slack message timestamp for threading
            'responses': [],  # List of responses
        }
        
        self.escalations[escalation_id] = escalation
        
        # Track by user
        if user_id not in self.user_escalations:
            self.user_escalations[user_id] = []
        self.user_escalations[user_id].append(escalation_id)
        
        self._save()
        logger.info(f"Created escalation {escalation_id} for user {user_id}")
        
        return escalation
    
    def get_escalation(self, escalation_id: str) -> Optional[Dict]:
        """Get an escalation by ID"""
        return self.escalations.get(escalation_id)
    
    def get_user_pending_escalation(self, user_id: int, ticket_id: str = None) -> Optional[Dict]:
        """Get user's pending escalation (optionally for a specific ticket)"""
        user_escs = self.user_escalations.get(user_id, [])
        
        for esc_id in reversed(user_escs):  # Most recent first
            esc = self.escalations.get(esc_id)
            if esc and esc['status'] == 'pending':
                if ticket_id is None or esc['ticket_id'] == ticket_id:
                    return esc
        return None
    
    def get_user_escalations(self, user_id: int, status: str = None) -> List[Dict]:
        """Get all escalations for a user"""
        user_escs = self.user_escalations.get(user_id, [])
        escalations = []
        
        for esc_id in user_escs:
            esc = self.escalations.get(esc_id)
            if esc:
                if status is None or esc['status'] == status:
                    escalations.append(esc)
        
        return escalations
    
    def update_escalation(self, escalation_id: str, **kwargs) -> Optional[Dict]:
        """Update an escalation"""
        if escalation_id not in self.escalations:
            return None
        
        self.escalations[escalation_id].update(kwargs)
        self.escalations[escalation_id]['updated_at'] = datetime.now(timezone.utc).isoformat()
        self._save()
        
        return self.escalations[escalation_id]
    
    def add_response(self, escalation_id: str, responder: str, message: str) -> Optional[Dict]:
        """Add a response to an escalation"""
        if escalation_id not in self.escalations:
            return None
        
        response = {
            'responder': responder,
            'message': message,
            'timestamp': datetime.now(timezone.utc).isoformat()
        }
        
        self.escalations[escalation_id]['responses'].append(response)
        self.escalations[escalation_id]['status'] = 'in_progress'
        self.escalations[escalation_id]['updated_at'] = datetime.now(timezone.utc).isoformat()
        self._save()
        
        return self.escalations[escalation_id]
    
    def resolve_escalation(self, escalation_id: str, resolved_by: str = None) -> Optional[Dict]:
        """Mark an escalation as resolved"""
        if escalation_id not in self.escalations:
            return None
        
        self.escalations[escalation_id]['status'] = 'resolved'
        self.escalations[escalation_id]['resolved_at'] = datetime.now(timezone.utc).isoformat()
        self.escalations[escalation_id]['resolved_by'] = resolved_by
        self.escalations[escalation_id]['updated_at'] = datetime.now(timezone.utc).isoformat()
        self._save()
        
        return self.escalations[escalation_id]
    
    def set_slack_ts(self, escalation_id: str, slack_ts: str):
        """Set the Slack message timestamp for an escalation"""
        if escalation_id in self.escalations:
            self.escalations[escalation_id]['slack_ts'] = slack_ts
            self._save()
    
    def get_by_slack_ts(self, slack_ts: str) -> Optional[Dict]:
        """Find escalation by Slack message timestamp"""
        for esc in self.escalations.values():
            if esc.get('slack_ts') == slack_ts:
                return esc
        return None
    
    # ===== User Conversation State =====
    
    def get_user_state(self, user_id: int) -> Dict:
        """Get user's conversation state"""
        return self.user_state.get(user_id, {'step': 'idle'})
    
    def set_user_state(self, user_id: int, step: str, **kwargs):
        """Set user's conversation state"""
        self.user_state[user_id] = {
            'step': step,
            'updated_at': datetime.now(timezone.utc).isoformat(),
            **kwargs
        }
    
    def clear_user_state(self, user_id: int):
        """Clear user's conversation state"""
        if user_id in self.user_state:
            del self.user_state[user_id]
    
    # ===== Statistics =====
    
    def get_stats(self) -> Dict:
        """Get escalation statistics"""
        total = len(self.escalations)
        pending = len([e for e in self.escalations.values() if e['status'] == 'pending'])
        in_progress = len([e for e in self.escalations.values() if e['status'] == 'in_progress'])
        resolved = len([e for e in self.escalations.values() if e['status'] == 'resolved'])
        
        return {
            'total': total,
            'pending': pending,
            'in_progress': in_progress,
            'resolved': resolved
        }
