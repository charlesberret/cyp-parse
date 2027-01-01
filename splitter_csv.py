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

# Placeholder the archives use for messages sent without a subject
NO_SUBJECT = 'no subject'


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
    basis: str  # 'reply' (from In-Reply-To) or 'subject' (inferred)
    edge_type: str = "Directed"

    def to_row(self) -> list:
        """Convert to a CSV row."""
        return [self.source, self.target, self.edge_type, self.basis]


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
    parser.add_argument(
        '--sparse',
        action='store_true',
        help='Link each message only to the one it replies to, falling back to '
             'the previous message with the same subject'
    )
    return parser.parse_args()


def decode_line(line: bytes) -> str:
    """
    Decode a line as UTF-8, or as Windows-1252 if it isn't valid UTF-8.

    The few bytes Windows-1252 leaves undefined are read as Latin-1, so no
    input is ever lost.
    """
    try:
        return line.decode('utf-8')
    except UnicodeDecodeError:
        return ''.join(bytes([b]).decode('cp1252', errors='ignore') or chr(b) for b in line)


def read_archive(path: Path) -> str:
    """
    Read an archive whose messages may use different text encodings.

    Args:
        path: Path to the mailing list archive file.

    Returns:
        The archive text, with line endings normalized to newlines.
    """
    text = '\n'.join(decode_line(line) for line in path.read_bytes().split(b'\n'))
    return text.replace('\r\n', '\n').replace('\r', '\n')


def parse_message(message: str) -> tuple[dict[str, str], str]:
    """
    Separate an email into its headers and body.

    Only the block before the first blank line is treated as headers, so
    headers quoted or forwarded in the body are never mistaken for real ones.

    Args:
        message: The raw email message text.

    Returns:
        A dict of header values keyed by lowercase name, and the body text.
    """
    head, _, body = message.lstrip('\n').partition('\n\n')
    headers: dict[str, str] = {}
    # Unfold continuation lines, which start with whitespace
    for line in re.sub(r'\n[ \t]+', ' ', head).split('\n'):
        name, colon, value = line.partition(':')
        if colon:
            headers.setdefault(name.lower(), value.strip())
    return headers, body.strip()


def split_messages(file_text: str) -> list[str]:
    """
    Split a mailing list archive into individual messages.

    A separator counts only if a From: header follows it, since message bodies
    sometimes quote separator lines.

    Args:
        file_text: The full text of the mailing list archive.

    Returns:
        A list of individual email messages.
    """
    return re.split(r'^From .*@.* \d{2}:\d{2}:\d{2} \d{4}$(?=\n+From: )', file_text, flags=re.MULTILINE)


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
        An EmailNode object, or None if essential fields are missing. Its
        message_id is empty if the message had none; see clean_repeated_ids.
    """
    headers, body = parse_message(message)

    # Date is required
    date = headers.get('date')
    if not date:
        return None

    # Reduce In-Reply-To to the bare message ID when it contains one, since
    # mail clients often add text such as "Your message of ..." around it
    in_reply_to = headers.get('in-reply-to', '')
    reply_id = re.search(r'<[^<>\s]+@[^<>\s]+>', in_reply_to)
    if reply_id:
        in_reply_to = reply_id.group(0)

    # Some mailers, mostly for spam, send an empty ID such as "<>"
    message_id = headers.get('message-id', '')
    if not message_id.strip('<> '):
        message_id = ''

    return EmailNode(
        message_id=message_id,
        index=index,
        from_author=headers.get('from') or 'Unknown',
        date=date,
        to_author=headers.get('to', ''),
        subject=headers.get('subject', ''),
        in_reply_to=in_reply_to,
        body=body
    )


def clean_repeated_ids(nodes: list[EmailNode]) -> list[EmailNode]:
    """
    Drop exact copies and give every other message a unique ID.

    Messages without an ID get one generated from their position.
    The first message with an ID keeps it, and later ones get a numbered suffix
    such as '<id>#2'. A reply to a shared ID is pointed at the closest earlier
    message that had it or, if there is none, at the first one.

    Args:
        nodes: List of EmailNode objects, in archive order. Modified in place.

    Returns:
        The nodes that remain, each with a unique message_id.
    """
    seen: set[tuple[str, ...]] = set()
    by_id: dict[str, list[EmailNode]] = {}
    kept: list[EmailNode] = []

    for node in nodes:
        key = (node.message_id, node.from_author, node.date, node.subject,
               ' '.join(node.body.split()))
        if key not in seen:
            seen.add(key)
            kept.append(node)
            node.message_id = node.message_id or f"generated-{node.index}"
            by_id.setdefault(node.message_id, []).append(node)

    shared = {message_id: group for message_id, group in by_id.items() if len(group) > 1}
    for group in shared.values():
        for number, node in enumerate(group[1:], start=2):
            node.message_id = f"{node.message_id}#{number}"

    for node in kept:
        candidates = [n for n in shared.get(node.in_reply_to, []) if n is not node]
        if candidates:
            earlier = [n for n in candidates if n.index < node.index]
            node.in_reply_to = (earlier[-1] if earlier else candidates[0]).message_id

    return kept


def build_edges(nodes: list[EmailNode], sparse: bool = False) -> list[EmailEdge]:
    """
    Build edges between email nodes based on threading relationships.

    By default, every message links to all earlier messages with the same
    subject, so edges grow with the square of the size of each thread. In sparse
    mode, each message has at most one edge: to the message it replies to or, if
    that is unknown or not in the archive, to the previous one on the subject.

    Edges are created based on:
    1. Message-ID to In-Reply-To matching (explicit threading)
    2. Normalized subject matching (implicit threading), except for messages
       with no subject, which are otherwise unrelated
    Each edge's basis records which applied; 'reply' wins if both did.

    Args:
        nodes: List of EmailNode objects, in archive order.
        sparse: Whether to link each message to at most one other.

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
        if normalized and normalized != NO_SUBJECT:
            if normalized not in subject_to_nodes:
                subject_to_nodes[normalized] = []
            subject_to_nodes[normalized].append(node)

    def add_edge(source_id: str, target_id: str, basis: str) -> None:
        """Add an edge if it doesn't already exist."""
        edge_key = (source_id, target_id)
        if edge_key not in seen_edges and source_id != target_id:
            edges.append(EmailEdge(source=source_id, target=target_id, basis=basis))
            seen_edges.add(edge_key)

    previous_on_subject: dict[str, EmailNode] = {}

    for node in nodes:
        # Check for explicit In-Reply-To threading
        has_parent = node.in_reply_to in id_to_node and node.in_reply_to != node.message_id
        if has_parent:
            add_edge(node.message_id, node.in_reply_to, 'reply')

        # Check for subject-based threading
        normalized = normalize_subject(node.subject)
        if sparse:
            if not has_parent and normalized in previous_on_subject:
                add_edge(node.message_id, previous_on_subject[normalized].message_id, 'subject')
            if normalized in subject_to_nodes:
                previous_on_subject[normalized] = node
            continue

        for related_node in subject_to_nodes.get(normalized, []):
            # Only link to earlier messages (by index) to avoid duplicates
            if related_node.index >= node.index:
                break
            add_edge(node.message_id, related_node.message_id, 'subject')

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
    messages = split_messages(read_archive(input_path))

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

    parsed_count = len(all_nodes)
    all_nodes = clean_repeated_ids(all_nodes)

    # Build edges between nodes
    all_edges = build_edges(all_nodes, sparse=args.sparse)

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
        writer.writerow(['Source', 'Target', 'Type', 'Basis'])
        for edge in all_edges:
            writer.writerow(edge.to_row())

    print(f"Processed {len(all_nodes)} messages, skipped {skipped_count}, "
          f"dropped {parsed_count - len(all_nodes)} exact copies.")
    print(f"Found {len(all_edges)} edges (relationships).")
    print(f"Output: {nodefile}, {edgefile}")


if __name__ == '__main__':
    main()
