"""
SSTable Module with Query-Aware Extensions
Supports per-file compression and auxiliary indexes (zone maps)
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
import hashlib
import time

from .compression import CompressionCodec, CompressionDecision


@dataclass
class Block:
    """Data block within an SSTable"""
    block_id: int
    data: bytes
    compression: CompressionCodec
    zone_map: Optional[Dict[str, Any]] = None  # min/max per column
    bloom_filter: Optional[bytes] = None


@dataclass
class SSTable:
    """
    Query-aware SSTable with per-file compression and optional indexes.
    Extends baseline SSTable with QA-LSM metadata.
    """
    sstable_id: str
    level: int
    blocks: List[Block] = field(default_factory=list)
    compression: CompressionCodec = CompressionCodec.SNAPPY
    has_zone_maps: bool = False
    bloom_filter_bits: int = 10
    
    # QA-LSM metadata
    sensitivity_score: float = 0.0
    access_count: int = 0
    hot_columns: List[str] = field(default_factory=list)
    created_at: float = field(default_factory=time.time)
    
    def size_bytes(self) -> int:
        """Estimate total size in bytes"""
        return sum(len(b.data) for b in self.blocks)
    
    def compressed_size_bytes(self) -> int:
        """Estimate compressed size"""
        ratios = {
            CompressionCodec.UNCOMPRESSED: 1.0,
            CompressionCodec.LZ4: 2.5,
            CompressionCodec.SNAPPY: 3.0,
            CompressionCodec.ZSTD: 4.5,
        }
        return self.size_bytes() / ratios.get(self.compression, 1.0)
    
    def get_zone_map(self, column: str, block_id: int) -> Optional[Dict]:
        """Get zone map for a column in a block"""
        if not self.has_zone_maps:
            return None
        block = self.blocks[block_id]
        if block.zone_map and column in block.zone_map:
            return block.zone_map[column]
        return None
    
    def can_skip_block(self, block_id: int, predicate: Dict) -> bool:
        """
        Check if a block can be skipped using zone maps.
        predicate: {'column': 'price', 'op': '>', 'value': 100}
        """
        if not self.has_zone_maps:
            return False
        
        block = self.blocks[block_id]
        if not block.zone_map:
            return False
        
        col = predicate.get('column')
        if not col or col not in block.zone_map:
            return False
        
        zone = block.zone_map[col]
        op = predicate.get('op', '=')
        val = predicate.get('value')
        
        # Simple zone map pruning
        if op == '>' and zone.get('max', float('inf')) <= val:
            return True
        if op == '<' and zone.get('min', float('-inf')) >= val:
            return True
        if op == '=' and (zone.get('min', val) > val or zone.get('max', val) < val):
            return True
        
        return False


class SSTableBuilder:
    """
    Builds SSTables with query-aware compression and indexing.
    """
    
    def __init__(self, sstable_id: str, level: int = 0):
        self.sstable_id = sstable_id
        self.level = level
        self.blocks: List[Block] = []
        self.compression = CompressionCodec.SNAPPY  # Default
        self.has_zone_maps = False
        self.hot_columns: List[str] = []
        
    def set_compression(self, codec: CompressionCodec):
        """Set compression codec for this SSTable"""
        self.compression = codec
        return self
    
    def enable_zone_maps(self, columns: List[str]):
        """Enable zone maps for specified columns"""
        self.has_zone_maps = True
        self.hot_columns = columns
        return self
    
    def add_block(self, data: bytes, block_id: int, zone_map: Optional[Dict] = None):
        """Add a data block"""
        block = Block(
            block_id=block_id,
            data=data,
            compression=self.compression,
            zone_map=zone_map if self.has_zone_maps else None
        )
        self.blocks.append(block)
        return self
    
    def build(self) -> SSTable:
        """Build the SSTable"""
        return SSTable(
            sstable_id=self.sstable_id,
            level=self.level,
            blocks=self.blocks,
            compression=self.compression,
            has_zone_maps=self.has_zone_maps,
            hot_columns=self.hot_columns
        )
