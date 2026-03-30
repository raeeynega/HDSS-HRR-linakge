# ai_matcher.py - Fixed safe version
import re
from rapidfuzz import fuzz

class MiniLMMatcher:
    def __init__(self):
        """Initialize AI matcher"""
        print("🤖 Initializing Phonetic AI Matcher...")
        
        # Try to load sentence-transformers
        try:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer('all-MiniLM-L6-v2')
            self.model.to('cpu')
            self.has_model = True
            print("✅ Semantic AI loaded")
        except Exception as e:
            print(f"⚠️ Semantic AI not available: {e}")
            print("   Using phonetic matching only")
            self.has_model = False
        
        # Try to load phonetics library safely
        self.has_phonetics = False
        try:
            import phonetics
            self.soundex = phonetics.soundex
            self.metaphone = phonetics.metaphone
            self.nysiis = phonetics.nysiis
            self.has_phonetics = True
            print("✅ Phonetics library loaded")
        except Exception as e:
            print(f"⚠️ Phonetics library not available: {e}")
            print("   Using fallback matching")
        
        # Cache for phonetic codes
        self.phonetic_cache = {}
        
        print("✅ AI Matcher ready")
    
    def _clean(self, text):
        """Clean text for comparison - handles special characters safely"""
        if not text:
            return ""
        text = str(text).upper().strip()
        # Only keep letters and numbers, remove special chars
        text = re.sub(r'[^A-Z0-9]', '', text)
        return text
    
    def _simple_soundex(self, name):
        """Simple soundex implementation - safe fallback"""
        if not name:
            return ""
        
        name = self._clean(name)
        if not name:
            return ""
        
        # Keep first letter
        soundex = name[0]
        
        # Mapping for letters
        mapping = {
            'BFPV': '1',
            'CGJKQSXZ': '2',
            'DT': '3',
            'L': '4',
            'MN': '5',
            'R': '6'
        }
        
        # Process remaining letters
        for char in name[1:]:
            for key, value in mapping.items():
                if char in key:
                    if soundex[-1] != value:
                        soundex += value
                    break
        
        # Pad or truncate to 4 characters
        soundex = (soundex + '000')[:4]
        return soundex
    
    def _get_phonetic_codes(self, name):
        """Generate multiple phonetic codes safely"""
        if not name:
            return None
        
        cleaned = self._clean(name)
        if not cleaned:
            return None
        
        # Check cache
        if cleaned in self.phonetic_cache:
            return self.phonetic_cache[cleaned]
        
        # Generate codes safely
        codes = {}
        
        # Use simple soundex always (safe)
        codes['soundex'] = self._simple_soundex(cleaned)
        
        # Try external phonetics if available
        if self.has_phonetics:
            try:
                codes['metaphone'] = self.metaphone(cleaned)
            except:
                codes['metaphone'] = cleaned[:4] if len(cleaned) >= 4 else cleaned
            try:
                codes['nysiis'] = self.nysiis(cleaned)
            except:
                codes['nysiis'] = cleaned[:4] if len(cleaned) >= 4 else cleaned
        else:
            codes['metaphone'] = cleaned[:4] if len(cleaned) >= 4 else cleaned
            codes['nysiis'] = cleaned[:4] if len(cleaned) >= 4 else cleaned
        
        codes['first_4'] = cleaned[:4] if len(cleaned) >= 4 else cleaned
        codes['last_4'] = cleaned[-4:] if len(cleaned) >= 4 else cleaned
        
        # Cache it
        self.phonetic_cache[cleaned] = codes
        return codes
    
    def _phonetic_similarity(self, name1, name2):
        """
        Advanced phonetic similarity - understands QIMI = KIMI
        Safe version with no index errors
        """
        if not name1 or not name2:
            return 0
        
        name1 = self._clean(name1)
        name2 = self._clean(name2)
        
        if not name1 or not name2:
            return 0
        
        # Direct string similarity
        direct = fuzz.ratio(name1, name2) / 100.0
        
        # Check for Q/K variations
        if ('Q' in name1 and 'K' in name2) or ('K' in name1 and 'Q' in name2):
            # Replace Q with K and compare
            name1_fixed = name1.replace('Q', 'K')
            name2_fixed = name2.replace('K', 'Q')
            if name1_fixed == name2 or name1 == name2_fixed:
                return 0.95  # High score for Q/K variation
            else:
                qk_score = fuzz.ratio(name1_fixed, name2) / 100.0
                direct = max(direct, qk_score)
        
        # Get phonetic codes
        codes1 = self._get_phonetic_codes(name1)
        codes2 = self._get_phonetic_codes(name2)
        
        if codes1 and codes2:
            # Soundex comparison
            if codes1['soundex'] == codes2['soundex']:
                direct = max(direct, 0.9)
            elif codes1['soundex'][:2] == codes2['soundex'][:2]:
                direct = max(direct, 0.75)
            
            # Metaphone comparison
            if codes1['metaphone'] == codes2['metaphone']:
                direct = max(direct, 0.95)
            
            # First 4 characters comparison
            if codes1['first_4'] == codes2['first_4']:
                direct = max(direct, 0.85)
        
        # Check for common letter substitutions
        substitutions = [
            ('C', 'K'), ('K', 'C'),
            ('S', 'Z'), ('Z', 'S'),
            ('PH', 'F'), ('F', 'PH'),
            ('IE', 'Y'), ('Y', 'IE'),
        ]
        
        for old, new in substitutions:
            if old in name1 or new in name2:
                name1_sub = name1.replace(old, new)
                sub_score = fuzz.ratio(name1_sub, name2) / 100.0
                direct = max(direct, sub_score)
        
        return direct
    
    def _semantic_similarity(self, name1, name2):
        """Semantic similarity using MiniLM"""
        if not self.has_model:
            return 0.5
        
        if not name1 or not name2:
            return 0.5
        
        try:
            from sentence_transformers import util
            name1 = self._clean(name1)
            name2 = self._clean(name2)
            
            if not name1 or not name2:
                return 0.5
            
            emb1 = self.model.encode(name1, convert_to_tensor=True)
            emb2 = self.model.encode(name2, convert_to_tensor=True)
            sim = util.cos_sim(emb1, emb2).item()
            return sim
        except Exception as e:
            print(f"   Semantic error: {e}")
            return 0.5
    
    def match_names(self, name1, name2, field_type="name"):
        """Compare two names and return similarity"""
        if not name1 or not name2:
            return 0.5, 0.5, 0.5, False
        
        try:
            # Phonetic score (handles Q/K)
            phonetic = self._phonetic_similarity(name1, name2)
            
            # Semantic score
            semantic = self._semantic_similarity(name1, name2)
            
            # Check if it's a variation
            is_variation = phonetic > 0.85 and phonetic < 0.95
            
            # Combined score
            if is_variation:
                total = (phonetic * 0.7) + (semantic * 0.3)
            else:
                total = (phonetic * 0.5) + (semantic * 0.5)
            
            return total, semantic, phonetic, is_variation
        except Exception as e:
            print(f"   Error in match_names: {e}")
            return 0.5, 0.5, 0.5, False
    
    def verify_match(self, patient, candidate):
        """Verify if two records match"""
        try:
            patient_first = patient.get('first_name', '')
            patient_last = patient.get('last_name', '')
            candidate_first = candidate.get('first_name', '')
            candidate_last = candidate.get('last_name', '')
            
            # First name
            first_score, _, _, first_var = self.match_names(patient_first, candidate_first)
            
            # Last name
            last_score, _, _, last_var = self.match_names(patient_last, candidate_last)
            
            # Combined name score
            name_score = (first_score * 0.5) + (last_score * 0.5)
            
            # Father's names (if available)
            patient_father = f"{patient.get('father_first', '')} {patient.get('father_last', '')}".strip()
            candidate_father = f"{candidate.get('father_first', '')} {candidate.get('father_last', '')}".strip()
            
            father_score = 0.5
            if patient_father and candidate_father:
                father_score, _, _, _ = self.match_names(patient_father, candidate_father)
            
            # Overall score
            total_score = (name_score * 0.7) + (father_score * 0.3)
            
            # Determine match
            if total_score >= 0.7:
                is_match = True
            elif total_score < 0.4:
                is_match = False
            else:
                if first_var or last_var:
                    is_match = True
                    total_score = max(total_score, 0.75)
                else:
                    is_match = None
            
            details = {
                'first_name': {'score': first_score},
                'last_name': {'score': last_score},
                'name_total': name_score,
                'father_score': father_score,
                'overall': total_score
            }
            
            return is_match, total_score, details
        except Exception as e:
            print(f"   Error in verify_match: {e}")
            return None, 0.5, {}
    
    def explain_match(self, name1, name2):
        """Explain why two names match"""
        if not name1 or not name2:
            return "No data provided"
        
        try:
            score, semantic, phonetic, is_variation = self.match_names(name1, name2)
            
            explanation = []
            explanation.append(f"Name 1: '{name1}'")
            explanation.append(f"Name 2: '{name2}'")
            explanation.append(f"Overall Similarity: {score:.1%}")
            explanation.append(f"Phonetic Similarity: {phonetic:.1%}")
            explanation.append(f"Semantic Similarity: {semantic:.1%}")
            
            if is_variation:
                explanation.append("✓ Detected as phonetic variation")
                if ('Q' in name1.upper() and 'K' in name2.upper()) or ('K' in name1.upper() and 'Q' in name2.upper()):
                    explanation.append("  → Q and K are phonetically similar")
            else:
                explanation.append("✓ Standard match")
            
            return "\n".join(explanation)
        except Exception as e:
            return f"Error analyzing: {e}"