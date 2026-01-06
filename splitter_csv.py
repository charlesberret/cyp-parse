#!/usr/bin/env python3
"""
Email Mailing List CSV Splitter

Parses a mailing list archive and generates Gephi-compatible CSV files
for network analysis and visualization. Outputs:
- A nodes CSV file containing email metadata
- An edges CSV file containing communication relationships
"""

import argparse
import csv
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class EmailNode:
    """Represents an email message as a node in the network."""
    message_id: str
    index: int
    from_author: str
    date: str
    to_author: str
    subject: str
    in_reply_to: str
    body: str

    def to_row(self) -> list:
        """Convert to a CSV row."""
        return [
            self.message_id,
            self.index,
            self.from_author,
            self.date,
            self.to_author,
            self.subject,
            self.in_reply_to,
            self.body
        ]


@dataclass
class EmailEdge:
    """Represents a relationship between two emails."""
    source: str
    target: str
    edge_type: str = "Directed"

    def to_row(self) -> list:
        """Convert to a CSV row."""
        return [self.source, self.target, self.edge_type]


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Parse mailing list archive and generate Gephi-compatible CSVs.'
    )
    parser.add_argument(
        'input_file',
        nargs='?',
        help='Path to the mailing list archive file'
    )
    parser.add_argument(
        '-o', '--output-dir',
        default='.',
        help='Directory to save output files (default: current directory)'
    )
    return parser.parse_args()


def extract_field(message: str, field_name: str) -> Optional[str]:
    """
    Extract a header field value from an email message.

    Args:
        message: The raw email message text.
        field_name: The header field name (e.g., 'From', 'Date', 'Subject').

    Returns:
        The field value, or None if not found.
    """
    match = re.search(rf'{field_name}: (.*)\n', message)
    if match:
        return match.group(1).strip()
    return None


def extract_plain_text_content(message: str) -> str:
    """
    Extract plain text content from an email message.

    Args:
        message: The raw email message text.

    Returns:
        The plain text body of the email, or empty string if extraction fails.
    """
    match = re.search(r'From: .*Content-Type: text/plain(.*)', message, flags=re.DOTALL)
    if match:
        return match.group(1).strip()
    return ''


def split_messages(file_text: str) -> list[str]:
    """
    Split a mailing list archive into individual messages.

    Args:
        file_text: The full text of the mailing list archive.

    Returns:
        A list of individual email messages.
    """
    return re.split(r'From .*@.* \d{2}:\d{2}:\d{2} \d{4}', file_text)


def normalize_subject(subject: str) -> str:
    """
    Normalize a subject line for comparison by removing Re:/Fwd: prefixes.

    Args:
        subject: The original subject line.

    Returns:
        The normalized subject line.
    """
    # Remove common reply/forward prefixes (case insensitive)
    normalized = re.sub(r'^(Re|Fwd|Fw):\s*', '', subject, flags=re.IGNORECASE)
    # Remove multiple prefixes (Re: Re: Re: ...)
    while re.match(r'^(Re|Fwd|Fw):\s*', normalized, flags=re.IGNORECASE):
        normalized = re.sub(r'^(Re|Fwd|Fw):\s*', '', normalized, flags=re.IGNORECASE)
    return normalized.strip().lower()


def parse_email_message(message: str, index: int) -> Optional[EmailNode]:
    """
    Parse an email message and extract its metadata.

    Args:
        message: The raw email message text.
        index: The message index for ID purposes.

    Returns:
        An EmailNode object, or None if essential fields are missing.
    """
    # Check for date (required field)
    date = extract_field(message, 'Date')
    if not date:
        return None

    # Extract message ID (generate one if missing)
    message_id = extract_field(message, 'Message-ID')
    if not message_id:
        message_id = f"generated-{index}"

    # Extract other fields with defaults
    from_author = extract_field(message, 'From') or 'Unknown'
    to_author = extract_field(message, 'To') or ''
    subject = extract_field(message, 'Subject') or ''
    in_reply_to = extract_field(message, 'In-Reply-To') or ''
    body = extract_plain_text_content(message)

    return EmailNode(
        message_id=message_id,
        index=index,
        from_author=from_author,
        date=date,
        to_author=to_author,
        subject=subject,
        in_reply_to=in_reply_to,
        body=body
    )


def build_edges(nodes: list[EmailNode]) -> list[EmailEdge]:
    """
    Build edges between email nodes based on threading relationships.

    Uses O(n) dictionary lookups instead of O(n²) nested loops.
    Edges are created based on:
    1. Message-ID to In-Reply-To matching (explicit threading)
    2. Normalized subject matching (implicit threading)

    Args:
        nodes: List of EmailNode objects.

    Returns:
        List of EmailEdge objects representing relationships.
    """
    edges: list[EmailEdge] = []
    seen_edges: set[tuple[str, str]] = set()

    # Build lookup dictionaries for O(1) access
    id_to_node: dict[str, EmailNode] = {node.message_id: node for node in nodes}
    subject_to_nodes: dict[str, list[EmailNode]] = {}

    for node in nodes:
        normalized = normalize_subject(node.subject)
        if normalized:
            if normalized not in subject_to_nodes:
                subject_to_nodes[normalized] = []
            subject_to_nodes[normalized].append(node)

    def add_edge(source_id: str, target_id: str) -> None:
        """Add an edge if it doesn't already exist."""
        edge_key = (source_id, target_id)
        if edge_key not in seen_edges and source_id != target_id:
            edges.append(EmailEdge(source=source_id, target=target_id))
            seen_edges.add(edge_key)

    for node in nodes:
        # Check for explicit In-Reply-To threading
        if node.in_reply_to and node.in_reply_to in id_to_node:
            add_edge(node.message_id, node.in_reply_to)

        # Check for subject-based threading
        normalized = normalize_subject(node.subject)
        if normalized and normalized in subject_to_nodes:
            for related_node in subject_to_nodes[normalized]:
                # Only link to earlier messages (by index) to avoid duplicates
                if related_node.index < node.index:
                    add_edge(node.message_id, related_node.message_id)

    return edges


def get_output_basename(input_path: Path) -> str:
    """
    Get the base name for output files from input path.

    Args:
        input_path: Path to the input file.

    Returns:
        The stem (filename without extension) of the input file.
    """
    return input_path.stem


def main() -> None:
    """Main entry point for the CSV splitter."""
    args = parse_arguments()

    # Get input file - from argument or prompt
    if args.input_file:
        file_to_split = args.input_file
    else:
        file_to_split = input('What file should be split? ')

    # Validate input file
    input_path = Path(file_to_split)
    if not input_path.exists():
        print(f"Error: File '{file_to_split}' not found.")
        return

    if not input_path.is_file():
        print(f"Error: '{file_to_split}' is not a file.")
        return

    # Set up output paths
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    basename = get_output_basename(input_path)
    nodefile = output_dir / f"{basename}_nodes.csv"
    edgefile = output_dir / f"{basename}_edges.csv"

    # Read and split the file
    with open(input_path, 'r', encoding='utf-8', errors='replace') as f:
        ftext = f.read()

    messages = split_messages(ftext)

    # Parse all messages into nodes
    all_nodes: list[EmailNode] = []
    skipped_count = 0

    for index, message in enumerate(messages):
        if not message.strip():
            continue

        node = parse_email_message(message, index)
        if node:
            all_nodes.append(node)
        else:
            skipped_count += 1

    # Build edges between nodes
    all_edges = build_edges(all_nodes)

    # Write nodes CSV
    with open(nodefile, 'w', encoding='utf-8', newline='') as nf:
        writer = csv.writer(nf, delimiter=',')
        writer.writerow(['Id', 'Label', 'From Author', 'Date', 'To Author',
                        'Subject', 'In Reply To', 'Body'])
        for node in all_nodes:
            writer.writerow(node.to_row())

    # Write edges CSV
    with open(edgefile, 'w', encoding='utf-8', newline='') as ef:
        writer = csv.writer(ef, delimiter=',')
        writer.writerow(['Source', 'Target', 'Type'])
        for edge in all_edges:
            writer.writerow(edge.to_row())

    print(f"Processed {len(all_nodes)} messages, skipped {skipped_count}.")
    print(f"Found {len(all_edges)} edges (relationships).")
    print(f"Output: {nodefile}, {edgefile}")


if __name__ == '__main__':
    main()
