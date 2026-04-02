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
            # NEW: Location indexes for fast blocking
        self.index_by_kebele = defaultdict(list)
        self.index_by_cluster = defaultdict(list)
        self.index_by_site = defaultdict(list)
        
        for idx, row in self.master_df.iterrows():
            kebele = self._clean_for_index(str(row.get('kebele', ''))).upper()
            cluster = self._clean_for_index(str(row.get('clusterid', ''))).upper()
            site = self._clean_for_index(str(row.get('site', ''))).upper()
            
            if kebele:
                self.index_by_kebele[kebele].append(idx)
            if cluster:
                self.index_by_cluster[cluster].append(idx)
            if site:
                self.index_by_site[site].append(idx)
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
                    'Kebele', 'clusterid', 'site', 'cluster']  # Add all location fields
        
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
    def _handle_site_name_patterns(self, patient_data, candidate_data, site):
        """
        Handle special name patterns for Harar and Kersa sites
        Returns adjusted similarity score
        """
        if not site or site.upper() not in ['HARAR', 'KERSA', 'HARER']:
            return None
        
        patient_first = patient_data.get('first_name', '').upper()
        patient_middle = patient_data.get('middle_name', '').upper()
        patient_last = patient_data.get('last_name', '').upper()
        
        candidate_first = candidate_data.get('first_name', '').upper()
        candidate_middle = candidate_data.get('middle_name', '').upper()
        candidate_last = candidate_data.get('last_name', '').upper()
        
        adjustments = []
        
        # ========== SCENARIO 1: Missing Last Name Only ==========
        # Pattern: Patient has first + middle, no last
        # Candidate has first + middle, no last
        if (patient_first and patient_middle and not patient_last and
            candidate_first and candidate_middle and not candidate_last):
            
            # Compare first + middle as full name
            patient_full = f"{patient_first} {patient_middle}"
            candidate_full = f"{candidate_first} {candidate_middle}"
            
            sim = self._name_similarity(patient_full, candidate_full)
            adjustments.append({
                'type': 'missing_last_name',
                'boost': sim * 15,
                'description': f"Both missing last name, comparing first+middle: {sim:.0%}"
            })
        
        # ========== SCENARIO 2: Missing Middle Name (Last name is actually middle) ==========
        # Pattern: Patient has first + last (but last is actually middle name)
        # Candidate has first + middle + last
        elif (patient_first and patient_last and not patient_middle and
            candidate_first and candidate_middle and candidate_last):
            
            # Compare patient last with candidate middle (true middle)
            sim_middle = self._name_similarity(patient_last, candidate_middle)
            # Compare patient last with candidate last (if nothing else)
            sim_last = self._name_similarity(patient_last, candidate_last)
            
            best_sim = max(sim_middle, sim_last)
            adjustments.append({
                'type': 'missing_middle_name',
                'boost': best_sim * 20,
                'description': f"Patient missing middle, comparing with candidate middle: {best_sim:.0%}"
            })
        
        # ========== SCENARIO 3: Swapped Middle and Last Name ==========
        # Pattern: Patient has middle + last swapped compared to candidate
        elif (patient_first and patient_middle and patient_last and
            candidate_first and candidate_middle and candidate_last):
            
            # Check if middle and last are swapped
            # Compare patient middle with candidate last
            mid_vs_last = self._name_similarity(patient_middle, candidate_last)
            # Compare patient last with candidate middle
            last_vs_mid = self._name_similarity(patient_last, candidate_middle)
            
            if mid_vs_last > 0.7 or last_vs_mid > 0.7:
                # Names are swapped!
                swap_score = (mid_vs_last + last_vs_mid) / 2
                adjustments.append({
                    'type': 'swapped_names',
                    'boost': swap_score * 25,
                    'description': f"Middle and last name swapped! Match score: {swap_score:.0%}"
                })
        
        return adjustments


    def _calculate_fs_score(self, patient, candidate):
        """
        Enhanced score calculation with site-specific name pattern handling
        """
        score = 0
        match_details = []
        breakdown = {}
        
        # Get site from candidate (assuming 'site' column exists)
        candidate_site = candidate.get('row', {}).get('site', '') if isinstance(candidate, dict) else candidate.get('site', '')
        
        # Clean data
        patient_first = self._clean(patient.get('first_name', '')).upper()
        patient_last = self._clean(patient.get('last_name', '')).upper()
        patient_middle = self._clean(patient.get('middle_name', '')).upper()
        
        candidate_first = self._clean(candidate.get('row', {}).get('first_name', '')).upper()
        candidate_last = self._clean(candidate.get('row', {}).get('last_name', '')).upper()
        candidate_middle = self._clean(candidate.get('row', {}).get('middle_name', '')).upper()
        
        # ========== SITE-SPECIFIC NAME PATTERN HANDLING ==========
        site_adjustments = self._handle_site_name_patterns(patient, candidate, candidate_site)
        
        if site_adjustments:
            for adj in site_adjustments:
                score += adj['boost']
                match_details.append(f"📍 {adj['description']}")
                print(f"      📍 Site pattern ({adj['type']}): +{adj['boost']:.1f} pts")
        
        # ========== REGULAR NAME MATCHING ==========
        # First name
        if patient_first and candidate_first:
            sim = self._advanced_name_similarity(patient_first, candidate_first)[0]
            if sim > 0.6:
                points = self.weights['first_name'] * sim
                score += points
                match_details.append(f"First: {sim:.0%}")
                breakdown['first_name'] = {'similarity': sim, 'points': points}
        
        # Last name - but with special handling for swapped names
        if patient_last and candidate_last:
            sim = self._advanced_name_similarity(patient_last, candidate_last)[0]
            if sim > 0.6:
                points = self.weights['last_name'] * sim
                score += points
                match_details.append(f"Last: {sim:.0%}")
                breakdown['last_name'] = {'similarity': sim, 'points': points}
        
        # Middle name
        if patient_middle and candidate_middle:
            sim = self._advanced_name_similarity(patient_middle, candidate_middle)[0]
            if sim > 0.5:
                points = self.weights.get('middle_name', 15) * sim
                score += points
                match_details.append(f"Middle: {sim:.0%}")
                breakdown['middle_name'] = {'similarity': sim, 'points': points}
        
        # ========== SPECIAL: If site is Harar/Kersa, try alternative name combinations ==========
        if candidate_site and candidate_site.upper() in ['HARAR', 'KERSA', 'HARER']:
            
            # Try matching patient name with candidate's alternative order
            # If patient has no middle name, try matching with candidate's middle + last
            if not patient_middle and candidate_middle and candidate_last:
                alt_sim = self._advanced_name_similarity(patient_last, f"{candidate_middle} {candidate_last}")[0]
                if alt_sim > 0.7:
                    bonus = 10 * alt_sim
                    score += bonus
                    match_details.append(f"Alt name match: +{bonus:.0f}")
            
            # Try matching patient's full name with candidate's full name (considering swaps)
            patient_full = f"{patient_first} {patient_middle} {patient_last}".strip()
            candidate_full = f"{candidate_first} {candidate_middle} {candidate_last}".strip()
            
            if patient_full and candidate_full:
                full_sim = self._advanced_name_similarity(patient_full, candidate_full)[0]
                if full_sim > 0.7:
                    bonus = 12 * full_sim
                    score += bonus
                    match_details.append(f"Full name: +{bonus:.0f}")
        
        # ... rest of your existing code (father's names, kebele, GPS, etc.) ...
        
        return score, match_details, breakdown
    
    def _get_comprehensive_candidates(self, patient_data, max_candidates=500):
        """
        Comprehensive candidate selection with site-specific handling
        """
        patient_first = self._clean_for_index(patient_data.get('first_name', '')).upper()
        patient_last = self._clean_for_index(patient_data.get('last_name', '')).upper()
        patient_middle = self._clean_for_index(patient_data.get('middle_name', '')).upper()
        patient_father_first = self._clean_for_index(patient_data.get('father_first', '')).upper()
        patient_father_last = self._clean_for_index(patient_data.get('father_last', '')).upper()
        
        # Get location fields from patient data
        patient_kebele = self._clean_for_index(patient_data.get('kebele', '')).upper()
        patient_clusterid = self._clean_for_index(patient_data.get('clusterid', '')).upper()
        patient_site = self._clean_for_index(patient_data.get('site', '')).upper()
        
        candidates = {}
        location_conditions = []
        
        # ========== SITE-SPECIFIC MODE ==========
        site_specific_mode = patient_site in ['HARAR', 'KERSA', 'HARER']
        if site_specific_mode:
            print(f"   📍 Site-specific mode enabled for: {patient_site}")
        
        # ========== COMBINED GEOGRAPHIC BLOCKING ==========
        if patient_kebele:
            location_conditions.append(f"Kebele = '{patient_kebele}'")
        if patient_clusterid:
            location_conditions.append(f"ClusterID = '{patient_clusterid}'")
        if patient_site:
            location_conditions.append(f"Site = '{patient_site}'")
        
        # If ANY location fields are provided, block by ALL of them (AND condition)
        if location_conditions:
            print(f"   📍 Blocking by: {', '.join(location_conditions)}")
            
            for idx, row in self.master_df.iterrows():
                match = True
                
                # Check each location condition (ALL must match) - CASE-INSENSITIVE
                if patient_kebele:
                    row_kebele = ''
                    if 'Kebele' in row:
                        row_kebele = self._clean_for_index(str(row['Kebele'])).upper()
                    elif 'kebele' in row:
                        row_kebele = self._clean_for_index(str(row['kebele'])).upper()
                    
                    if row_kebele != patient_kebele and patient_kebele not in row_kebele and row_kebele not in patient_kebele:
                        match = False
                
                if match and patient_clusterid:
                    row_clusterid = str(row.get('clusterid', '')).upper()
                    if row_clusterid != patient_clusterid and patient_clusterid not in row_clusterid and row_clusterid not in patient_clusterid:
                        match = False
                
                if match and patient_site:
                    row_site = self._clean_for_index(str(row.get('site', ''))).upper()
                    if row_site != patient_site and patient_site not in row_site and row_site not in patient_site:
                        match = False
                
                if match:
                    if idx < len(self.processed_records):
                        candidates[idx] = self.processed_records[idx]
            
            print(f"   📍 Location-blocked candidates: {len(candidates)}")
            
            # If we found candidates with combined location blocking, use them
            if candidates:
                candidate_list = list(candidates.values())
                # Sort by priority within location block
                def priority_score(record):
                    score = 0
                    if patient_first and record['first'] == patient_first:
                        score += 100
                    if patient_last and record['last'] == patient_last:
                        score += 100
                    if patient_middle and record['middle'] == patient_middle:
                        score += 80
                    return -score
                candidate_list.sort(key=priority_score)
                print(f"   📍 Using location-blocked candidates: {len(candidate_list)}")
                return candidate_list[:max_candidates]
            else:
                print(f"   ⚠️ No exact matches found with combined location, trying broader location search...")
                
                # BROADER SEARCH: Try matching at least ONE location field
                broader_candidates = {}
                for idx, row in self.master_df.iterrows():
                    match_count = 0
                    
                    if patient_kebele:
                        row_kebele = ''
                        if 'Kebele' in row:
                            row_kebele = self._clean_for_index(str(row['Kebele'])).upper()
                        elif 'kebele' in row:
                            row_kebele = self._clean_for_index(str(row['kebele'])).upper()
                        if row_kebele == patient_kebele or patient_kebele in row_kebele or row_kebele in patient_kebele:
                            match_count += 1
                    
                    if patient_clusterid:
                        row_clusterid = str(row.get('clusterid', '')).upper()
                        if row_clusterid == patient_clusterid or patient_clusterid in row_clusterid or row_clusterid in patient_clusterid:
                            match_count += 1
                    
                    if patient_site:
                        row_site = self._clean_for_index(str(row.get('site', ''))).upper()
                        if row_site == patient_site or patient_site in row_site or row_site in patient_site:
                            match_count += 1
                    
                    required_matches = min(len(location_conditions), 2)
                    if match_count >= required_matches:
                        if idx < len(self.processed_records):
                            broader_candidates[idx] = self.processed_records[idx]
                
                if broader_candidates:
                    print(f"   📍 Broader location search found: {len(broader_candidates)} candidates")
                    candidate_list = list(broader_candidates.values())
                    return candidate_list[:max_candidates]
        
        # ========== FALLBACK: NAME-BASED SEARCH ==========
        print(f"   ⚠️ No candidates from location blocking, falling back to name-based search...")
        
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
        Find top 5 matches - FIRST apply location blocking, THEN name matching
        """
        print(f"\n🔍 Searching for: {patient_data.get('first_name')} {patient_data.get('last_name')}")
        start_time = time.time()
        
        # Clean input
        for key in patient_data:
            if isinstance(patient_data[key], str):
                patient_data[key] = self._clean(patient_data[key])
        
        # ========== STEP 1: LOCATION BLOCKING (Filter the dataset) ==========
        filtered_df = self.master_df.copy()
        location_filters_applied = []
        
        # Get location fields
        patient_kebele = self._clean_for_index(patient_data.get('kebele', '')).upper()
        patient_clusterid = self._clean_for_index(patient_data.get('clusterid', '')).upper()
        patient_site = self._clean_for_index(patient_data.get('site', '')).upper()
        
        # Apply location filters
        if patient_kebele:
            # Filter by Kebele (try both column names)
            kebele_matches = []
            for idx, row in filtered_df.iterrows():
                row_kebele = ''
                if 'Kebele' in row:
                    row_kebele = self._clean_for_index(str(row['Kebele'])).upper()
                elif 'kebele' in row:
                    row_kebele = self._clean_for_index(str(row['kebele'])).upper()
                if row_kebele == patient_kebele or patient_kebele in row_kebele or row_kebele in patient_kebele:
                    kebele_matches.append(idx)
            if kebele_matches:
                filtered_df = filtered_df.loc[kebele_matches]
                location_filters_applied.append(f"Kebele='{patient_kebele}'")
                print(f"   📍 After Kebele filter: {len(filtered_df)} records")
        
        if patient_clusterid and len(filtered_df) > 0:
            # Filter by clusterid
            cluster_matches = []
            for idx, row in filtered_df.iterrows():
                row_clusterid = str(row.get('clusterid', '')).upper()
                if row_clusterid == patient_clusterid or patient_clusterid in row_clusterid or row_clusterid in patient_clusterid:
                    cluster_matches.append(idx)
            if cluster_matches:
                filtered_df = filtered_df.loc[cluster_matches]
                location_filters_applied.append(f"ClusterID='{patient_clusterid}'")
                print(f"   📍 After Cluster filter: {len(filtered_df)} records")
        
        if patient_site and len(filtered_df) > 0:
            # Filter by site
            site_matches = []
            for idx, row in filtered_df.iterrows():
                row_site = self._clean_for_index(str(row.get('site', ''))).upper()
                if row_site == patient_site or patient_site in row_site or row_site in patient_site:
                    site_matches.append(idx)
            if site_matches:
                filtered_df = filtered_df.loc[site_matches]
                location_filters_applied.append(f"Site='{patient_site}'")
                print(f"   📍 After Site filter: {len(filtered_df)} records")
        
        # If location filters were applied, use filtered dataframe for matching
        if location_filters_applied:
            print(f"   📍 Location filters applied: {', '.join(location_filters_applied)}")
            print(f"   📍 Filtered dataset size: {len(filtered_df)} records (from {len(self.master_df)})")
            
            if len(filtered_df) == 0:
                print(f"   ⚠️ No records match the location filters. Try broader location or remove filters.")
                # Fall back to full dataset with warning
                filtered_df = self.master_df
                print(f"   📍 Falling back to full dataset: {len(filtered_df)} records")
        else:
            print(f"   📍 No location filters applied, using full dataset: {len(filtered_df)} records")
        
        # ========== STEP 2: CANDIDATE SELECTION from filtered data ==========
        # Create a temporary matcher with filtered data
        temp_processed_records = []
        for idx, row in filtered_df.iterrows():
            first = self._clean_for_index(str(row.get('first_name', ''))).upper()
            last = self._clean_for_index(str(row.get('last_name', ''))).upper()
            middle = self._clean_for_index(str(row.get('middle_name', ''))).upper()
            
            if not first and not last:
                continue
            
            temp_processed_records.append({
                'idx': idx,
                'row': row,
                'first': first,
                'last': last,
                'middle': middle
            })
        
        # Score the filtered candidates
        print(f"   🔄 Scoring {len(temp_processed_records)} filtered candidates...")
        scoring_start = time.time()
        
        results = []
        for candidate in temp_processed_records:
            fs_score, match_details, breakdown = self._calculate_fs_score(patient_data, candidate)
            
            final_score = fs_score
            ai_verified = None
            ai_confidence = None
            ai_details = None
            
            # AI enhancement for borderline cases
            if self.use_ai and hasattr(self, 'ai') and 30 <= fs_score <= 85:
                patient_record = {
                    'first_name': patient_data.get('first_name', ''),
                    'last_name': patient_data.get('last_name', ''),
                    'middle_name': patient_data.get('middle_name', ''),
                    'father_first': patient_data.get('father_first', ''),
                    'father_last': patient_data.get('father_last', '')
                }
                
                candidate_record = {
                    'first_name': candidate['row'].get('first_name', ''),
                    'last_name': candidate['row'].get('last_name', ''),
                    'middle_name': candidate['row'].get('middle_name', ''),
                    'father_first': candidate['row'].get('father_first', ''),
                    'father_last': candidate['row'].get('father_last', '')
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
                    print(f"      AI error: {e}")
            
            results.append({
                'record': candidate['row'].to_dict(),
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
            for detail in r['match_details'][:3]:
                print(f"      • {detail}")
            if r.get('ai_verified') is True:
                print(f"      ✓ AI Verified ({r['ai_confidence']:.0%} confidence)")
        
        elapsed = time.time() - start_time
        print(f"   ⚡ TOTAL search time: {elapsed:.2f} seconds")
        
        return top_5
