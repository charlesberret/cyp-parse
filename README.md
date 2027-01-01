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

Add `--sparse` to `splitter_csv.py` to give each message at most one edge: to the
message it replies to or, if that is unknown or not in the archive, to the previous
message with the same subject. This is closer to who answered whom.

The `Basis` column in the edges file is `reply` for links from an `In-Reply-To`
header and `subject` for links inferred from matching subjects.

Exact copies of a message are dropped. Other messages sharing an ID get a numbered
one, such as `<id>#2`, and messages with an empty ID get `generated-N`. A reply to a
shared ID is linked to the closest earlier message that had it.

Run the tests with `python3 -m unittest`.
