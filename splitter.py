#!/usr/bin/env python3
"""
Email Mailing List Splitter

Splits a mailing list archive file into individual email text files.
Each email is saved with a filename based on its date.
"""

import argparse
import re
from collections import Counter
from pathlib import Path
from typing import Optional

from splitter_csv import parse_message, split_messages


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Split a mailing list archive into individual email files.'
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


def date_to_filename(date: str) -> Optional[str]:
    """
    Convert a Date header to a filename-safe string.

    Args:
        date: The Date header value, with or without a leading weekday.

    Returns:
        A string such as '21_Sep_1992_13-24-27', or None if there is no time.
    """
    match = re.search(r'(?:.*, *)?(.* \d{1,2}:\d{2}(?::\d{2})?)', date)
    if not match:
        return None

    fname = match.group(1).strip().replace(' ', '_').replace(':', '-')
    return re.sub(r'[<>"/\\|?*]', '', fname)


def main() -> None:
    """Main entry point for the email splitter."""
    args = parse_arguments()

    # Get input file - from argument or prompt
    if args.input_file:
        file_to_split = args.input_file
    else:
        file_to_split = input('What file should be split? ')

    # Validate input file exists
    input_path = Path(file_to_split)
    if not input_path.exists():
        print(f"Error: File '{file_to_split}' not found.")
        return

    if not input_path.is_file():
        print(f"Error: '{file_to_split}' is not a file.")
        return

    # Create output directory if needed
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    # Read and split the file
    with open(input_path, 'r', encoding='utf-8', errors='replace') as f:
        ftext = f.read()

    messages = split_messages(ftext)

    processed_count = 0
    skipped_count = 0
    name_counts: Counter[str] = Counter()

    for message in messages:
        if not message.strip():
            continue

        headers, body = parse_message(message)
        fname = date_to_filename(headers.get('date', ''))
        if not fname:
            skipped_count += 1
            continue

        # Number messages sharing a timestamp. Counting within this run, rather
        # than checking the disk, means a rerun replaces its earlier output.
        suffix = f"_{name_counts[fname]}" if name_counts[fname] else ''
        name_counts[fname] += 1
        output_path = output_dir / f"{fname}{suffix}.txt"

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(body)

        processed_count += 1

    print(f"Processed {processed_count} messages, skipped {skipped_count} (no usable date).")


if __name__ == '__main__':
    main()
