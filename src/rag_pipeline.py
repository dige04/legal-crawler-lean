"""
RAG (Retrieval-Augmented Generation) Pipeline for Legal Documents
Processes scraped documents into chunks suitable for embedding and retrieval
"""

import json
import logging
import os
import re
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import hashlib
from datetime import datetime
import tiktoken


@dataclass
class ChunkConfig:
    """Configuration for text chunking"""
    chunk_size: int = 1000  # tokens
    chunk_overlap: int = 200  # tokens
    min_chunk_size: int = 100  # tokens
    max_chunk_size: int = 2000  # tokens
    use_semantic_chunking: bool = True
    preserve_sections: bool = True


class RAGPipeline:
    """Processes legal documents for RAG system"""
    
    def __init__(self, config: Optional[ChunkConfig] = None):
        self.config = config or ChunkConfig()
        self.tokenizer = tiktoken.get_encoding("cl100k_base")
        
        # Setup logging
        self._setup_logging()
        
        # Statistics
        self.stats = {
            "total_documents": 0,
            "total_chunks": 0,
            "avg_chunk_size": 0,
            "failed_documents": 0
        }
    
    def _setup_logging(self):
        """Setup logging configuration"""
        os.makedirs("log", exist_ok=True)
        
        logging.basicConfig(
            level=logging.INFO,
            format='%(asctime)s - %(levelname)s - %(message)s',
            handlers=[
                logging.FileHandler("log/rag_pipeline.log"),
                logging.StreamHandler()
            ]
        )
        self.logger = logging.getLogger(__name__)
    
    def process_documents(self, documents: List[Dict]) -> List[Dict]:
        """Process documents into chunks for RAG"""
        all_chunks = []
        self.stats["total_documents"] = len(documents)
        
        self.logger.info(f"Processing {len(documents)} documents for RAG")
        
        for doc_idx, document in enumerate(documents):
            try:
                # Clean and preprocess content
                cleaned_content = self.clean_content(document.get("content", ""))
                
                if not cleaned_content or len(cleaned_content) < 50:
                    self.logger.warning(f"Skipping document {document.get('law_id')} - insufficient content")
                    continue
                
                # Create chunks
                if self.config.use_semantic_chunking:
                    chunks = self.semantic_chunk(cleaned_content, document)
                else:
                    chunks = self.simple_chunk(cleaned_content, document)
                
                # Add metadata to chunks
                for chunk_idx, chunk in enumerate(chunks):
                    chunk_data = {
                        "chunk_id": f"{document.get('law_id', 'unknown')}_{chunk_idx}",
                        "document_id": document.get("law_id", "unknown"),
                        "chunk_index": chunk_idx,
                        "total_chunks": len(chunks),
                        "content": chunk["content"],
                        "tokens": chunk["tokens"],
                        "metadata": {
                            "title": document.get("title", ""),
                            "date": document.get("date", ""),
                            "document_type": document.get("document_type", ""),
                            "issuing_agency": document.get("issuing_agency", ""),
                            "url": document.get("url", ""),
                            "section": chunk.get("section", ""),
                            "section_type": chunk.get("section_type", "")
                        },
                        "embedding_text": self.create_embedding_text(chunk, document),
                        "created_at": datetime.now().isoformat()
                    }
                    all_chunks.append(chunk_data)
                
                self.stats["total_chunks"] += len(chunks)
                
                if (doc_idx + 1) % 100 == 0:
                    self.logger.info(f"Processed {doc_idx + 1}/{len(documents)} documents")
                    
            except Exception as e:
                self.logger.error(f"Error processing document {document.get('law_id')}: {e}")
                self.stats["failed_documents"] += 1
        
        # Calculate statistics
        if all_chunks:
            self.stats["avg_chunk_size"] = sum(c["tokens"] for c in all_chunks) / len(all_chunks)
        
        self.logger.info(f"Created {len(all_chunks)} chunks from {len(documents)} documents")
        return all_chunks
    
    def clean_content(self, content: str) -> str:
        """Clean and normalize document content"""
        if not content:
            return ""
        
        # Remove excessive whitespace
        content = re.sub(r'\s+', ' ', content)
        
        # Remove special characters but keep Vietnamese
        content = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', content)
        
        # Fix common OCR errors in Vietnamese text
        replacements = {
            'ð': 'đ',
            'Ð': 'Đ',
            '–': '-',
            '—': '-',
            '"': '"',
            '"': '"',
            ''': "'",
            ''': "'",
        }
        
        for old, new in replacements.items():
            content = content.replace(old, new)
        
        # Remove duplicate punctuation
        content = re.sub(r'([.!?])\1+', r'\1', content)
        
        # Normalize spaces around punctuation
        content = re.sub(r'\s+([.,;!?])', r'\1', content)
        content = re.sub(r'([.,;!?])(?=[^\s])', r'\1 ', content)
        
        return content.strip()
    
    def semantic_chunk(self, content: str, document: Dict) -> List[Dict]:
        """Create semantic chunks based on document structure"""
        chunks = []
        
        # Try to identify sections
        sections = self.identify_sections(content)
        
        if sections and self.config.preserve_sections:
            # Chunk by sections
            for section in sections:
                section_content = section["content"]
                section_tokens = self.tokenizer.encode(section_content)
                
                if len(section_tokens) <= self.config.max_chunk_size:
                    # Section fits in one chunk
                    chunks.append({
                        "content": section_content,
                        "tokens": len(section_tokens),
                        "section": section.get("title", ""),
                        "section_type": section.get("type", "")
                    })
                else:
                    # Split large section
                    section_chunks = self.split_by_tokens(
                        section_content,
                        self.config.chunk_size,
                        self.config.chunk_overlap
                    )
                    for chunk in section_chunks:
                        chunks.append({
                            "content": chunk,
                            "tokens": len(self.tokenizer.encode(chunk)),
                            "section": section.get("title", ""),
                            "section_type": section.get("type", "")
                        })
        else:
            # Fall back to simple chunking
            chunks = self.simple_chunk(content, document)
        
        return chunks
    
    def simple_chunk(self, content: str, document: Dict) -> List[Dict]:
        """Create simple overlapping chunks"""
        chunks = []
        
        # Split into sentences first
        sentences = self.split_sentences(content)
        
        if not sentences:
            return []
        
        current_chunk = []
        current_tokens = 0
        
        for sentence in sentences:
            sentence_tokens = len(self.tokenizer.encode(sentence))
            
            if current_tokens + sentence_tokens > self.config.chunk_size:
                if current_chunk:
                    # Save current chunk
                    chunk_text = " ".join(current_chunk)
                    chunks.append({
                        "content": chunk_text,
                        "tokens": len(self.tokenizer.encode(chunk_text)),
                        "section": "",
                        "section_type": "content"
                    })
                    
                    # Start new chunk with overlap
                    if self.config.chunk_overlap > 0 and len(current_chunk) > 1:
                        # Keep last few sentences for overlap
                        overlap_sentences = []
                        overlap_tokens = 0
                        
                        for sent in reversed(current_chunk):
                            sent_tokens = len(self.tokenizer.encode(sent))
                            if overlap_tokens + sent_tokens <= self.config.chunk_overlap:
                                overlap_sentences.insert(0, sent)
                                overlap_tokens += sent_tokens
                            else:
                                break
                        
                        current_chunk = overlap_sentences
                        current_tokens = overlap_tokens
                    else:
                        current_chunk = []
                        current_tokens = 0
                
                # Add sentence to chunk if it's not too large
                if sentence_tokens <= self.config.max_chunk_size:
                    current_chunk.append(sentence)
                    current_tokens += sentence_tokens
                else:
                    # Split very long sentence
                    sub_chunks = self.split_by_tokens(
                        sentence,
                        self.config.chunk_size,
                        self.config.chunk_overlap
                    )
                    for sub_chunk in sub_chunks:
                        chunks.append({
                            "content": sub_chunk,
                            "tokens": len(self.tokenizer.encode(sub_chunk)),
                            "section": "",
                            "section_type": "content"
                        })
            else:
                current_chunk.append(sentence)
                current_tokens += sentence_tokens
        
        # Add remaining chunk
        if current_chunk:
            chunk_text = " ".join(current_chunk)
            chunks.append({
                "content": chunk_text,
                "tokens": len(self.tokenizer.encode(chunk_text)),
                "section": "",
                "section_type": "content"
            })
        
        return chunks
    
    def identify_sections(self, content: str) -> List[Dict]:
        """Identify legal document sections"""
        sections = []
        
        # Patterns for Vietnamese legal sections
        patterns = [
            (r"(Chương\s+[IVX\d]+[:\.]?\s*[^\n]*)", "chapter"),
            (r"(Điều\s+\d+[:\.]?\s*[^\n]*)", "article"),
            (r"(Mục\s+\d+[:\.]?\s*[^\n]*)", "section"),
            (r"(Phần\s+[IVX\d]+[:\.]?\s*[^\n]*)", "part")
        ]
        
        # Split content by sections
        lines = content.split('\n')
        current_section = None
        current_content = []
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            # Check if line is a section header
            is_header = False
            for pattern, section_type in patterns:
                match = re.match(pattern, line, re.IGNORECASE)
                if match:
                    # Save previous section
                    if current_section and current_content:
                        current_section["content"] = "\n".join(current_content)
                        sections.append(current_section)
                    
                    # Start new section
                    current_section = {
                        "type": section_type,
                        "title": line,
                        "content": ""
                    }
                    current_content = []
                    is_header = True
                    break
            
            if not is_header and current_section:
                current_content.append(line)
            elif not is_header and not current_section:
                # Content before first section
                if not sections:
                    sections.append({
                        "type": "preamble",
                        "title": "Phần mở đầu",
                        "content": line
                    })
                else:
                    sections[-1]["content"] += "\n" + line
        
        # Save last section
        if current_section and current_content:
            current_section["content"] = "\n".join(current_content)
            sections.append(current_section)
        
        return sections
    
    def split_sentences(self, text: str) -> List[str]:
        """Split text into sentences"""
        # Vietnamese sentence endings
        sentence_endings = r'[.!?]\s+'
        
        # Split by sentence endings
        sentences = re.split(sentence_endings, text)
        
        # Clean and filter sentences
        cleaned_sentences = []
        for sentence in sentences:
            sentence = sentence.strip()
            if sentence and len(sentence) > 10:
                # Add period if missing
                if not sentence[-1] in '.!?':
                    sentence += '.'
                cleaned_sentences.append(sentence)
        
        return cleaned_sentences
    
    def split_by_tokens(self, text: str, chunk_size: int, overlap: int) -> List[str]:
        """Split text by token count"""
        tokens = self.tokenizer.encode(text)
        chunks = []
        
        start = 0
        while start < len(tokens):
            end = min(start + chunk_size, len(tokens))
            chunk_tokens = tokens[start:end]
            chunk_text = self.tokenizer.decode(chunk_tokens)
            chunks.append(chunk_text)
            
            # Move start position considering overlap
            start = end - overlap if overlap > 0 else end
        
        return chunks
    
    def create_embedding_text(self, chunk: Dict, document: Dict) -> str:
        """Create text optimized for embedding"""
        parts = []
        
        # Add document title for context
        if document.get("title"):
            parts.append(f"Văn bản: {document['title']}")
        
        # Add section info if available
        if chunk.get("section"):
            parts.append(f"Phần: {chunk['section']}")
        
        # Add main content
        parts.append(chunk["content"])
        
        # Add metadata as context
        if document.get("document_type"):
            parts.append(f"Loại: {document['document_type']}")
        
        if document.get("issuing_agency"):
            parts.append(f"Cơ quan: {document['issuing_agency']}")
        
        return "\n".join(parts)
    
    def save_chunks(self, chunks: List[Dict], output_file: str = "data/processed/rag_chunks.json"):
        """Save processed chunks"""
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(chunks, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved {len(chunks)} chunks to {output_file}")
        
        # Save statistics
        stats_file = output_file.replace(".json", "_stats.json")
        with open(stats_file, "w", encoding="utf-8") as f:
            json.dump(self.stats, f, indent=2)
        
        # Save chunk index for quick lookup
        index_file = output_file.replace(".json", "_index.json")
        index = {}
        for chunk in chunks:
            doc_id = chunk["document_id"]
            if doc_id not in index:
                index[doc_id] = []
            index[doc_id].append(chunk["chunk_id"])
        
        with open(index_file, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False, indent=2)
        
        self.logger.info(f"Saved chunk index to {index_file}")
    
    def export_for_vector_db(self, chunks: List[Dict], output_file: str = "data/processed/vector_db_export.jsonl"):
        """Export chunks in format suitable for vector databases"""
        os.makedirs(os.path.dirname(output_file), exist_ok=True)
        
        with open(output_file, "w", encoding="utf-8") as f:
            for chunk in chunks:
                # Format for vector DB ingestion
                export_data = {
                    "id": chunk["chunk_id"],
                    "text": chunk["embedding_text"],
                    "metadata": {
                        **chunk["metadata"],
                        "chunk_index": chunk["chunk_index"],
                        "total_chunks": chunk["total_chunks"],
                        "tokens": chunk["tokens"]
                    }
                }
                f.write(json.dumps(export_data, ensure_ascii=False) + "\n")
        
        self.logger.info(f"Exported {len(chunks)} chunks to {output_file} for vector DB")


def main():
    """Main function to run RAG pipeline"""
    import argparse
    
    parser = argparse.ArgumentParser(description="Process documents for RAG system")
    parser.add_argument("--input-file", type=str,
                       default="data/raw/documents/all_documents.json",
                       help="Input JSON file with documents")
    parser.add_argument("--output-file", type=str,
                       default="data/processed/rag_chunks.json",
                       help="Output file for processed chunks")
    parser.add_argument("--chunk-size", type=int, default=1000,
                       help="Target chunk size in tokens")
    parser.add_argument("--chunk-overlap", type=int, default=200,
                       help="Overlap between chunks in tokens")
    parser.add_argument("--semantic", action="store_true",
                       help="Use semantic chunking based on document structure")
    parser.add_argument("--export-vector-db", action="store_true",
                       help="Export in vector database format")
    
    args = parser.parse_args()
    
    # Load documents
    if not os.path.exists(args.input_file):
        print(f"Input file not found: {args.input_file}")
        return
    
    with open(args.input_file, "r", encoding="utf-8") as f:
        documents = json.load(f)
    
    print(f"Loaded {len(documents)} documents from {args.input_file}")
    
    # Configure chunking
    config = ChunkConfig(
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        use_semantic_chunking=args.semantic
    )
    
    # Initialize pipeline
    pipeline = RAGPipeline(config=config)
    
    try:
        # Process documents
        chunks = pipeline.process_documents(documents)
        
        # Save chunks
        pipeline.save_chunks(chunks, args.output_file)
        
        # Export for vector DB if requested
        if args.export_vector_db:
            vector_db_file = args.output_file.replace(".json", "_vector.jsonl")
            pipeline.export_for_vector_db(chunks, vector_db_file)
        
        # Print summary
        print("\n" + "=" * 60)
        print("RAG PIPELINE COMPLETED")
        print("=" * 60)
        print(f"Total documents processed: {pipeline.stats['total_documents']}")
        print(f"Total chunks created: {pipeline.stats['total_chunks']}")
        print(f"Average chunk size: {pipeline.stats['avg_chunk_size']:.1f} tokens")
        print(f"Failed documents: {pipeline.stats['failed_documents']}")
        print(f"Output file: {args.output_file}")
        print("=" * 60)
        
    except KeyboardInterrupt:
        print("\nPipeline interrupted by user")
    except Exception as e:
        logging.error(f"Fatal error: {e}")
        raise


if __name__ == "__main__":
    main()
