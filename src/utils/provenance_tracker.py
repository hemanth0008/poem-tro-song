import sqlite3
import json
import time
from typing import Dict, List, Optional
import logging

logger = logging.getLogger(__name__)

class ProvenanceTracker:
    def __init__(self, db_path: str = None):
        import config
        if db_path is None:
            self.db_path = config.PROVENANCE_DB_PATH
        else:
            self.db_path = db_path
        logger.info(f"ProvenanceTracker initialized with DB path: {self.db_path}")
        self._ensure_data_dir()
        self._init_database()
    
    def _ensure_data_dir(self):
        import os
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
    
    def _init_database(self):
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS generations (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    poem_text TEXT NOT NULL,
                    user_style TEXT,
                    emotion TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    tempo INTEGER NOT NULL,
                    musical_key TEXT NOT NULL,
                    instrumentation TEXT NOT NULL,
                    genre TEXT NOT NULL,
                    refinement_applied INTEGER NOT NULL,
                    refinement_iterations INTEGER DEFAULT 0,
                    final_alignment_score REAL,
                    output_file TEXT,
                    metadata_file TEXT,
                    created_at INTEGER NOT NULL,
                    completed_at INTEGER
                )
            ''')
            
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS refinement_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    generation_id INTEGER NOT NULL,
                    iteration INTEGER NOT NULL,
                    adjustments TEXT NOT NULL,
                    previous_score REAL,
                    new_score REAL,
                    timestamp INTEGER NOT NULL,
                    FOREIGN KEY (generation_id) REFERENCES generations(id)
                )
            ''')
            
            conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Database initialization failed: {e}")
        finally:
            if conn:
                conn.close()
    
    def start_generation(
        self, 
        session_id: str,
        poem_text: str,
        emotion: str,
        confidence: float,
        control_signals: Dict,
        user_style: Optional[str] = None
    ) -> int:
        conn = None
        generation_id = 0
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO generations (
                    session_id, poem_text, user_style, emotion, confidence,
                    tempo, musical_key, instrumentation, genre,
                    refinement_applied, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                session_id,
                poem_text,
                user_style,
                emotion,
                confidence,
                # Prefer tempo_bpm; fallback to tempo
                int(control_signals.get('tempo_bpm', control_signals.get('tempo', 0))),
                control_signals.get('key', ''),
                json.dumps(control_signals.get('instrumentation', [])),
                control_signals.get('genre', ''),
                0,
                int(time.time())
            ))
            
            generation_id = cursor.lastrowid if cursor.lastrowid is not None else 0
            conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Failed to start generation for session {session_id}: {e}")
        finally:
            if conn:
                conn.close()
        
        return generation_id
    
    def log_refinement(
        self,
        generation_id: int,
        iteration: int,
        adjustments: Dict,
        previous_score: float,
        new_score: float
    ):
        conn = None
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            
            cursor.execute('''
                INSERT INTO refinement_history (
                    generation_id, iteration, adjustments,
                    previous_score, new_score, timestamp
                ) VALUES (?, ?, ?, ?, ?, ?)
            ''', (
                generation_id,
                iteration,
                json.dumps(adjustments),
                previous_score,
                new_score,
                int(time.time())
            ))
            
            cursor.execute('''
                UPDATE generations
                SET refinement_applied = 1,
                    refinement_iterations = ?
                WHERE id = ?
            ''', (iteration, generation_id))
            
            conn.commit()
        except sqlite3.Error as e:
            logger.error(f"Failed to log refinement for generation {generation_id}: {e}")
        finally:
            if conn:
                conn.close()
    
    def complete_generation(
        self,
        generation_id: int,
        final_alignment_score: float,
        output_file: str,
        metadata_file: str
    ):
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            UPDATE generations
            SET final_alignment_score = ?,
                output_file = ?,
                metadata_file = ?,
                completed_at = ?
            WHERE id = ?
        ''', (
            final_alignment_score,
            output_file,
            metadata_file,
            int(time.time()),
            generation_id
        ))
        
        conn.commit()
        conn.close()
    
    def get_generation_lineage(self, generation_id: int) -> Optional[Dict]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('SELECT * FROM generations WHERE id = ?', (generation_id,))
        row = cursor.fetchone()
        
        if not row:
            conn.close()
            return None
        
        generation = dict(row)
        generation['instrumentation'] = json.loads(generation['instrumentation'])
        
        cursor.execute('''
            SELECT * FROM refinement_history
            WHERE generation_id = ?
            ORDER BY iteration
        ''', (generation_id,))
        
        refinements = []
        for ref_row in cursor.fetchall():
            ref = dict(ref_row)
            ref['adjustments'] = json.loads(ref['adjustments'])
            refinements.append(ref)
        
        generation['refinement_history'] = refinements
        
        conn.close()
        return generation
    
    def get_recent_generations(self, limit: int = 10) -> List[Dict]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, emotion, tempo, musical_key, genre,
                   refinement_applied, created_at, completed_at
            FROM generations
            ORDER BY created_at DESC
            LIMIT ?
        ''', (limit,))
        
        generations = []
        for row in cursor.fetchall():
            generations.append(dict(row))
        
        conn.close()
        return generations
    
    def get_statistics(self) -> Dict:
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT COUNT(*) FROM generations')
        total_generations = cursor.fetchone()[0]
        
        cursor.execute('SELECT COUNT(*) FROM generations WHERE refinement_applied = 1')
        refined_count = cursor.fetchone()[0]
        
        cursor.execute('SELECT emotion, COUNT(*) as count FROM generations GROUP BY emotion')
        emotion_distribution = {}
        for row in cursor.fetchall():
            emotion_distribution[row[0]] = row[1]
        
        cursor.execute('SELECT AVG(final_alignment_score) FROM generations WHERE final_alignment_score IS NOT NULL')
        avg_alignment = cursor.fetchone()[0] or 0
        
        conn.close()
        
        return {
            'total_generations': total_generations,
            'refined_count': refined_count,
            'emotion_distribution': emotion_distribution,
            'average_alignment_score': round(avg_alignment, 2)
        }

if __name__ == "__main__":
    tracker = ProvenanceTracker()
    
    test_controls = {
        'tempo': 70,
        'key': 'A minor',
        'instrumentation': ['solo piano', 'cello'],
        'genre': 'melancholic ballad'
    }
    
    gen_id = tracker.start_generation(
        session_id="test_session_1",
        poem_text="The sun sets, a mournful hue",
        emotion="Sadness",
        confidence=0.92,
        control_signals=test_controls
    )
    
    print(f"Generation started with ID: {gen_id}")
    
    tracker.log_refinement(
        generation_id=gen_id,
        iteration=1,
        adjustments={'tempo': 65},
        previous_score=0.7,
        new_score=0.9
    )
    
    tracker.complete_generation(
        generation_id=gen_id,
        final_alignment_score=0.9,
        output_file="output.wav",
        metadata_file="metadata.json"
    )
    
    lineage = tracker.get_generation_lineage(gen_id)
    print("\nGeneration Lineage:")
    print(json.dumps(lineage, indent=2))
    
    stats = tracker.get_statistics()
    print("\nStatistics:")
    print(json.dumps(stats, indent=2))
