"""
Compression Selector Module
Chooses compression codec based on query sensitivity and data characteristics
"""

from enum import Enum
from dataclasses import dataclass
from typing import Optional
from .sensitivity import SSTableSensitivity, SensitivityLevel


class CompressionCodec(Enum):
    """Supported compression codecs"""
    UNCOMPRESSED = "uncompressed"
    SNAPPY = "snappy"      # Fast, moderate compression
    ZSTD = "zstd"         # Slower, better compression
    LZ4 = "lz4"           # Very fast, light compression


@dataclass
class CompressionDecision:
    """Compression decision for an SSTable"""
    codec: CompressionCodec
    reason: str
    expected_ratio: float  # Expected compression ratio
    latency_impact_ms: float  # Estimated decompression latency


class CompressionSelector:
    """
    Selects compression codec based on query sensitivity.
    
    Decision logic:
    - CRITICAL/HIGH sensitivity: Light compression (Snappy/LZ4) for fast decompression
    - MEDIUM sensitivity: Balanced (Snappy)
    - LOW sensitivity: Heavy compression (ZSTD) for storage efficiency
    """
    
    # Compression characteristics (empirical estimates)
    CODEC_CHARS = {
        CompressionCodec.UNCOMPRESSED: {'ratio': 1.0, 'latency_ms': 0.0},
        CompressionCodec.LZ4: {'ratio': 2.5, 'latency_ms': 0.5},
        CompressionCodec.SNAPPY: {'ratio': 3.0, 'latency_ms': 1.0},
        CompressionCodec.ZSTD: {'ratio': 4.5, 'latency_ms': 3.0},
    }
    
    def __init__(self, latency_threshold_ms: float = 2.0):
        self.latency_threshold_ms = latency_threshold_ms
        
    def select_compression(
        self,
        sensitivity: SSTableSensitivity,
        data_size_bytes: Optional[int] = None
    ) -> CompressionDecision:
        """Select compression codec based on sensitivity"""
        
        level = sensitivity.sensitivity_level
        score = sensitivity.sensitivity_score
        
        # Decision logic from paper Section III.A
        if level == SensitivityLevel.CRITICAL:
            # Latency-sensitive: minimize decompression overhead
            codec = CompressionCodec.SNAPPY
            reason = "Critical sensitivity: prioritizing query latency"
        elif level == SensitivityLevel.HIGH:
            # Frequently accessed: light compression
            if score >= 0.7:
                codec = CompressionCodec.LZ4
                reason = "High sensitivity + very hot: fastest decompression"
            else:
                codec = CompressionCodec.SNAPPY
                reason = "High sensitivity: balanced compression"
        elif level == SensitivityLevel.MEDIUM:
            # Moderate access: standard compression
            codec = CompressionCodec.SNAPPY
            reason = "Medium sensitivity: default compression"
        else:  # LOW
            # Rarely accessed: maximize compression
            codec = CompressionCodec.ZSTD
            reason = "Low sensitivity: storage-optimized compression"
        
        chars = self.CODEC_CHARS[codec]
        return CompressionDecision(
            codec=codec,
            reason=reason,
            expected_ratio=chars['ratio'],
            latency_impact_ms=chars['latency_ms']
        )
    
    def estimate_query_latency(
        self,
        compressed_size_bytes: int,
        codec: CompressionCodec,
        base_latency_ms: float = 10.0
    ) -> float:
        """
        Estimate query latency including decompression overhead.
        Simplified model for benchmarking.
        """
        chars = self.CODEC_CHARS[codec]
        decompression_time = (compressed_size_bytes / 1024 / 1024) * chars['latency_ms']
        return base_latency_ms + decompression_time
