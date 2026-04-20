"""
Indexing Advisor Module
Recommends auxiliary indexes (zone maps, bloom filters) based on query patterns
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from .sensitivity import SSTableSensitivity, SensitivityLevel


@dataclass
class IndexRecommendation:
    """Index recommendation for an SSTable"""
    sstable_id: str
    add_zone_maps: bool
    zone_map_columns: List[str]
    bloom_filter_bits: int
    reason: str
    estimated_overhead_percent: float


class IndexingAdvisor:
    """
    Recommends auxiliary indexes based on query sensitivity and column usage.
    
    Decision logic:
    - HIGH/CRITICAL sensitivity with selective predicates: Add zone maps
    - All SSTables: Maintain bloom filters (baseline)
    - LOW sensitivity: Skip zone maps to save space
    """
    
    # Overhead estimates
    ZONE_MAP_OVERHEAD_PER_COLUMN = 0.005  # 0.5% per column
    BLOOM_FILTER_OVERHEAD = 0.01  # 1% baseline
    
    def __init__(self, max_zone_map_columns: int = 3):
        self.max_zone_map_columns = max_zone_map_columns
        
    def recommend(
        self,
        sensitivity: SSTableSensitivity,
        column_selectivity: Dict[str, float]
    ) -> IndexRecommendation:
        """Generate index recommendation for an SSTable"""
        
        level = sensitivity.sensitivity_level
        hot_cols = sensitivity.hot_columns
        
        # Decide on zone maps
        add_zone_maps = level in [SensitivityLevel.HIGH, SensitivityLevel.CRITICAL]
        zone_map_columns = []
        
        if add_zone_maps:
            # Select columns with high access frequency and good selectivity
            scored_columns = []
            for col in hot_cols:
                selectivity = column_selectivity.get(col, 1.0)
                # Prefer columns with low selectivity (more selective predicates)
                score = (1.0 - selectivity) * 0.7 + 0.3  # Weight selectivity
                scored_columns.append((col, score))
            
            scored_columns.sort(key=lambda x: x[1], reverse=True)
            zone_map_columns = [c[0] for c in scored_columns[:self.max_zone_map_columns]]
        
        # Bloom filter tuning
        if level == SensitivityLevel.CRITICAL:
            bloom_bits = 12  # More bits for fewer false positives
        elif level == SensitivityLevel.LOW:
            bloom_bits = 8   # Fewer bits to save space
        else:
            bloom_bits = 10  # Default
        
        # Calculate overhead
        overhead = self.BLOOM_FILTER_OVERHEAD
        if add_zone_maps:
            overhead += len(zone_map_columns) * self.ZONE_MAP_OVERHEAD_PER_COLUMN
        
        # Generate reason
        if add_zone_maps and zone_map_columns:
            reason = f"High sensitivity: zone maps on {', '.join(zone_map_columns)}"
        elif level in [SensitivityLevel.HIGH, SensitivityLevel.CRITICAL]:
            reason = "High sensitivity: bloom filter optimization only"
        else:
            reason = "Standard indexing for low/medium sensitivity"
        
        return IndexRecommendation(
            sstable_id=sensitivity.sstable_id,
            add_zone_maps=add_zone_maps,
            zone_map_columns=zone_map_columns,
            bloom_filter_bits=bloom_bits,
            reason=reason,
            estimated_overhead_percent=overhead * 100
        )
