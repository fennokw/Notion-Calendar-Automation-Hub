import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
import json
import zipfile
from export_canvas_course import Canvas, CourseExport, ExportError, select_course, safe_name, archive_course

class ExportTests(unittest.TestCase):
    def test_selector(self):
        courses = [{'id': 7, 'name': 'Unified Engineering', 'course_code': '16.001'},
                   {'id': 8, 'name': 'Unified Systems', 'course_code': '16.002'}]
        self.assertEqual(select_course(courses, '7')['id'], 7)
        self.assertEqual(select_course(courses, '16.002')['id'], 8)
        self.assertRaises(ExportError, select_course, courses, 'Unified')
        self.assertRaises(ExportError, select_course, courses, '999')

    def test_path_safety(self):
        self.assertNotIn('/', safe_name('../../escape'))
        self.assertNotIn('\\', safe_name('a\\b'))

    def test_pagination(self):
        api = Canvas('https://canvas.example.edu', 'fake')
        # requests Response supports context management; use MagicMock.
        from unittest.mock import MagicMock
        a, b = MagicMock(), MagicMock()
        for obj in (a,b):
            obj.__enter__.return_value = obj
        a.json.return_value = [{'id': 1}]
        a.links = {'next': {'url': 'https://canvas.example.edu/api/v1/courses?page=2'}}
        a.url = 'https://canvas.example.edu/api/v1/courses'
        b.json.return_value = [{'id': 2}]
        b.links = {}
        api.request = Mock(side_effect=[a,b])
        self.assertEqual(list(api.many('/api/v1/courses')), [{'id': 1}, {'id': 2}])
        self.assertIsNone(api.request.call_args_list[1].args[1])

    def test_cross_origin_api_rejected(self):
        session = Mock()
        api = Canvas('https://canvas.example.edu', 'fake', session)
        with self.assertRaises(ExportError):
            api.request('https://other.example/api/v1/courses')
        session.get.assert_not_called()

    def test_download_redirect_no_token(self):
        session = Mock()
        a, b = Mock(), Mock()
        a.status_code, a.is_redirect, a.headers = 302, True, {'Location': 'https://cdn.example/file'}
        b.status_code, b.is_redirect = 200, False
        session.get.side_effect = [a,b]
        api = Canvas('https://canvas.example.edu', 'fake', session)
        api.request('/files/1/download', download=True)
        self.assertEqual(session.get.call_args_list[0].kwargs['headers']['Authorization'], 'Bearer fake')
        self.assertEqual(session.get.call_args_list[1].kwargs['headers'], {})

    def test_archive_and_partial_report(self):
        api = Mock()
        api.base = 'https://canvas.example.edu'
        course = {'id': 7, 'name': 'Course', 'course_code': '16.001'}
        def one(path, params=None):
            if '/pages/' in path:
                return {'page_id': 5, 'title': 'Notes', 'body': '<p>Study this</p>'}
            return {'syllabus_body': '<p>Course syllabus</p>'}
        def many(path, params=None):
            if path.endswith('/modules'):
                return iter([{'id': 1, 'name': 'Week 1'}])
            if path.endswith('/modules/1/items'):
                return iter([{'id': 3, 'type': 'Page', 'page_url': 'notes', 'title': 'Notes'}])
            if path.endswith('/assignments'):
                return iter([{'id': 9, 'name': 'Problem set', 'description': '<p>Find x</p>'}])
            if path.endswith('/files'):
                return iter([{'id': 10, 'display_name': 'notes.pdf'}, {'id': 11, 'display_name': 'missing.pdf'}])
            return iter([])
        def download(file, dest):
            if file['id'] == 11:
                raise ExportError('HTTP 403')
            dest.write_bytes(b'%PDF-example')
            return 12, 'hash'
        api.one.side_effect = one
        api.many.side_effect = many
        api.download.side_effect = download
        with tempfile.TemporaryDirectory() as tmp:
            path, manifest = archive_course(api, course, Path(tmp))
            self.assertEqual(len(manifest['resources']), 4)
            self.assertEqual(len(manifest['issues']), 1)
            with zipfile.ZipFile(path) as z:
                self.assertIn('COURSE_INDEX.md', z.namelist())
                self.assertIn('files/10-notes.pdf', z.namelist())
                self.assertEqual(json.loads(z.read('MANIFEST.json'))['course']['id'], 7)


    def test_link_only_homework_and_solutions(self):
        api = Mock()
        api.base = 'https://canvas.example.edu'
        course = {'id': 7, 'name': 'Course', 'course_code': 'TEST'}
        def one(path, params=None):
            if '/files/' in path:
                fid = int(path.split('/')[-1])
                return {'id': fid, 'hidden_for_user': True, 'locked_for_user': False,
                        'display_name': f'handout-{fid}.pdf', 'url': f'https://canvas.example.edu/files/{fid}/download'}
            return {}
        # Reproduce the real link-only pattern using entirely synthetic IDs
        # and verifier values. Include the data-display-name variant.
        body = ''.join(f'<a class="instructure_file_link inline_disabled" '
                       f'{"title" if fid % 2 else "data-display-name"}="handout-{fid}.pdf" '
                       f'href="https://canvas.example.edu/courses/7/files/{fid}?verifier=test-only&amp;wrap=1" '
                       f'data-api-endpoint="https://canvas.example.edu/api/v1/courses/7/files/{fid}">PDF</a>'
                       for fid in range(100, 128))
        def many(path, params=None):
            if path.endswith('/assignments'):
                return iter([{'id': 9, 'name': 'Homework', 'description': body}])
            if path.endswith('/files'):
                raise ExportError('HTTP 403')
            return iter([])
        def download(obj, dest):
            self.assertIn(f"/courses/7/files/{obj['id']}/download?", obj['url'])
            self.assertIn('verifier=test-only', obj['url'])
            self.assertNotIn('wrap=', obj['url'])
            dest.write_bytes(b'%PDF-example')
            return 12, 'hash'
        api.one.side_effect = one
        api.many.side_effect = many
        api.download.side_effect = download
        with tempfile.TemporaryDirectory() as tmp:
            archive, m = archive_course(api, course, Path(tmp))
            self.assertEqual(len(m['linked_file_coverage']), 28)
            self.assertTrue(all(x['status'] == 'downloaded' for x in m['linked_file_coverage']))
            self.assertEqual(len([x for x in m['resources'] if x['kind'] == 'files']), 28)
            self.assertEqual(len(m['issues']), 1)
            self.assertNotIn('test-only', json.dumps(m))
            with zipfile.ZipFile(archive) as z:
                self.assertIn('files/127-handout-127.pdf', z.namelist())
                self.assertIn('Downloaded 28 of 28', z.read('COURSE_INDEX.md').decode())

    def test_locked_and_unlinked_hidden_files_stay_unavailable(self):
        api = Mock()
        api.base = 'https://canvas.example.edu'
        with tempfile.TemporaryDirectory() as tmp:
            exporter = CourseExport(api, {'id': 7, 'name': 'Course'}, Path(tmp))
            exporter.remember_attachment('/courses/7/files/10?verifier=fake', '/api/v1/courses/7/files/10', 'locked.pdf', 'assignment')
            exporter.file({'id': 10, 'locked_for_user': True, 'hidden_for_user': True})
            exporter.file({'id': 11, 'hidden_for_user': True})
            api.download.assert_not_called()
            self.assertEqual(len(exporter.file_failures), 2)

    def test_same_course_only_and_denial_not_bypassed(self):
        api = Mock()
        api.base = 'https://canvas.example.edu'
        with tempfile.TemporaryDirectory() as tmp:
            exporter = CourseExport(api, {'id': 7, 'name': 'Course'}, Path(tmp))
            self.assertIsNone(exporter.remember_attachment('/courses/8/files/10', None, 'x.pdf', 'assignment'))
            self.assertIsNone(exporter.remember_attachment('https://other.example/files/10', None, 'x.pdf', 'assignment'))
            self.assertIsNone(exporter.remember_attachment('/courses/7/files/10', '/api/v1/courses/7/files/11', 'x.pdf', 'assignment'))
            exporter.remember_attachment('/courses/7/files/10?verifier=fake', '/api/v1/courses/7/files/10', 'x.pdf', 'assignment')
            api.download.side_effect = ExportError('HTTP 403')
            exporter.file({'id': 10, 'hidden_for_user': True, 'url': 'https://canvas.example.edu/files/10/download'})
            self.assertEqual(api.download.call_count, 1)
            self.assertEqual(exporter.file_failures[10], 'HTTP 403')
            self.assertNotIn(10, exporter.file_ids)

    def test_pdf_rejects_non_pdf_bytes(self):
        from unittest.mock import MagicMock
        api = Canvas('https://canvas.example.edu', 'fake')
        response = MagicMock()
        response.__enter__.return_value = response
        response.headers = {'Content-Type': 'application/octet-stream'}
        response.iter_content.return_value = [b'not a real PDF']
        api.request = Mock(return_value=response)
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'handout.pdf'
            with self.assertRaisesRegex(ExportError, 'not a PDF'):
                api.download({'url': '/files/1/download'}, dest)
            self.assertFalse(dest.exists())

if __name__ == '__main__':
    unittest.main()
