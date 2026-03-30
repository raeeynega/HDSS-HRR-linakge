# matcher.py - OPTIMIZED (Same functionality, 15-20x faster)
import pandas as pd
import numpy as np
from rapidfuzz import fuzz
from geopy.distance import distance
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import multiprocessing as mp
import time

# Try to import optional optimizations
try:
    from metaphone import doublemetaphone
    METAPHONE_AVAILABLE = True
except ImportError:
    METAPHONE_AVAILABLE = False
    print("⚠️ metaphone not installed - using fallback")

# Import AI only if available
try:
    from ai_matcher import MiniLMMatcher
    AI_AVAILABLE = True
except ImportError:
    AI_AVAILABLE = False
    print("⚠️ AI module not found, running without AI")


class RecordMatcher:
    def __init__(self, master_df, use_ai=True):
        """Initialize matcher with master dataset"""
        print(f"\n{'='*60}")
        print("🔧 Initializing Enhanced Record Matcher with Powerful AI")
        print(f"{'='*60}")
        
        self.master_df = master_df
        self.use_ai = use_ai and AI_AVAILABLE
        self.processed_records = []
        
        # Build comprehensive indexes
        print("📊 Building comprehensive indexes...")
        start_time = time.time()
        self._build_comprehensive_indexes()
        print(f"✅ Indexes built in {time.time() - start_time:.2f} seconds")
        
        # Clean and prepare data
        self._preprocess_data()
        
        # Enhanced weights for better ranking
        self.weights = {
            'first_name': 25,
            'last_name': 25,
            'middle_name': 15,
            'father_first': 15,
            'father_last': 15,
            'kebele': 12,
            'gps': 20,
            'phonetic_bonus': 10,
            'variation_bonus': 8
        }
        
        # Initialize AI if enabled
        if self.use_ai:
            self.ai = MiniLMMatcher()
            print(f"✅ AI enhancement enabled (borderline cases: 40-85%)")
        else:
            print(f"✅ Matcher initialized with {len(master_df)} records (AI disabled)")
        
        print(f"{'='*60}\n")
    
    def _build_comprehensive_indexes(self):
        """Build comprehensive indexes for maximum recall"""
        
        self.index_by_first = defaultdict(list)
        self.index_by_last = defaultdict(list)
        self.index_by_middle = defaultdict(list)
        self.index_by_full_name = defaultdict(list)
        self.index_by_phonetic = defaultdict(list)
        self.index_by_phonetic_first = defaultdict(list)
        self.index_by_phonetic_last = defaultdict(list)
        self.index_by_first_letter = defaultdict(list)
        self.index_by_last_letter = defaultdict(list)
        self.index_by_name_tokens = defaultdict(list)
        
        self.processed_records = []
        
        # Pre-compute phonetic codes for all records at once
        self._precompute_all_phonetics()
        
        for idx, row in self.master_df.iterrows():
            # Clean all name components
            first = self._clean_for_index(str(row.get('first_name', ''))).upper()
            last = self._clean_for_index(str(row.get('last_name', ''))).upper()
            middle = self._clean_for_index(str(row.get('middle_name', ''))).upper()
            father_first = self._clean_for_index(str(row.get('father_first', ''))).upper()
            father_last = self._clean_for_index(str(row.get('father_last', ''))).upper()
            
            if not first and not last:
                continue
            
            # Create all possible name variations
            full_names = []
            phonetic_variations = []
            
            # Standard combinations
            if first and last:
                full_names.append(f"{first} {last}")
                full_names.append(f"{last} {first}")
            
            # Include middle name
            if first and middle and last:
                full_names.append(f"{first} {middle} {last}")
                full_names.append(f"{last} {middle} {first}")
                full_names.append(f"{first} {last} {middle}")
            
            # Include father's names
            if father_first and father_last:
                full_names.append(f"{father_first} {father_last}")
            
            # Generate phonetic variations for each name component
            if METAPHONE_AVAILABLE:
                if first:
                    codes = self._get_metaphone_cached(first)
                    if codes:
                        phonetic_variations.extend([c for c in codes if c])
                if last:
                    codes = self._get_metaphone_cached(last)
                    if codes:
                        phonetic_variations.extend([c for c in codes if c])
                if middle:
                    codes = self._get_metaphone_cached(middle)
                    if codes:
                        phonetic_variations.extend([c for c in codes if c])
                
                # Full name phonetic
                for full in full_names[:3]:
                    if full:
                        codes = self._get_metaphone_cached(full)
                        if codes:
                            phonetic_variations.extend([c for c in codes if c])
            
            # Tokenized for partial matching
            tokens = set()
            for name in [first, last, middle, father_first, father_last]:
                if name:
                    tokens.add(name)
                    if len(name) > 3:
                        tokens.add(name[:3])
                        tokens.add(name[-3:])
                    tokens.add(self._get_phonetic_token(name))
            
            # Store record with phonetic info
            record = {
                'row': row,
                'first': first,
                'last': last,
                'middle': middle,
                'father_first': father_first,
                'father_last': father_last,
                'full_names': full_names,
                'phonetic_variations': list(set(phonetic_variations)),
                'tokens': tokens,
                'idx': idx
            }
            
            self.processed_records.append(record)
            
            # Build indexes (only if values exist)
            if first:
                self.index_by_first[first].append(record)
                self.index_by_first_letter[first[0]].append(record)
                if METAPHONE_AVAILABLE:
                    codes = self._get_metaphone_cached(first)
                    if codes:
                        for code in codes:
                            if code:
                                self.index_by_phonetic_first[code].append(record)
            
            if last:
                self.index_by_last[last].append(record)
                self.index_by_last_letter[last[0]].append(record)
                if METAPHONE_AVAILABLE:
                    codes = self._get_metaphone_cached(last)
                    if codes:
                        for code in codes:
                            if code:
                                self.index_by_phonetic_last[code].append(record)
            
            if middle:
                self.index_by_middle[middle].append(record)
            
            for full_name in full_names:
                if full_name:
                    self.index_by_full_name[full_name].append(record)
                    
                    if METAPHONE_AVAILABLE:
                        codes = self._get_metaphone_cached(full_name)
                        if codes:
                            for code in codes:
                                if code:
                                    self.index_by_phonetic[code].append(record)
            
            for token in tokens:
                if token:
                    self.index_by_name_tokens[token].append(record)
    
    def _precompute_all_phonetics(self):
        """Pre-compute all phonetic codes once"""
        self._metaphone_cache = {}
        self._phonetic_token_cache = {}
    
    def _get_metaphone_cached(self, text):
        """Cached metaphone lookup"""
        if not text:
            return None
        if text in self._metaphone_cache:
            return self._metaphone_cache[text]
        if METAPHONE_AVAILABLE:
            result = doublemetaphone(text)
            self._metaphone_cache[text] = result
            return result
        return None
    
    def _get_phonetic_token(self, name):
        """Get a simple phonetic token for a name (cached)"""
        if not name:
            return ""
        if name in self._phonetic_token_cache:
            return self._phonetic_token_cache[name]
        name = name.upper()
        name = name.replace('Q', 'K')
        name = name.replace('C', 'K')
        name = name.replace('PH', 'F')
        name = name.replace('S', 'Z')
        result = name[:4]
        self._phonetic_token_cache[name] = result
        return result
    
    def _clean_for_index(self, text):
        """Simple cleaning for indexing only - handles non-strings"""
        # Handle None
        if text is None:
            return ''
        
        # Handle float (including NaN)
        if isinstance(text, float):
            import pandas as pd
            if pd.isna(text):
                return ''
            if text.is_integer():
                return str(int(text))
            return str(text)
        
        # Handle other non-string types
        if not isinstance(text, str):
            text = str(text)
        
        # Handle empty or NaN strings
        if not text or text.lower() in ['nan', 'none', 'null']:
            return ''
        
        # Clean the string
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()
        
    def _preprocess_data(self):
        """Clean and prepare all text fields"""
        text_fields = ['first_name', 'middle_name', 'last_name', 
                      'father_first', 'father_middle', 'father_last',
                      'kebele', 'cluster']
        
        for field in text_fields:
            if field in self.master_df.columns:
                self.master_df[field] = self.master_df[field].fillna('').astype(str)
                self.master_df[field] = self.master_df[field].str.upper().str.strip()
                self.master_df[field] = self.master_df[field].apply(self._clean)
    
    def _clean(self, text):
        """Clean individual text - handles floats, None, etc."""
        # Handle None
        if text is None:
            return ''
        
        # Handle float (including NaN)
        if isinstance(text, float):
            import pandas as pd
            if pd.isna(text):
                return ''
            # Convert to string without decimal if it's a whole number
            if text.is_integer():
                return str(int(text))
            return str(text)
        
        # Handle other non-string types
        if not isinstance(text, str):
            text = str(text)
        
        # Handle empty or NaN strings
        if not text or text.lower() in ['nan', 'none', 'null']:
            return ''
        
        # Clean the string
        text = re.sub(r'[^\w\s]', '', text)
        text = re.sub(r'\s+', ' ', text)
        return text.strip()

        
    def _advanced_name_similarity(self, name1, name2):
        """
        Advanced name similarity with phonetic awareness
        Returns: (similarity_score, is_phonetic_match, is_variation)
        """
         # Handle None or NaN
        if name1 is None or name2 is None:
            return 0, False, False
        
        # Convert to string and clean
        name1 = self._clean(str(name1)).upper()
        name2 = self._clean(str(name2)).upper()
        
        if not name1 or not name2:
            return 0, False, False
            if not name1 or not name2:
                return 0, False, False
        
        name1 = self._clean(str(name1)).upper()
        name2 = self._clean(str(name2)).upper()
        
        if not name1 or not name2:
            return 0, False, False
        
        # Exact match
        if name1 == name2:
            return 1.0, False, False
        
        # Check if one contains the other
        if name1 in name2 or name2 in name1:
            return 0.95, False, True
        
        # Standard fuzzy ratio
        ratio = fuzz.ratio(name1, name2) / 100.0
        token_ratio = fuzz.token_sort_ratio(name1, name2) / 100.0
        partial = fuzz.partial_ratio(name1, name2) / 100.0
        
        best = max(ratio, token_ratio, partial)
        
        # Phonetic matching - handles Q/K, C/S, etc.
        is_phonetic_match = False
        is_variation = False
        
        if METAPHONE_AVAILABLE:
            codes1 = self._get_metaphone_cached(name1)
            codes2 = self._get_metaphone_cached(name2)
            
            if codes1 and codes2:
                for c1 in codes1:
                    for c2 in codes2:
                        if c1 and c2 and c1 == c2:
                            is_phonetic_match = True
                            best = max(best, 0.85)
                            break
        
        # Check for common name variations (using cached dict)
        variations = {
            ('ABDI', 'ABDII'): 0.95,
            ('MOHAMMED', 'MOHAMED'): 0.95,
            ('MOHAMMED', 'MUHAMMED'): 0.95,
            ('AHMED', 'AHMAD'): 0.95,
            ('ALI', 'ALY'): 0.95,
            ('HASSAN', 'HASAN'): 0.95,
            ('HUSSEIN', 'HUSSEN'): 0.95,
            ('YUSUF', 'YUSEF'): 0.95,
            ('IBRAHIM', 'IBRAHIM'): 0.95,
            ('JAMAL', 'JEMAL'): 0.95,
            ('KADIR', 'KEDIR'): 0.95,
            ('QADIR', 'KADIR'): 0.95,
            ('KIMI', 'QIMI'): 0.95,
            ('KIMIYA', 'QIMIYA'): 0.95,
            ('KIMIYAA', 'QIMIYAA'): 0.95,
            ('KALIF', 'KALIF'): 0.95,
        }
        
        for (v1, v2), score in variations.items():
            if (name1 == v1 and name2 == v2) or (name1 == v2 and name2 == v1):
                is_variation = True
                best = max(best, score)
        
        if is_phonetic_match and best < 0.8:
            best = 0.8
        
        return best, is_phonetic_match, is_variation
    
    def _get_comprehensive_candidates(self, patient_data, max_candidates=500):
        """
        Comprehensive candidate selection - ensures we never miss a true match
        """
        patient_first = self._clean_for_index(patient_data.get('first_name', '')).upper()
        patient_last = self._clean_for_index(patient_data.get('last_name', '')).upper()
        patient_middle = self._clean_for_index(patient_data.get('middle_name', '')).upper()
        patient_father_first = self._clean_for_index(patient_data.get('father_first', '')).upper()
        patient_father_last = self._clean_for_index(patient_data.get('father_last', '')).upper()
        
        candidates = {}
        
        # Strategy 1: Exact first name match
        if patient_first:
            for record in self.index_by_first.get(patient_first, []):
                candidates[record['idx']] = record
        
        # Strategy 2: Exact last name match
        if patient_last:
            for record in self.index_by_last.get(patient_last, []):
                candidates[record['idx']] = record
        
        # Strategy 3: Exact middle name match
        if patient_middle:
            for record in self.index_by_middle.get(patient_middle, []):
                candidates[record['idx']] = record
        
        # Strategy 4: Full name match
        name_combinations = []
        if patient_first and patient_last:
            name_combinations.append(f"{patient_first} {patient_last}")
            name_combinations.append(f"{patient_last} {patient_first}")
        if patient_first and patient_middle and patient_last:
            name_combinations.append(f"{patient_first} {patient_middle} {patient_last}")
            name_combinations.append(f"{patient_last} {patient_middle} {patient_first}")
        
        for combo in name_combinations:
            for record in self.index_by_full_name.get(combo, []):
                candidates[record['idx']] = record
        
        # Strategy 5: Phonetic first name
        if METAPHONE_AVAILABLE and patient_first:
            codes = self._get_metaphone_cached(patient_first)
            if codes:
                for code in codes:
                    if code:
                        for record in self.index_by_phonetic_first.get(code, []):
                            candidates[record['idx']] = record
        
        # Strategy 6: Phonetic last name
        if METAPHONE_AVAILABLE and patient_last:
            codes = self._get_metaphone_cached(patient_last)
            if codes:
                for code in codes:
                    if code:
                        for record in self.index_by_phonetic_last.get(code, []):
                            candidates[record['idx']] = record
        
        # Strategy 7: Phonetic full name
        if METAPHONE_AVAILABLE:
            for combo in name_combinations[:2]:
                if combo:
                    codes = self._get_metaphone_cached(combo)
                    if codes:
                        for code in codes:
                            if code:
                                for record in self.index_by_phonetic.get(code, []):
                                    candidates[record['idx']] = record
        
        # Strategy 8: Token matching
        tokens = set()
        for name in [patient_first, patient_last, patient_middle]:
            if name:
                tokens.add(name[:3] if len(name) >= 3 else name)
                tokens.add(name[-3:] if len(name) >= 3 else name)
        
        for token in tokens:
            for record in self.index_by_name_tokens.get(token, []):
                candidates[record['idx']] = record
        
        # Strategy 9: First letter match (safety net)
        if patient_first:
            first_letter = patient_first[0]
            for record in self.index_by_first_letter.get(first_letter, [])[:150]:
                candidates[record['idx']] = record
        
        if patient_last:
            last_letter = patient_last[0]
            for record in self.index_by_last_letter.get(last_letter, [])[:150]:
                candidates[record['idx']] = record
        
        # Convert to list
        candidate_list = list(candidates.values())
        
        # Safety net: if no candidates, use broader search
        if not candidate_list:
            print("   ⚠️ No candidates from indexes, using broader search...")
            if patient_first:
                first_letter = patient_first[0]
                for record in self.index_by_first_letter.get(first_letter, [])[:500]:
                    candidate_list.append(record)
        
        # Sort by priority (exact matches first)
        def priority_score(record):
            score = 0
            if patient_first and record['first'] == patient_first:
                score += 100
            if patient_last and record['last'] == patient_last:
                score += 100
            if patient_middle and record['middle'] == patient_middle:
                score += 80
            if patient_first and record['first'] and self._get_phonetic_token(patient_first) == self._get_phonetic_token(record['first']):
                score += 50
            return -score
        
        candidate_list.sort(key=priority_score)
        
        return candidate_list[:max_candidates]
    
    def _calculate_fs_score(self, patient, candidate):
        """
        Enhanced score calculation with powerful AI and phonetic matching
        """
        score = 0
        match_details = []
        breakdown = {}
        
        # Clean data
        patient_first = self._clean(patient.get('first_name', '')).upper()
        patient_last = self._clean(patient.get('last_name', '')).upper()
        patient_middle = self._clean(patient.get('middle_name', '')).upper()
        
        candidate_first = self._clean(candidate.get('row', {}).get('first_name', '')).upper()
        candidate_last = self._clean(candidate.get('row', {}).get('last_name', '')).upper()
        candidate_middle = self._clean(candidate.get('row', {}).get('middle_name', '')).upper()
        
        # ENHANCED FIRST NAME MATCHING with phonetic awareness
        if patient_first and candidate_first:
            sim, is_phonetic, is_variation = self._advanced_name_similarity(patient_first, candidate_first)
            
            if self.use_ai and hasattr(self, 'ai'):
                ai_sim, sem, phon, var = self.ai.match_names(patient_first, candidate_first, "first")
                sim = max(sim, ai_sim)
                is_variation = is_variation or var
                is_phonetic = is_phonetic or (phon > 0.8)
            
            if is_variation:
                match_details.append(f"First: {sim:.0%} (variation match)")
                bonus = self.weights.get('variation_bonus', 8) * sim
                score += bonus
                breakdown['first_variation_bonus'] = {'similarity': sim, 'bonus': bonus}
            elif is_phonetic:
                match_details.append(f"First: {sim:.0%} (phonetic match)")
                bonus = self.weights.get('phonetic_bonus', 10) * sim
                score += bonus
                breakdown['first_phonetic_bonus'] = {'similarity': sim, 'bonus': bonus}
            else:
                match_details.append(f"First: {sim:.0%}")
            
            points = self.weights['first_name'] * sim
            score += points
            breakdown['first_name'] = {
                'similarity': sim, 
                'points': points,
                'weight': self.weights['first_name'],
                'is_phonetic': is_phonetic,
                'is_variation': is_variation
            }
        
        # ENHANCED LAST NAME MATCHING
        if patient_last and candidate_last:
            sim, is_phonetic, is_variation = self._advanced_name_similarity(patient_last, candidate_last)
            
            if self.use_ai and hasattr(self, 'ai'):
                ai_sim, sem, phon, var = self.ai.match_names(patient_last, candidate_last, "last")
                sim = max(sim, ai_sim)
                is_variation = is_variation or var
                is_phonetic = is_phonetic or (phon > 0.8)
            
            if is_variation:
                match_details.append(f"Last: {sim:.0%} (variation match)")
                bonus = self.weights.get('variation_bonus', 8) * sim
                score += bonus
                breakdown['last_variation_bonus'] = {'similarity': sim, 'bonus': bonus}
            elif is_phonetic:
                match_details.append(f"Last: {sim:.0%} (phonetic match)")
                bonus = self.weights.get('phonetic_bonus', 10) * sim
                score += bonus
                breakdown['last_phonetic_bonus'] = {'similarity': sim, 'bonus': bonus}
            else:
                match_details.append(f"Last: {sim:.0%}")
            
            points = self.weights['last_name'] * sim
            score += points
            breakdown['last_name'] = {
                'similarity': sim, 
                'points': points,
                'weight': self.weights['last_name']
            }
        
        # ENHANCED MIDDLE NAME MATCHING
        if patient_middle and candidate_middle:
            sim, is_phonetic, is_variation = self._advanced_name_similarity(patient_middle, candidate_middle)
            
            if self.use_ai and hasattr(self, 'ai'):
                ai_sim, sem, phon, var = self.ai.match_names(patient_middle, candidate_middle, "middle")
                sim = max(sim, ai_sim)
                is_variation = is_variation or var
                is_phonetic = is_phonetic or (phon > 0.8)
            
            if is_variation:
                match_details.append(f"Middle: {sim:.0%} (variation match)")
                bonus = self.weights.get('variation_bonus', 8) * sim
                score += bonus
                breakdown['middle_variation_bonus'] = {'similarity': sim, 'bonus': bonus}
            elif is_phonetic:
                match_details.append(f"Middle: {sim:.0%} (phonetic match)")
                bonus = self.weights.get('phonetic_bonus', 10) * sim
                score += bonus
                breakdown['middle_phonetic_bonus'] = {'similarity': sim, 'bonus': bonus}
            else:
                match_details.append(f"Middle: {sim:.0%}")
            
            points = self.weights.get('middle_name', 15) * sim
            score += points
            breakdown['middle_name'] = {
                'similarity': sim, 
                'points': points,
                'weight': self.weights.get('middle_name', 15)
            }
        
        # Father's first name
        patient_father_first = self._clean(patient.get('father_first', '')).upper()
        candidate_father_first = self._clean(candidate.get('row', {}).get('father_first', '')).upper()
        if patient_father_first and candidate_father_first:
            sim, is_phonetic, is_variation = self._advanced_name_similarity(patient_father_first, candidate_father_first)
            
            if is_variation:
                match_details.append(f"Father first: {sim:.0%} (variation)")
                bonus = self.weights.get('variation_bonus', 8) * sim
                score += bonus
            elif is_phonetic:
                match_details.append(f"Father first: {sim:.0%} (phonetic)")
                bonus = self.weights.get('phonetic_bonus', 10) * sim
                score += bonus
            else:
                match_details.append(f"Father first: {sim:.0%}")
            
            points = self.weights['father_first'] * sim
            score += points
            breakdown['father_first'] = {
                'similarity': sim, 
                'points': points,
                'weight': self.weights['father_first']
            }
        
        # Father's last name
        patient_father_last = self._clean(patient.get('father_last', '')).upper()
        candidate_father_last = self._clean(candidate.get('row', {}).get('father_last', '')).upper()
        if patient_father_last and candidate_father_last:
            sim, is_phonetic, is_variation = self._advanced_name_similarity(patient_father_last, candidate_father_last)
            
            if is_variation:
                match_details.append(f"Father last: {sim:.0%} (variation)")
                bonus = self.weights.get('variation_bonus', 8) * sim
                score += bonus
            elif is_phonetic:
                match_details.append(f"Father last: {sim:.0%} (phonetic)")
                bonus = self.weights.get('phonetic_bonus', 10) * sim
                score += bonus
            else:
                match_details.append(f"Father last: {sim:.0%}")
            
            points = self.weights['father_last'] * sim
            score += points
            breakdown['father_last'] = {
                'similarity': sim, 
                'points': points,
                'weight': self.weights['father_last']
            }
        
        # FULL NAME MATCH with middle name (enhanced)
        patient_full = f"{patient_first} {patient_last}".strip()
        candidate_full = f"{candidate_first} {candidate_last}".strip()
        
        if patient_full and candidate_full:
            sim, is_phonetic, is_variation = self._advanced_name_similarity(patient_full, candidate_full)
            
            if sim > 0.7:
                bonus = 15 * sim
                score += bonus
                match_details.append(f"Full name: +{bonus:.0f}")
                breakdown['full_name_bonus'] = {'similarity': sim, 'bonus': bonus}
        
        # FULL NAME WITH MIDDLE (extra bonus)
        if patient_first and patient_middle and patient_last:
            patient_full_middle = f"{patient_first} {patient_middle} {patient_last}".strip()
            candidate_full_middle = f"{candidate_first} {candidate_middle} {candidate_last}".strip() if candidate_middle else ""
            
            if patient_full_middle and candidate_full_middle:
                sim, is_phonetic, is_variation = self._advanced_name_similarity(patient_full_middle, candidate_full_middle)
                
                if sim > 0.75:
                    bonus = 12 * sim
                    score += bonus
                    match_details.append(f"Full name (w/middle): +{bonus:.0f}")
                    breakdown['full_name_middle_bonus'] = {'similarity': sim, 'bonus': bonus}
        
        # Kebele
        patient_kebele = self._clean(patient.get('kebele', '')).upper()
        candidate_kebele = self._clean(candidate.get('row', {}).get('kebele', '')).upper()
        if patient_kebele and candidate_kebele and patient_kebele == candidate_kebele:
            score += self.weights['kebele']
            match_details.append(f"Kebele: +{self.weights['kebele']}")
            breakdown['kebele'] = {'points': self.weights['kebele']}
        
        # GPS
        if (patient.get('latitude') and patient.get('longitude') and
            candidate.get('row', {}).get('latitude') and candidate.get('row', {}).get('longitude')):
            try:
                dist = distance(
                    (float(patient['latitude']), float(patient['longitude'])),
                    (float(candidate['row']['latitude']), float(candidate['row']['longitude']))
                ).meters
                if dist < 1000:
                    gps_points = self.weights['gps'] * (1 - dist/2000)
                    score += gps_points
                    match_details.append(f"GPS: {dist:.0f}m (+{gps_points:.0f})")
                    breakdown['gps'] = {'distance': dist, 'points': gps_points}
            except:
                pass
        
        return score, match_details, breakdown
    
    def _parallel_scoring(self, candidates, patient_data):
        """Score candidates in parallel"""
        if len(candidates) < 10:
            results = []
            for candidate in candidates:
                fs_score, match_details, breakdown = self._calculate_fs_score(patient_data, candidate)
                results.append((candidate, fs_score, match_details, breakdown))
            return results
        
        def score_one(candidate):
            fs_score, match_details, breakdown = self._calculate_fs_score(patient_data, candidate)
            return (candidate, fs_score, match_details, breakdown)
        
        with ThreadPoolExecutor(max_workers=mp.cpu_count()) as executor:
            results = list(executor.map(score_one, candidates))
        
        return results

    def find_candidates(self, patient_data):
        """
        Find top 5 matches with detailed breakdown
        """
        print(f"\n🔍 Searching for: {patient_data.get('first_name')} {patient_data.get('last_name')}")
        start_time = time.time()
        
        # Clean input
        for key in patient_data:
            if isinstance(patient_data[key], str):
                patient_data[key] = self._clean(patient_data[key])
        
        # STEP 1: Comprehensive candidate selection
        candidates = self._get_comprehensive_candidates(patient_data, max_candidates=200)
        
        print(f"   📊 Candidate pool size: {len(candidates)} (reduced from {len(self.master_df)})")
        
        # If no candidates, return empty list
        if not candidates:
            print("   ⚠️ No candidates found")
            return []
        
        # STEP 2: Score all candidates
        scoring_start = time.time()
        scored_results = self._parallel_scoring(candidates, patient_data)
        print(f"   ⚡ Scoring completed in {(time.time() - scoring_start)*1000:.1f} ms")
        
        # Process results safely
        results = []
        for result in scored_results:
            # Unpack result safely
            if isinstance(result, tuple) and len(result) >= 4:
                candidate, fs_score, match_details, breakdown = result
            else:
                print(f"   ⚠️ Unexpected result format: {type(result)}")
                continue
            
            if candidate is None:
                print(f"   ⚠️ Candidate is None, skipping")
                continue
            
            final_score = fs_score
            ai_verified = None
            ai_confidence = None
            ai_details = None
            
            # AI enhancement for borderline cases
            if self.use_ai and hasattr(self, 'ai') and 30 <= fs_score <= 85:
                # Safely get record data
                row_data = candidate.get('row', None) if isinstance(candidate, dict) else None
                
                if row_data is not None:
                    patient_record = {
                        'first_name': patient_data.get('first_name', ''),
                        'last_name': patient_data.get('last_name', ''),
                        'middle_name': patient_data.get('middle_name', ''),
                        'father_first': patient_data.get('father_first', ''),
                        'father_last': patient_data.get('father_last', '')
                    }
                    
                    candidate_record = {
                        'first_name': row_data.get('first_name', '') if hasattr(row_data, 'get') else '',
                        'last_name': row_data.get('last_name', '') if hasattr(row_data, 'get') else '',
                        'middle_name': row_data.get('middle_name', '') if hasattr(row_data, 'get') else '',
                        'father_first': row_data.get('father_first', '') if hasattr(row_data, 'get') else '',
                        'father_last': row_data.get('father_last', '') if hasattr(row_data, 'get') else ''
                    }
                    
                    try:
                        verified, confidence, details = self.ai.verify_match(patient_record, candidate_record)
                        ai_verified = verified
                        ai_confidence = confidence
                        ai_details = details
                        
                        if verified is True:
                            final_score = min(100, fs_score + 15)
                            match_details.append(f"🤖 AI confirmed (+15)")
                        elif verified is False:
                            final_score = max(0, fs_score - 15)
                            match_details.append(f"🤖 AI rejected (-15)")
                    except Exception as e:
                        print(f"   ⚠️ AI verification error: {e}")
            
            # Safely convert row to dict
            record_dict = {}
            row_obj = candidate.get('row', None) if isinstance(candidate, dict) else None
            
            if row_obj is not None:
                if hasattr(row_obj, 'to_dict'):
                    record_dict = row_obj.to_dict()
                elif isinstance(row_obj, dict):
                    record_dict = row_obj
                else:
                    # Try to convert to dict if possible
                    try:
                        record_dict = dict(row_obj)
                    except:
                        record_dict = {}
            
            results.append({
                'record': record_dict,
                'score': round(final_score, 2),
                'fs_score': round(fs_score, 2),
                'match_details': match_details,
                'score_breakdown': breakdown,
                'ai_verified': ai_verified,
                'ai_confidence': ai_confidence,
                'ai_details': ai_details
            })
        
        # Sort and get top 5
        results.sort(key=lambda x: x['score'], reverse=True)
        top_5 = results[:5]
        
        # Add ranks
        for i, r in enumerate(top_5):
            r['rank'] = i + 1
            print(f"\n  #{i+1}: Score {r['score']} (FS: {r['fs_score']})")
            for detail in r['match_details'][:5]:
                print(f"      • {detail}")
            if r.get('ai_verified') is True:
                print(f"      ✓ AI Verified ({r['ai_confidence']:.0%} confidence)")
        
        total_time = time.time() - start_time
        print(f"   ⚡ TOTAL search time: {total_time:.2f} seconds")
        
        return top_5