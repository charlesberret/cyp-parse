# cyp-parse

Parses plain-text mailing list archives. Requires Python 3.9+ and no other packages.

    # Gephi CSVs: archive_nodes.csv and archive_edges.csv
    python3 splitter_csv.py archive.txt -o output/

    # One text file per message, named by date
    python3 splitter.py archive.txt -o output/

Both prompt for a filename if none is given. An edge points from a message to
an earlier one it replies to (`In-Reply-To`), or to every earlier message with the
same subject, ignoring `Re:` and `Fwd:`. Messages with no subject are linked only
by `In-Reply-To`.

Run the tests with `python3 -m unittest`.
