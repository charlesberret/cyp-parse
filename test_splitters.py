import unittest

from splitter import date_to_filename
from splitter_csv import (build_edges, clean_repeated_ids, decode_line,
                          parse_email_message, split_messages)

SEP = 'From a@example.com Mon, 21 Sep 92 13:24:27 1992\n'


def message(msg_id, subject, body='Hello', extra=''):
    return (f'{SEP}From: a@example.com\nDate: Mon, 21 Sep 1992 13:24:27 +0000\n'
            f'Subject: {subject}\nMessage-Id: <{msg_id}@x>\n{extra}\n{body}\n\n')


def parse(text, sparse=False):
    nodes = [parse_email_message(m, i) for i, m in enumerate(split_messages(text))
             if m.strip()]
    nodes = clean_repeated_ids(nodes)
    return nodes, {(e.source, e.target) for e in build_edges(nodes, sparse)}


class SplitterTests(unittest.TestCase):
    def test_quoted_headers_and_separators_stay_in_body(self):
        body = f'> {SEP}> To: b@example.com\nTo: c@example.com\nIn-Reply-To: <z@x>'
        nodes, _ = parse(message('1', 'Hi', body))
        self.assertEqual(len(nodes), 1)
        self.assertEqual(nodes[0].body, body)
        self.assertEqual((nodes[0].to_author, nodes[0].in_reply_to), ('', ''))
        self.assertEqual(nodes[0].message_id, '<1@x>')

    def test_separator_without_from_header_stays_in_body(self):
        body = f'Forwarded:\n\n{SEP}Subject: Press release\n\nText'
        nodes, _ = parse(message('1', 'Hi', body) + message('2', 'Other'))
        self.assertEqual([n.body for n in nodes], [body, 'Hello'])

    def test_decoding(self):
        self.assertEqual(decode_line('dépôt'.encode('utf-8')), 'dépôt')
        self.assertEqual(decode_line('dépôt •'.encode('cp1252')), 'dépôt •')
        self.assertEqual(decode_line(b'\xe9\x81'), 'é\x81')

    def test_in_reply_to_is_not_read_as_to(self):
        nodes, edges = parse(message('1', 'Hi') + message(
            '2', 'Other', extra='In-Reply-To: Your message <1@x>\n'))
        self.assertEqual(nodes[1].to_author, '')
        self.assertEqual(edges, {('<2@x>', '<1@x>')})

    def test_subject_edges(self):
        _, edges = parse(message('1', 'Hi') + message('2', 'Re: RE: hi')
                         + message('3', 'Hi everyone'))
        self.assertEqual(edges, {('<2@x>', '<1@x>')})

    def test_missing_subjects_are_not_linked(self):
        _, edges = parse(message('1', 'No Subject') + message('2', 'No Subject'))
        self.assertEqual(edges, set())

    def test_sparse_edges(self):
        text = (message('1', 'Hi') + message('2', 'Re: Hi') + message('3', 'Re: Hi')
                + message('4', 'Re: Hi', extra='In-Reply-To: <1@x>\n')
                + message('5', 'Re: Hi', extra='In-Reply-To: <absent@x>\n')
                + message('6', 'No Subject') + message('7', 'No Subject'))
        _, edges = parse(text, sparse=True)
        self.assertEqual(edges, {('<2@x>', '<1@x>'), ('<3@x>', '<2@x>'),
                                 ('<4@x>', '<1@x>'), ('<5@x>', '<4@x>')})

    def test_edge_basis(self):
        nodes, _ = parse(message('1', 'Hi') + message('2', 'Re: Hi')
                         + message('3', 'Re: Hi', extra='In-Reply-To: <1@x>\n'))
        dense = {(e.source, e.target): e.basis for e in build_edges(nodes)}
        self.assertEqual(dense, {('<2@x>', '<1@x>'): 'subject',
                                 ('<3@x>', '<1@x>'): 'reply',
                                 ('<3@x>', '<2@x>'): 'subject'})
        sparse = {(e.source, e.target): e.basis for e in build_edges(nodes, sparse=True)}
        self.assertEqual(sparse, {('<2@x>', '<1@x>'): 'subject',
                                  ('<3@x>', '<1@x>'): 'reply'})

    def test_exact_copies_are_dropped(self):
        nodes, _ = parse(message('1', 'Hi') * 2 + message('1', 'Hi', 'Different'))
        self.assertEqual([n.message_id for n in nodes], ['<1@x>', '<1@x>#2'])

    def test_empty_ids_are_replaced(self):
        text = message('1', 'A') + message('2', 'B') + message('1', 'A')
        nodes, _ = parse(text.replace('<1@x>', '<>').replace('<2@x>', '< >'))
        self.assertEqual([n.message_id for n in nodes], ['generated-1', 'generated-2'])

    def test_reply_to_shared_id_uses_closest_earlier_message(self):
        reply = 'In-Reply-To: <1@x>\n'
        nodes, edges = parse(message('1', 'A') + message('2', 'B', extra=reply)
                             + message('1', 'C') + message('3', 'D', extra=reply)
                             + message('1', 'E'))
        self.assertEqual(edges, {('<2@x>', '<1@x>'), ('<3@x>', '<1@x>#2')})
        self.assertEqual(nodes[3].in_reply_to, '<1@x>#2')

    def test_date_filenames(self):
        for date in ('Mon, 21 Sep 1992 13:24:27 +0000', '21 Sep 1992 13:24:27 GMT'):
            self.assertEqual(date_to_filename(date), '21_Sep_1992_13-24-27')
        self.assertIsNone(date_to_filename(''))


if __name__ == '__main__':
    unittest.main()
