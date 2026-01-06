#!/usr/bin/env python3
"""
Email Mailing List Splitter

Splits a mailing list archive file into individual email text files.
Each email is saved with a filename based on its date.
"""

import argparse
import os
import re
from pathlib import Path
from typing import Optional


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


def extract_date_filename(message: str) -> Optional[str]:
    """
    Extract a filename-safe date string from an email message.

    Args:
        message: The raw email message text.

    Returns:
        A sanitized date string suitable for a filename, or None if no date found.
    """
    match = re.search(r'Date: .*, (.* \d{2}:\d{2}:\d{2})', message)
    if not match:
        return None

    fname = match.group(1)
    fname = fname.replace(' ', '_')
    fname = fname.replace(':', '-')
    # Remove any other problematic characters
    fname = re.sub(r'[<>:"/\\|?*]', '', fname)
    return fname


def extract_plain_text_content(message: str) -> str:
    """
    Extract plain text content from an email message.

    Args:
        message: The raw email message text.

    Returns:
        The plain text body of the email, or the full message if extraction fails.
    """
    match = re.search(r'From: .*Content-Type: text/plain(.*)', message, flags=re.DOTALL)
    if match:
        return match.group(1)
    return message


def get_unique_filename(base_path: Path, extension: str = '.txt') -> Path:
    """
    Generate a unique filename by appending a counter if the file already exists.

    Args:
        base_path: The desired file path without extension.
        extension: The file extension to use.

    Returns:
        A unique file path that doesn't exist.
    """
    candidate = base_path.with_suffix(extension)
    if not candidate.exists():
        return candidate

    counter = 1
    while True:
        candidate = base_path.parent / f"{base_path.name}_{counter}{extension}"
        if not candidate.exists():
            return candidate
        counter += 1


def split_messages(file_text: str) -> list[str]:
    """
    Split a mailing list archive into individual messages.

    Args:
        file_text: The full text of the mailing list archive.

    Returns:
        A list of individual email messages.
    """
    return re.split(r'From .*@.* \d{2}:\d{2}:\d{2} \d{4}', file_text)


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

    for message in messages:
        if not message.strip():
            continue

        fname = extract_date_filename(message)
        if not fname:
            skipped_count += 1
            continue

        content = extract_plain_text_content(message)
        base_path = output_dir / fname
        output_path = get_unique_filename(base_path)

        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(content)

        processed_count += 1

    print(f"Processed {processed_count} messages, skipped {skipped_count} (no date found).")


if __name__ == '__main__':
    main()
