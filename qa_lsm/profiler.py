"""
Query Profiler Module
Captures query metadata: predicate columns, selectivity, access frequency
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional
from collections import defaultdict
import time


@dataclass
class QueryMetadata:
    """Metadata captured for each query"""
    query_id: str
    timestamp: float
    predicate_columns: List[str]
    selectivity: float  # 0.0 to 1.0 (lower = more selective)
    scan_type: str  # 'point', 'range', 'full_scan'
    latency_ms: Optional[float] = None
    bytes_read: Optional[int] = None


class QueryProfiler:
    """
    Captures and maintains query workload statistics.
    In production, this would parse query logs from the database engine.
    """
    
    def __init__(self):
        self.queries: List[QueryMetadata] = []
        self.column_stats: Dict[str, Dict] = defaultdict(lambda: {
            'access_count': 0,
            'total_selectivity': 0.0,
            'latency_sum': 0.0
        })
        self.query_count = 0
        
    def record_query(self, metadata: QueryMetadata):
        """Record a query and update column statistics"""
        self.queries.append(metadata)
        self.query_count += 1
        
        for col in metadata.predicate_columns:
            self.column_stats[col]['access_count'] += 1
            self.column_stats[col]['total_selectivity'] += metadata.selectivity
            if metadata.latency_ms:
                self.column_stats[col]['latency_sum'] += metadata.latency_ms
    
    def get_column_hotness(self, column: str) -> float:
        """
        Compute hotness score for a column (0.0 to 1.0)
        Based on access frequency and recency
        """
        if column not in self.column_stats:
            return 0.0
        
        stats = self.column_stats[column]
        # Normalize by total queries
        return min(1.0, stats['access_count'] / max(1, self.query_count * 0.3))
    
    def get_average_selectivity(self, column: str) -> float:
        """Get average selectivity for predicate column"""
        if column not in self.column_stats:
            return 1.0
        
        stats = self.column_stats[column]
        if stats['access_count'] == 0:
            return 1.0
        
        return stats['total_selectivity'] / stats['access_count']
    
    def get_workload_summary(self) -> Dict:
        """Return summary statistics for the workload"""
        if not self.queries:
            return {}
        
        latencies = [q.latency_ms for q in self.queries if q.latency_ms]
        return {
            'total_queries': self.query_count,
            'avg_latency_ms': sum(latencies) / len(latencies) if latencies else 0,
            'p95_latency_ms': sorted(latencies)[int(len(latencies) * 0.95)] if len(latencies) > 20 else 0,
            'top_predicate_columns': sorted(
                self.column_stats.keys(),
                key=lambda c: self.column_stats[c]['access_count'],
                reverse=True
            )[:5]
        }
