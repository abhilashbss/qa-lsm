"""
Query Sensitivity Tracker
Computes sensitivity scores for SSTables based on query access patterns
"""

from dataclasses import dataclass
from typing import Dict, List, Optional
from enum import Enum


class SensitivityLevel(Enum):
    """Query sensitivity levels for SSTables"""
    LOW = "low"           # Rarely queried, full scans
    MEDIUM = "medium"     # Moderate access
    HIGH = "high"         # Frequently accessed, selective queries
    CRITICAL = "critical" # Hot data, latency-sensitive


@dataclass
class SSTableSensitivity:
    """Sensitivity metadata for an SSTable"""
    sstable_id: str
    sensitivity_level: SensitivityLevel
    sensitivity_score: float  # 0.0 to 1.0
    access_count: int
    avg_selectivity: float
    hot_columns: List[str]
    last_access_time: Optional[float] = None


class QuerySensitivityTracker:
    """
    Tracks query sensitivity for SSTables and computes scores
    for compaction and indexing decisions.
    """
    
    def __init__(self, decay_factor: float = 0.95):
        self.sstable_stats: Dict[str, SSTableSensitivity] = {}
        self.decay_factor = decay_factor  # Time-decay for hotness
        self.column_to_sstables: Dict[str, set] = {}
        
    def record_sstable_access(
        self,
        sstable_id: str,
        predicate_columns: List[str],
        selectivity: float,
        timestamp: float
    ):
        """Record an access to an SSTable"""
        if sstable_id not in self.sstable_stats:
            self.sstable_stats[sstable_id] = SSTableSensitivity(
                sstable_id=sstable_id,
                sensitivity_level=SensitivityLevel.LOW,
                sensitivity_score=0.0,
                access_count=0,
                avg_selectivity=1.0,
                hot_columns=[]
            )
        
        stats = self.sstable_stats[sstable_id]
        stats.access_count += 1
        stats.last_access_time = timestamp
        
        # Update average selectivity (exponential moving average)
        alpha = 0.3
        stats.avg_selectivity = (1 - alpha) * stats.avg_selectivity + alpha * selectivity
        
        # Track hot columns
        for col in predicate_columns:
            if col not in stats.hot_columns:
                stats.hot_columns.append(col)
            if col not in self.column_to_sstables:
                self.column_to_sstables[col] = set()
            self.column_to_sstables[col].add(sstable_id)
        
        # Recompute sensitivity score
        self._update_sensitivity_score(stats)
    
    def _update_sensitivity_score(self, stats: SSTableSensitivity):
        """Compute sensitivity score based on access patterns"""
        # Base score from access count (log scale)
        import math
        access_score = min(1.0, math.log1p(stats.access_count) / 10.0)
        
        # Selectivity bonus (lower selectivity = more selective = higher score)
        selectivity_bonus = (1.0 - stats.avg_selectivity) * 0.3
        
        # Recency bonus
        recency_bonus = 0.0
        if stats.last_access_time:
            import time
            age_hours = (time.time() - stats.last_access_time) / 3600
            recency_bonus = max(0, 0.2 * (1.0 - age_hours / 24.0))
        
        stats.sensitivity_score = min(1.0, access_score + selectivity_bonus + recency_bonus)
        
        # Update sensitivity level
        if stats.sensitivity_score >= 0.8:
            stats.sensitivity_level = SensitivityLevel.CRITICAL
        elif stats.sensitivity_score >= 0.5:
            stats.sensitivity_level = SensitivityLevel.HIGH
        elif stats.sensitivity_score >= 0.2:
            stats.sensitivity_level = SensitivityLevel.MEDIUM
        else:
            stats.sensitivity_level = SensitivityLevel.LOW
    
    def get_sensitivity(self, sstable_id: str) -> Optional[SSTableSensitivity]:
        """Get sensitivity metadata for an SSTable"""
        return self.sstable_stats.get(sstable_id)
    
    def apply_decay(self):
        """Apply time-decay to all sensitivity scores"""
        for stats in self.sstable_stats.values():
            stats.sensitivity_score *= self.decay_factor
            self._update_sensitivity_score(stats)
    
    def get_sstables_by_level(self, level: SensitivityLevel) -> List[str]:
        """Get all SSTables at a given sensitivity level"""
        return [
            s.sstable_id for s in self.sstable_stats.values()
            if s.sensitivity_level == level
        ]
