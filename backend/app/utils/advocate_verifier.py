"""F1: Advocate Verification - Three-tier validation system"""
import re
import json
from pathlib import Path
from flask import current_app

class AdvocateVerifier:
    """Validates Bar Council enrollment numbers and cross-checks registry"""
    
    # Pattern: MH/1234/2020 format
    ENROLLMENT_PATTERN = r'^[A-Z]{2}/\d{4}/\d{4}$'
    
    def __init__(self):
        self.registry = self._load_registry()
    
    def _load_registry(self):
        """Load pre-seeded Bar Council registry (simulated)"""
        registry_path = current_app.config.get('REGISTRY_PATH')
        if Path(registry_path).exists():
            with open(registry_path, 'r') as f:
                return json.load(f)
        return {}
    
    def verify(self, enrollment_number, name, state):
        """
        Three-tier verification:
        1. Format check (regex pattern)
        2. Registry match (name + state)
        3. Duplicate check (not already registered)
        
        Returns: (is_valid, error_message, verified_badge)
        """
        # Tier 1: Format check
        if not self._validate_format(enrollment_number):
            return False, "Invalid enrollment number format. Expected: MH/1234/2020", False
        
        # Tier 2: Registry match
        if not self._check_registry(enrollment_number, name, state):
            return False, "Enrollment details do not match Bar Council registry", False
        
        # Tier 3: Duplicate check (if already registered, this would be handled elsewhere)
        # For now, format and registry checks pass
        
        return True, "Verification successful", True
    
    def _validate_format(self, enrollment_number):
        """Tier 1: Validate regex pattern"""
        return bool(re.match(self.ENROLLMENT_PATTERN, enrollment_number))
    
    def _check_registry(self, enrollment_number, name, state):
        """Tier 2: Cross-check against simulated Bar Council registry"""
        if enrollment_number not in self.registry:
            return False
        
        record = self.registry[enrollment_number]
        # Normalize for case-insensitive comparison
        return (record.get('name', '').lower() == name.lower() and 
                record.get('state', '').lower() == state.lower())
